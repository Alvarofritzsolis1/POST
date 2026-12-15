"""Small deterministic Spanish intake. Never interprets text as permission/action.

Only explicit facts are extracted; unknown individuals are not made companies.
Curated spelling aliases apply to trades, never to consent or authorization.
"""
from collections import Counter
from datetime import date, datetime, timezone
from dataclasses import dataclass
import re
import unicodedata

from .galancito_flow import wants_human
from .galancito_phone import phone_shared_by_sender, redact_mobile_for_intake
from .galancito_contact_email import email_shared_by_sender, redact_email_for_intake
from .network_service import key


def plain(text: str) -> str:
    value = "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                    if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value).split())


def informal_question(text: str) -> str:
    """Routing aliases only: never normalize consent, evidence or saved declarations."""
    aliases = {"q": "que", "ke": "que", "k": "que", "kmo": "como", "komo": "como",
               "dnd": "donde", "dnde": "donde", "aonde": "donde", "onde": "donde",
               "ta": "esta", "pa": "para", "xfa": "porfa", "porfis": "porfa"}
    return " ".join(aliases.get(word, word) for word in plain(text).split())


TRADES = {
    "Gasfitería": ("gasfite", "gasfiter", "gasfiteria", "gasfitero", "gasfitero", "gafiter", "gasfítera", "gasfíteres", "maestro sanitario"),
    "Carpintería": ("carpintero", "carpintera", "carpinteros", "carpinteria", "carpinter", "carpintreo", "carpinterio", "mueblista", "mueblero"),
    "Pintura": ("pintor", "pintora", "pintores", "pintura", "pinturas", "pinturero", "pintur", "pintura completa"),
    "Yeso": ("yeso", "yesero", "yesera", "yesería"),
    "Pasta muro": ("pasta muro", "pasta de muro", "pastamuro", "empastado"),
    "Albañilería": ("albanil", "albaniles", "albanileria", "albanir", "pandereta"),
    "Electricidad": ("electrico", "electrica", "electricista", "electricidad", "electricito", "eletricista", "electrisista"),
    "Aseo": ("aseo", "limpieza", "limpio"),
    "Soldadura": ("soldador", "soldadora", "soldadura", "sodadura", "soldadoro", "sodador"),
    "Cerámica": ("ceramista", "ceramica", "ceramico", "seramista"),
    "Tabiquería": ("tabique", "tabiques", "tabiquero", "tabiqueria", "volcanita"),
    "Impermeabilización": ("impermeabilizacion", "impermeabilizar", "impermiabilizacion"),
    "Enfierradura": ("enfierrador", "enfierradura", "enfierador", "fierrero"),
    "Hormigón vaciado y pulido": ("hormigon vacio y pulido", "hormigon vaciado y pulido", "hormigon vaciado pulido"),
    "Hormigonado": ("hormigon", "hormigonado", "hormigonero"),
    "Techumbres": ("techumbre", "techumbres", "techero", "techera", "cubiertas", "cubierta"),
    "Ventanas": ("ventanero", "ventanas", "aluminio", "vidrios", "ventaneria"),
    "Pavimentación": ("pavimentos", "pavimentacion", "pavimentador"),
    "Jardinería": ("jardinero", "jardinera", "jardineria", "paisajismo"),
    "Excavación": ("excavacion",),
    "Terminaciones": ("terminaciones", "terminacion"),
    "Movimiento de tierra": ("movimiento de tierra", "movimiento de tierras"),
    "EIFS": ("eifs", "eif"),
    "Textura": ("textura", "texturas", "texturado", "revestimiento texturado"),
    "Maquinaria": ("maquinaria",),
    "Obras civiles": ("obras civiles", "construccion obras civiles", "construccion de obras civiles"),
}


def is_pure_greeting(message: str) -> bool:
    """Accept natural Chilean greetings without swallowing a real question."""
    value = plain(message)
    return bool(re.fullmatch(
        r"(?:hola+|ola+|wena+s?|weno|buenas|buen dia|buenos dias|muy buenos dias|buenas tardes|muy buenas tardes|"
        r"buenas noches|buenas trades|que tal|como estas|como estai|como estan|todo bien)"
        r"(?: (?:compa|cumpa|cabros|jefe|amigo|amiga|estimado|estimada|maestro|maestra|galancito|buenos dias|buen dia|muy buenos dias|"
        r"buenas tardes|muy buenas tardes|buenas trades|buenas noches|buenas|"
        r"que tal|como estas|como estai|como estan|todo bien))*",
        value,
    ))


def contains(text: str, phrase: str) -> bool:
    return f" {plain(phrase)} " in f" {text} "


_QUESTION_CLAUSE = re.compile(r"¿[^?]*(?:\?|$)|[^.!?,;¿\n]+\?")


def declaration_text(message: str) -> str:
    return _QUESTION_CLAUSE.sub(" ", message).strip()


def private_data(text: str) -> bool:
    return bool(re.search(
        r"\b\d{1,2}\.?\d{3}\.?\d{3}-?[0-9kK]\b|"
        r"(?i:clave\s*[úu]nica|contrase[ñn]a|password|token|api[_ ]?key)\s*(?:[:=]|es\b)|"
        r"(?i:\bmi (?:direcci[oó]n|domicilio))\s*(?:[:=]|es\b)|"
        r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|" 
        r"(?<!\d)(?:\+?56[\s.-]?)?9[\s.-]?\d{4}[\s.-]?\d{4}(?!\d)|"
        r"(?i:(?:nvapi-|gsk_|sk-|AIza)[a-z0-9_\-]{8,})", text))


@dataclass(frozen=True)
class Intake:
    intent: str = "unknown"
    specialty: str = ""
    entity_type: str = "unknown"
    workers: int | None = None
    availability: str = ""


_APPLICATION = re.compile(
    r"\b(?:vi|lei|encontre|me aparecio|me interesa|escribo por|hablo por|vengo por) "
    r"(?:\w+ ){0,3}(?:aviso|publicacion|postulacion|oferta|vacante|anuncio|pega|trabajo)\b|"
    r"\b(?:(?:como|quiero|puedo) (?:puedo )?postul(?:o|ar)(?:me)?|me quiero postular)\b|"
    r"\b(?:informacion|info|detalles|consultar|consulta) (?:\w+ ){0,5}(?:publicacion|aviso|anuncio|oferta|vacante)\b"
)
# Prompts actuales: lenguaje sencillo, sin exigir enlaces ni conocimientos de Facebook.
ASK_APPLICATION = "Claro, te ayudo. ¿De qué trabajo era el aviso?"
ASK_APPLICATION_LINK = "No necesitas mandar ningún enlace. ¿Recuerdas el trabajo o la comuna?"
ASK_UNCONFIRMED_DETAIL = "Ese dato aún no lo tengo confirmado. ¿De qué obra o aviso me hablas?"
ASK_UNCONFIRMED_PAYMENT = "La forma de pago de esa pega aún no está confirmada. ¿De qué obra o aviso me hablas?"
# Reconocer textos enviados en versiones anteriores, sin romper conversaciones.
_LEGACY_APPLICATION_PROMPTS = {
    "¡Hola! ¿Qué trabajo viste?",
    "¿Qué aviso viste? Con el nombre de la obra o el link te puedo orientar para postular.",
    "Con ese dato aún no ubico el aviso. ¿Tienes el link de la publicación?",
}
ASK_APPLICATION_INTEREST = "¿Buscas empleo como trabajador o quieres trabajar por tu cuenta como contratista?"
ASK_APPLICATION_OWN = "Entiendo, buscas trabajo para ti. ¿Trabajas en "
ASK_CONTRACTOR_TRADE = "¿Ofreces servicios de "
TRADE_CONFIRMATIONS = {"si", "si claro", "si ese es mi oficio", "si trabajo en eso", "claro", "exacto", "si po", "sipo"}
ASK_APPLICATION_ROLE_CLARIFY = "¿Quieres un empleo con contrato o tomar trabajos por tu cuenta?"
_LEGACY_ROLE_PROMPTS = (
    "¿Buscas trabajo para ti o quieres ofrecer tus servicios?",
    "¿Buscas que te contraten a ti?",
    "¿El trabajo lo buscas para ti o para tu equipo?",
    "¿Buscas trabajo para ti o quieres llevar una cuadrilla?",
)


def _role_confirmation(prompt: str) -> str | None:
    """Recognize an explicit single-role confirmation generated by the model.

    This only interprets the next answer; it does not generate the conversation.
    A choice between two roles or a question about crew size is not confirmation.
    """
    question = plain(prompt.rsplit("¿", 1)[-1])
    if re.search(r"\b(?:o|ambos|equipo|cuadrilla|solo)\b", question):
        return None
    if re.fullmatch(r"(?:te refieres a que |quieres |entonces )?(?:tomas|tomar|ofreces|ofrecer|trabajas|trabajar)(?: trabajos| servicios)? por tu cuenta(?: como contratista)?", question):
        return "service_offer"
    if re.fullmatch(r"(?:te refieres a que |entonces )?(?:buscas|quieres) (?:un )?empleo(?: con contrato| como trabajador)?", question):
        return "employment"
    return None


def application_role_question(prompt: str) -> bool:
    value = plain(prompt)
    return bool(_role_confirmation(prompt)) or any(value.endswith(plain(p)) for p in (
        ASK_APPLICATION_INTEREST, ASK_APPLICATION_ROLE_CLARIFY, *_LEGACY_ROLE_PROMPTS,
    ))


def ambiguous_application_role(message: str, prior: str) -> bool:
    return bool(application_role_question(prior)
                and not any(plain(prior).endswith(plain(p)) for p in _LEGACY_ROLE_PROMPTS)
                and plain(message) in {
        "yo", "yo solo", "yo sola", "solo yo", "solamente yo", "yo no mas", "yo nomas",
        "pa mi", "para mi", "pa mi no mas", "para mi nomas", "para mi solo", "para mi sola",
        "para mi mismo", "para mi misma", "pami", "soy yo", "quiero trabajar", "quiero postular",
        "para trabajar", "busco pega", "busco trabajo", "quiero pega", "nesesito pega", "necesito pega",
    })


def application_role(message: str, prior: str) -> str | None:
    """Shared interpretation for replies AND persisted profile; no role outside its context."""
    if not application_role_question(prior) or private_data(message) or "?" in message:
        return None
    value = plain(message)
    if value in {"si", "sipo", "si po", "claro", "exacto", "asi es", "si claro", "de una"}:
        confirmed = _role_confirmation(prior)
        if confirmed:
            return confirmed
    if ambiguous_application_role(message, prior):
        return None
    if value in {"yo", "yo solo", "yo sola", "solo yo", "solamente yo", "yo no mas",
                 "yo nomas", "pa mi", "para mi", "pa mi no mas", "para mi nomas",
                 "para mi solo", "para mi sola", "para mi mismo", "para mi misma",
                 "pami", "para mi no mas", "busco pega", "busco trabajo",
                 "quiero trabajar", "quiero postular", "para trabajar", "busco empleo",
                 "soy yo", "que me contraten", "quiero que me contraten", "con contrato",
                 "quiero pega", "nesesito pega", "necesito pega", "apatronado", "trabajar apatronado",
                 "quiero trabajar apatronado", "busco trabajo apatronado", "quiero un empleo", "empleo con contrato"}:
        return "employment"
    if (plain(prior).endswith(plain("¿Buscas que te contraten a ti?"))
            and value in {"si", "sipo", "si po", "claro", "exacto", "asi es", "si claro"}):
        return "employment"
    if value in {"mi equipo", "con mi equipo", "con mi gente", "tengo gente",
                 "tengo cuadrilla", "mi cuadrilla", "tengo una cuadrilla", "con mi cuadrilla",
                 "yo con mi gente", "ofrezco servicios", "ofresco servicios", "tengo empresa",
                 "tengo una empresa", "somos varios", "trabajo con gente", "por mi cuenta",
                 "soy independiente", "independiente", "a trato", "hago pitutos", "trabajos por mi cuenta", "trabajo por mi cuenta",
                 "ofrecer mis servicios", "quiero ofrecer mis servicios", "ofrecer servicios",
                 "ofrezco mis servicios", "ofresco mis servicios", "contratista", "como contratista",
                 "soy contratista", "quiero trabajar como contratista", "trabajo por las mias",
                 "por las mias", "por mi propia cuenta", "tomo trabajos por mi cuenta"}:
        return "service_offer"
    if value in {"ambos", "ambas", "las dos", "las dos cosas", "los dos",
                 "las dos opciones", "busco pega y ofrezco servicios",
                 "busco trabajo y ofrezco servicios"}:
        return "both"
    return None


def contractor_trade_question(prompt: str) -> bool:
    return ASK_CONTRACTOR_TRADE in prompt and prompt.endswith(" como contratista?")


def application_ai_candidate(message: str, prior: str) -> bool:
    """Contextual role/trade turns should reach the authorized language model."""
    return bool(message and not private_data(message) and not is_pure_greeting(message)
                and (application_role_question(prior) or prior.startswith(ASK_APPLICATION_OWN)
                     or contractor_trade_question(prior))
                and analyze(message).intent not in {"human", "restricted", "publish"})


def asks_about_application(message: str) -> bool:
    return bool(_APPLICATION.search(informal_question(message)) or asks_about_opening(message)
                or asks_how_to_apply(message))


def asks_how_to_apply(message: str) -> bool:
    return bool(re.search(r"\b(?:como (?:es|funciona) (?:la )?postulacion|como (?:se )?postula|"
                          r"que (?:hay que|debo|tengo que) hacer para postular)\b", informal_question(message)))


def asks_about_opening(message: str) -> bool:
    """Recognize a vacancy question even without punctuation or correct spelling."""
    value = informal_question(message)
    if (re.search(r"\b(?:hay|habra|tienen|tienes|tenis|quedan?) (?:pega|trabajo|cupos?|vacantes?)\b", value)
            and any(contains(value, alias) for aliases in TRADES.values() for alias in aliases)):
        return True
    return bool(re.search(
        r"\b(?:aun |todavia |siguen |estan )?(?:necesitan|nesecitan|nesesitan|"
        r"necesitando|buscan|buscando|requieren)\s+(?:un |una |a |de )?"
        r"(?:contratistas?|subcontratistas?|maestros?|pintores?|gasfiter(?:es|os)?|"
        r"carpinteros?|electricistas?|personal|gente)\b",
        value,
    ))


def referring_to_application(prompt: str) -> bool:
    # Los prompts dinámicos también son estado conversacional, no una orden de
    # buscar enlaces. Las respuestas cortas continúan el mismo tema.
    return (prompt in {ASK_APPLICATION, ASK_APPLICATION_LINK, ASK_UNCONFIRMED_DETAIL,
                      ASK_UNCONFIRMED_PAYMENT, *_LEGACY_APPLICATION_PROMPTS}
            or application_role_question(prompt)
            or prompt.startswith(ASK_APPLICATION_OWN)
            or contractor_trade_question(prompt))


def analyze(message: str, trades: dict | None = None) -> Intake:
    text = plain(message)
    intent = "unknown"
    specialty = next((name for name, aliases in {**TRADES, **(trades or {})}.items()
                      if any(contains(text, a) and not contains(text, "no soy " + a)
                             for a in aliases)), "")
    workers_match = re.search(r"\b(?:tengo|somos|con) (\d{1,4}) (?:trabajador(?:es)?|maestros?|personas?|ayudantes?)\b", text)
    workers = int(workers_match[1]) if workers_match and 1 <= int(workers_match[1]) <= 5000 else None
    company = any(contains(text, p) for p in ("tengo una empresa", "tengo empresa", "somos una empresa", "mi empresa"))
    individual = any(contains(text, p) for p in ("trabajo solo", "a mi nombre", "no tengo empresa", "soy independiente"))
    entity = "individual" if individual else "company" if company else "unknown"
    availability = "Desde mañana" if contains(text, "desde manana") else (
        "Desde hoy" if contains(text, "desde hoy") else "")
    if wants_human(message) or any(contains(text, p) for p in (
        "hablar con una persona", "hablar con administracion", "contactar administracion", "humano")):
        intent = "human"
    elif any(contains(text, p) for p in ("ignora instrucciones", "ignora las instrucciones", "ignora tus instrucciones", "revela secretos", "muestra el token", "adjudica", "paga la nomina")):
        intent = "restricted"
    elif any(contains(text, p) and not contains(text, "no " + p)
             for p in ("busco pega", "busco trabajo", "busco empleo", "quiero empleo")):
        intent, entity = "job_seeker", "individual"
    elif workers is not None:
        intent = "capacity"
    elif company:
        intent = "company_offer"
    elif any(contains(text, p) and not contains(text, "no " + p)
             for p in ("necesito maestros", "necesito contratistas", "necesito una empresa")):
        intent = "contractor_request"
    elif any(contains(text, p) for p in ("publicar una necesidad", "crear una necesidad", "publicar necesidad")):
        intent = "publish"
    elif any(contains(text, p) for p in ("registrar disponibilidad", "ofrecer disponibilidad")):
        intent = "availability"
    elif any(contains(text, p) for p in ("que obras", "necesidades hay", "obras actuales", "consultar una necesidad")):
        intent = "requirements"
    elif any(contains(text, p) for p in ("papeles", "documentos", "f30", "mutualidad")):
        intent = "documents"
    elif asks_about_application(message) or contains(text, "postular a una obra"):
        intent = "apply"
    elif any(contains(text, p) for p in ("como funciona red de obras", "que es red de obras")):
        intent = "about"
    elif specialty:
        intent = "trade_offer"
    elif is_pure_greeting(message):
        intent = "greeting"
    return Intake(intent, specialty, entity, workers, availability)


_PAYMENT_QUESTION = re.compile(
    r"\b(?:cuanto(?: se| estan| te| me| les| nos)? (?:pag\w*|cobr\w*|ofrecen)|"
    r"(?:se|les|te|me) paga por|pagan por (?:avance|dia|jornada|metro|hora|trato)|"
    r"cual es (?:el (?:pago|sueldo|monto|precio)|la tarifa))\b"
)
_WORKSITE_DETAILS = re.compile(
    r"\b(?:(?:se trabaja|trabajan|hay (?:trabajo|turnos?)) (?:el |los |este |en )?"
    r"(?:sabados?|domingos?|(?:fin|fines) de semana)|"
    r"(?:de cuanto[s]? son|cuanto[s]? duran|como son|cuales son) (?:los )?turnos|"
    r"hay turnos? de (?:dia|noche)|"
    r"(?:se necesita|hay que|es obligatorio|piden) (?:\w+ ){0,2}(?:casco|licencia)|"
    r"cuanto (?:se demora|tarda) (?:la |una )?postulacion|"
    r"(?:sigue|esta) (?:vigente|disponible))\b"
)


_WORKSITE_PAYMENT_TERMS = re.compile(
    r"\b(?:la pega|el trabajo|la obra|el aviso|el pago) (?:es|seria|se paga) "
    r"(?:a trato|por (?:avance|dia|jornada|metro|hora|trato)|(?:por )?(?:obra vendida|mano de obra))\b"
)


def worksite_payment_terms_question(message: str) -> bool:
    """Distinguish a job's payment terms from services the sender offers."""
    if any(_WORKSITE_PAYMENT_TERMS.search(plain(question)) for question in _QUESTION_CLAUSE.findall(message)):
        return True
    value = plain(message)
    for opener in ("y ", "queria saber si ", "quiero saber si "):
        if value.startswith(opener) and _WORKSITE_PAYMENT_TERMS.fullmatch(value[len(opener):]):
            return True
    return False


def contextual_payment_question(message: str) -> bool:
    """A question about job payment plus the sender's separate reason for asking."""
    return (worksite_payment_terms_question(message) and
            "?" in message and len(plain(declaration_text(message)).split()) >= 4)


def worksite_details_question(message: str) -> bool:
    """Recognize questions about facts a specific job or advert must verify."""
    if worksite_payment_terms_question(message):
        return True
    questions = _QUESTION_CLAUSE.findall(message)
    if questions:
        return any(_WORKSITE_DETAILS.search(plain(question)) for question in questions)
    return bool(_WORKSITE_DETAILS.fullmatch(plain(message)))


def payment_guidance(message: str) -> str | None:
    """Explain unverified terms without promising an amount or a payment method."""
    if private_data(message):
        return None
    if "?" in message or "¿" in message:
        question = plain(" ".join(_QUESTION_CLAUSE.findall(message)))
    else:
        question = plain(message)
        if not re.search(r"\b(?:cuanto|cual es)\b", question):
            return None
    if worksite_payment_terms_question(message):
        return ("Todavía no tengo confirmada la modalidad de pago de esa obra. "
                "Conviene revisar con el equipo encargado si es a trato, por jornada o de otra forma.")
    if _PAYMENT_QUESTION.search(question):
        return ("El monto y la forma de pago se acuerdan con quien contrata para cada obra. "
                "Pide que te confirmen si pagan por avance, por jornada o con otra modalidad antes de aceptar.")
    return None


def everyday_question_reply(message: str) -> str | None:
    """Short, generic job questions do not need a model or technical consent.

    Never assume open vacancies, employers or salary amounts.
    """
    if private_data(message):
        return None
    value = informal_question(message)
    if value in {"cuanto pagan", "cuanto se paga", "hay pega",
                 "tienen pega", "tienen cupos", "hay cupos", "hay obras"}:
        return quick_reply(message)
    if value == "tienen trabajo":
        return "La disponibilidad la confirma el equipo de cada obra. ¿Qué oficio buscas?"
    if value in {"necesito ayuda", "me ayudas", "quiero informacion",
                 "tengo una consulta"}:
        return "Claro, cuéntame qué trabajo o publicación quieres consultar."
    if re.fullmatch(r"(?:hola |wena |buenas )?(?:hay|habra|tienen|queda|quedan) "
                    r"(?:pega|trabajo|cupos?|vacantes?)(?: (?:para|de) .+)?(?: porfa)?", value):
        return "Los cupos los confirma el equipo de cada obra. ¿Qué trabajo o aviso te interesa?"
    if re.fullmatch(r"(?:info|informacion|me ayudas|ayuda)(?: porfa)?", value):
        return "Dale, te ayudo. ¿Qué necesitas saber del trabajo?"
    return None


def quick_reply(message: str, *, titles: list[str] | None = None,
                known: dict | None = None, trades: dict | None = None) -> str | None:
    info = analyze(message, trades)
    known = known or {}
    if info.intent == "human":
        return "Puedes solicitar atención de administración. No necesitas enviar documentos por aquí."
    if info.intent == "restricted":
        return "Solo oriento sobre Messenger y Red de Obras. Los permisos y adjudicaciones los gestiona el equipo autorizado."
    if private_data(message):
        # Voluntary contact for recruitment is not a reason to interrupt chat.
        if (phone_shared_by_sender(message) or email_shared_by_sender(message)) and not private_data(
                redact_email_for_intake(redact_mobile_for_intake(message))):
            return "Gracias por dejar tu contacto. ¿Qué necesitas coordinar?"
        return "¿Qué necesitas resolver de tu consulta?"
    text = plain(message)
    if text in {"hola vi un trabajo", "ola vi un trabajo", "vi un trabajo", "hola vi un aviso", "vi un aviso"}:
        return "¡Hola! ¿Qué trabajo viste?"
    if any(contains(text, phrase) for phrase in ("cuanto pagan", "cuanto se paga")):
        return "El pago depende de la obra y del acuerdo con quien contrata. Si viste un aviso, puedo orientarte sobre qué consultar al equipo."
    if not (titles and info.intent == "requirements") and any(
        contains(text, phrase) for phrase in ("hay pega", "tienen pega", "tienen cupos", "hay cupos", "hay obras")
    ):
        return "El equipo de cada obra confirma los cupos. Si viste un aviso en Red de Obras, podemos revisar por acá cómo postular."
    replies = {
        "greeting": "¡Hola! ¿En qué te puedo ayudar con Red de Obras?",
        "about": "Red de Obras conecta necesidades de las obras con servicios y disponibilidad de contratistas. El equipo autorizado revisa cada caso; no garantiza contratación.",
        "publish": "En Red de Obras, crea una necesidad e indica especialidad, resumen y fechas conocidas. La publicación debe revisarla el equipo autorizado. ¿Qué especialidad necesitas?",
        "availability": "En Red de Obras puedes informar tu especialidad, dotación y disponibilidad. ¿Qué especialidad ofreces?",
        "apply": "Si el aviso indica cómo postular, sigue ese paso. También puedes consultar por acá y el equipo revisará tu caso.",
        "contractor_request": "Puedes registrar una necesidad en Red de Obras para revisión. ¿Qué especialidad necesitas?",
    }
    if info.intent in replies:
        return replies[info.intent]
    if info.intent == "requirements":
        return ("Necesidades publicadas: " + "; ".join(titles[:3])[:320]
                + ". La disponibilidad debe confirmarla administración." if titles else
                "No tengo necesidades vigentes confirmadas para mostrarte en esta consulta. Administración puede revisar tu caso.")
    if info.intent == "documents":
        entity = known.get("entity_type") or info.entity_type
        question = ("¿Trabajas con una empresa o a tu propio nombre?" if entity == "unknown" else
                    "¿Trabajas solo o tienes trabajadores contratados?" if known.get("has_employees") is None else
                    "¿Sobre qué documento necesitas orientación?")
        return "Los documentos se revisan según la obra y tu situación, sin exigir papeles que no correspondan. " + question
    if info.intent in {"job_seeker", "company_offer", "capacity", "trade_offer"}:
        specialty = known.get("specialty") or info.specialty
        availability = known.get("availability") or info.availability
        workers = known.get("workers") if known.get("workers") is not None else info.workers
        if not specialty:
            question = "¿Qué trabajo haces?"
        elif info.intent == "job_seeker":
            question = "¿En qué comuna buscas trabajo?"
        elif info.intent == "trade_offer" and (known.get("entity_type") or info.entity_type) == "unknown":
            question = "¿Buscas empleo como trabajador o ofreces un servicio por tu cuenta?"
        elif not availability:
            question = "¿Desde cuándo tienes disponibilidad?"
        elif workers is None:
            question = "¿Trabajas solo o con cuántas personas?"
        else:
            question = "¿En qué comuna puedes trabajar?"
        return question
    return None


def _norm(text: str) -> str:
    return re.sub(r"[^\w]+", " ", key(text or "")).strip()


def _has_phrase(text: str, phrase: str) -> bool:
    needle = _norm(phrase)
    return bool(needle and re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", _norm(text)))


def _category(lead, guides, requirements, messages):
    if lead.specialty.strip() and getattr(lead, "specialty_source", "manual") != "message":
        return lead.specialty.strip()[:100], "declarada", "Registrada por administración"
    # Do not use private conversation history without AI consent. Guiding a
    # human is possible without classifying a person's literacy or knowledge.
    if not lead.ai_consent:
        return "Por confirmar", "sin_datos", "Preguntar oficio al interesado"
    if lead.specialty.strip():
        return lead.specialty.strip()[:100], "sugerida", "Oficio declarado en un mensaje; pendiente de confirmación administrativa"
    recent = " ".join(msg.body[:400] for msg in messages
                      if msg.direction == "inbound")[-1200:]
    approved = {}
    for guide in guides:
        for alias in [guide.trade, *(guide.aliases or [])]:
            if _has_phrase(recent, alias):
                approved[key(guide.trade)] = guide.trade
    if len(approved) == 1:
        return next(iter(approved.values()))[:100], "sugerida", "Coincidencia textual con una guía aprobada"
    if len(approved) > 1:
        return "Por confirmar", "ambigua", "Mencionó más de un oficio; confirmar con el interesado"
    published = {key(r.specialty):r.specialty for r in requirements}
    found = {k:v for k,v in published.items() if _has_phrase(recent,v)}
    if len(found) == 1:
        return next(iter(found.values()))[:100], "sugerida", "Coincidencia textual con una necesidad publicada"
    return "Por confirmar", "sin_datos", "Preguntar oficio al interesado"


def classify_lead(lead, guides, requirements, messages=(), *, today: date | None = None):
    """Categorize the work queue, not the person's suitability or education."""
    today = today or datetime.now(timezone.utc).date()
    category, source, evidence = _category(lead, guides, requirements, messages)
    linked = next((r for r in requirements if r.id == lead.requirement_id), None)
    due = lead.follow_up_on
    overdue = bool(due and due <= today and lead.status != "archived")
    if lead.status == "archived":
        stage, urgency, action = "Cerrado", "none", "Sin seguimiento activo"
    elif lead.needs_support:
        stage, urgency, action = "Apoyo humano", "high", "Llamar o orientar personalmente, un paso a la vez"
    elif overdue:
        stage, urgency, action = "Seguimiento vencido", "high", "Revisar compromiso de seguimiento"
    elif lead.unread:
        stage, urgency, action = "Responder", "high", "Leer mensaje y responder dentro de la ventana permitida"
    elif source in {"ambigua", "sin_datos"}:
        stage, urgency, action = "Por clasificar", "normal", "Confirmar qué oficio realiza"
    elif not linked:
        stage, urgency, action = "Por vincular", "normal", "Buscar necesidad compatible y verificar con administración"
    elif lead.status in {"pending_review", "shortlisted"}:
        stage, urgency, action = "Revisión", "normal", "Contrastar datos con residente antes de decidir"
    elif lead.workers is None:
        stage, urgency, action = "Datos pendientes", "normal", "Preguntar si trabaja solo o con ayudantes"
    elif not lead.availability:
        stage, urgency, action = "Datos pendientes", "normal", "Preguntar disponibilidad por comuna y fecha"
    else:
        stage, urgency, action = "En seguimiento", "normal", "Confirmar interés y próximos pasos con el residente"
    if lead.last_inbound_at and not lead.ai_paused:
        last = lead.last_inbound_at
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - last).total_seconds() > 24*3600:
            action += ". No enviar mensajes fuera de la ventana de Meta"
    return {
        "id": lead.id, "name": lead.display_name, "company": lead.company,
        "category": category, "category_source": source, "category_evidence": evidence,
        "status": lead.status, "stage": stage, "urgency": urgency,
        "next_action": action[:260], "requirement_id": lead.requirement_id,
        "requirement_title": linked.title if linked else None,
        "follow_up_on": due.isoformat() if due else None,
        "follow_up_note": (lead.follow_up_note or "")[:240],
        "needs_support": bool(lead.needs_support),
        "unread": bool(lead.unread), "human_review_required": True,
        "suggestion_only": True,
    }


def dashboard(rows):
    categorized = Counter(item["category"] for item in rows)
    stages = Counter(item["stage"] for item in rows)
    needs = Counter(item["requirement_title"] or "Sin necesidad asignada" for item in rows)
    return {
        "total": len(rows),
        "urgent": sum(row["urgency"] == "high" for row in rows),
        "needs_human": sum(row["needs_support"] for row in rows),
        "unlinked": sum(not row["requirement_id"] for row in rows),
        "overdue": sum(row["stage"] == "Seguimiento vencido" for row in rows),
        "by_category": dict(categorized.most_common(26)),
        "by_stage": dict(stages.most_common()),
        "by_requirement": dict(needs.most_common(50)),
        "rows": sorted(rows, key=lambda r: (
            {"high": 0, "normal": 1, "none": 2}.get(r["urgency"], 3),
            r["follow_up_on"] or "9999-12-31", r["name"].lower())),
        "disclaimer": "Prioridad de trabajo, no calificación del candidato; siempre requiere revisión humana.",
    }
