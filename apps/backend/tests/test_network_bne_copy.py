import pytest
from app import network_bne_copy as copy

@pytest.mark.parametrize("value", ["Contacto al 912345678", "Enviar a correo@empresa.cl", "Trabajo en Obra Secreta", "Ir a calle Central"])
def test_private_text_never_calls_model(monkeypatch,value):
    monkeypatch.setattr(copy,"infer",lambda *a,**k: pytest.fail("private content reached model"))
    with pytest.raises(ValueError):
        copy.suggest_copy(None,description=value,site_name="Obra Secreta")

def test_local_writer_suggestion(monkeypatch):
    def run(db,fn,**kwargs):
        assert kwargs=={"yield_to_messenger":True}
        return fn()
    monkeypatch.setattr(copy,"infer",run)
    monkeypatch.setattr(copy,"generate_local_text",lambda *a,**k:"Carpintería en interiores.")
    result=copy.suggest_copy(None,description="CARPINTERIA EN INTERIORES")
    assert result["source"]=="ia"
    assert result["suggestion"]=="Carpintería en interiores."

@pytest.mark.parametrize("candidate",["Carpintería en interiores con bono.", "Carpintería en interiores y techos.", "Carpintería en interiores 3.", "Carpintería en interiores, sin experiencia."])
def test_reject_invented_facts(monkeypatch,candidate):
    monkeypatch.setattr(copy,"infer",lambda *a,**k:candidate)
    original="CARPINTERIA EN INTERIORES"
    result=copy.suggest_copy(None,description=original)
    assert result["source"]=="original" and result["suggestion"]==original

def test_busy_fallback(monkeypatch):
    def busy(*a,**k):
        raise RuntimeError("busy")
    monkeypatch.setattr(copy,"infer",busy)
    result=copy.suggest_copy(None,description="Carpintería en interiores.")
    assert result["source"]=="original" and "ocupada" in result["message"]

def test_do_not_change_negation():
    assert not copy.grounded_copy("Carpintería interior.", "Carpintería interior sin pintura.")
