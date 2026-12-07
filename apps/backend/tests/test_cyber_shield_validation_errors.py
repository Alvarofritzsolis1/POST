from app.validation_errors import public_validation_detail


def test_public_gate_error_preserves_static_business_message():
    error = {"loc": ("body",), "type": "gate_future_date",
             "msg": "untrusted", "input": "private-synthetic", "ctx": {"value": "private-synthetic"}}
    result = public_validation_detail([error])
    assert result == [{"loc": ["body"], "type": "gate_future_date",
                       "msg": "No se pueden registrar accesos futuros como evidencia"}]


def test_unknown_errors_never_echo_input_or_context():
    errors = [{"loc": ("body", "password"), "type": "value_error",
               "msg": "synthetic-private", "input": "synthetic-private",
               "ctx": {"error": ValueError("synthetic-private")}},
              {"loc": ("body", "synthetic-private"), "type": "extra_forbidden",
               "msg": "synthetic-private", "input": "synthetic-private"}]
    result = public_validation_detail(errors)
    assert all(item["msg"] == "Valor inválido" for item in result)
    assert "synthetic-private" not in str(result)
