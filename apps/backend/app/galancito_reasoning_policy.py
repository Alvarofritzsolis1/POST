"""Bounded structured inference budgets; never selected by user text."""
from dataclasses import dataclass

@dataclass(frozen=True)
class StructuredBudget:
    tokens: int
    timeout: float

def structured_budget(*, extended: bool, retry: bool = False) -> StructuredBudget:
    if not extended:
        return StructuredBudget(300, 0)
    return StructuredBudget(1024, 95) if retry else StructuredBudget(512, 75)

def can_repair(previous_retry, *, repair_states, validation_rejected, timings, model):
    if previous_retry in repair_states:
        return False
    if validation_rejected:
        return True
    return (timings.get("response_model") == model
            and bool(timings.get("local_model_calls"))
            and timings.get("done_reason") == "length")
