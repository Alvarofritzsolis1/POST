"""Profile state and conservative presupposition checks; never authors replies."""
import re
from datetime import date
from .galancito_triage import plain

FIELDS = {
    "trade": ("specialty", "trades"), "area": ("work_communes", "work_area"),
    "origin": ("declared_origin",), "role": ("interest_type",),
    "team": ("team_available",), "crew": ("workers", "crew_size"),
    "experience": ("experience",), "availability": ("availability",),
    "entity": ("entity_type",), "channel": ("preferred_contact",),
    "name": ("display_name",), "contact": ("contact_available",),
}

def has_value(value):
    return value is not None and value not in ("", "unknown", "Interesado de Facebook", "Contacto sin nombre", [], {})

def profile_state(facts, *, today=None):
    declared = facts.get("declared_context") or {}
    states = facts.get("field_states") or {}
    manual = set(facts.get("manual_fields") or [])
    dates = facts.get("declaration_dates") or {}
    result = {}
    for topic, keys in FIELDS.items():
        known = any(has_value(facts.get(key, declared.get(key))) for key in keys)
        if topic == "contact":
            known = bool(facts.get("contact_available"))
        status = "known" if known else "unknown"
        if any(states.get(key) == "retirado_por_usuario" for key in keys) and not known:
            status = "unknown"
        if any(states.get(key) == "ambiguo" for key in keys):
            status = "uncertain"
        if topic == "availability" and known and status == "known":
            try:
                age = ((today or date.today()) - date.fromisoformat(dates["availability"])).days
            except (KeyError, TypeError, ValueError):
                age = None
            if age is None or age < 0 or age >= 7 or (
                    age > 0 and re.search(r"\b(?:hoy|manana|al tiro|ahora|lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b",
                                          plain(str(facts.get("availability", ""))))):
                status = "stale"
        if any(key in manual for key in keys):
            status = "protected" if known else "protected_unknown"
        if any(states.get(key) == "rechazado_por_usuario" for key in keys) or (
                topic == "name" and facts.get("name_opt_out")) or (
                topic == "contact" and facts.get("contact_declined")):
            status = "declined"
        result[topic] = status
    return result

_REFERENCE = {
    "area": r"\b(?:misma[s]? comuna[s]?|misma zona|mismo lugar de trabajo|sigues trabajando (?:alli|ahi))\b",
    "origin": r"\b(?:sigues viviendo (?:alli|ahi|en la misma comuna)|mismo domicilio)\b",
    "crew": r"\b(?:misma cantidad de (?:personas|maestros|trabajadores)|siguen siendo los mismos)\b",
    "team": r"\b(?:misma cuadrilla|mismo equipo|sigues con tu cuadrilla)\b",
    "experience": r"\b(?:misma experiencia|mismos anos de experiencia)\b",
    "availability": r"\b(?:misma disponibilidad|misma fecha de inicio|sigues disponible desde entonces)\b",
    "trade": r"\b(?:mismo oficio|misma especialidad)\b",
}
_EMPLOYMENT = r"\b(?:donde buscas (?:pega|trabajo)|en que comuna buscas (?:pega|trabajo)|en que comuna estas buscando (?:pega|trabajo)|para que obra buscas (?:pega|trabajo))\b"
_SERVICE = r"\b(?:donde ofreces tus servicios|en que comuna ofreces tus servicios)\b"
_SAVED = r"\b(?:ya (?:actualice|registre|guarde|anote|elimine|borre|cambie)|(?:he|hemos) (?:actualizado|registrado|guardado|eliminado)|quedo (?:registrad[oa]|actualizad[oa]|guardad[oa])|(?:actualice|registre|guarde|anote|elimine|borre|cambie) (?:tu ficha|tus datos|tu oficio|la ficha|el registro))\b"

def presupposition_codes(reply, facts, declarations, *, question_field="none"):
    state = profile_state(facts)
    text = plain(reply)
    codes = []
    for topic, pattern in _REFERENCE.items():
        if re.search(pattern, text) and state[topic] not in {"known", "protected", "stale"}:
            # Work area and residence are distinct.
            if topic == "area" and re.search(r"\bsigues viviendo\b", text):
                continue
            codes.append("unknown_reference_" + topic)
    roles = {value for topic, value, _ in declarations if topic == "role"}
    if not roles and state["role"] in {"known", "protected"}:
        roles.add(facts.get("interest_type"))
    if question_field != "role" and "?" in reply:
        if re.search(_EMPLOYMENT, text) and not roles & {"employment", "both"}:
            codes.append("unconfirmed_employment")
        if re.search(_SERVICE, text) and not roles & {"service_offer", "both"}:
            codes.append("unconfirmed_service")
    if re.search(_SAVED, text):
        codes.append("premature_write_claim")
    if question_field in state and "?" in reply and state[question_field] in {"declined", "protected_unknown"}:
        codes.append("protected_question_" + question_field)
    return codes
