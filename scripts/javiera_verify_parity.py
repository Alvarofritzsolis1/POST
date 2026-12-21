"""Offline comparison of ten JAVIERA PDF pairs. Only use trusted local inputs.

Run with Python 3.11+ and PyMuPDF. The original PDFs must be exported separately
from the approved workbook, using exactly the same synthetic data as the candidate.
Each directory contains <code>.pdf for each code in SHEETS.

python scripts/javiera_verify_parity.py original.xlsx > inventory.json
python scripts/javiera_verify_parity.py original.xlsx excel_pdf/ native_pdf/ > parity.json

An inventory alone returns 2 (unverified). A complete A4 match returns 0, any
mismatch or missing pair returns 1. No text, images or file paths are exported.
Each run checks one case. Repeat for each role, activity and boundary case.
This does not validate formulas, signatures or correctness of the source data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import fitz

SHEETS = {
    "labor_contract": "Contrato Imprimible",
    "transfer_addendum": "Anexo Traslado",
    "extension_addendum": "Anexo extension contrato",
    "sworn_declaration": "DECLARACION JURADA",
    "internal_rules_receipt": "REGLAMENTO INTERNO",
    "ppe_delivery": "Registros Entrega EPP",
    "irl": "IRL",
    "pts": "PTS.",
    "pts_receipt": "ENTREGA PTS",
    "induction": "INDUCCION PREVENCION",
}
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
DPI = 144


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def relationships(book: ZipFile, part: str) -> dict[str, str]:
    parent, name = posixpath.split(part)
    file = posixpath.join(parent, "_rels", name + ".rels")
    return {
        rel.attrib["Id"]: posixpath.normpath(posixpath.join(parent, rel.attrib["Target"])).lstrip("/")
        for rel in ET.fromstring(book.read(file))
        if rel.get("TargetMode") != "External"
    }


def inventory(path: Path) -> dict:
    """Count formula cells and pictures without loading private cell values into the report."""
    result = {}
    all_formula_cells = 0
    all_formula_hash = hashlib.sha256()
    cached_formula_errors = 0
    with ZipFile(path) as book:
        workbook = "xl/workbook.xml"
        refs = relationships(book, workbook)
        sheets = ET.fromstring(book.read(workbook)).findall("./{*}sheets/{*}sheet")
        # Inventory every formula, including support sheets and shared formulas.
        # Digest sheet names, coordinates, formula attributes and expressions;
        # never expose source formulas, cached values or private sheet names.
        formulas_by_part = {}
        for sheet in sheets:
            part = refs[sheet.attrib[RID]]
            root = ET.fromstring(book.read(part))
            formula_hash = hashlib.sha256()
            count = errors = 0
            for cell in root.findall(".//{*}c"):
                formula = cell.find("{*}f")
                if formula is None:
                    continue
                count += 1
                errors += cell.get("t") == "e"
                item = json.dumps([cell.get("r", ""), sorted(formula.attrib.items()),
                                   formula.text or ""], ensure_ascii=False,
                                  separators=(",", ":")).encode("utf-8")
                formula_hash.update(item + b"\n")
            all_formula_cells += count
            cached_formula_errors += errors
            all_formula_hash.update(json.dumps([sheet.get("name", ""), count,
                                               formula_hash.hexdigest()],
                                              ensure_ascii=False).encode("utf-8") + b"\n")
            formulas_by_part[part] = (count, formula_hash.hexdigest())
        for code, name in SHEETS.items():
            matches = [s for s in sheets if s.get("name", "").strip() == name]
            if len(matches) != 1:
                result[code] = {"sheet": name, "status": "missing_or_ambiguous"}
                continue
            part = refs[matches[0].attrib[RID]]
            xml = ET.fromstring(book.read(part))
            pictures = 0
            for drawing in xml.findall("./{*}drawing"):
                target = relationships(book, part)[drawing.attrib[RID]]
                pictures += len(ET.fromstring(book.read(target)).findall(".//{*}pic"))
            result[code] = {"sheet": name, "status": "present",
                            "formulas": formulas_by_part[part][0],
                            "formula_sha256": formulas_by_part[part][1], "pictures": pictures}
    return {"workbook_sha256": digest(path), "documents": result,
            "formula_inventory": {"sheets": len(sheets), "formula_cells": all_formula_cells,
                                  "cached_formula_errors": cached_formula_errors,
                                  "formula_sha256": all_formula_hash.hexdigest()}}


def fingerprint(page: fitz.Page) -> dict:
    rect = page.rect
    # ISO A4 portrait or landscape, within one PDF point of integer rounding.
    a4 = all(abs(a - b) <= 1 for a, b in zip(sorted([rect.width, rect.height]), [595.28, 841.89]))
    if max(rect.width, rect.height) > 1500:
        raise ValueError("oversize_page")
    pix = page.get_pixmap(dpi=DPI, colorspace=fitz.csRGB, alpha=False, annots=True)
    pixels = pix.samples
    if pixels == pixels[:3] * (pix.width * pix.height):
        raise ValueError("blank_page")
    return {
        "size": [rect.width, rect.height], "a4": a4,
        "rotation": page.rotation,
        "rgb_sha256": hashlib.sha256(pixels).hexdigest(),
        "text_sha256": hashlib.sha256(page.get_text("text", sort=True).encode()).hexdigest(),
    }


def compare(reference: Path, candidate: Path) -> dict:
    if not reference.is_file():
        return {"status": "missing_reference"}
    if not candidate.is_file():
        return {"status": "missing_candidate"}
    if reference.samefile(candidate):
        return {"status": "same_file"}
    details = {"reference_sha256": digest(reference), "candidate_sha256": digest(candidate)}
    with fitz.open(reference) as original, fitz.open(candidate) as current:
        if any(not doc.is_pdf or doc.needs_pass or doc.is_repaired or not len(doc)
               for doc in (original, current)):
            return {**details, "status": "invalid_pdf"}
        details.update(reference_pages=len(original), candidate_pages=len(current))
        if len(original) != len(current):
            return {**details, "status": "pagination_mismatch"}
        pages = []
        for index in range(len(original)):
            try:
                left, right = fingerprint(original[index]), fingerprint(current[index])
            except ValueError as error:
                reason = str(error) if str(error) in {"oversize_page", "blank_page"} else "invalid_page"
                pages.append({"page": index + 1, "differences": [reason]})
                continue
            pages.append({"page": index + 1, "reference_a4": left["a4"], "candidate_a4": right["a4"],
                          "differences": [k for k in left if left[k] != right[k]]})
        matched = all(not page["differences"] for page in pages)
        return {**details, "status": "match" if matched else "mismatch", "pages": pages,
                "a4": all(p.get("candidate_a4", False) for p in pages)}


def verify(workbook: Path, reference: Path, candidate: Path) -> dict:
    report = inventory(workbook)
    report.update(dpi=DPI, pymupdf=fitz.VersionBind)
    seen = {}
    for code, entry in report["documents"].items():
        if entry["status"] != "present":
            continue
        try:
            pair = compare(reference / f"{code}.pdf", candidate / f"{code}.pdf")
        except (RuntimeError, ValueError, OSError, fitz.FileDataError):
            pair = {"status": "unreadable_pair"}
        entry.update(pair)
        # Prevent a duplicated reference PDF from passing as different forms.
        key = pair.get("reference_sha256")
        if key and key in seen:
            entry["status"] = "duplicate_reference"
            report["documents"][seen[key]]["status"] = "duplicate_reference"
        elif key:
            seen[key] = code
    report["matches"] = sum(v["status"] == "match" for v in report["documents"].values())
    report["all_a4"] = all(v.get("a4", False) for v in report["documents"].values())
    report["verified"] = report["matches"] == len(SHEETS) and report["all_a4"]
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("reference", type=Path, nargs="?")
    parser.add_argument("candidate", type=Path, nargs="?")
    args = parser.parse_args()
    if bool(args.reference) != bool(args.candidate):
        parser.error("Supply both PDF directories or neither.")
    try:
        if args.reference:
            report = verify(args.workbook, args.reference, args.candidate)
            code = 0 if report["verified"] else 1
        else:
            report = {**inventory(args.workbook), "verified": False, "status": "inventory_only"}
            code = 2
    except (BadZipFile, ET.ParseError, KeyError, ValueError, OSError):
        report, code = {"verified": False, "status": "invalid_workbook"}, 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

