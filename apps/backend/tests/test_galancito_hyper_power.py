"""Offline contract; actual CPU, RAM and model quality require VPS acceptance."""
import json
import pytest
from app.config import Settings
from app import galancito_local as local

@pytest.mark.parametrize("thinking,budget", [(False, 256), (True, 1024)])
def test_extended_budget_only_for_internal_opt_in(monkeypatch, thinking, budget):
    cfg = Settings(galancito_hyper_power=True, galancito_num_thread=4,
                   galancito_num_ctx=4096, galancito_keep_alive="15m")
    calls = []
    class Reply:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, n):
            return json.dumps({"model": cfg.galancito_local_model,
                "done_reason": "stop", "message": {"thinking": "private", "content": "Respuesta."}}).encode()
    def open_mock(req, timeout):
        calls.append((json.loads(req.data), timeout))
        return Reply()
    monkeypatch.setattr(local, "settings", lambda: cfg)
    monkeypatch.setattr(local, "available_memory_mb", lambda: 8192)
    monkeypatch.setattr(local._opener, "open", open_mock)
    assert local.generate_local_text("Sistema", "Consulta", thinking=thinking, extended=True) == "Respuesta."
    assert calls[-1][0]["options"]["num_predict"] == budget
    assert calls[-1][1] == (150 if thinking else 24)
    assert local.generate_local_text("Sistema", "Consulta") == "Respuesta."
    assert calls[-1][0]["options"]["num_predict"] == 140

def test_extended_rejects_truncated_answer(monkeypatch):
    cfg = Settings(galancito_hyper_power=True)
    class Reply:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, n):
            return b'{"done_reason":"length","message":{"content":"Incompleta"}}'
    monkeypatch.setattr(local, "settings", lambda: cfg)
    monkeypatch.setattr(local, "available_memory_mb", lambda: 8192)
    monkeypatch.setattr(local._opener, "open", lambda *a, **kw: Reply())
    with pytest.raises(RuntimeError, match="presupuesto"):
        local.generate_local_text("Sistema", "Consulta", thinking=True, extended=True)
    assert local.last_timings.get()["done_reason"] == "length"

def test_default_stays_legacy():
    cfg = Settings(galancito_hyper_power=False)
    assert local.general_timeout_seconds(cfg) == local.interactive_timeout_seconds(cfg)


def test_structured_repair_uses_bounded_expanded_budget_only_in_exclusive_mode(monkeypatch):
    cfg = Settings(facebook_qwen_only=True)
    requests = []
    class Reply:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, n):
            return b'{"done_reason":"stop","message":{"content":"{}"}}'
    def open_mock(req, timeout):
        requests.append((json.loads(req.data), timeout))
        return Reply()
    monkeypatch.setattr(local, "settings", lambda: cfg)
    monkeypatch.setattr(local, "available_memory_mb", lambda: 8192)
    monkeypatch.setattr(local._opener, "open", open_mock)
    for retry, tokens, seconds in [(False, 512, 75), (True, 1024, 95)]:
        assert local.generate_local_text("Sistema", "Consulta", response_format={"type": "object"},
                                        structured_extended=True, structured_retry=retry) == "{}"
        assert requests[-1][0]["options"]["num_predict"] == tokens
        assert requests[-1][1] == seconds
        assert not requests[-1][0]["think"]
    cfg = Settings()
    local.generate_local_text("Sistema", "Consulta", response_format={"type": "object"},
                              structured_extended=True, structured_retry=True)
    assert requests[-1][0]["options"]["num_predict"] == 300

def test_repair_policy_only_once_for_actual_truncation():
    from app.galancito_reasoning_policy import can_repair
    stats = {"response_model": local.MODEL, "done_reason": "length", "local_model_calls": 1}
    def allowed(previous=None, timings=stats, rejected=False):
        return can_repair(previous, repair_states=("repair", "busy_after_repair"),
                          validation_rejected=rejected, timings=timings, model=local.MODEL)
    assert allowed()
    assert allowed(rejected=True, timings={})
    assert not allowed("repair")
    assert not allowed("busy_after_repair")
    assert not allowed(timings={**stats, "response_model": "other"})
    assert not allowed(timings={**stats, "done_reason": "stop"})
