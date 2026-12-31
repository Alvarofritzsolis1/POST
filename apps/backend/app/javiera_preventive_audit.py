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
    if PLACEHOLDERS.search(text):
        issues.append("HDS contiene campos pendientes de completar con evidencia real.")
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
            def semantic_lines(value):
                return {re.sub(r"^(?:[0-9]+[.)]\s*|[•-]\s*|pts especifico:\s*)+", "", normalized(line)).strip(" .")
                        for line in value.splitlines() if line.strip()}
            for a, b, label in ((3, 4, "tareas y lugares de trabajo"), (3, 7, "tareas y subespecialidades"),
                                (2, 3, "descripción y tareas")):
                left, right = semantic_lines(sections[a]), semantic_lines(sections[b])
                if left and right and (left == right or len(left & right) >= 2 and len(left & right) / min(len(left), len(right)) >= .9):
                    issues.append(f"PTS: {label} duplicados. Diferenciar función y contenido del apartado.")
        if kind == "SUSTANCIAS":
            issues.extend(hds_issues(sections))
            if role_key(cargo) == "PAISAJISMO (REVISAR HDS)":
                issues.append("No vincular sustancias de pintura al paisajista sin evidencia independiente.")
    text = "\n".join(sections)
    if PLACEHOLDERS.search(normalized(text)):
        issues.append("Existen instrucciones editoriales o datos pendientes.")
    issues.extend(wording_issues(text))
    return list(dict.fromkeys(issues))


def hds_reference_issues(substances, reference, *, work_front=None):
    """Check evidence metadata, not the authenticity of the referenced document.

    One record per product; the alternative is a documented absence of products.
    Free text saying that HDS were checked is not evidence metadata.
    """
    from datetime import date
    lines = [line.strip() for line in str(reference or "").splitlines() if line.strip()]
    no_products = bool(substances and len(substances) == 12 and
                       all(normalized(value) == "no aplica" for value in substances[1:]))
    if not lines:
        return ["event.hds_reference: registra una línea por ficha: Producto: … | Fabricante: … | Revisión: … | HDS: identificador o enlace. Si no se usan productos: Acta: … | Responsable: … | Fecha: AAAA-MM-DD | Frente: …."]
    declared_products = {normalized(part) for part in re.split(r"[\n;]+", str(substances[0] if substances else "")) if part.strip()} if not no_products else set()
    required = ("acta", "responsable", "fecha", "frente") if no_products else ("producto", "fabricante", "revision", "hds")
    issues, products = [], set()
    for i, line in enumerate(lines, 1):
        parts = [part.partition(":") for part in line.split("|")]
        labels = [normalized(label) for label, _, _ in parts]
        fields = {normalized(label): value.strip() for label, separator, value in parts if separator}
        if len(labels) != len(set(labels)) or any(not fields.get(key) or normalized(fields[key]) in {"no aplica", "pendiente", "sin datos", "n/a", "desconocido"} for key in required):
            example = "Acta: … | Responsable: … | Fecha: AAAA-MM-DD | Frente: …" if no_products else "Producto: … | Fabricante: … | Revisión: … | HDS: identificador o enlace"
            issues.append(f"event.hds_reference: registro {i} incompleto. Formato: {example}.")
            continue
        if no_products:
            try:
                date.fromisoformat(fields["fecha"])
            except ValueError:
                issues.append("event.hds_reference: fecha de acta inválida; usa AAAA-MM-DD.")
            if work_front and normalized(fields["frente"]) != normalized(work_front):
                issues.append("event.hds_reference: el frente del acta no coincide con el frente de trabajo.")
        else:
            key = normalized(fields["producto"])
            if key in products:
                issues.append("event.hds_reference: producto repetido; identificar cada ficha de manera independiente.")
            products.add(key)
            if key not in declared_products:
                issues.append("event.hds_reference: el nombre del producto no coincide con el apartado químico declarado.")
    if not no_products and declared_products - products:
        issues.append("event.hds_reference: falta una HDS por cada nombre de producto declarado; registrar cada nombre en una línea independiente.")
    return list(dict.fromkeys(issues))


def irl_document_issues(cargo, rows, substances, hds_reference, *, unchanged_catalog=False, work_front=None):
    """Bloquea patrones comprobados y referencias químicas no acreditadas.

    Una referencia textual no acredita por sí misma una HDS real; el
    responsable debe verificar el inventario y sus documentos. Esta función
    jamás devuelve una certificación técnica.
    """
    issues = risk_row_issues(cargo, rows)
    issues.extend(wording_issues("\n".join(str(v) for row in rows for v in row)))
    issues.extend("event.hds_reference: " + issue for issue in hds_issues(substances))
    issues.extend(hds_reference_issues(substances, hds_reference, work_front=work_front))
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
