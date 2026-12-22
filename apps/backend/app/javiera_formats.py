"""Contenido inicial editable. Los datos de la obra provienen del expediente."""
from .javiera_studio import Block, SECTIONS, seed_content

TEXT = {
    "labor_contract": [
        ("Servicios y lugar de trabajo",
         "La persona trabajadora se obliga a prestar los servicios individualizados, en la obra y dirección pactadas, bajo la dirección de su entidad empleadora."),
        ("Jornada y remuneración",
         "La jornada, su distribución y la forma y periodicidad de pago se establecen en las condiciones del contrato. La empleadora practicará los descuentos legales que correspondan."),
        ("Vigencia y ejemplares",
         "La vigencia se determina por la modalidad pactada. Cada parte recibe un ejemplar firmado. La empleadora registra el contrato en la Dirección del Trabajo dentro del plazo legal."),
    ],
    "transfer_addendum": [
        ("Acuerdo de traslado",
         "Las partes acuerdan modificar el lugar de prestación de servicios del contrato individualizado, desde el origen indicado a la obra y dirección de destino, en la fecha indicada. Las demás estipulaciones continúan vigentes."),
        ("Información preventiva del destino",
         "Antes de iniciar labores en el destino, la empleadora verifica los riesgos del nuevo frente, informa las medidas aplicables y coordina las interferencias con las demás empresas."),
    ],
    "extension_addendum": [
        ("Prórroga del contrato",
         "Las partes acuerdan por escrito la primera renovación del contrato a plazo fijo individualizado, hasta la nueva fecha indicada. Las demás estipulaciones continúan vigentes."),
        ("Revisión de la vigencia",
         "La empleadora verifica el historial del vínculo, su duración legal y si hubo continuidad de servicios después del vencimiento. La segunda renovación o la continuidad con conocimiento de la empleadora produce los efectos del artículo 159 N.º 4 del Código del Trabajo."),
    ],
    "sworn_declaration": [
        ("Declaración del representante",
         "En representación de la empresa individualizada, y según los registros de respaldo identificados, declaro bajo juramento que durante el mes indicado la empresa no tuvo personal prestando servicios en la obra identificada."),
    ],
    "internal_rules_receipt": [
        ("Constancia de recepción",
         "Con mi firma dejo constancia de que recibí gratuitamente un ejemplar del reglamento vigente individualizado en este documento."),
    ],
    "ppe_delivery": [
        (SECTIONS["ppe_delivery"][0],
         "El registro identifica los elementos efectivamente entregados sin costo y sus cantidades. La empleadora determina su adecuación al riesgo residual y organiza la capacitación, mantenimiento y reposición. Si un equipo está dañado o es inadecuado, informa a la supervisión antes de exponerte al riesgo."),
    ],
    "pts_receipt": [
        ("Recepción del procedimiento",
         "La firma registra la recepción del PTS individualizado. Registra aparte la instrucción práctica y la verificación de competencias cuando correspondan a la tarea."),
    ],
    "induction": [
        (SECTIONS["induction"][0],
         "La firma registra la participación en los temas de la inducción indicada. Incluye las interferencias con otros frentes, restricciones de acceso y mecanismos de coordinación aplicables. La empleadora mantiene su deber de informar los riesgos del puesto y capacitar a su personal."),
    ],
}
EMERGENCY = (
    "Ante un riesgo grave e inminente, interrumpe las labores, aléjate si es necesario y avisa de inmediato a la supervisión. "
    "Sigue la alarma, ruta y punto de encuentro del plan identificado para este frente. "
    "La reanudación exige condiciones seguras y, en accidentes graves o fatales, la verificación de la autoridad competente."
)


def initial(code, data, activity=""):
    content = seed_content(code, data, activity=activity)
    if code in TEXT:
        content.blocks = [Block(section=title, title=title, text=text) for title, text in TEXT[code]]
    else:
        content.blocks[-1].text = EMERGENCY
        if code == "irl":
            content.blocks.append(Block(title="Constancia de información", text=(
                "La firma registra la entrega de esta información sobre los riesgos del cargo y sus medidas "
                "preventivas. Antes de iniciar la tarea, comunique cualquier condición de peligro que no esté "
                "contemplada en este documento.")))
    return content


def integrate(content, code, extra):
    """Conservar cada fila de riesgo y cada texto una sola vez."""
    if code == "irl":
        groups = [[], [], [], []]
        tables = []
        for block in extra:
            if block.kind == "table":
                tables.append(block)
            elif not block.title.startswith("SUSTANCIAS"):
                groups[0].append(block)
        by_name = {b.section or b.title:b for b in content.blocks}
        if not all(label in by_name for label in SECTIONS["irl"]):
            raise ValueError("Faltan apartados del IRL")
        standard = [by_name[label] for label in SECTIONS["irl"]]
        if tables:
            standard[1].text = standard[1].text or "Consulte los peligros y riesgos de cada tarea en la matriz siguiente."
            if not standard[2].text.strip():
                from .javiera_studio import import_reference
                from .javiera_studio_catalog import catalog_reference
                pts = import_reference("pts", content.values.get("role",""), catalog_reference())
                method = [b.text for b in pts if "TAREA QUE REALIZA" in b.title or "10.1. EN LAS TAREAS" in b.title]
                standard[2].text = "\n".join(method) or "Verifique los controles de cada tarea antes de comenzar y manténgalos durante el trabajo."
            for table in tables:
                for row in table.rows[1:]:
                    row[0] = row[0].partition(" · ")[2] or row[0]
    else:
        groups = [extra[:1], extra[1:2], extra[2:8], extra[8:]]
        tables = []
    for block, group in zip(standard if code == "irl" else content.blocks, groups):
        if group and not block.text.strip():
            block.text = "\n\n".join(b.title.split(" · ", 1)[-1].strip().capitalize() + ":\n" + b.text for b in group)
    if code == "irl":
        from .javiera_irl_dpr import PRODUCT, COLUMNS
        if not standard[3].text.strip():
            standard[3].text = "\n\n".join(name + ":\n" for name in PRODUCT)
        if not any(b.rows and b.rows[0] == COLUMNS for b in content.blocks):
            content.blocks[3:3] = tables
