"""DPR-IRL-03 v9.1. Base sin identidades ni datos de un oficio concreto."""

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


def _split_result(value, labels):
    # Explicit validation result; never send exception internals to clients.
    pattern = r"(?im)^(" + "|".join(map(re.escape, labels)) + r"):[ \t]*\n"
    pieces = re.split(pattern, value.replace("\r\n", "\n"))
    if pieces[0].strip() or [v.casefold() for v in pieces[1::2]] != [
        v.casefold() for v in labels
    ]:
        return None, (
            "Completa los apartados en orden desde " + labels[0]
            + " hasta " + labels[-1] + "."
        )
    for label, item in zip(labels, pieces[2::2]):
        if not item.strip():
            return None, "Falta completar " + label + "."
    return pieces[2::2], None


def _split(value, labels):
    result, message = _split_result(value, labels)
    if message:
        raise ValueError(message)
    return result


HDS_PAPER_MARKER = "Referencia preventiva por familia de productos"


def prepare_products(content, suggestion=None):
    """Prepare the original catalog or conservative family-level guidance, never assert HDS verification.
    Only an unedited, empty product skeleton may be filled automatically.
    """
    from .javiera_studio import SECTIONS
    sections = [b for b in content.blocks if (b.section or b.title) == SECTIONS["irl"][3]]
    if len(sections) != 1 or sections[0].kind != "text":
        return
    section = sections[0]
    if section.text.strip() and not re.fullmatch(r"\s*".join(re.escape(name + ":") for name in PRODUCT) + r"\s*", section.text.strip()):
        return
    if suggestion and not _split_result(suggestion, PRODUCT)[1]:
        section.text = suggestion
    else:
        from .javiera_studio import studio_role
        role = studio_role(content.values.get("role")) or "cargo"
        families = {
            "PAISAJISTA": "combustibles y lubricantes de equipos motorizados; fertilizantes y productos fitosanitarios únicamente si la tarea los utiliza",
            "HOJALATERO": "selladores, adhesivos, lubricantes y materiales de unión si se utilizan",
            "ESTRUCTURERO METALICO": "consumibles de unión, lubricantes y recubrimientos si se utilizan",
        }
        examples = families.get(role, "productos propios de la tarea, materiales auxiliares y residuos según el método de trabajo")
        guidance = (
            f"{HDS_PAPER_MARKER} ({role}): {examples}. No implica uso efectivo.",
            "Denominación comercial y sinónimos según identificación del envase y la HDS vigente.",
            "Composición y concentración según sección 3 de la HDS; no se presupone una formulación.",
            "Estado físico y color según sección 9 de la HDS.",
            "Olor según sección 9 de la HDS. No utilizar el olor como indicador de seguridad.",
            "Utilizar solo para el uso previsto, con instrucciones del proveedor y controles de la tarea.",
            "Aplicar los límites pertinentes de la sección 8 de la HDS y la evaluación de exposición.",
            "Conservar según sección 7 de la HDS, en envase identificado y separado de incompatibles.",
            "Seleccionar protección según sección 8 de la HDS y evaluación del riesgo de exposición.",
            "Aplicar sección 4 de la HDS; dar aviso y solicitar atención según el protocolo de la obra.",
            "Consultar pictogramas, palabra de advertencia e indicaciones H y P de la etiqueta vigente.",
            "Antes del uso, contrastar el producto real con su HDS del proveedor y comunicar las medidas al trabajador.",
        )
        section.text = "\n\n".join(f"{name}:\n{value}" for name, value in zip(PRODUCT, guidance))


def components_result(content):
    """Validate the ordered IRL and return only deliberately constructed messages."""
    from .javiera_studio import SECTIONS

    work, _, _, products, _ = SECTIONS["irl"]

    def section(key):
        blocks = [b for b in content.blocks if (b.section or b.title) == key]
        return blocks[0] if len(blocks) == 1 else None

    job = section(work)
    if job is None:
        return None, "Se requiere un único apartado de " + work + "."
    hds = section(products)
    if hds is None:
        return None, "Se requiere un único apartado de " + products + "."
    tables = [
        b for b in content.blocks
        if b.kind == "table" and b.rows and b.rows[0] == COLUMNS
    ]
    if not tables:
        return None, "Agrega la matriz de actividad, peligro, riesgo y medida preventiva del cargo."
    rows = [row for table in tables for row in table.rows[1:]]
    if not rows:
        return None, "Completa la matriz de riesgos."
    for number, row in enumerate(rows, 1):
        missing = [label for label, value in zip(COLUMNS, row) if not value.strip()]
        if missing:
            return None, (
                f"Fila {number} de la matriz. Falta completar "
                + " y ".join(missing) + "."
            )
    if len(rows) > 196:
        return None, "La matriz supera el límite de impresión."
    notes = [(b.title, "") for b in tables if b.title != "Matriz IRL · riesgos y medidas"]
    for b in content.blocks:
        if b is job or b is hds or b in tables:
            continue
        if b.kind != "text":
            return None, "Usa las cuatro columnas de la matriz IRL para las tablas."
        notes.append((b.title, b.text))
    absent, separator, reason = hds.text.strip().partition(":")
    if separator and absent.casefold() == "sin productos ni sustancias aplicables" and reason.strip():
        substances = [reason.strip()] + ["No aplica"] * (len(PRODUCT) - 1)
    else:
        substances, message = _split_result(hds.text, PRODUCT)
        if message:
            return None, message
    work_fields, message = _split_result(job.text, WORK)
    if message:
        return None, message
    return (work_fields, substances, rows, notes), None


def components(content):
    result, message = components_result(content)
    if message:
        raise ValueError(message)
    return result


def _key(text):
    return "".join(normalize("NFKC", text).split())


# Letter format. All positions and line measures are expressed in points.
NAVY = (0.10, 0.13, 0.15)
INK = (0.15, 0.17, 0.18)
MUTED = (0.32, 0.34, 0.35)
TEAL = (0.13, 0.24, 0.25)
BRASS = (0.30, 0.35, 0.37)
PALE = (0.95, 0.96, 0.96)
LINE = (0.73, 0.75, 0.76)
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

    def paint(self, doc, accent=None):
        page = doc.new_page(width=612, height=792)
        expected = []
        writer = None
        previous = None
        for item in self.items:
            if item[0] == "box":
                page.draw_rect(item[1], color=None, fill=item[2])
            else:
                _, point, row, face, size, color = item
                if accent and color in (NAVY, TEAL):
                    color = tuple(int(accent[i:i+2], 16) / 255 for i in (1, 3, 5))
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
    employer = content.values.get("employer.name", "").strip() or "Entidad empleadora"
    if len(lines(employer, 247, FACES["hebo"], 9)) > 3:
        raise ValueError("La razón social supera el espacio del encabezado IRL.")
    s.text(L, 24, employer, 9, "hebo", NAVY, 247)
    s.text(
        363,
        26,
        "CÓDIGO DPR-IRL-03    /    VERSIÓN 9.1",
        9,
        "hebo",
        NAVY,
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
        NAVY,
        align="right",
    )
    s.rule(65)
    s.rule(744)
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


def dpr_wording():
    texts = {"intro": DATA["intro"], "notice": DATA["notice"], "declaration": DATA["declaration"]}
    for group in ("basis", "duties"):
        texts.update({f"{group}.{i}": value for i, value in enumerate(DATA[group])})
    for i, rule in enumerate(DATA["rules"]):
        texts.update({f"rule.{i}.{j}": value for j, value in enumerate(rule)})
    texts.update({f"product.{i}": label for i, label in enumerate(PRODUCT)})
    texts.update({
        "cover.identification": "IDENTIFICACIÓN",
        "cover.norms": "MARCO NORMATIVO",
        "job.specialty": "Especialidad evaluada de riesgos",
        "job.description": "Descripción del cargo",
        "job.area": "a) Espacio de trabajo",
        "job.environment": "b) Condiciones ambientales del puesto",
        "job.order": "c) Orden y aseo del puesto",
        "job.tools": "d) Máquinas y herramientas que se deberán emplear",
        "risk.title": "Riesgos y medidas preventivas",
        "risk.hazard": "Riesgos detectados",
        "risk.harm": "Consecuencias potenciales",
        "risk.measure": "Medidas preventivas obligatorias",
        "products.title": "Productos y sustancias a manipular",
        "sign.title": "Constancia de recepción",
        "sign.duty": "Obligaciones preventivas del trabajador",
        "sign.role": "Cargo informado"
    })
    return texts


def cover(s, z, v, content, texts):
    if s.text(L, 110, content.title, 28, "tibo", NAVY, 520) > 152:
        raise ValueError("Acorta el título de la portada del IRL.")
    s.text(L, 152, v("role"), 13, "hebo", MUTED, 520)
    s.text(L, 178, "DECRETO SUPREMO N° 44", 8.5, "hebo", TEAL)
    s.rule(205)
    s.name(222, texts["cover.identification"])
    def label_for(key, default):
        return content.wording.get(key, [default])[0]

    y = 250
    for label, value, label2, value2 in (
        (label_for("worker.name", "Trabajador"), v("worker.name"), label_for("worker.rut", "RUT"), v("worker.rut")),
        (label_for("employer.name", "Entidad empleadora"), v("employer.name"), label_for("employer.rut", "RUT empleadora"), v("employer.rut")),
        (label_for("role", "Cargo"), v("role"), label_for("event.date", "Fecha de información"), v("event.date")),
    ):
        ends = []
        for x, k, t, w in [(L, label, value, 334), (408, label2, value2, 158)]:
            s.text(x, y, k.upper(), 8, "hebo", MUTED, w)
            ends.append(s.text(x, y + 13, t, z + 1, "hebo", NAVY, w))
        y = max(ends) + 9
        s.rule(y)
        y += 10
    y += 10
    s.name(y, texts["cover.norms"])
    y = (
        s.text(
            L,
            y + 21,
            texts["intro"].rstrip(".") + " " + v("role") + ".",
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
    y = s.text(62, y + 11, texts["basis.0"], z - 0.5, "hebo", TEAL, 486) + 8
    return s.text(62, y, texts["basis.1"], z + 1, "tiit", NAVY, 486, 1.27) + 10


def job_page(s, z, v, work, notes, content, texts):
    y = s.heading(
        content.wording.get("coordination", ["Puesto y método de trabajo"])[0],
        "01    /    RIESGOS INHERENTES A LA ACTIVIDAD REALIZADA",
    )
    y = (
        s.text(
            L, y, texts["job.specialty"] + "   /   " + v("role"), z, "hebo", NAVY
        )
        + 3
    )
    y = s.text(L, y, content.wording.get("site.name", ["Obra"])[0] + "   /   " + v("site.name"), z, "helv", MUTED) + 11
    for label, desc in zip(
        (
            texts["job.description"],
            texts["job.area"],
            texts["job.environment"],
            texts["job.order"],
            texts["job.tools"],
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


def risk_page(s, z, rows, start, texts):
    y = s.heading(texts["risk.title"], "02    /    ACTIVIDADES DEL CARGO")
    for j, (activity, hazard, harm, measure) in enumerate(rows):
        s.rule(y)
        s.text(L, y + 8, f"{start + j + 1:02}", 18, "tiro", BRASS)
        y = s.text(82, y + 10, activity, z + 2, "hebo", NAVY, 484) + 7
        ends = []
        for x, label, body in [
            (82, texts["risk.hazard"], hazard),
            (331, texts["risk.harm"], harm),
        ]:
            s.text(x, y, label.upper(), 8, "hebo", MUTED, 235)
            ends.append(s.text(x, y + 13, body, z, "helv", INK, 235))
        y = max(ends) + 7
        label = texts["risk.measure"]
        height = len(lines(measure, 459, FACES["helv"], z)) * z * 1.29 + 29
        s.rect(82, y, 484, height, PALE)
        s.rect(82, y, 2, height, TEAL)
        s.text(94, y + 6, label.upper(), 8, "hebo", TEAL)
        y = s.text(94, y + 18, measure, z, "helv", INK, 459) + 19
    return y - 4


def products(s, z, hds, texts, verified=False):
    y = s.heading(
        texts["products.title"],
        "03    /    CARACTERÍSTICAS Y FICHAS DE SEGURIDAD",
    )
    if not verified or any(HDS_PAPER_MARKER in value for value in hds):
        y = s.text(L, y, "Referencia técnica. Contrastar los productos y las HDS reales antes de informar y firmar.", z, "helv", INK, 520, 1.2) + 8
    for i, value in enumerate(hds):
        s.rule(y)
        s.text(L, y + 6, chr(97 + i) + ")", z, "hebo", BRASS)
        y = (
            max(
                s.text(66, y + 6, texts[f"product.{i}"], z, "hebo", NAVY, 164),
                s.text(243, y + 6, value, z, "helv", INK, 323),
            )
            + 7
        )
    s.rule(y)
    return y


def rules(s, z, first, last, title, texts, emergency=""):
    y = s.heading(title, "04    /    NORMAS GENERALES DE SEGURIDAD")
    if first == 1:
        y = s.text(L, y, texts["notice"], z, "tiit", INK, 520, 1.33) + 14
        if emergency.strip() and emergency.strip().casefold().rstrip(".") not in {"no existe", "no aplica", "pendiente", "n/a", "pdf"}:
            y = s.text(L, y, "Respuesta ante emergencias de la obra", z, "hebo", TEAL, 520) + 4
            y = s.text(L, y, emergency, z, "helv", INK, 520, 1.25) + 12
        else:
            y = s.text(L, y, "Antes de iniciar, identificar con la supervisión el plan vigente, alarma, ruta de evacuación, punto de encuentro y contacto de la obra.", z, "helv", INK, 520, 1.25) + 12
    for number in range(first, last + 1):
        heading, *items = [texts[f"rule.{number-1}.{j}"] for j in range(len(DATA["rules"][number-1]))]
        s.rule(y)
        s.tick(L, y + 13)
        y = s.text(73, y + 10, f"{number}.- {heading}", z + 0.8, "hebo", NAVY, 493) + 7
        for item in items:
            s.rect(75, y + z * 0.55, 3, 3, BRASS)
            y = s.text(87, y, item, z, "helv", INK, 479, 1.32) + z * 0.42
        y += 10
    return y - 6


def sign(s, z, v, texts):
    y = s.heading(texts["sign.title"], "05    /    DECLARACIÓN Y FIRMA")
    y = s.text(L, y, texts["sign.duty"], 14, "tibo", NAVY) + 10
    for i in range(len(DATA["duties"])):
        duty = texts[f"duties.{i}"]
        s.rect(48, y + 5, 3, 3, BRASS)
        y = s.text(61, y, duty, z, "helv", INK, 505, 1.35) + 6
    y += 14
    s.rule(y)
    y = s.text(L, y + 16, texts["declaration"], z, "helv", INK) + 13
    y = s.text(L, y, texts["sign.role"] + ": " + v("role"), z, "hebo", NAVY) + 10
    y = max(y + 65, 586)
    for x, caption, name in [
        (L, texts.get("signature.0", "FIRMA TRABAJADOR"), v("worker.name")),
        (315, texts.get("signature.1", "FIRMA DE QUIEN INFORMA"), v("event.instructor")),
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
        if not value and k == "event.instructor":
            return "Nombre y cargo: __________________"
        if not value and k in {"event.risk_matrix", "event.preventive_program"}:
            return "Referencia no registrada en este documento; consultar el instrumento preventivo aplicable."
        return value or "Pendiente"

    texts = dpr_wording()
    texts.update({key: parts[0] for key, parts in content.wording.items()})
    sheets = [
        _fit(lambda s, z: cover(s, z, field, content, texts)),
        _fit(lambda s, z: job_page(s, z, field, work, notes, content, texts)),
    ]
    count = (len(rows) + 3) // 4
    start = 0
    for n in range(count):
        end = (n + 1) * len(rows) // count
        sheets.append(
            _fit(
                lambda s, z, start=start, end=end: risk_page(
                    s, z, rows[start:end], start, texts
                ),
                11,
                7.5,
            )
        )
        start = end
    sheets.extend([
        _fit(lambda s, z: products(s, z, hds, texts, bool(content.values.get("event.hds_reference", "").strip()))),
    ])
    for first, last, title in [
        (1, 5, "Accidentes, emergencias y protección personal"),
        (6, 10, "Controles y procedimientos de trabajo"),
        (11, 13, "Energías, exposición y sustancias"),
    ]:
        sheets.append(
            _fit(
                lambda s, z, first=first, last=last, title=title: rules(
                    s, z, first, last, title, texts, content.values.get("event.emergency_plan", "")
                ),
                11.5,
            )
        )
    sheets.append(_fit(lambda s, z: sign(s, z, field, texts)))
    with fitz.open() as doc:
        for num, sheet in enumerate(sheets, 1):
            _frame(sheet, num, len(sheets), content, folio)
            sheet.paint(doc, content.style.accent)
        doc.set_metadata(
            {"title": content.title, "subject": "DPR-IRL-03 · Versión 9.1"}
        )
        doc.subset_fonts()
        from .javiera_paper import normalize_letter_pages
        normalize_letter_pages(doc)
        raw = doc.tobytes(garbage=4, deflate=True)
    verify_irl_print_layout(raw)
    return raw


