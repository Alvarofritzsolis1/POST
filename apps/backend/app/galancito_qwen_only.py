"""Final Messenger send gate: reject rather than substitute a scripted reply."""
from .galancito_model_config import QWEN_2B
from .galancito_flow import grounded_reply, numbered_menu
from .galancito_intake import acceptable_intake_draft
from .galancito_triage import private_data

def verified_qwen_reply(text, context, timings, facts):
    if (not isinstance(text, str) or not text.strip() or text != text.strip()
            or len(text) > 550 or text.count("?") > 1 or numbered_menu(text)
            or private_data(text) or private_data(context)):
        return False
    if (timings.get("response_model") != QWEN_2B
            or not timings.get("local_model_calls") or not timings.get("output_tokens")
            or timings.get("done_reason") != "stop"
            or timings.get("external_model_calls")):
        return False
    # Existing safety validator may return a generic scripted correction.
    # Equality prevents treating that correction as model-authored output.
    return (grounded_reply(text, context) == text
            and acceptable_intake_draft(text, facts))
