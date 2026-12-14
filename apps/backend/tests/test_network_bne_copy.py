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


def test_offer_two_fields_one_model_call(monkeypatch):
    calls=[]
    def local(*a,**k):
        calls.append(k)
        return '{"title":"Carpintería interior","description":"Carpintería en interiores."}'
    monkeypatch.setattr(copy,"infer",lambda db,fn,**kw:fn())
    monkeypatch.setattr(copy,"generate_local_text",local)
    out=copy.suggest_offer(None,title="CARPINTERIA INTERIOR",description="CARPINTERIA EN INTERIORES")
    assert len(calls)==1 and calls[0]["response_format"]==copy.OFFER_SCHEMA
    assert out["title_source"]=="ia" and out["source"]=="ia"

def test_offer_rejects_title_invention_and_invalid_json(monkeypatch):
    monkeypatch.setattr(copy,"infer",lambda *a,**k:'{"title":"Carpintería supervisor","description":"Carpintería con bono."}')
    out=copy.suggest_offer(None,title="CARPINTERIA INTERIOR",description="CARPINTERIA EN INTERIORES")
    assert out["title_source"]==out["source"]=="original"
    monkeypatch.setattr(copy,"infer",lambda *a,**k:'invalid json')
    assert copy.suggest_offer(None,title="CARPINTERIA INTERIOR",description="CARPINTERIA EN INTERIORES")["source"]=="original"


def test_initial_offer_uses_exact_public_title_only():
    result=copy.initial_offer("Carpinteria en interiores","Se requiere personal para labores de Carpintería.","Carpintería")
    assert result["title"]=="Carpintero/a de interiores"
    assert "carpintería en interiores" in result["description"]
    assert "puertas" not in result["description"]
    assert copy.initial_offer("Carpinteria en interiores","Instalación de puertas y marcos","Carpintería") is None
    assert copy.initial_offer("Carpinteria en interiores","Se requiere personal para labores de Carpintería.","Carpintería","Carpinteria en interiores") is None
    assert copy.initial_offer("Carpinteria en interiores y techos","Se requiere personal para labores de Carpintería.","Carpintería") is None


@pytest.mark.parametrize("reason,code",[
    ("Galancito está ocupado","busy"),
    ("Galancito priorizó una conversación de Messenger","busy"),
    ("Galancito priorizó la memoria de GALANT","memory"),
    ("Galancito local devolvió JSON incompleto","invalid_output"),
    ("Galancito local no disponible","unavailable"),
])
def test_offer_retryable_errors_preserve_source(monkeypatch,reason,code):
    def fail(*a,**k):
        raise RuntimeError(reason)
    monkeypatch.setattr(copy,"infer",fail)
    out=copy.suggest_offer(None,title="Carpintería interior",description="Carpintería en interiores.")
    assert out["retryable"] is True and out["error_code"]==code
    assert out["source"]==out["title_source"]=="original"
    assert out["title"]=="Carpintería interior"
    assert out["suggestion"]=="Carpintería en interiores."

@pytest.mark.parametrize("raw",["invalid json","[]","{}",'{"title":123,"description":"Carpintería"}'])
def test_offer_invalid_response_is_retryable(monkeypatch,raw):
    monkeypatch.setattr(copy,"infer",lambda *a,**k:raw)
    out=copy.suggest_offer(None,title="Carpintería interior",description="Carpintería en interiores.")
    assert out["retryable"] is True and out["error_code"]=="invalid_output"

def test_offer_valid_but_unsafe_is_not_retried(monkeypatch):
    monkeypatch.setattr(copy,"infer",lambda *a,**k:'{"title":"Supervisor","description":"Carpintería con bono."}')
    out=copy.suggest_offer(None,title="Carpintería interior",description="Carpintería en interiores.")
    assert not out.get("retryable") and out["source"]==out["title_source"]=="original"

def test_offer_prompt_has_one_structured_output_contract(monkeypatch):
    def local(instructions,data,**kw):
        assert "Devuelve solo una oración" not in instructions
        assert "exclusivamente el objeto JSON" in instructions
        assert kw["response_format"]==copy.OFFER_SCHEMA
        return '{"title":"Carpintería interior","description":"Carpintería en interiores."}'
    monkeypatch.setattr(copy,"infer",lambda db,fn,**kw:fn())
    monkeypatch.setattr(copy,"generate_local_text",local)
    assert copy.suggest_offer(None,title="CARPINTERIA INTERIOR",description="CARPINTERIA EN INTERIORES")["source"]=="ia"
