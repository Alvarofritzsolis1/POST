"""Final Messenger send gate: reject rather than substitute a scripted reply."""
from .galancito_model_config import QWEN_2B
from .galancito_flow import grounded_reply, numbered_menu
from .galancito_intake import acceptable_intake_draft
from .galancito_triage import private_data

def qwen_reply_rejections(text, context, timings, facts):
    """Content-free reason codes; no prompt, private values or generated text logged."""
    if not isinstance(text, str) or not text.strip():
        return ["empty_reply"]
    reasons = []
    if text != text.strip() or len(text) > 550:
        reasons.append("reply_format")
    if text.count("?") > 1 or numbered_menu(text):
        reasons.append("reply_multiple_questions")
    if private_data(text) or private_data(context):
        reasons.append("private_data")
    if timings.get("response_model") != QWEN_2B:
        reasons.append("wrong_model")
    if not timings.get("local_model_calls") or not timings.get("output_tokens"):
        reasons.append("missing_model_evidence")
    if timings.get("done_reason") != "stop":
        reasons.append("incomplete_model_output")
    if timings.get("external_model_calls"):
        reasons.append("external_model_used")
    if grounded_reply(text, context) != text:
        reasons.append("final_grounding")
    if not acceptable_intake_draft(text, facts):
        reasons.append("final_intake")
    return reasons

def verified_qwen_reply(text, context, timings, facts):
    return not qwen_reply_rejections(text, context, timings, facts)
