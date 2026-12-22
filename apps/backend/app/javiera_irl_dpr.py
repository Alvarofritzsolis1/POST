"""DPR-IRL-03 v9.0. Base sin identidades ni datos de un oficio concreto."""

import json
import re
from datetime import date
from pathlib import Path
from unicodedata import normalize

import fitz

BASE = Path(__file__).with_name("templates") / "irl_dpr_03_base.json"
DATA = json.loads(BASE.read_text(encoding="utf-8"))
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
    absent, separator, reason = hds.text.strip().partition(":")
    if separator and absent.casefold() == "sin productos ni sustancias aplicables" and reason.strip():
        substances = [reason.strip()] + ["No aplica"] * (len(PRODUCT) - 1)
    else:
        substances = _split(hds.text, PRODUCT)
    return _split(job.text, WORK), substances, rows, notes


def _key(text):
    return "".join(normalize("NFKC", text).split())


# Letter format. All positions and line measures are expressed in points.
NAVY = (0.065, 0.157, 0.239)
INK = (0.113, 0.188, 0.245)
MUTED = (0.286, 0.364, 0.415)
TEAL = (0.012, 0.354, 0.358)
BRASS = (0.65, 0.414, 0.165)
GOLD = (0.87, 0.705, 0.424)
PALE = (0.927, 0.962, 0.954)
LINE = (0.81, 0.85, 0.86)
WHITE = (1, 1, 1)
L, R = 46, 566
FACES = {name: fitz.Font(name) for name in ("helv", "hebo", "tiro", "tibo", "tiit")}


def lines(value, width, font, size):
    result = []
    for paragraph in value.splitlines():
        row = ""
        for word in paragraph.split():
            new = (row + " " + word).strip()
            if font.text_length(new, fontsize=size) > width:
                if row:
                    result.append(row)
                row = word
            else:
                row = new
            if font.text_length(row, fontsize=size) > width:
                raise ValueError(
                    "Divide la palabra o referencia demasiado larga en el IRL."
                )
        if row:
            result.append(row)
    return result


class Sheet:
    def __init__(self):
        self.items = []
        self.bottom = 0

    def rect(self, x, y, w, h, color):
        self.items.append(("box", (x, y, x + w, y + h), color))

    def rule(self, y, x=L, w=520, color=LINE):
        self.rect(x, y, w, 0.65, color)

    def text(
        self,
        x,
        y,
        t,
        size=10,
        font="helv",
        color=INK,
        width=None,
        leading=1.29,
        align="left",
    ):
        face = FACES[font]
        textlines = lines(str(t), width or R - x, face, size)
        for row in textlines:
            length = face.text_length(row, fontsize=size)
            shift = {"left": 0, "right": 1, "center": 0.5}[align] * (
                (width or R - x) - length
            )
            self.items.append(("text", (x + shift, y + size), row, face, size, color))
            y += size * leading
        self.bottom = max(self.bottom, y)
        return y

    def tick(self, x, y):
        self.rect(x, y, 11, 11, MUTED)
        self.rect(x + 1, y + 1, 9, 9, WHITE)

    def name(self, y, label):
        self.rect(L, y + 3, 14, 2, BRASS)
        return self.text(68, y, label, 8.6, "hebo", TEAL)

    def heading(self, title, caption):
        self.name(79, caption)
        return self.text(L, 99, title, 26, "tiro", NAVY) + 14

    def paint(self, doc):
        page = doc.new_page(width=612, height=792)
        expected = []
        writer = None
        previous = None
        for item in self.items:
            if item[0] == "box":
                page.draw_rect(item[1], color=None, fill=item[2])
            else:
                _, point, row, face, size, color = item
                if writer is None or previous != color:
                    if writer is not None:
                        writer.write_text(page, color=previous)
                    writer = fitz.TextWriter(page.rect)
                    previous = color
                writer.append(point, row, font=face, fontsize=size)
                expected.append(row)
        if writer is not None:
            writer.write_text(page, color=previous)
        if _key(page.get_text()) != _key("".join(expected)):
            raise ValueError(f"El IRL perdería texto en la página {page.number + 1}.")


def _frame(s, num, total, content, folio):
    dark = num == 1
    color = WHITE if dark else NAVY
    accent = GOLD if dark else BRASS
    # A small architectural monogram, drawn as vector paths for print.
    for i, h in enumerate((10, 16, 22)):
        s.rect(L + 7 * i, 48 - h, 4.8, h, accent if i == 2 else color)
    employer = content.values.get("employer.name", "").strip() or "Entidad empleadora"
    if len(lines(employer, 247, FACES["hebo"], 9)) > 3:
        raise ValueError("La razón social supera el espacio del encabezado IRL.")
    s.text(74, 24, employer, 9, "hebo", color, 247)
    s.text(
        363,
        26,
        "CÓDIGO DPR-IRL-03    /    VERSIÓN 9.0",
        9,
        "hebo",
        color,
        align="right",
    )
    if (
        len(lines(content.title + "   ·   IRL   ·   D.S. N° 44", 278, FACES["helv"], 8))
        > 1
    ):
        raise ValueError("El título del IRL supera el espacio disponible.")
    s.text(
        288,
        41,
        content.title + "   ·   IRL   ·   D.S. N° 44",
        8,
        "helv",
        color,
        align="right",
    )
    s.rule(65, color=(0.29, 0.38, 0.45) if dark else LINE)
    s.rule(744)
    s.rect(L, 744, 34, 1.7, BRASS)
    tag = (
        "Folio " + folio + "  ·  Pendiente de firma"
        if folio
        else "BORRADOR - NO VALIDADO / NO ACREDITA FIRMA NI ENTREGA"
    )
    s.text(L, 754, tag, 7.5, "helv", MUTED, 350)
    s.text(435, 753, f"Página: {num}  de  {total}", 8.3, "hebo", NAVY, align="right")
    if content.header.strip():
        if len(lines(content.header, 520, FACES["hebo"], 7.2)) > 1:
            raise ValueError("Encabezado demasiado largo para el IRL.")
        s.text(
            L,
            732,
            content.header,
            7.2,
            "hebo",
            TEAL if folio else BRASS,
            520,
            align="right",
        )
    if s.bottom > 778:
        raise ValueError("Pie del IRL demasiado largo.")


def _fit(draw, maximum=11, minimum=8):
    for q in range(round(maximum * 4), round(minimum * 4) - 1, -1):
        s = Sheet()
        y = draw(s, q / 4)
        if max(y, s.bottom) <= 724:
            return s
    raise ValueError(
        "El texto supera el área de impresión del IRL. Comprueba la extensión de los campos."
    )


def cover(s, z, v, work):
    s.rect(0, 0, 612, 246, NAVY)
    # Fine lines suggest a structural elevation. Nothing is rasterised.
    for j in range(12):
        x = 438 + j * 13
        h = 25 + j * 11
        s.rect(x, 246 - h, 0.65, h, (0.21, 0.317, 0.397))
        s.rect(x, 246 - h, 612 - x, 0.65, (0.21, 0.317, 0.397))
    s.rect(L, 92, 27, 2, GOLD)
    s.text(83, 87, "DECRETO SUPREMO N° 44", 9, "hebo", GOLD)
    s.text(
        L, 112, "Información de riesgos\nlaborales (IRL)", 36, "tiro", WHITE, 424, 1.06
    )
    s.text(L, 205, v("role"), 12, "hebo", WHITE, 413, 1.2)
    s.rect(L, 243, 78, 3, GOLD)
    s.name(270, "IDENTIFICACIÓN")
    y = 297
    for label, value, label2, value2 in (
        ("Trabajador", v("worker.name"), "RUT", v("worker.rut")),
        ("Entidad empleadora", v("employer.name"), "RUT empleadora", v("employer.rut")),
        ("Cargo", v("role"), "Fecha de información", v("event.date")),
    ):
        ends = []
        for x, k, t, w in [(L, label, value, 334), (408, label2, value2, 158)]:
            s.text(x, y, k.upper(), 8, "hebo", MUTED, w)
            ends.append(s.text(x, y + 13, t, z + 1, "hebo", NAVY, w))
        y = max(ends) + 9
        s.rule(y)
        y += 10
    y += 10
    s.name(y, "MARCO NORMATIVO")
    y = (
        s.text(
            L,
            y + 21,
            DATA["intro"].rstrip(".") + " " + v("role") + ".",
            z,
            "helv",
            INK,
            520,
            1.39,
        )
        + 16
    )
    if y + 135 > 724:
        return y + 135
    s.rect(L, y, 520, 135, PALE)
    s.rect(L, y, 2.5, 135, TEAL)
    y = s.text(62, y + 11, DATA["basis"][0], z - 0.5, "hebo", TEAL, 486) + 8
    return s.text(62, y, DATA["basis"][1], z + 1, "tiit", NAVY, 486, 1.27) + 10


def job_page(s, z, v, work, notes, content):
    y = s.heading(
        "Puesto y método de trabajo",
        "01    /    RIESGOS INHERENTES A LA ACTIVIDAD REALIZADA",
    )
    y = (
        s.text(
            L, y, "Especialidad evaluada de riesgos   /   " + v("role"), z, "hebo", NAVY
        )
        + 3
    )
    y = s.text(L, y, "Obra   /   " + v("site.name"), z, "helv", MUTED) + 11
    for label, desc in zip(
        (
            "Descripción del cargo",
            "a) Espacio de trabajo",
            "b) Condiciones ambientales del puesto",
            "c) Orden y aseo del puesto",
            "d) Máquinas y herramientas que se deberán emplear",
        ),
        work,
    ):
        s.rule(y)
        y = (
            max(
                s.text(L, y + 6, label, z - 0.15, "hebo", TEAL, 151),
                s.text(213, y + 6, desc, z, "helv", INK, 353),
            )
            + 6
        )
    extras = [(f.label, v(f.key)) for f in content.extra_fields]
    if content.footer:
        extras.append(("", content.footer))
    for title, value in notes + extras:
        y += 6
        if title:
            y = s.text(L, y, title, z + 0.8, "hebo", TEAL) + 2
        y = s.text(L, y, value, z, "helv", INK, 520, 1.23)
    return y


def risk_page(s, z, rows, start):
    y = s.heading("Riesgos y medidas preventivas", "02    /    ACTIVIDADES DEL CARGO")
    for j, (activity, hazard, harm, measure) in enumerate(rows):
        s.rule(y)
        s.text(L, y + 8, f"{start + j + 1:02}", 18, "tiro", BRASS)
        y = s.text(82, y + 10, activity, z + 2, "hebo", NAVY, 484) + 7
        ends = []
        for x, label, body in [
            (82, "Riesgos detectados", hazard),
            (331, "Consecuencias potenciales", harm),
        ]:
            s.text(x, y, label.upper(), 8, "hebo", MUTED, 235)
            ends.append(s.text(x, y + 13, body, z, "helv", INK, 235))
        y = max(ends) + 7
        label = "Medidas preventivas obligatorias"
        height = len(lines(measure, 459, FACES["helv"], z)) * z * 1.29 + 29
        s.rect(82, y, 484, height, PALE)
        s.rect(82, y, 2, height, TEAL)
        s.text(94, y + 6, label.upper(), 8, "hebo", TEAL)
        y = s.text(94, y + 18, measure, z, "helv", INK, 459) + 19
    return y - 4


def products(s, z, hds):
    y = s.heading(
        "Productos y sustancias a manipular",
        "03    /    CARACTERÍSTICAS Y FICHAS DE SEGURIDAD",
    )
    for i, (title, value) in enumerate(zip(PRODUCT, hds)):
        s.rule(y)
        s.text(L, y + 6, chr(97 + i) + ")", z, "hebo", BRASS)
        y = (
            max(
                s.text(66, y + 6, title, z, "hebo", NAVY, 164),
                s.text(243, y + 6, value, z, "helv", INK, 323),
            )
            + 7
        )
    s.rule(y)
    return y


def evidence(s, z, content, v):
    y = s.heading("Antecedentes de la faena", "04    /    INFORMACIÓN Y COORDINACIÓN")
    fields = [
        ("Inicio efectivo de las labores", "event.effective_start_date"),
        ("Frente de trabajo", "event.work_front"),
        ("MIPER de la faena", "event.risk_matrix"),
        ("Programa preventivo", "event.preventive_program"),
        ("Plan, alarma, ruta, punto de encuentro y contacto", "event.emergency_plan"),
        ("Productos y fichas de seguridad verificadas", "event.hds_reference"),
    ]
    for label, key in [
        ("Empresa principal", "extra.principal_company"),
        ("RUT empresa principal", "extra.principal_rut"),
        ("Contratista que encarga la subcontrata", "extra.direct_contractor"),
        ("RUT contratista que encarga la subcontrata", "extra.direct_contractor_rut"),
    ]:
        if content.values.get(key, "").strip():
            fields.append((label, key))
    for label, key in fields:
        s.rule(y)
        y = s.text(L, y + 7, label, z, "hebo", TEAL, 520) + 3
        y = s.text(L, y, v(key), z, "helv", INK, 520, 1.25) + 9
    return y


def rules(s, z, first, last, title):
    y = s.heading(title, "05    /    NORMAS GENERALES DE SEGURIDAD")
    if first == 1:
        y = s.text(L, y, DATA["notice"], z, "tiit", INK, 520, 1.33) + 14
    for number in range(first, last + 1):
        heading, *items = DATA["rules"][number - 1]
        s.rule(y)
        s.tick(L, y + 13)
        y = s.text(73, y + 10, f"{number}.- {heading}", z + 0.8, "hebo", NAVY, 493) + 7
        for item in items:
            s.rect(75, y + z * 0.55, 3, 3, BRASS)
            y = s.text(87, y, item, z, "helv", INK, 479, 1.32) + z * 0.42
        y += 10
    return y - 6


def sign(s, z, v):
    y = s.heading("Constancia de recepción", "06    /    DECLARACIÓN Y FIRMA")
    y = s.text(L, y, "Obligaciones preventivas del trabajador", 14, "tibo", NAVY) + 10
    for duty in DATA["duties"]:
        s.rect(48, y + 5, 3, 3, BRASS)
        y = s.text(61, y, duty, z, "helv", INK, 505, 1.35) + 6
    y += 14
    s.rule(y)
    y = s.text(L, y + 16, DATA["declaration"], z, "helv", INK) + 13
    y = s.text(L, y, "Cargo informado: " + v("role"), z, "hebo", NAVY) + 10
    y = max(y + 65, 586)
    for x, caption, name in [
        (L, "FIRMA TRABAJADOR", v("worker.name")),
        (315, "FIRMA DE QUIEN INFORMA", v("event.instructor")),
    ]:
        s.rule(y, x, 248, NAVY)
        s.text(x, y + 9, caption, 8.4, "hebo", TEAL)
        s.text(x, y + 25, name, z + 1, "hebo", NAVY, 248)
    return max(s.bottom, y + 25)


def render(content, folio):
    from .javiera_document_quality import verify_irl_print_layout

    work, hds, rows, notes = components(content)

    def field(k):
        value = content.values.get(k, "").strip()
        if k in {"event.date", "event.effective_start_date"} and value:
            return date.fromisoformat(value).strftime("%d/%m/%Y")
        return value or "Pendiente"

    sheets = [
        _fit(lambda s, z: cover(s, z, field, work)),
        _fit(lambda s, z: job_page(s, z, field, work, notes, content)),
    ]
    count = (len(rows) + 3) // 4
    start = 0
    for n in range(count):
        end = (n + 1) * len(rows) // count
        sheets.append(
            _fit(
                lambda s, z, start=start, end=end: risk_page(
                    s, z, rows[start:end], start
                ),
                11,
                7.5,
            )
        )
        start = end
    sheets.extend([
        _fit(lambda s, z: products(s, z, hds)),
        _fit(lambda s, z: evidence(s, z, content, field)),
    ])
    for first, last, title in [
        (1, 2, "Accidentes y manejo de cargas"),
        (3, 5, "Emergencias y protección personal"),
        (6, 8, "Ergonomía, extintores y señalización"),
        (9, 10, "Análisis y procedimientos de trabajo"),
        (11, 13, "Energías, protocolos y sustancias"),
    ]:
        sheets.append(
            _fit(
                lambda s, z, first=first, last=last, title=title: rules(
                    s, z, first, last, title
                ),
                11.5,
            )
        )
    sheets.append(_fit(lambda s, z: sign(s, z, field)))
    with fitz.open() as doc:
        for num, sheet in enumerate(sheets, 1):
            _frame(sheet, num, len(sheets), content, folio)
            sheet.paint(doc)
        doc.set_metadata(
            {"title": content.title, "subject": "DPR-IRL-03 · Versión 9.0"}
        )
        doc.subset_fonts()
        raw = doc.tobytes(garbage=4, deflate=True)
    verify_irl_print_layout(raw)
    return raw
