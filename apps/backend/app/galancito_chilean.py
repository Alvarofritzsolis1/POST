"""Conservative spelling aids for exclusive Qwen Messenger evidence validation.

Never rewrite the stored message, decide intent, create facts or author a reply.
Only normalize unambiguous grammatical cues; no fuzzy matches on names,
places, amounts, negation, or occupational identity.
"""
import re

from .galancito_triage import plain

_CUES = {
    "soi": "soy", "somo": "somos", "ago": "hago", "acemos": "hacemos",
    "travajo": "trabajo", "trabjo": "trabajo", "travajamos": "trabajamos",
    "bibo": "vivo", "bibimos": "vivimos", "ermano": "hermano",
    "ermana": "hermana", "conosco": "conozco", "conosemos": "conocemos",
    "qizas": "quizas", "talvez": "tal vez", "nose si": "no se si",
    "me ekivoque": "me equivoque", "me equiboke": "me equivoque",
    "me equivoke": "me equivoque", "kise decir": "quise decir",
    "me muebo": "me muevo",
}
_PATTERN = re.compile(r"(?<!\w)(?:" + "|".join(
    re.escape(cue) for cue in sorted(_CUES, key=len, reverse=True)) + r")(?!\w)")

def evidence_cues(text: str) -> str:
    return _PATTERN.sub(lambda match: _CUES[match[0]], plain(text))


MODEL_GUIDANCE = (
    "Comprende errores y modismos sin corregir ni juzgar a la persona: soi=soy, "
    "travajo=trabajo, pega=trabajo, al tiro=inmediato, lucas=miles de pesos, "
    "no cacho=no entiendo, cabros=personas según contexto. "
    "Copia la evidencia como fue escrita, no su corrección. "
    "Distingue no, todavía no, quizás, si consigo y datos de otros; "
    "una corrección explícita reemplaza el dato anterior, no una suposición. "
    "Una cifra aproximada no es un total exacto. No confundas edad, experiencia, "
    "cantidad de personas y precio. Si el texto está incompleto o hay dos interpretaciones "
    "relevantes, no extraigas datos dudosos: pregunta algo concreto. "
    "Responde primero la consulta actual aunque incluya nuevos datos de ficha."
)
