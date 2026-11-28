from app.ine_excel_calc import calculate, derived_value, ratio_basis

def test_exact_same_row_arithmetic():
    values={"cct":8,"cesp":2,"ind":1,"th":35,"tm":0}
    assert calculate("=SUM(D3:H3)",3,values)==46
    assert calculate("=F3/(D3+F3)",3,values)==1/9
    assert calculate("=F3/I3",3,values,46)==1/46

def test_missing_zero_and_unsupported():
    values={"cct":0,"cesp":None,"ind":0,"th":0,"tm":0}
    assert calculate("=IFERROR(F3/(D3+F3),0)",3,values) is None
    assert calculate("=SUM(D3:H3)",3,values) is None
    assert calculate("=D4+F3",3,values) is None
    assert calculate("=D3+F3",3,values)==0
    assert calculate("=INDIRECT(\"D3\")",3,values) is None

def test_cached_original_never_overwritten_or_reused_after_edit():
    original={"cct":8,"cesp":2,"ind":1,"th":35,"tm":0}
    assert derived_value(None,3,original,original,0.2)==(0.2,"Original Excel")
    edited={**original,"ind":2}
    assert derived_value(None,3,edited,original,0.2)==(None,"Sin fórmula")
    assert derived_value("=F3/(D3+F3)",3,edited,original,1/9)==(0.2,"Recalculado")
    assert derived_value("=F3/(D3+F3)",3,edited,original,0.2)==(None,"Fórmula no conciliada")

def test_ratio_base_is_explicit_and_conservative():
    v={"cct":8,"cesp":2,"ind":1,"th":35,"tm":0}
    assert ratio_basis("=IFERROR(F3/(D3+F3),0)",3,v)==("D+F",9)
    assert ratio_basis("=F3/(D3+E3+F3)",3,v)==("D+E+F",11)
    assert ratio_basis("=F3/I3",3,v,46)==(None,None)
    assert calculate("=SUM(H3:D3)",3,v) is None


def test_unparenthesized_addition_is_not_a_ratio_denominator():
    values={"cct":8,"cesp":2,"ind":1,"th":35,"tm":0}
    assert ratio_basis("=F3/D3+F3",3,values)==(None,None)
