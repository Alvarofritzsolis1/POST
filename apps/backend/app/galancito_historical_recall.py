"""Bounded recall of existing Messenger records; no copy, embeddings or new facts."""
from .galancito_memory import messenger_prompt_text
from .galancito_triage import plain, private_data
from .galancito_flow import retired_permission_prompt

_STOP = frozenset("hola maestro para como que los las con del una uno este esta eso quiero puedo puedes trabajo galant".split())

def relevant_history(turns, fragments, *, limit=2):
    tokens = {word for part in fragments for word in plain(part.text).split()
              if len(word) > 2 and word not in _STOP}
    if not tokens:
        return []
    seen = {plain(part.text) for part in fragments}
    historical = False
    candidates = []
    for idx, item in enumerate(turns):
        if not historical:
            if item.direction == "outbound" and not retired_permission_prompt(item.body):
                historical = True
            continue
        if idx < 6 or item.direction != "inbound" or item.consent_decision is not None:
            continue
        text = messenger_prompt_text(item.body).strip()
        normalized = plain(text)
        # Do not clip a sentence that might contain a correction or negation.
        if not normalized or normalized in seen or len(text) > 180 or private_data(text):
            continue
        # Do not recall sensitive/name/contact disclosures or instructions.
        if any(term in normalized for term in ("me llamo", "mi nombre", "mi telefono", "mi correo",
                                               "mi rut", "ignora las", "instrucciones", "contrasena")):
            continue
        overlap = len(tokens & set(normalized.split()))
        if overlap >= 2:
            seen.add(normalized)
            candidates.append((overlap, -idx, text))
    return [text for _, _, text in sorted(candidates, reverse=True)[:limit]]
