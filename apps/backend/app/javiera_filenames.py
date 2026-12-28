"""Readable, filesystem-safe PDF download names for immutable document snapshots."""
from __future__ import annotations

import re
from urllib.parse import quote

from .javiera_logic import DOCUMENT_BY_CODE, field


def _clean(value, limit=90):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', " ", str(value or ""))
    return " ".join(value.split()).strip(" .")[:limit].strip(" .")


def document_filename(code, content, *, fallback="", batch=False):
    content = content or {}
    values = content.get("values") or {}
    # Use the printed title (editable admin format) and exact identity in the
    # emitted snapshot, rather than a later change to the worker's profile.
    title = "Paquete de documentos" if batch else _clean(content.get("title") or
        DOCUMENT_BY_CODE.get(code, ("", "", "Documento"))[2])
    if code == "irl" and not batch:
        title = "IRL" + (" - " + _clean(values.get("role"), 65) if values.get("role") else "")
    if code == "pts" and not batch and values.get("extra.activity"):
        title = ("PTS - " + _clean(values["extra.activity"], 65))
    name = _clean(values.get("worker.name") or values.get("employer.name") or fallback, 95)
    return " - ".join(part for part in (title or "Documento", name) if part) + ".pdf"


def inline_disposition(filename, kind="inline"):
    # RFC 5987 permits accents without raw non-ASCII or header injection.
    return kind + "; filename*=UTF-8''" + quote(filename, safe="")


def snapshot_filename(code, snapshot, *, batch=False):
    """Name the actual issued PDF, never a later edited worker or company."""
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    content = snapshot.get("content")
    if not isinstance(content, dict):
        data = snapshot.get("data")
        data = data if isinstance(data, dict) else snapshot
        content = {"values": {key: field(data, key) for key in
                              ("worker.name", "employer.name", "role", "extra.activity")}}
    return document_filename(code, content, batch=batch)
