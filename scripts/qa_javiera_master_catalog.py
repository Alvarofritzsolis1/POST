"""Generate real, unapproved synthetic QA PDF samples of the 11 formats and 53 PTS.

Run with PYTHONPATH=apps/backend python scripts/qa_javiera_master_catalog.py OUTPUT.
Never issue these as actual employer documents. Automated geometry/text inspection
does not establish occupational safety approval or replace visual review.
"""
import argparse
from datetime import date
import json
from pathlib import Path
import re

import fitz
from app.javiera_contractor_induction import render_contractor_induction
from app.javiera_formats import initial, integrate
from app.javiera_irl_dpr import PRODUCT
from app.javiera_pts_activities import activity_catalog, activity_profile
from app.javiera_pts_profiles import apply_profile
from app.javiera_regulation import render_regulation
from app.javiera_studio import SECTIONS, catalog, import_reference, render_draft
from app.javiera_studio_catalog import catalog_reference

COMPANY = dict(name="EMPRESA FICTICIA QA", rut="10.000.111-K",
               representative_name="REPRESENTANTE FICTICIO QA", representative_rut="10.000.112-8",
               address="Avenida Ejemplo 123", email="qa@example.cl", phone="+56 9 1234 5678",
               specialty="Enfierradura")
DATA = {"role":"ENFIERRADOR","site":{"name":"OBRA FICTICIA QA"},
        "employer":{"name":COMPANY["name"],"rut":COMPANY["rut"]},
        "worker":{"name":"PERSONA FICTICIA QA","rut":"10.000.112-8"},
        "event":{"date":"2026-12-30"}}

def slug(value):
    return re.sub(r"[^\w.-]+", "_", value).strip("_")

def inspect(raw, path, kind):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    pages=[]
    with fitz.open(stream=raw,filetype="pdf") as doc:
        for i,page in enumerate(doc,1):
            blocks=page.get_text("blocks")
            out=[list(b[:4]) for b in blocks if b[0]<-1 or b[1]<-1 or b[2]>page.rect.width+1 or b[3]>page.rect.height+1]
            # Rendering every page detects corrupt image streams and page failures.
            pix=page.get_pixmap(matrix=fitz.Matrix(.30,.30),alpha=False)
            pages.append({"page":i,"width":page.rect.width,"height":page.rect.height,
                          "text_chars":len(page.get_text()),"out_of_bounds":out,
                          "a4":abs(page.rect.width-595.28)<1 and abs(page.rect.height-841.89)<1,
                          "raster":[pix.width,pix.height]})
        signature_only = (kind == "pts" or path.stem == "pts") and "Firmas\n" in doc[-1].get_text()
    return {"kind":kind,"file":str(path.name),"pages":pages,"signature_only_last_page":signature_only,
            "automated_pass":bool(pages) and not signature_only and all(p["a4"] and p["text_chars"]>10 and not p["out_of_bounds"] for p in pages)}

def pts(role, activity):
    p=activity_profile(role,activity)
    content=initial("pts",{**DATA,"role":role,"worker":{},"event":{**DATA["event"],
         "pts_code":"PTS-QA","pts_version":"1","pts_scope":p["scope"],"control_references":p["prerequisites"],
         "work_front":"Frente ficticio","emergency_plan":"Muestra: verificar plan real antes del trabajo.",
         "stop_conditions":p["stop"],"work_closeout":p["stages"][-1][-1]}},activity)
    content.header="MUESTRA TÉCNICA QA · NO VÁLIDA PARA USO EN FAENA"
    apply_profile(content,p)
    return render_draft("pts",content)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    output=parser.parse_args().output
    output.mkdir(parents=True,exist_ok=True)
    results=[]
    errors=[]
    def generate(kind,name,make):
        try: results.append(inspect(make(),output/kind/(slug(name)+".pdf"),kind))
        except Exception as e: errors.append({"kind":kind,"file":name,"error":str(e)})
    for doc in catalog():
        code=doc["code"]
        def make():
            if code=="induction":
                return render_contractor_induction(COMPANY,"OBRA FICTICIA QA","Avenida Ejemplo 123",date(2026,12,30))
            if code=="pts":
                return pts("ENFIERRADOR",activity_catalog()["ENFIERRADOR"][0])
            content=initial(code, DATA if code!="sworn_declaration" else {**DATA,"worker":{}})
            for f in doc["fields"]:
                key=f["key"]
                if f["required"] and not content.values.get(key):
                    content.values[key]=("2026-12-30" if f["type"]=="date" else "2026-12" if f["type"]=="month"
                       else next(iter(f["options"])) if f["type"]=="select" else "Ejemplo QA")
            if code=="irl":
                integrate(content,"irl",import_reference("irl",DATA["role"],catalog_reference()))
                product=next(b for b in content.blocks if b.section==SECTIONS["irl"][3])
                product.text="\n".join(f"{label}:\nMuestra QA" for label in PRODUCT)
            if code=="ppe_delivery":
                content.values["event.epp_items"]="[ ] Casco de seguridad\n[ ] Guantes de seguridad"
            for block in content.blocks:
                if block.kind=="text" and not block.text: block.text="Muestra de impresión QA."
            return render_draft(code,content)
        generate("formatos",code,make)
    generate("formatos","company_regulation",lambda: render_regulation(
        {k:COMPANY[k] for k in ("name","rut","specialty","address","email")}|{"administrator":"Organismo ficticio QA","other_measures":"Canal confidencial QA","complaint_contact":"Persona designada ficticia QA"},fewer_than_ten=True))
    for role,activities in activity_catalog().items():
        for activity in activities:
            generate("pts",role+"__"+activity,lambda:pts(role,activity))
    summary={"formats":sum(r["kind"]=="formatos" for r in results),"pts":sum(r["kind"]=="pts" for r in results),
             "total_pages":sum(len(r["pages"]) for r in results),"errors":errors,
             "geometry_failures":[r["file"] for r in results if not r["automated_pass"]],"files":results,
             "status":"SYNTHETIC QA ONLY; VISUAL AND TECHNICAL REVIEW REQUIRED"}
    (output/"auditoria.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k!="files"},ensure_ascii=False))
    return 1 if errors or summary["geometry_failures"] else 0
if __name__=="__main__":
    raise SystemExit(main())
