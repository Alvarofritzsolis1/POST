from app.ine_excel_calc import calculate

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
