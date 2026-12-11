"""Allowlisted Qwen models on the PRIVATE Ollama Docker network.

Production callers: Messenger replies and Red de Obras. The training worker uses a separate server.
Never accepts an arbitrary model, host, URL, or general GALANT business action.
No paid API, no Internet endpoint, no stored prompts and no tool execution.
"""
from __future__ import annotations

import json
import re
import os
import time
from pathlib import Path
from contextvars import ContextVar
from threading import BoundedSemaphore
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from .config import settings
from .galancito_model_config import QWEN_2B
from .galancito_reasoning_policy import structured_budget

MODEL = QWEN_2B
INTERNAL_URL = "http://galancito-ollama:11434/api/chat"
TRAINING_OLLAMA = "http://galancito-training-ollama:11434"
# Explicit runtime guard: MAX POWER must never send model experiments to
# the production Ollama instance while this isolation mode is enabled.
MAX_POWER_ISOLATED = os.environ.get("GALANT_MAX_POWER_ISOLATED", "").lower() == "true"
MAX_CONTEXT_CHARS = 3000
MAX_INSTRUCTIONS_CHARS = 3300


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise URLError("Ollama no debe redirigir consultas")


# Ollama is reachable only through the private network. Ignore ambient egress proxies.
_opener = build_opener(ProxyHandler({}), NoRedirect)
_slot = BoundedSemaphore(1)
last_timings: ContextVar[dict] = ContextVar("galancito_timings", default={})

def record_model_attempt(*, external: bool) -> None:
    stats = last_timings.get()
    key = "external_model_calls" if external else "local_model_calls"
    last_timings.set({**stats, key: stats.get(key, 0) + 1})


def record_model_tokens(input_tokens, output_tokens) -> None:
    stats = dict(last_timings.get())
    for key, count in (("input_tokens", input_tokens), ("output_tokens", output_tokens)):
        if type(count) is int and count >= 0:
            stats[key] = stats.get(key, 0) + count
    last_timings.set(stats)



def available_memory_mb() -> int | None:
    """Host pressure signal. Ollama has a separate hard container limit."""
    try:
        values = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        available = int(values["MemAvailable"].split()[0]) // 1024
        # The caller's cgroup is *not* the Ollama cgroup. Only use it as an
        # additional pressure signal, never as the model's RAM measurement.
        return available
    except (OSError, ValueError, KeyError):
        return None


def model_status() -> dict:
    try:
        with _opener.open(Request(INTERNAL_URL.replace("/api/chat", "/api/ps")), timeout=1) as response:
            result = json.loads(response.read(16384))
        models = result.get("models", [])
        active = next((m for m in models if m.get("name") == settings().galancito_local_model), None)
        return {"state": "available", "loaded": bool(active),
                "model_ram_bytes": active.get("size") if active else 0}
    except (OSError, ValueError, AttributeError, TypeError):
        return {"state": "unavailable", "model_ram_bytes": None}


def installed_model_status(model: str) -> bool | None:
    """Read-only exact Ollama /api/show verification, never downloads a model.

    False means the requested model was not found. None means no reliable
    answer (server unreachable, timeout, malformed response); callers must
    never report installation as confirmed on that basis.
    """
    request = Request(
        INTERNAL_URL.replace("/api/chat", "/api/show"),
        data=json.dumps({"model": model}).encode("utf-8"),
        method="POST", headers={"Content-Type": "application/json"},
    )
    try:
        with _opener.open(request, timeout=3) as response:
            info = json.loads(response.read(50000))
        return bool(isinstance(info, dict) and
                    (info.get("model_info") or info.get("details") or info.get("modelfile")))
    except HTTPError as exc:
        return False if exc.code == 404 else None
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        return None

def interactive_timeout_seconds(cfg) -> float:
    """Prevent obsolete 8-second VPS config from cutting off Ollama inference.

    The local model may need time to load after keep_alive expires. The browser
    obtains this effective deadline from the API instead of guessing.
    """
    return max(24.0, min(float(cfg.galancito_timeout_seconds), 60.0))


def general_timeout_seconds(cfg) -> float:
    """Bounded internal-chat deadline, separate from Messenger."""
    if getattr(cfg, "galancito_hyper_power", False):
        return max(interactive_timeout_seconds(cfg), float(cfg.galancito_reasoning_timeout_seconds))
    return interactive_timeout_seconds(cfg)


def generate_local_text(instructions: str, data: str,
                        max_chars: int = 550, *, thinking: bool = False,
                        seed: int | None = None, response_format: dict | None = None,
                        extended: bool = False, structured_extended: bool = False,
                        structured_retry: bool = False) -> str:
    """Synchronous bounded chat with a single small model, no external APIs."""
    last_timings.set({})
    cfg = settings()
    extended = bool(extended and getattr(cfg, "galancito_hyper_power", False) and response_format is None)
    structured_extended = bool(structured_extended and response_format is not None and
                               (getattr(cfg, "facebook_qwen_only", False) or getattr(cfg, "galancito_hyper_power", False)))
    if not 1 <= max_chars <= (3200 if extended else 2400 if structured_extended else 1200):
        raise ValueError("Longitud de respuesta de Galancito inválida")
    memory = available_memory_mb()
    pressured = memory is not None and memory < cfg.galancito_memory_reserve_mb
    if pressured:
        # An empty chat with keep_alive=0 unloads an existing model, without
        # asking Ollama to generate or preload it under memory pressure.
        try:
            unload = Request(INTERNAL_URL, data=json.dumps({"model": cfg.galancito_local_model, "keep_alive": 0}).encode(),
                             headers={"Content-Type": "application/json"}, method="POST")
            with _opener.open(unload, timeout=1):
                pass
        except (OSError, ValueError):
            pass
        raise RuntimeError("Galancito priorizó la memoria de GALANT")
    if not _slot.acquire(blocking=False):
        last_timings.set({"queue_ms": 0, "busy": True})
        raise RuntimeError("Galancito está ocupado")
    try:
        return _generate(instructions, data, max_chars, cfg, thinking=thinking, seed=seed,
                         response_format=response_format, extended=extended,
                         structured_extended=structured_extended, structured_retry=structured_retry)
    finally:
        _slot.release()


def training_timeout_seconds(tokens: int, *, thinking: bool = False) -> int:
    """Bound a laboratory request using its actual generation budget.

    Cold model loading and prefill can take extra time on CPU.
    Interactive Messenger retains its separate, shorter deadline.
    """
    output = max(1, min(512, int(tokens)))
    return min(360, max(180, int(75 + output * (0.60 if thinking else 0.48))))


def _generate(instructions, data, max_chars, cfg, *, url=None, seed=None, allow_training=False,
              thinking=False, response_format=None, extended=False, structured_extended=False,
              structured_retry=False):
    structured_extended = bool(structured_extended and not allow_training and response_format is not None and
                               (getattr(cfg, "facebook_qwen_only", False) or getattr(cfg, "galancito_hyper_power", False)))
    extended = bool(extended and not allow_training and response_format is None and getattr(cfg, "galancito_hyper_power", False))
    payload = {
        "model": getattr(cfg, "galancito_local_model", MODEL) if allow_training else cfg.galancito_local_model,
        "messages": [
            {"role": "system", "content": instructions[:4000 if allow_training else MAX_INSTRUCTIONS_CHARS]},
            {"role": "user", "content": data[:MAX_CONTEXT_CHARS]},
        ],
        "stream": False,
        "think": bool(thinking),  # Ollama entrega razonamiento separado; jamás mostrarlo
        "keep_alive": "2m" if allow_training and MAX_POWER_ISOLATED else cfg.galancito_keep_alive,
        "options": {
            "num_ctx": cfg.galancito_num_ctx,
            # Interactive thinking retains its production safety allowance.
            # The *isolated training worker* owns an explicit output budget;
            # don't silently force 512 generated tokens for a two-line answer.
            "num_predict": (cfg.galancito_num_predict if allow_training else
                            min(640, max(cfg.galancito_num_predict, 512)))
            if thinking else cfg.galancito_num_predict,
            "num_thread": min(cfg.galancito_num_thread, os.cpu_count() or 1),
            "temperature": 0.2,
        },
    }
    if extended:
        payload["options"]["num_predict"] = cfg.galancito_reasoning_tokens if thinking else cfg.galancito_general_tokens
    budget = structured_budget(extended=structured_extended, retry=structured_retry)
    if response_format is not None:
        payload["format"] = response_format
        payload["options"].update(temperature=0, num_predict=budget.tokens)
    if seed is not None:
        payload["options"]["seed"] = seed
    request = Request(
        url or INTERNAL_URL, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST", headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    record_model_attempt(external=False)
    if allow_training:
        timeout = training_timeout_seconds(cfg.galancito_num_predict, thinking=thinking)
    elif structured_extended:
        timeout = budget.timeout
    elif extended and thinking:
        timeout = general_timeout_seconds(cfg)
    elif response_format is not None:
        timeout = max(45, interactive_timeout_seconds(cfg))
    else:
        timeout = interactive_timeout_seconds(cfg)
    try:
        with _opener.open(request, timeout=timeout) as response:
            from .provider_payload import bounded_json_object
            result = bounded_json_object(response, 100000)
    except HTTPError as exc:
        if allow_training:
            raise RuntimeError(f"Ollama de práctica respondió HTTP {exc.code}") from None
        raise RuntimeError("Galancito local no disponible") from None
    except (TimeoutError, URLError, OSError) as exc:
        if isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError):
            last_timings.set({**last_timings.get(), "model_error_type": "timeout"})
            if allow_training:
                raise RuntimeError("Tiempo de espera agotado en Ollama de práctica") from None
        raise RuntimeError("Galancito local no disponible") from None
    except ValueError:
        raise RuntimeError("Galancito local no disponible") from None
    if not isinstance(result, dict):
        raise RuntimeError("Galancito local devolvió datos inválidos")
    def ms(name):
        value = result.get(name, 0)
        return max(0, value / 1_000_000) if isinstance(value, (float, int)) else 0
    # Ollama's durations are nanoseconds; transport is a residual, not a claim
    # of independently measured server queue time.
    elapsed = (time.perf_counter() - started) * 1000
    reported_model = result.get("model")
    last_timings.set({**last_timings.get(), "load_ms": ms("load_duration"), "prompt_ms": ms("prompt_eval_duration"),
                      "generation_ms": ms("eval_duration"), "ollama_total_ms": ms("total_duration"),
                      "transport_ms": max(0, elapsed - ms("total_duration")), "queue_ms": 0,
                      "eval_count": result.get("eval_count", 0),
                      "prompt_eval_count": result.get("prompt_eval_count", 0),
                      "reasoning_enabled": bool(thinking),
                      "generation_budget": payload["options"]["num_predict"],
                      "structured_retry": bool(structured_extended and structured_retry),
                      "structured_phase": None,
                      "inference_timeout_seconds": timeout,
                      "done_reason": result.get("done_reason") if result.get("done_reason") in ("stop", "length") else None,
                      "response_model": reported_model if isinstance(reported_model, str) else None})
    record_model_tokens(result.get("prompt_eval_count"), result.get("eval_count"))
    if (isinstance(reported_model, str)
            and reported_model.casefold() != payload["model"].casefold()):
        raise RuntimeError("Ollama devolvió un modelo distinto al solicitado")
    msg = result.get("message")
    content = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(content, str):
        last_timings.set({**last_timings.get(), "model_error_type": "empty_output"})
        raise RuntimeError("Galancito local no devolvió una respuesta")
    # La salida de modelos de razonamiento no se entrega al usuario.
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL | re.IGNORECASE)
    if "<think>" in content.lower() or "</think>" in content.lower():
        raise RuntimeError("Galancito local devolvió razonamiento no público")
    clean = content.strip()
    if not clean:
        last_timings.set({**last_timings.get(), "model_error_type": "empty_output"})
        raise RuntimeError("Galancito local no devolvió contenido útil")
    if response_format is not None and (len(clean) > max_chars or result.get("done_reason") == "length"):
        raise RuntimeError("Galancito local devolvió JSON incompleto")
    if extended and (result.get("done_reason") == "length" or len(clean) > max_chars):
        raise RuntimeError("Galancito local agotó el presupuesto de respuesta")
    return clean[:max_chars]


def generate_training_text(instructions: str, data: str, seed: int, cfg, *, thinking=False) -> str:
    """Send practice to the dedicated Ollama instance."""
    last_timings.set({})
    target = getattr(cfg, "galancito_local_model", MODEL)
    if target != QWEN_2B:
        raise ValueError("La práctica requiere Qwen3.5 2B")
    return _generate(instructions, data, 650, cfg, seed=seed, allow_training=True,
                     url=TRAINING_OLLAMA + "/api/chat", thinking=thinking)
