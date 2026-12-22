"""Contenido inicial editable. Los datos de la obra provienen del expediente."""
from .javiera_studio import Block, SECTIONS, seed_content

TEXT = {
    "labor_contract": [
        ("Servicios y lugar de trabajo", "La persona trabajadora prestará servicios en el cargo y la obra individualizados, bajo la dirección del empleador y dentro de las funciones convenidas."),
        ("Jornada y remuneración", "La jornada semanal y la remuneración pactadas se indican en las condiciones del contrato. El empleador pagará con la periodicidad indicada y practicará los descuentos legales que correspondan."),
        ("Vigencia y ejemplares", "La relación regirá entre las fechas indicadas. Al suscribir este instrumento, cada parte recibirá un ejemplar del mismo tenor.")],
    "transfer_addendum": [("Acuerdo de traslado", "A contar de la fecha de traslado indicada, las partes acuerdan que los servicios se prestarán en la obra y dirección individualizadas, en el cargo señalado. Las demás cláusulas del contrato se mantienen vigentes.")],
    "extension_addendum": [("Prórroga del contrato", "Las partes acuerdan extender el plazo del contrato hasta la nueva fecha de término indicada. Se mantienen las demás estipulaciones, sin perjuicio de los derechos que correspondan por ley.")],
    "sworn_declaration": [("Declaración del representante", "En representación de la empresa individualizada, declaro bajo juramento la veracidad de los hechos descritos en el motivo de esta declaración, para la obra, mandante y período señalados.")],
    "internal_rules_receipt": [("Constancia de recepción", "Con mi firma dejo constancia de la recepción de un ejemplar de la versión indicada del Reglamento Interno de Orden, Higiene y Seguridad de la empresa.")],
    "ppe_delivery": [(SECTIONS["ppe_delivery"][0], "Antes de utilizar cada equipo, compruebe su estado, ajuste y compatibilidad con la tarea. Siga las instrucciones de uso, limpieza y almacenamiento del fabricante. Informe daños y solicite reposición antes de exponerse al riesgo. La firma registra la recepción de los elementos y cantidades detallados.")],
    "pts_receipt": [("Recepción del procedimiento", "Con mi firma dejo constancia de la recepción de la versión indicada del procedimiento de trabajo seguro. Antes de iniciar la tarea, consultaré las dudas sobre sus etapas, riesgos y controles con la supervisión.")],
    "induction": [(SECTIONS["induction"][0], "El registro identifica a la empresa contratista, la obra y la persona participante. La firma de asistencia se refiere exclusivamente a los temas y a la fecha indicados en este documento.")],
}
EMERGENCY = ("Ante un peligro grave, detenga la tarea y aléjese del área de riesgo. Avise a la supervisión, "
             "active el protocolo de emergencia de la obra y siga las rutas señalizadas hacia la zona segura. "
             "No reanude el trabajo hasta que se hayan controlado los riesgos.")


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
            else:
                groups[3 if block.title.startswith("SUSTANCIAS") else 0].append(block)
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
