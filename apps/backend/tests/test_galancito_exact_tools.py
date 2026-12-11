from app.galancito_exact_tools import proportional_days

def test_explicit_workload_arithmetic():
    result = proportional_days("Una obra necesita 12 trabajadores durante 15 días. Si trabajan 9 personas al mismo rendimiento, ¿cuántos días necesitan? Explica brevemente y entrega el resultado.")
    assert "Resultado: 20 días" in result

def test_non_integer_exact_fraction():
    result = proportional_days("Un trabajo necesita 5 trabajadores durante 3 días. Si trabajan 2 trabajadores al mismo rendimiento, ¿cuántos días necesitan?")
    assert "Resultado: 15/2 días" in result

def test_declines_unknown_assumptions_and_real_records():
    assert proportional_days("En GALANT, ¿cuántos trabajadores hay?") is None
    assert proportional_days("Una obra necesita 12 trabajadores durante 15 días. Si trabajan 0 personas al mismo rendimiento, ¿cuántos días necesitan?") is None
    assert proportional_days("Una obra necesita 12 trabajadores durante 15 días. Si trabajan 9 personas, ¿cuántos días necesitan?") is None
