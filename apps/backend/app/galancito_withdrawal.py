"""Explicit Qwen-proposed withdrawals, not semantic extraction by Python.

Never deletes contact data or overwrites manually maintained facts. Privacy
requests require the existing human/data-subject workflow, not this operation.
"""
import re
from .galancito_chilean import evidence_cues
from .galancito_evidence import personal_statements
from .galancito_triage import plain, private_data

# A withdrawal clears uncertainty about the old value; it does not infer a
# replacement. Some coupled facts must be cleared together.
TARGETS = {
    "availability": (("availability", ""),),
    "experience": (("experience", ""),),
    "crew": (("workers", None),),
    "team": (("team_available", None), ("workers", None)),
    "role": (("interest_type", "unknown"),),
    "entity": (("entity_type", "unknown"),),
    "area": (("work_area", ""), ("work_communes", [])),
    "origin": (),
    "channel": (),
}
CONTEXT_KEYS = {"crew": ("crew_size",), "team": ("crew_size", "crew_expandable"),
                "origin": ("declared_origin",), "channel": ("preferred_contact",)}
_PATTERNS = {
    "availability": r"(?:ya no estoy disponible|ya no tengo disponibilidad|no tengo fecha de inicio confirmada|retiro mi disponibilidad)",
    "experience": r"(?:retiro mi dato de experiencia|no tengo confirmada mi experiencia|mi dato de experiencia es incorrecto)",
    "crew": r"(?:ya no se cuantos somos|no tengo confirmada la cantidad de personas|retiro el dato de cantidad de personas)",
    "team": r"(?:ya no tengo cuadrilla confirmada|no tengo confirmado mi equipo|retiro el dato de mi cuadrilla)",
    "role": r"(?:retiro mi modalidad de trabajo|no tengo definida mi modalidad de trabajo|ya no busco trabajo ni ofrezco servicios)",
    "entity": r"(?:retiro mi dato de tipo de empresa|mi tipo de empresa es incorrecto)",
    "area": r"(?:retiro mis comunas de trabajo|ya no tengo definida mi zona de trabajo|no tengo comunas de trabajo confirmadas)",
    "origin": r"(?:retiro mi comuna de origen|mi comuna de origen es incorrecta)",
    "channel": r"(?:retiro mi preferencia de contacto|ya no tengo un canal de contacto preferido)",
}

def explicit_withdrawal(part, topic, evidence):
    if topic not in _PATTERNS or not part.complete or private_data(part.text) or "?" in part.text or "¿" in part.text:
        return False
    literal = plain(evidence)
    return any(plain(clause) == literal and re.fullmatch(_PATTERNS[topic], evidence_cues(clause))
               for clause in personal_statements(part.text, model_led=True))

def allowed_withdrawal(lead, topic, at):
    sources = lead.profile_sources or {}
    context = sources.get("_declared_context") or {}
    origins = [sources.get(key, {}) for key, _ in TARGETS[topic]]
    origins += [context.get(key, {}) for key in CONTEXT_KEYS.get(topic, ())]
    # Unknown legacy provenance is not permission to erase a nonempty value.
    for key, empty in TARGETS[topic]:
        current = getattr(lead, key)
        if current not in (None, "", [], "unknown") and not sources.get(key, {}).get("source"):
            return False
    return all(origin.get("source") != "manual" and origin.get("state") != "rechazado_por_usuario"
               and (not origin.get("at") or origin["at"] <= at.isoformat()) for origin in origins)
