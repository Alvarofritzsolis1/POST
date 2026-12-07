"""Public validation messages must be static and explicitly allowlisted."""
SAFE_MESSAGES = {
    "gate_future_date": "No se pueden registrar accesos futuros como evidencia",
    "gate_period_mismatch": "La fecha de movimiento debe pertenecer al período indicado",
}


def public_validation_detail(errors):
    result = []
    for error in errors:
        kind = error["type"]
        location = list(error["loc"])
        # Extra keys may be attacker-controlled; never reflect their names.
        if kind == "extra_forbidden" and location:
            location[-1] = "[campo adicional]"
        result.append({"loc": location, "msg": SAFE_MESSAGES.get(kind, "Valor inválido"),
                       "type": kind})
    return result
