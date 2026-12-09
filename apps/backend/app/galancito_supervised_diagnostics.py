"""Bounded technical diagnostics, not labels or automatic training."""
from collections import Counter
from sqlalchemy import select
from .galancito_knowledge_models import AssistantRun

def summarize_strict_runs(runs):
    reasons = Counter()
    delivered = failed = deferred = observed = 0
    for run in runs:
        trace = run.timings or {}
        if trace.get("semantic_owner") != "qwen":
            continue
        observed += 1
        if trace.get("deferred"):
            deferred += 1
        elif trace.get("qwen_only_verified") is True and trace.get("delivery_error") is False:
            delivered += 1
        elif trace.get("human_review") or trace.get("delivery_error"):
            failed += 1
        for code in set(trace.get("validation_codes") or []):
            if isinstance(code, str) and len(code) <= 80 and code.replace("_", "").isalnum():
                reasons[code] += 1
    return {"observed_runs": observed, "verified_deliveries": delivered,
            "deferred_runs": deferred, "failed_or_review_runs": failed,
            "validation_rejections": dict(reasons.most_common(20)),
            "quality_grade": None,
            "note": "Son ejecuciones técnicas, no conversaciones únicas ni evaluaciones humanas. No habilitan entrenamiento ni promoción."}

def strict_diagnostics(db, org_id, since):
    runs = list(db.scalars(select(AssistantRun).where(
        AssistantRun.org_id == org_id, AssistantRun.channel == "messenger",
        AssistantRun.created_at >= since
    ).order_by(AssistantRun.created_at.desc()).limit(1000)))
    return {**summarize_strict_runs(runs), "sampled_runs": len(runs),
            "sample_cap": 1000, "may_be_truncated": len(runs) == 1000}
