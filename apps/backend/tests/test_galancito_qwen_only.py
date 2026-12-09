from app.config import Settings
from app.facebook_ai import messenger_ai_source, messenger_external_fallback_selected, qwen_only_messenger
from app.galancito_qwen_only import verified_qwen_reply
from app.galancito_model_config import QWEN_2B

def test_strict_disables_external_even_if_configured():
    cfg = Settings(facebook_qwen_only=True, facebook_ai_enabled=True,
                   facebook_ai_provider="openai", facebook_ai_api_key="test")
    assert qwen_only_messenger(cfg)
    assert messenger_ai_source(None, "org", cfg) == "disabled"
    assert not messenger_external_fallback_selected(None, "org", cfg)
    cfg = cfg.model_copy(update={"facebook_ai_provider": "ollama", "galancito_local_ai_enabled": True})
    assert messenger_ai_source(None, "org", cfg) == "ollama"

def test_final_reply_requires_real_qwen_stop_and_tokens():
    timings = {"response_model": QWEN_2B, "local_model_calls": 1, "output_tokens": 12, "done_reason": "stop"}
    text = "Hola, gracias por escribir."
    assert verified_qwen_reply(text, "Hola", timings, {})
    for patch in ({"response_model": "other"}, {"output_tokens": 0}, {"done_reason": "length"}, {"external_model_calls": 1}):
        assert not verified_qwen_reply(text, "Hola", {**timings, **patch}, {})
    assert not verified_qwen_reply("Ya estás contratado.", "Hola", timings, {})
    assert not verified_qwen_reply("El pago es 300000 pesos.", "Hola", timings, {})

def test_hyper_activates_strict_messenger():
    assert qwen_only_messenger(Settings(galancito_hyper_power=True))
