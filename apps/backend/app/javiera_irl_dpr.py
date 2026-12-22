"""DPR-IRL-03 v8.0. Base sin identidades ni datos de un oficio concreto."""

from datetime import date
from pathlib import Path
import re
from unicodedata import normalize

import fitz

BASE = Path(__file__).with_name("templates") / "irl_dpr_03_base.pdf"
WORK = (
    "(perfil técnico)",
    "Espacio de trabajo",
    "Condiciones ambientales del puesto de trabajo",
    "Condiciones de orden y aseo exigidas en el puesto de trabajo",
    "Máquinas y herramientas de trabajo que se deberán emplear",
)
PRODUCT = (
    "Nombre del producto",
    "Sinónimo",
    "Fórmula",
    "Aspecto",
    "Olor",
    "Modo de empleo",
    "Límites de exposición",
    "Forma de almacenamiento",
    "Uso correcto de EPP",
    "Medidas sobre primeros auxilios",
    "Información técnica de la etiqueta (DS 57 MINSAL)",
    "Otra información relevante contenida en la HDS",
)
Y = (144, 185, 229, 269, 310, 354, 392, 418, 462, 502, 543, 581, 621)
X = (18, 112, 264, 382, 568)
COLUMNS = ["Actividad o tarea", "Peligro", "Riesgo", "Medida preventiva"]


def _split(value, labels):
    # Split by the named boundaries, never by arbitrary paragraph breaks.
    pattern = r"(?im)^(" + "|".join(map(re.escape, labels)) + r"):[ \t]*\n"
    pieces = re.split(pattern, value.replace("\r\n", "\n"))
    if pieces[0].strip() or [v.casefold() for v in pieces[1::2]] != [
        v.casefold() for v in labels
    ]:
        raise ValueError(
            "Completa los apartados en orden desde "
            + labels[0]
            + " hasta "
            + labels[-1]
            + "."
        )
    for label, item in zip(labels, pieces[2::2]):
        if not item.strip():
            raise ValueError("Falta completar " + label + ".")
    return pieces[2::2]


def components(content):
    from .javiera_studio import SECTIONS

    work, _, _, products, _ = SECTIONS["irl"]

    def section(key):
        blocks = [b for b in content.blocks if (b.section or b.title) == key]
        if len(blocks) != 1:
            raise ValueError("Se requiere un único apartado de " + key + ".")
        return blocks[0]

    job = section(work)
    hds = section(products)
    tables = [
        b
        for b in content.blocks
        if b.kind == "table" and b.rows and b.rows[0] == COLUMNS
    ]
    if not tables:
        raise ValueError(
            "Agrega la matriz de actividad, peligro, riesgo y medida preventiva del cargo."
        )
    rows = [row for table in tables for row in table.rows[1:]]
    if not rows:
        raise ValueError("Completa la matriz de riesgos.")
    for number, row in enumerate(rows, 1):
        missing = [label for label, value in zip(COLUMNS, row) if not value.strip()]
        if missing:
            raise ValueError(
                f"Fila {number} de la matriz. Falta completar "
                + " y ".join(missing)
                + "."
            )
    if len(rows) > 196:
        raise ValueError("La matriz supera el límite de impresión.")
    notes = [
        (b.title, "") for b in tables if b.title != "Matriz IRL · riesgos y medidas"
    ]
    for b in content.blocks:
        if b is job or b is hds or b in tables:
            continue
        if b.kind != "text":
            raise ValueError(
                "Usa las cuatro columnas de la matriz IRL para las tablas."
            )
        notes.append((b.title, b.text))
    return _split(job.text, WORK), _split(hds.text, PRODUCT), rows, notes


def _key(text):
    return "".join(normalize("NFKC", text).split())


def _write(page, box, text, size=10, bold=False, center=False):
    """Fit the complete value, check its glyphs and never clip overflow."""
    rect = fitz.Rect(box)
    text = text.strip()
    if not text:
        return
    face = fitz.Font("hebo" if bold else "helv")
    while size >= 7:
        writer = fitz.TextWriter(page.rect)
        overflow = writer.fill_textbox(
            rect,
            text,
            font=face,
            fontsize=size,
            lineheight=1.17,
            align=1 if center else 0,
            warn=None,
        )
        if not overflow and writer.text_rect.y1 <= rect.y1 + 2:
            before = _key(page.get_text())
            writer.write_text(page)
            if _key(page.get_text()) != before + _key(text):
                raise ValueError(
                    "Error de integridad del texto en página " + str(page.number + 1)
                )
            return
        size -= 0.25
    if "\n" in text:
        return _write(page, box, " ".join(text.split()), 8.5, bold, center)
    raise ValueError(
        f"El contenido no cabe en la página {page.number + 1} del IRL. Ajusta el campo sin eliminar información."
    )


def render(content, folio):
    work, hds, rows, notes = components(content)
    data = content.values

    def field(k):
        return data.get(k, "").strip() or "Pendiente"

    worker = field("worker.name")
    rut = "RUT: " + field("worker.rut")
    role = field("role")
    when = data.get("event.date", "")
    when = date.fromisoformat(when).strftime("%d/%m/%Y") if when else "Pendiente"
    with fitz.open(BASE) as source, fitz.open() as pdf:

        def copy(index):
            pdf.insert_pdf(source, from_page=index, to_page=index, final=0)
            return pdf[-1]

        p = copy(0)
        for box, value in [
            ((19, 230, 272, 250), "Trabajador: " + worker),
            ((280, 230, 568, 250), rut),
            ((19, 254, 272, 280), "FECHA: " + when),
            ((280, 254, 568, 280), "CARGO: " + role),
            ((19, 283, 568, 297), "EMPRESA: " + field("employer.name")),
            ((19, 297, 568, 311), "RUT EMPRESA: " + field("employer.rut")),
            ((25, 314, 566, 332), "Especialidad Evaluada de Riesgos: " + role),
        ]:
            _write(p, box, value, 10, True)
        for y, end, value in zip([469, 581, 641], [521, 616, 681], work[:3]):
            _write(p, (21, y, 566, end), value)
        p = copy(1)
        _write(p, (21, 108, 566, 143), work[3])
        _write(p, (21, 168, 566, 202), work[4])
        _write(p, (20, 223, 565, 250), content.title, 13, True)
        _write(p, (20, 251, 565, 279), "Obra: " + field("site.name"), 10, True)
        extra = [f.label + ": " + field(f.key) for f in content.extra_fields]
        # Allocate space to each section by its actual number of lines.
        # The second page of the original leaves this area available.
        if extra or content.footer.strip():
            notes.append(("Datos adicionales", "\n".join([*extra, content.footer])))
        if len(notes) > 10:
            raise ValueError(
                "Demasiados apartados adicionales para la página 2 del IRL."
            )
        y = 280
        for heading, text in notes:
            p.draw_rect((19, y, 568, y + 16), color=None, fill=(0.91, 0.95, 0.98))
            _write(p, (23, y + 1, 565, y + 16), heading, 9, True)
            y += 19
            _write(p, (23, y, 565, 735), text, 9)
            y = max([y] + [b[3] for b in p.get_text("blocks") if b[1] >= y - 3]) + 6
            if y > 741:
                raise ValueError(
                    "El contenido adicional sobrepasa la página 2 del IRL."
                )
        for start in range(0, len(rows), 4):
            group = rows[start : start + 4]
            index = 5 if len(group) == 1 and start else min(2 + start // 4, 4)
            p = copy(index)
            bars = sorted(
                [
                    g["rect"]
                    for g in p.get_drawings()
                    if g["rect"].width > 500 and g["rect"].height > 20
                ],
                key=lambda b: b.y0,
            )
            if len(group) < len(bars):
                p.add_redact_annot(
                    (16, bars[len(group)].y0 - 1, 575, 744), fill=(1, 1, 1)
                )
                p.apply_redactions()
            for j, row in enumerate(group):
                end = bars[j + 1].y0 - 2 if j + 1 < len(group) else 735
                for col, value in enumerate(row):
                    _write(
                        p,
                        (X[col] + 2, bars[j].y1 + 4, X[col + 1] - 2, end),
                        value,
                        9,
                        center=True,
                    )
        p = copy(6)
        for j, value in enumerate(hds):
            _write(p, (266, Y[j] + 1, 566, Y[j + 1] - 1), value, 8.5)
        for index in range(7, 14):
            p = copy(index)
        _write(
            p,
            (19, 452, 568, 524),
            "Declaro haber recibido información clara, oportuna y adecuada respecto de los peligros, "
            "riesgos laborales, consecuencias, medidas preventivas y métodos de trabajo correctos asociados al cargo "
            + role
            + ", conforme al D.S. N° 44, Ley N° 16.744 y normativa laboral vigente. Declaro además haber "
            "comprendido la información entregada y recibir copia de este documento.",
            9,
        )
        _write(p, (40, 638, 548, 658), worker, 9, True, True)
        _write(p, (40, 660, 548, 681), rut, 9, True, True)
        for num, page in enumerate(pdf, 1):
            _write(
                page,
                (390, 104 if num == 1 else 90, 562, 120 if num == 1 else 105),
                f"Página: {num}",
                8,
                center=True,
            )
            tag = (
                "Folio " + folio
                if folio
                else "BORRADOR - NO VALIDADO / NO ACREDITA FIRMA NI ENTREGA"
            )
            _write(
                page,
                (19, 751, 570, 771),
                f"JAVIERA   /   IRL   /   {tag}      -      Página {num} de {len(pdf)}",
                8,
            )
            if content.header:
                _write(page, (19, 22, 570, 49), content.header, 9, True, True)
        from .javiera_document_quality import verify_irl_print_layout

        pdf.subset_fonts()
        raw = pdf.tobytes(garbage=4, deflate=True)
        verify_irl_print_layout(raw)
        return raw
