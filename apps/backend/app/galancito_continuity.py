"""Bounded clarification for an ordinary chat turn, without invented job facts."""
import re

from .galancito_intake import (
    clarification_reply, intake_question_fields, next_intake_reply, pending_professional_questions, small_talk_reply,
)
from .galancito_triage import analyze, plain, private_data, worksite_payment_terms_question


_EXPLAIN = {
    "specialty": "Me refiero al trabajo que haces, como pintura o carpintería.",
    "interest_type": "Puedes buscar un empleo o tomar trabajos por tu cuenta.",
    "work_communes": "Me refiero a las comunas donde te acomoda ir a trabajar.",
    "team_available": "Puede ser que trabajes por tu cuenta o que vayas con más gente.",
    "workers": "Me refiero a cuántas personas podrían ir a trabajar contigo.",
    "experience": "Puede ser una cantidad aproximada de meses o años en ese trabajo.",
    "availability": "Me refiero a desde cuándo podrías empezar a trabajar.",
}


def continuity_reply(message: str, facts: dict, prior: str = "") -> str | None:
    """Keep benign ambiguity open; never bypass refusal, private data or a handoff."""
    if not message.strip() or private_data(message) or analyze(message).intent in {"human", "restricted", "publish"}:
        return None
    if reply := small_talk_reply(message, prior):
        return reply
    if reply := clarification_reply(message, prior):
        return reply
    value = plain(message)
    if worksite_payment_terms_question(message):
        return "La forma de pago de esa pega aún no está confirmada. ¿De qué obra o aviso me hablas?"
    if message.strip() in {"👍", "👍🏻", "👍🏼", "👍🏽", "👍🏾", "👍🏿", "👌", "💪"}:
        return "Dale, seguimos por acá."
    pending = pending_professional_questions(facts)
    previous_fields = intake_question_fields(prior)
    confused = bool(re.search(r"\b(?:no cacho|no entiendo|no entendi|no comprendo|como asi|"
                              r"que significa|no se|nose|ya te dije|te dije|ya dije)\b", value))
    if confused:
        for field in pending:
            if field in previous_fields and field in _EXPLAIN and "te dije" not in value and "ya dije" not in value:
                return _EXPLAIN[field] + " " + pending[field]
        next_question = next((question for field, question in pending.items() if field not in previous_fields), None)
        if next_question:
            return "Ya, vamos de a poco. " + next_question
        return "Ya, sigamos por acá. ¿Qué necesitas aclarar del trabajo?"
    if re.fullmatch(r"(?:ya|dale|ok|oka|okey|buena|bacan|listo|sipo|si po|sip|claro|asi es|de acuerdo|me tinca)", value):
        next_question = next((question for field, question in pending.items() if field not in previous_fields), None)
        return "Ya, sigamos. " + next_question if next_question else "Dale, seguimos por acá si tienes otra consulta."
    if re.fullmatch(r"(?:gracias|vale|muchas gracias|gracias compa|vale compa|chao|chau|nos vemos|hasta luego|gracias chao)", value):
        return "De nada, que te vaya bien. Seguimos por acá cuando necesites."
    if "?" in message or re.search(r"\b(?:cuanto|cuando|donde|cual|aonde|kmo|komo|dnd|onde)\b", value):
        if plain(prior) == plain("Ese dato aún no lo tengo confirmado. ¿De qué obra o aviso me hablas?"):
            return "Ese dato queda por confirmar con el equipo de la obra. Podemos seguir por acá con tus otras consultas."
        return "Ese dato aún no lo tengo confirmado. ¿De qué obra o aviso me hablas?"
    if facts.get("turn_changed"):
        if reply := next_intake_reply(message, facts, prior):
            return reply
    if prior == "Ya, te ayudo. ¿Quieres consultar por una pega o contarme los trabajos que haces?":
        return "Cuéntame con tus palabras qué necesitas y seguimos por acá."
    return "Ya, te ayudo. ¿Quieres consultar por una pega o contarme los trabajos que haces?"
