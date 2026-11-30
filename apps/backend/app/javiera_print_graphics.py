"""Bounded inspection of signature captions already present in EMF drawings."""
from __future__ import annotations

import posixpath
import re
import struct
from xml.etree import ElementTree as ET

from .javiera_excel import Q, R, cell_text, set_text

X = "{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _key(value: str) -> str:
    return re.sub(r"[\W_]+", "", value.casefold())


def emf_caption_text(raw: bytes) -> str:
    """Read Unicode text records; never execute or rewrite graphic resources."""
    if len(raw) < 88 or raw[40:44] != b" EMF":
        return ""
    parts = []
    offset = 0
    while offset + 8 <= len(raw):
        kind, size = struct.unpack_from("<II", raw, offset)
        if size < 8 or offset + size > len(raw):
            return ""
        if kind == 84 and size >= 76:  # EMR_EXTTEXTOUTW / EMRTEXT
            count, start, options = struct.unpack_from("<III", raw, offset + 44)
            if not options & 16 and start >= 76 and start + count * 2 <= size:
                try:
                    parts.append(raw[offset + start:offset + start + count * 2].decode("utf-16le"))
                except UnicodeDecodeError:
                    return ""
        offset += size
    return " ".join(parts) if offset == len(raw) else ""


def _relationships(z, part: str) -> dict[str, str]:
    path = posixpath.dirname(part) + "/_rels/" + posixpath.basename(part) + ".rels"
    if path not in z.namelist():
        return {}
    return {r.get("Id"): posixpath.normpath(posixpath.join(posixpath.dirname(part), r.get("Target", ""))).lstrip("/")
            for r in ET.fromstring(z.read(path)) if r.get("TargetMode") != "External"}


def drop_duplicate_signature_labels(z, part: str, source: ET.Element, strings: list[str]) -> int:
    """Keep drawing captions; clear only matching static cells inside anchors.

    Formulas, identities, unrelated text, cropped drawings and unknown graphic
    formats remain untouched. The original ZIP and image bytes are unchanged.
    """
    drawing = source.find(Q("drawing"))
    path = _relationships(z, part).get(drawing.get("{" + R + "}id")) if drawing is not None else None
    if not path or path not in z.namelist():
        return 0
    images = _relationships(z, path)
    defaults = source.find(Q("sheetFormatPr"))
    default_height = float(defaults.get("defaultRowHeight", "15")) if defaults is not None else 15
    heights = {int(row.get("r")): float(row.get("ht", str(default_height)))
               for row in source.findall(".//" + Q("row"))}
    removed = 0
    for anchor in ET.fromstring(z.read(path)):
        start = anchor.find(X + "from")
        blip = anchor.find(".//" + A + "blip")
        crop = anchor.find(".//" + A + "srcRect")
        properties = anchor.find(".//" + X + "cNvPr")
        if properties is not None and properties.get("hidden") in {"1", "true"}:
            continue
        if start is None or blip is None or crop is not None and any(value != "0" for value in crop.attrib.values()):
            continue
        image = images.get(blip.get("{" + R + "}embed"))
        if not image or not image.endswith(".emf") or image not in z.namelist():
            continue
        caption = _key(emf_caption_text(z.read(image)))
        if not caption:
            continue
        first_row = int(start.findtext(X + "row")) + 1
        first_col = int(start.findtext(X + "col")) + 1
        end = anchor.find(X + "to")
        if end is not None:
            last_row = int(end.findtext(X + "row")) + 1
            last_col = int(end.findtext(X + "col")) + 1
        else:
            extent = anchor.find(X + "ext")
            if extent is None:
                continue
            remaining = (int(extent.get("cy", "0")) + int(start.findtext(X + "rowOff", "0"))) / 12700
            for last_row in range(first_row, first_row + 1000):
                remaining -= heights.get(last_row, default_height)
                if remaining <= 0:
                    break
            else:
                continue
            last_col = first_col
        for cell in source.findall(".//" + Q("c")):
            value = cell_text(cell, strings).strip()
            if cell.find(Q("f")) is not None or not value.upper().startswith("FIRMA ") or len(_key(value)) < 15:
                continue
            match = re.fullmatch(r"([A-Z]{1,3})(\d+)", cell.get("r", ""))
            if not match:
                continue
            column = 0
            for letter in match[1]:
                column = column * 26 + ord(letter) - 64
            if first_row <= int(match[2]) <= last_row and first_col <= column <= last_col and _key(value) in caption:
                set_text(source, cell.get("r"), "")
                removed += 1
    return removed
