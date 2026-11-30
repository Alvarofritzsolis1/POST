"""Duplicate static captions, with synthetic Unicode EMF records."""
import io
import struct
from zipfile import ZipFile
from xml.etree import ElementTree as ET

import pytest

from app.javiera_excel import Q, R, set_text, cell_text
from app.javiera_print_graphics import emf_caption_text, drop_duplicate_signature_labels

CAPTION = "FIRMA REPRESENTANTE EMPRESA CONTRATISTA"


def emf_text(text):
    value = text.encode("utf-16le")
    size = (76 + len(value) + 3) // 4 * 4
    record = bytearray(size)
    struct.pack_into("<II", record, 0, 84, size)
    struct.pack_into("<III", record, 44, len(value)//2, 76, 0)
    record[76:76+len(value)] = value
    header = bytearray(88)
    struct.pack_into("<II", header, 0, 1, 88)
    header[40:44] = b" EMF"
    return bytes(header + record)


@pytest.mark.parametrize("cropped,malformed,hidden", [(False,False,False),(True,False,False),(False,True,False),(False,False,True)])
@pytest.mark.parametrize("one_cell", [False, True])
def test_remove_only_proven_duplicate_inside_drawing(cropped, malformed, hidden, one_cell):
    source = ET.Element(Q("worksheet"))
    ET.SubElement(source, Q("sheetData"))
    set_text(source, "A230", CAPTION)
    set_text(source, "A260", CAPTION)  # Outside the image.
    set_text(source, "B230", "FIRMA DE OTRA PERSONA")
    formula = ET.SubElement(ET.SubElement(source.find(Q("sheetData")), Q("row"), {"r":"231"}), Q("c"), {"r":"A231","t":"str"})
    ET.SubElement(formula,Q("f")).text = "'Datos Contrato'!C17"
    ET.SubElement(formula,Q("v")).text = CAPTION
    ET.SubElement(source, Q("drawing"), {"{"+R+"}id":"drawing"})
    crop = '<a:srcRect l="10"/>' if cropped else ''
    drawing = f'''<x:wsDr xmlns:x="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="{R}"><x:twoCellAnchor><x:from><x:col>0</x:col><x:row>228</x:row></x:from><x:to><x:col>1</x:col><x:row>231</x:row></x:to><x:pic><x:blipFill><a:blip r:embed="image"/>{crop}</x:blipFill></x:pic></x:twoCellAnchor></x:wsDr>'''
    if one_cell:
        drawing = drawing.replace('twoCellAnchor','oneCellAnchor').replace('<x:to><x:col>1</x:col><x:row>231</x:row></x:to>', '<x:ext cx="3000000" cy="450000"/>')
    if hidden:
        drawing = drawing.replace('<x:pic>', '<x:pic><x:nvPicPr><x:cNvPr hidden="1"/></x:nvPicPr>')
    graphic = emf_text(CAPTION) if not malformed else b"not an EMF"
    output = io.BytesIO()
    with ZipFile(output,"w") as z:
        z.writestr("xl/worksheets/_rels/sheet.xml.rels", '<Relationships><Relationship Id="drawing" Target="../drawings/drawing.xml"/></Relationships>')
        z.writestr("xl/drawings/drawing.xml", drawing)
        z.writestr("xl/drawings/_rels/drawing.xml.rels", '<Relationships><Relationship Id="image" Target="../media/signature.emf"/></Relationships>')
        z.writestr("xl/media/signature.emf", graphic)
    with ZipFile(io.BytesIO(output.getvalue())) as z:
        removed = drop_duplicate_signature_labels(z,"xl/worksheets/sheet.xml",source,[])
        assert removed == (0 if cropped or malformed or hidden else 1)
        assert z.read("xl/media/signature.emf") == graphic
    cells = {c.get("r"):c for c in source.findall(".//"+Q("c"))}
    assert cell_text(cells["A230"],[]) == (CAPTION if cropped or malformed or hidden else "")
    assert cell_text(cells["A260"],[]) == CAPTION
    assert cell_text(cells["A231"],[]) == CAPTION
    assert cells["A231"].find(Q("f")) is not None
    assert cell_text(cells["B230"],[]) == "FIRMA DE OTRA PERSONA"


def test_emf_invalid_offsets_do_not_return_caption():
    raw = bytearray(emf_text(CAPTION))
    struct.pack_into("<I",raw,88+4,len(raw)*2)
    assert emf_caption_text(bytes(raw)) == ""
