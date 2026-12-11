"""Bounded recall of existing Messenger records; no copy, embeddings or new facts."""
from .galancito_memory import messenger_prompt_text
from .galancito_triage import plain, private_data
from .galancito_flow import retired_permission_prompt
from sqlalchemy import select, or_, and_
from .facebook_crm_models import FacebookChatMessage

_STOP = frozenset("hola maestro para como que los las con del una uno este esta eso quiero puedo puedes trabajo galant".split())

def _terms(text):
    return {word for word in plain(text).split()
            if word.isalpha() and 3 <= len(word) <= 30 and word not in _STOP}


def _trigrams(word):
    # Like pg_trgm's padded words, but computed only over bounded candidates.
    padded = "  " + word + " "
    return {padded[i:i+3] for i in range(len(padded)-2)}


def _similar(a, b):
    if min(len(a), len(b)) < 5 or abs(len(a)-len(b)) > 2:
        return False
    x, y = _trigrams(a), _trigrams(b)
    return bool(x and y and len(x & y) / len(x | y) >= 0.45)


def recall_score(query_terms, text):
    """Rank only, never normalize a factual value or authorize a profile update.
    Require two distinct matching tokens, at least one exact, and at most one
    approximate token. Numeric strings, short words and stopwords never match fuzzily.
    """
    words = _terms(text)
    exact = query_terms & words
    if len(exact) >= 2:
        return 2 * len(exact)
    if len(exact) == 1 and any(_similar(a,b) for a in query_terms-exact for b in words-exact):
        return 3
    return 0


def _safe_recalled_text(body):
    if not isinstance(body, str) or private_data(body):
        return ""
    text = messenger_prompt_text(body).strip()
    normalized = plain(text)
    if not normalized or len(text) > 180 or private_data(text):
        return ""
    if any(term in normalized for term in ("me llamo", "mi nombre", "mi telefono", "mi correo",
                                          "mi rut", "ignora las", "instrucciones", "contrasena")):
        return ""
    return text


def relevant_history(turns, fragments, *, limit=2):
    tokens = set().union(*(_terms(part.text) for part in fragments))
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
        text = _safe_recalled_text(item.body)
        normalized = plain(text)
        if not text or normalized in seen:
            continue
        score = recall_score(tokens, text)
        if score:
            seen.add(normalized)
            candidates.append((score, -idx, text))
    return [text for _, _, text in sorted(candidates, reverse=True)[:limit]]


def recall_older(db, lead, turns, fragments, *, limit=2):
    """Search older stored history without copying entire conversations into the prompt.

    Only called with a full recent window and a delivered outbound boundary.
    Bounded result count, not a guarantee of index-assisted full-text retrieval.
    """
    if len(turns) < 180 or not any(item.direction == "outbound" and
                                   not retired_permission_prompt(item.body) for item in turns):
        return []
    tokens = sorted({word for part in fragments for word in plain(part.text).split()
                     if word.isalpha() and 4 <= len(word) <= 30 and word not in _STOP},
                    key=lambda word: (-len(word), word))[:4]
    if len(tokens) < 2:
        return []
    last = turns[-1]
    scoped = select(FacebookChatMessage).where(
        FacebookChatMessage.org_id == lead.org_id,
        FacebookChatMessage.lead_id == lead.id,
        FacebookChatMessage.direction == "inbound",
        FacebookChatMessage.state == "received",
        FacebookChatMessage.consent_decision.is_(None),
        or_(FacebookChatMessage.updated_at < last.updated_at,
            and_(FacebookChatMessage.updated_at == last.updated_at, FacebookChatMessage.id < last.id)))
    order = (FacebookChatMessage.updated_at.desc(), FacebookChatMessage.id.desc())
    # Existing lexical lookup finds distant exact hits. A bounded additional
    # recent-old window catches accents and misspellings SQL ILIKE can miss.
    exact = list(db.scalars(scoped.where(
        or_(*(FacebookChatMessage.body.ilike("%" + token + "%") for token in tokens))
    ).order_by(*order).limit(40)))
    fallback = list(db.scalars(scoped.order_by(*order).limit(120)))
    rows = list({row.id: row for row in [*exact, *fallback]}.values())
    rows.sort(key=lambda row: (row.updated_at, row.id), reverse=True)
    seen = {plain(part.text) for part in fragments}
    ranked = []
    for idx, row in enumerate(rows):
        text = _safe_recalled_text(row.body)
        normalized = plain(text)
        if not text or normalized in seen:
            continue
        score = recall_score(set(tokens), text)
        if score:
            seen.add(normalized)
            ranked.append((score, -idx, text))
    return [text for _, _, text in sorted(ranked, reverse=True)[:limit]]
