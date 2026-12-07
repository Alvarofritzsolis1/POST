"""Vetted outbound AI endpoints. Secrets never leave the backend or appear in logs."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, HTTPRedirectHandler, build_opener

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .ai_models import AIConnection, AIOrchestration, AIUsage
from .ai_review import REVIEW_INSTRUCTIONS, review_prompt, accepted_review
from .galancito_flow import grounded_reply
from .galancito_local import record_model_attempt, record_model_tokens
from .galancito_triage import private_data
from .models import utcnow

# Adding a provider means registering a known HTTPS host, not accepting arbitrary URLs.
PROVIDERS = {
    "gemini": {"name": "Google Gemini", "mode": "gemini", "url": None, "docs": "https://aistudio.google.com/apikey"},
    "groq": {"name": "Groq", "mode": "chat", "url": "https://api.groq.com/openai/v1/chat/completions", "docs": "https://console.groq.com/keys"},
    # Coding Plan is licensed for supported development tools, not multi-user GALANT.
    "zai": {"name": "Z.ai · API estándar", "mode": "chat", "url": "https://api.z.ai/api/paas/v4/chat/completions", "docs": "https://z.ai/manage-apikey/apikey-list"},
    "nvidia": {"name": "NVIDIA Build", "mode": "chat", "url": "https://integrate.api.nvidia.com/v1/chat/completions", "docs": "https://build.nvidia.com/settings/api-keys"},
    "openai": {"name": "OpenAI", "mode": "chat", "url": "https://api.openai.com/v1/chat/completions", "docs": "https://platform.openai.com/api-keys"},
    "mistral": {"name": "Mistral", "mode": "chat", "url": "https://api.mistral.ai/v1/chat/completions", "docs": "https://console.mistral.ai/"},
    "openrouter": {"name": "OpenRouter", "mode": "chat", "url": "https://openrouter.ai/api/v1/chat/completions", "docs": "https://openrouter.ai/settings/keys"},
}
TASKS = {
    "red_obras": "Consultas de Red de Obras",
    "messenger": "Respuestas de Messenger",
    "ads": "Redacción de anuncios",
    "classification": "Clasificación y especialidades",
    "followup": "Seguimiento de interesados",
    "review": "Segunda opinión / calidad",
}
MODEL_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:/-]{1,159}$")


class _NoExternalRedirects(HTTPRedirectHandler):
    """Prevent credential-bearing requests from following redirects to other hosts."""

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


# Endpoint hosts are allowlisted and redirects are never followed.
# Keep a replaceable module-local callable for deterministic synthetic tests.
urlopen = build_opener(_NoExternalRedirects).open


class AIServiceError(Exception):
    """Safe provider error; transient timeouts must not revoke a verified key."""

    def __init__(self, message: str, *, requires_reverify: bool = False):
        super().__init__(message)
        self.requires_reverify = requires_reverify


def _cipher() -> Fernet:
    value = os.environ.get("AI_CREDENTIAL_ENCRYPTION_KEY", "").strip()
    if not value:
        raise AIServiceError("Configura AI_CREDENTIAL_ENCRYPTION_KEY en el servidor antes de guardar claves.")
    try:
        return Fernet(value.encode("ascii"))
    except (ValueError, TypeError, UnicodeError):
        raise AIServiceError("La clave de cifrado del servidor es inválida.") from None


def encryption_ready() -> bool:
    try:
        _cipher()
        return True
    except AIServiceError:
        return False


def encrypt_key(value: str) -> str:
    if not value or not value.strip() or len(value) > 4096 or any(c in value for c in "\r\n\x00"):
        raise AIServiceError("La clave API es inválida.")
    return _cipher().encrypt(value.strip().encode()).decode("ascii")


def decrypt_key(value: str) -> str:
    try:
        return _cipher().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError, ValueError):
        raise AIServiceError("No se puede descifrar la credencial; revisa la clave de cifrado del servidor.") from None


def invoke(connection: AIConnection, *, instructions: str, prompt: str,
           max_output_tokens: int = 300, timeout: float = 10) -> tuple[str, int, int]:
    """One request only; validated host and model, bounded payload, exact reported usage."""
    provider = PROVIDERS.get(connection.provider)
    if not provider or not MODEL_RE.fullmatch(connection.model):
        raise AIServiceError("Proveedor o modelo no admitido.")
    if not connection.encrypted_key:
        raise AIServiceError("Falta configurar la clave API.")
    token = decrypt_key(connection.encrypted_key)
    max_output_tokens = max(8, min(600, max_output_tokens))
    if provider["mode"] == "gemini":
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               + quote(connection.model, safe="") + ":generateContent")
        body = {
            "systemInstruction": {"parts": [{"text": instructions[:4000]}]},
            "contents": [{"role": "user", "parts": [{"text": prompt[:7000]}]}],
            "generationConfig": {"maxOutputTokens": max_output_tokens, "temperature": 0.2},
        }
        headers = {"x-goog-api-key": token}
    else:
        url = provider["url"]
        body = {
            "model": connection.model,
            "messages": [
                {"role": "system", "content": instructions[:4000]},
                {"role": "user", "content": prompt[:7000]},
            ],
            "max_tokens": max_output_tokens,
            "temperature": 0.2,
            "stream": False,
        }
        # GLM-4.7 supports non-thinking mode, suitable for short connectivity checks.
        # GLM-5.3 Flash uses forced thinking: do NOT send thinking=disabled.
        if connection.provider == "zai":
            if connection.model.startswith(("glm-4.7", "glm-4.6", "glm-5.2")):
                body["thinking"] = {"type": "disabled"}
            if connection.model.startswith("glm-5.3"):
                body["temperature"] = 1.0
        if (connection.provider == "nvidia"
                and connection.model == "nvidia/nemotron-3.5-lightning-30b-a3b"):
            # NVIDIA's documented fast path: avoid spending output on reasoning.
            body["temperature"] = 1.0
            body["chat_template_kwargs"] = {"enable_thinking": False}
        if connection.provider == "nvidia" and connection.model.startswith("deepseek-ai/"):
            # Use NVIDIA's documented defaults for DeepSeek V4 Flash.
            body["temperature"] = 1.0
            body["top_p"] = 0.95
            if connection.model == "deepseek-ai/deepseek-v4-flash":
                # Fast, visible replies for GALANT's short synchronous requests.
                body["reasoning_effort"] = "none"
        headers = {"Authorization": "Bearer " + token}
    headers["Content-Type"] = "application/json"
    request = Request(url, data=json.dumps(body).encode("utf-8"),
                      headers=headers, method="POST")
    record_model_attempt(external=True)
    try:
        with urlopen(request, timeout=timeout) as response:
            from .provider_payload import bounded_json_object
            result = bounded_json_object(response, 250000)
    except HTTPError as exc:
        # Never include the remote error body, headers or full exception message.
        help_text = {
            400: "El proveedor no acepta este modelo o sus parámetros.",
            401: "La API Key fue rechazada. Genera o copia una clave válida.",
            402: "La cuenta del proveedor requiere saldo o facturación.",
            403: "Esta cuenta no tiene permiso para utilizar el modelo.",
            404: "El modelo elegido no está disponible en esta cuenta.",
            410: "Este modelo fue retirado por el proveedor. Selecciona uno vigente o recupera la conexión.",
            422: "Revisa el modelo seleccionado y vuelve a probar.",
            429: "Se alcanzó el límite de uso del proveedor. Vuelve a probar luego.",
            500: "El proveedor tuvo un error temporal. Vuelve a probar luego.",
            502: "El proveedor tuvo un error temporal. Vuelve a probar luego.",
            503: "El proveedor está temporalmente no disponible. Vuelve a probar luego.",
            504: "El proveedor tardó demasiado en responder. Vuelve a probar luego.",
        }.get(exc.code, "El proveedor no pudo completar la prueba.")
        raise AIServiceError(
            help_text + " (HTTP " + str(exc.code) + ").",
            requires_reverify=exc.code in (400, 401, 402, 403, 404, 410, 422),
        ) from None
    except (URLError, TimeoutError, OSError, ValueError, UnicodeError):
        raise AIServiceError("No se pudo contactar al proveedor de IA.") from None
    if not isinstance(result, dict):
        raise AIServiceError("El proveedor respondió con un formato inválido.")
    try:
        if provider["mode"] == "gemini":
            text = "\n".join(str(part.get("text", "")) for candidate in result.get("candidates", [])
                             for part in candidate.get("content", {}).get("parts", []) if isinstance(part, dict))
            usage = result.get("usageMetadata") or {}
            raw_input = usage.get("promptTokenCount")
            raw_output = usage.get("candidatesTokenCount")
            input_tokens, output_tokens = int(raw_input or 0), int(raw_output or 0)
        else:
            choices = result.get("choices") or []
            text = str((choices[0].get("message") or {}).get("content") or "") if choices else ""
            usage = result.get("usage") or {}
            raw_input = usage.get("prompt_tokens")
            raw_output = usage.get("completion_tokens")
            input_tokens, output_tokens = int(raw_input or 0), int(raw_output or 0)
    except (TypeError, ValueError, AttributeError, IndexError, OverflowError):
        raise AIServiceError("El proveedor respondió con un formato inválido.") from None
    record_model_tokens(input_tokens if raw_input is not None else None,
                        output_tokens if raw_output is not None else None)
    if not text.strip():
        if provider["mode"] == "chat" and connection.provider in ("groq", "zai"):
            raise AIServiceError("El modelo respondió sin texto. Puede haber consumido los tokens de salida razonando; prueba otro modelo o aumenta el límite de tokens.")
        raise AIServiceError("El proveedor respondió sin texto utilizable.")
    return text.strip(), max(0, input_tokens), max(0, output_tokens)


def record_usage(db: Session, conn: AIConnection, task: str, *, status: str,
                 input_tokens: int = 0, output_tokens: int = 0, duration_ms: int = 0) -> AIUsage:
    cost = None
    if (conn.price_input_per_million is not None and
            conn.price_output_per_million is not None):
        cost = ((Decimal(input_tokens) * Decimal(conn.price_input_per_million)
                + Decimal(output_tokens) * Decimal(conn.price_output_per_million)) / Decimal(1000000))
    row = AIUsage(org_id=conn.org_id, connection_id=conn.id, task=task,
                  status=status, input_tokens=input_tokens, output_tokens=output_tokens,
                  total_tokens=input_tokens + output_tokens,
                  estimated_cost_usd=cost, duration_ms=duration_ms)
    db.add(row)
    db.flush()
    return row


def run_connection(db: Session, conn: AIConnection, *, task: str, instructions: str,
                   prompt: str, max_output_tokens: int = 300, timeout: float = 10) -> str:
    started = time.perf_counter()
    try:
        generated, inp, out = invoke(conn, instructions=instructions, prompt=prompt,
                                    max_output_tokens=max_output_tokens, timeout=timeout)
    except AIServiceError as exc:
        record_usage(db, conn, task, status="error",
                     duration_ms=round((time.perf_counter() - started) * 1000))
        # A network timeout, 429 or transient 5xx does not mean the API key
        # stopped working. Preserve the last verified connection for the next
        # request, while recording the failure in usage and allowing fallback.
        if exc.requires_reverify or conn.last_status != "verified":
            conn.last_status = "error"
            conn.last_checked_at = utcnow()
        raise
    record_usage(db, conn, task, status="success", input_tokens=inp, output_tokens=out,
                 duration_ms=round((time.perf_counter() - started) * 1000))
    conn.last_status = "verified"
    conn.last_checked_at = utcnow()
    return generated


def monthly_tokens(db: Session, org_id: str) -> int:
    now = datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return int(db.scalar(select(func.coalesce(func.sum(AIUsage.total_tokens), 0)).where(
        AIUsage.org_id == org_id, AIUsage.created_at >= start)) or 0)



def estimated_tokens(instructions: str, prompt: str, output_limit: int) -> int:
    """Conservative preflight, NOT an exact tokenizer or provider spending guarantee."""
    return max(1, (len(instructions) + len(prompt) + 2) // 3) + max(8, output_limit)


def within_budget(db: Session, policy: AIOrchestration, org_id: str,
                  instructions: str, prompt: str, max_output_tokens: int) -> bool:
    if not policy.monthly_token_limit:
        return True
    estimated = estimated_tokens(instructions, prompt, max_output_tokens)
    return monthly_tokens(db, org_id) + estimated <= policy.monthly_token_limit


def orchestration_available(db: Session, org_id: str, task: str) -> bool:
    policy = db.get(AIOrchestration, org_id)
    if not policy or not policy.enabled or task not in ("red_obras", "messenger"):
        return False
    conn = db.get(AIConnection, (policy.task_routes or {}).get(task, ""))
    candidates = [conn] if (conn and conn.org_id == org_id and conn.enabled
                            and conn.encrypted_key and conn.last_status == "verified") else []
    if policy.fallback_enabled:
        candidates += [item for item in db.scalars(select(AIConnection).where(
            AIConnection.org_id == org_id, AIConnection.enabled.is_(True),
            AIConnection.last_status == "verified",
            AIConnection.id != (policy.task_routes or {}).get("review", ""),
        )) if item.encrypted_key]
    if not candidates:
        return False
    if policy.monthly_token_limit and monthly_tokens(db, org_id) >= policy.monthly_token_limit:
        return False
    if policy.review_enabled:
        reviewer = db.get(AIConnection, (policy.task_routes or {}).get("review", ""))
        if not (reviewer and reviewer.org_id == org_id and reviewer.enabled
                and reviewer.encrypted_key and reviewer.last_status == "verified"):
            return False
        if not any(candidate.id != reviewer.id and
                   (candidate.provider, candidate.model) != (reviewer.provider, reviewer.model)
                   for candidate in candidates):
            return False
    return True


def orchestration_selected(db: Session, org_id: str, task: str) -> bool:
    policy = db.get(AIOrchestration, org_id)
    return bool(policy and policy.enabled and (policy.task_routes or {}).get(task))



def _fast_fallback_order(db: Session, org_id: str, task: str,
                         connections: list[AIConnection]) -> list[AIConnection]:
    """Rank only administrator-authorized backups using recent real latency.

    Never change the configured primary model. Sparse history stays neutral;
    errors make unreliable backup models less attractive. No prompts or
    credentials are stored or inspected here.
    """
    if len(connections) < 2:
        return connections
    samples = list(db.scalars(select(AIUsage).where(
        AIUsage.org_id == org_id, AIUsage.task == task,
        AIUsage.created_at >= datetime.now(timezone.utc) - timedelta(days=14),
    ).order_by(AIUsage.created_at.desc()).limit(120)))
    observed: dict[str, list[AIUsage]] = {}
    for sample in samples:
        observed.setdefault(sample.connection_id, []).append(sample)

    def score(conn: AIConnection) -> tuple[float, str]:
        rows = observed.get(conn.id, [])[:20]
        successes = [row.duration_ms for row in rows
                     if row.status == "success" and row.duration_ms > 0]
        if not successes:
            return (6500.0 if len(rows) < 3 else 10000.0, conn.name)
        if len(rows) < 3:
            return (6500.0, conn.name)
        successes.sort()
        median = float(successes[len(successes) // 2])
        error_rate = (len(rows) - len(successes)) / len(rows)
        return (median + 4500.0 * error_rate, conn.name)

    return sorted(connections, key=score)


def orchestrated_text(db: Session, org_id: str, *, task: str, instructions: str,
                      prompt: str, max_output_tokens: int = 300) -> str | None:
    """Opt-in multi-provider routing; optional independent review, not weight training.

    The transaction-level organizational inference lock is acquired by
    galancito_runtime.infer BEFORE this method to serialize budget checks.
    """
    policy = db.get(AIOrchestration, org_id)
    if not policy or not policy.enabled or task not in ("red_obras", "messenger"):
        return None
    if not within_budget(db, policy, org_id, instructions, prompt, max_output_tokens):
        return None
    started = time.perf_counter()
    # A slow first provider must not hold Messenger for 18 seconds.
    # Bound the whole multi-provider path, including optional review.
    deadline_seconds = 10.5 if task == "messenger" else 7.5
    routes = policy.task_routes or {}
    connections = list(db.scalars(select(AIConnection).where(
        AIConnection.org_id == org_id, AIConnection.enabled.is_(True))))
    primary_id = routes.get(task)
    review_id = routes.get("review") if policy.review_enabled else None
    reviewer = next((c for c in connections if c.id == review_id and
                     c.encrypted_key and c.last_status == "verified"), None) if review_id else None
    ordered = [c for c in connections if c.id == primary_id and
               c.encrypted_key and c.last_status == "verified"]
    if policy.review_enabled and (not reviewer or reviewer.id == primary_id or
                                  (ordered and (reviewer.provider, reviewer.model) ==
                                   (ordered[0].provider, ordered[0].model))):
        return None
    if policy.fallback_enabled:
        alternatives = [c for c in connections if c.id not in {primary_id, review_id}
                        and c.encrypted_key and c.last_status == "verified"
                        and (not ordered or (c.provider, c.model) !=
                             (ordered[0].provider, ordered[0].model))]
        ordered += _fast_fallback_order(db, org_id, task, alternatives)[:2]
    for attempt, conn in enumerate(ordered):
        if reviewer and (conn.provider, conn.model) == (reviewer.provider, reviewer.model):
            continue
        # Messenger runs in a worker, so it can try another approved provider.
        # Synchronous Red de Obras requests retain their shorter deadline.
        remaining = deadline_seconds - (time.perf_counter() - started)
        reserve = 2.5 if policy.review_enabled else 0.3
        if remaining < reserve + 0.75:
            break
        # The administrator-selected primary gets more time; approved backups
        # get a short chance instead of a second long request.
        timeout = min(remaining - reserve, 5.0 if attempt == 0 else 3.0)
        if timeout < 0.75:
            break
        if not within_budget(db, policy, org_id, instructions, prompt, max_output_tokens):
            break
        try:
            answer = run_connection(db, conn, task=task, instructions=instructions,
                                    prompt=prompt, max_output_tokens=max_output_tokens,
                                    timeout=timeout)
        except AIServiceError:
            continue
        # Even a generated response might accidentally include a private datum.
        # Do not forward it to another external model (or return it to the user).
        if private_data(answer) or (task == "messenger" and
                                    grounded_reply(answer, prompt) is None):
            if policy.fallback_enabled:
                continue
            return None
        if not policy.review_enabled:
            return answer
        context = review_prompt(prompt, answer)
        review_output = 64
        if not within_budget(db, policy, org_id, REVIEW_INSTRUCTIONS, context, review_output):
            return None
        remaining = deadline_seconds - (time.perf_counter() - started)
        if remaining < 0.8:
            return None
        try:
            verdict = run_connection(db, reviewer, task="review",
                                     instructions=REVIEW_INSTRUCTIONS,
                                     prompt=context, max_output_tokens=review_output,
                                     timeout=min(remaining, 2.7))
        except AIServiceError:
            if policy.fallback_enabled:
                continue
            return None
        if accepted_review(verdict):
            return answer
        # A rejected answer may be retried with another administrator-approved
        # provider. Only the original user question and approved context are sent.
        if not policy.fallback_enabled:
            return None
    return None
