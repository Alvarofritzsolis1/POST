"""Heurísticas explícitas para el diagnóstico de contenido preventivo.

No evalúa magnitud de riesgo ni certifica HDS, pertinencia o aptitud. La
revisión técnica de los productos y condiciones de terreno sigue siendo
obligatoria. Los bloqueos detectables no se ignoran por estar en modo piloto.
"""
from __future__ import annotations

from collections import Counter
import re
import unicodedata

from .javiera_irl_role_drafts import role_key, proposal_for

LABELS = ("Tarea", "Peligro", "Riesgo", "Medidas")
RISK = re.compile(r"(?m)^(Tarea|Peligro|Riesgo|Medidas):[ \t]*")
WIDTHS = {"PTS": 17, "PERFILES": 1, "PUESTOS": 4, "SUSTANCIAS": 12}
# Patrones identificados en la exportación, no reglas semánticas universales.
LEGACY_TASKS = (
    "despliegue y preparacion de frentes para",
    "manipulacion, carga y estiba de insumos y materia prima",
    "operacion de herramientas manuales de corte y ensamblaje",
    "uso de maquinaria electrica de alta potencia (esmeriles/sierras)",
    "trabajos con exposicion a agentes quimicos / cementos",
    "trabajo de soldadura y oxicorte (si aplica)",
    "trabajo en espacios confinados o zanjas",
    "uso de maquinaria vibratoria (vibrador de hormigon)",
)
BAD_WORDING = (
    (r"uso obligatorio de fajas? lumbares?", "No prescribir fajas lumbares obligatorias como control de manejo de cargas (ISP)."),
    (r"cinturon (?:o arnes )?de seguridad para trabajos en altura", "Definir un sistema anticaídas apropiado, no un cinturón de seguridad genérico."),
    (r"filtros mixtos[^.\n]*gases de alcantarillado", "No seleccionar filtros para gases de alcantarillado sin evaluar atmósfera; no aportan oxígeno."),
    (r"solda tuberias de cobre mediante sistema de termofusion", "Distinguir la unión autorizada de cobre de la termofusión de plásticos."),
    (r"\bpvr\s*/\s*ppr\b", "Verificar sigla PVR: el procedimiento describe PVC/PPR/PEX."),
    (r"\bemergengia\b|\birritacion ocular severe\b|\bherramientas hechiceras\b", "Corregir errores de redacción detectados."),
)
GENERIC_HDS = (
    "productos inherentes a la labor especifica",
    "particulado del entorno",
    "referencia preventiva por familia de productos",
    "caracteristico al material",
    "no aplica / multiple",
)
PLACEHOLDERS = re.compile(r"\[(?:completar|pendiente)\]|pendiente de evidencia|otros:\s*especificar aqui", re.I)


def normalized(text: str) -> str:
    nfd = unicodedata.normalize("NFD", str(text or "").casefold())
    return re.sub(r"\s+", " ", "".join(c for c in nfd if unicodedata.category(c) != "Mn")).strip()


def parse_risk(section: str) -> tuple[str, str, str, str] | None:
    parts = RISK.split(section)
    if parts[0].strip() or tuple(parts[1::2]) != LABELS:
        return None
    return tuple(v.strip() for v in parts[2::2])


def _task(text):
    return re.sub(r"^fila\s+\d+\s*[·:-]\s*", "", normalized(text))


def _risk_signature(row, role):
    task, *rest = (_task(row[0]), *(normalized(x) for x in row[1:]))
    if role == "GASFITER":
        task = re.sub(r"\bgasfiteria\b", "gasfiter", task)
    return task, *rest


def risk_row_issues(cargo: str, rows: list) -> list[str]:
    role = role_key(cargo)
    issues = []
    valid = []
    legacy = 0
    for index, row in enumerate(rows, 1):
        if len(row) != 4 or not all(str(v or "").strip() for v in row):
            issues.append(f"Tarea {index}: falta actividad, peligro, riesgo o medida.")
            continue
        valid.append(row)
        task = _task(row[0])
        legacy += any(task.startswith(x) for x in LEGACY_TASKS)
        # Este texto específico proviene de una clonación masiva, no de un
        # inventario de herramientas. Para oficios ajenos solicitar pertinencia.
        if "vibrador de hormigon" in task and role not in {"OPERARIO DE HORMIGON", "OPERARIO DE OBRA GRUESA", "ALBANIL"}:
            issues.append(f"Tarea {index}: vibrador de hormigón no justificado por el perfil {cargo}; acreditar alcance o retirar.")
        if "soldadura y oxicorte (si aplica)" in task and role not in {"SOLDADOR", "ESTRUCTURERO METALICO"}:
            issues.append(f"Tarea {index}: trabajo en caliente genérico sin vinculación al oficio; acreditar alcance o retirar.")
        if "trabajo en espacios confinados o zanjas" in task and role not in {"CAMARERO", "GASFITER", "OPERARIO DE URBANIZACION", "OPERARIO DE OBRA GRUESA"}:
            issues.append(f"Tarea {index}: combina espacio confinado y excavación sin acreditar pertinencia ni diferenciar controles.")
    if legacy >= 6:
        issues.append("IRL reproduce la plantilla transversal detectada. Sustituir por actividades y peligros propios del cargo, conservando la fuente histórica.")
    counts = Counter(_risk_signature(row, role) for row in valid)
    repeated = sum(count - 1 for count in counts.values() if count > 1)
    if repeated:
        issues.append(f"IRL contiene {repeated} tareas repetidas con los mismos peligros, riesgos y controles.")
    return issues


def wording_issues(text):
    flat = normalized(text)
    return [message for pattern, message in BAD_WORDING if re.search(pattern, flat)]


def hds_issues(sections):
    if not sections:
        return ["Falta inventario real de productos/HDS o justificación de no utilización."]
    text = normalized("\n".join(sections))
    issues = []
    if any(marker in text for marker in GENERIC_HDS):
        issues.append("HDS de relleno: identificar producto comercial, fabricante y versión de ficha real; no sustituirla por una familia.")
    if "electrodos" in text and re.search(r"1 y 2\.?\s*atencion\s*/\s*h280", text):
        issues.append("Clasificación H280 agrupada para electrodos y gases: separar productos y verificar etiqueta individual.")
    return issues


def matrix_issues(kind: str, cargo: str, sections: list[str]) -> list[str]:
    if not sections:
        return ["No hay contenido para este cargo."]
    issues = []
    if kind == "IRL":
        rows = []
        for i, section in enumerate(sections, 1):
            row = parse_risk(section)
            if row is None:
                issues.append(f"Tarea {i}: no conserva los cuatro campos en orden.")
            else:
                rows.append(row)
        issues.extend(risk_row_issues(cargo, rows))
    else:
        width = WIDTHS.get(kind)
        if width is not None and (len(sections) != width or not all(s.strip() for s in sections)):
            issues.append(f"{kind}: requiere {width} apartados completos.")
        if kind == "PTS" and len(sections) == 17:
            task, place = (re.sub(r"[\s•]+", "", normalized(sections[i])) for i in (3, 4))
            if task and task == place:
                issues.append("PTS: tareas y lugares de trabajo duplicados. Describir una secuencia operativa real.")
        if kind == "SUSTANCIAS":
            issues.extend(hds_issues(sections))
            if role_key(cargo) == "PAISAJISMO (REVISAR HDS)":
                issues.append("No vincular sustancias de pintura al paisajista sin evidencia independiente.")
    text = "\n".join(sections)
    if PLACEHOLDERS.search(normalized(text)):
        issues.append("Existen instrucciones editoriales o datos pendientes.")
    issues.extend(wording_issues(text))
    return list(dict.fromkeys(issues))


def irl_document_issues(cargo, rows, substances, hds_reference, *, unchanged_catalog=False):
    """Bloquea patrones comprobados y referencias químicas no acreditadas.

    Una referencia textual no acredita por sí misma una HDS real; el
    responsable debe verificar el inventario y sus documentos. Esta función
    jamás devuelve una certificación técnica.
    """
    issues = risk_row_issues(cargo, rows)
    issues.extend(wording_issues("\n".join(str(v) for row in rows for v in row)))
    issues.extend(hds_issues(substances))
    reference = normalized(hds_reference)
    if not reference or reference == "antecedentes del cargo contrastados con productos y hds vigentes de la faena.":
        issues.append("event.hds_reference: identifica las HDS reales, versión y fabricante o acta de no utilización del frente; una confirmación genérica no basta.")
    if unchanged_catalog:
        issues.append("event.hds_reference: el texto químico inicial del catálogo no demuestra productos reales ni validación de fichas.")
    return list(dict.fromkeys(issues))


def task_proposal(cargo, kind, sections=None):
    if kind == "IRL":
        return proposal_for(cargo)
    if kind == "PTS":
        from .javiera_pts_role_drafts import pts_proposal
        return pts_proposal(cargo, sections)
    if kind in {"PERFILES", "PUESTOS"}:
        from .javiera_role_scope_drafts import scope_proposal
        return scope_proposal(cargo, kind)
    # Las sustancias se levantan de inventario y HDS reales, no de IA.
    return None


def catalog_findings(roles):
    """Detectar clonado exacto entre cargos; compartir riesgos comunes no es error."""
    alerts = {}
    chemistry = {}
    for role in roles:
        for cell in role.get("cells", []):
            current = cell.get("current")
            if cell.get("kind") != "SUSTANCIAS" or not current:
                continue
            key = tuple(normalized(s) for s in current["sections"])
            chemistry.setdefault(key, []).append(role["cargo"])
    for group in chemistry.values():
        if len(group) > 1:
            for cargo in group:
                alerts[(cargo, "SUSTANCIAS")] = (
                    f"Bloque químico exacto compartido por {len(group)} cargos. "
                    "Contrastar individualmente productos, proveedor, HDS y exposición; no asumir equivalencia."
                )
    return alerts
