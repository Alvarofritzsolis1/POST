"""Produce synthetic inspection PDFs through the same runtime renderer."""
from copy import deepcopy
from pathlib import Path
import fitz

from app.javiera_formats import initial, integrate
from app.javiera_studio import render_document, status, import_reference, SECTIONS, _references
from app.javiera_studio_catalog import catalog_reference
from app.javiera_pts_profiles import apply_profile, technical_profile
from app.javiera_irl_dpr import PRODUCT
from app.javiera_irl_corrective_drafts import CARPINTERO_ROW40_DRAFT
from app.javiera_regulation import render_regulation

ORDER = ["irl", "pts", "pts_receipt", "ppe_delivery", "induction", "labor_contract",
         "transfer_addendum", "extension_addendum", "internal_rules_receipt", "sworn_declaration"]
NAMES = ["IRL","PTS","Recepcion_PTS","Entrega_EPP","Induccion","Contrato_Trabajo",
         "Anexo_Traslado","Anexo_Prorroga","Recepcion_Reglamento","Declaracion_Jurada"]

def generate(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    today = "2026-12-24"
    base = {"role":"CARPINTERO", "employment_type":"dependiente",
        "employer":{"name":"Constructora Modelo SpA","rut":"10.000.111-K"},
        "worker":{"name":"Persona Trabajadora Ejemplo","rut":"10.000.112-8"},
        "site":{"name":"Conjunto Modelo Norte"},
        "contract":{"start":today,"end":"2027-01-31","new_end":"2027-02-28",
            "salary":"750000","hours":"42","kind":"plazo_fijo",
            "service":"Preparar, cortar, armar y montar componentes de madera conforme a planos de la obra.",
            "schedule":"Lunes a jueves 08:00–17:30 y viernes 08:00–17:00, con 60 minutos de colación no imputables a jornada.",
            "payment_method":"Transferencia bancaria el último día hábil de cada mes, con liquidación de remuneraciones.",
            "transfer_date":"2027-01-14","original_ref":"Contrato suscrito el 24/12/2026",
            "origin":"Taller de prearmado, Concepción","renewal_count":"1",
            "declaration_reason":"Sin trabajadores en la obra durante noviembre de 2026."},
        "extra":{"representative_name":"Daniel Pérez Ejemplo","representative_rut":"10.000.113-6",
            "representative_nationality":"Chilena","employer_address":"Avenida Modelo 145",
            "employer_commune":"Concepción","employer_city":"Concepción","employer_phone":"+56 9 0000 0000",
            "employer_email":"empresa@example.invalid","worker_nationality":"Chilena","worker_birthdate":"1993-04-12",
            "worker_address":"Pasaje Demostrativo 28","worker_commune":"Concepción",
            "worker_email":"trabajador@example.invalid","payment_frequency":"Mensual",
            "contract_city":"Concepción","site_address":"Sector Modelo Norte, Concepción","specialty":"Carpintería",
            "principal_company":"Mandante Modelo SpA","principal_rut":"10.000.114-4",
            "regulation_type":"RIHS","regulation_version":"2026","regulation_reference":"Reglamento interno completo RIHS 2026",
            "regulation_effective_date":today,"declaration_period":"2026-11"},
        "event":{"date":today,"effective_start_date":today,"instructor":"Paula Ejemplo, supervisora",
            "risk_matrix":"MIPER demostrativa 2026", "preventive_program":"Programa preventivo demostrativo 2026",
            "work_front":"Taller y montaje","emergency_plan":"Simulación: alarma radial, ruta A, punto de encuentro norte.",
            "hds_reference":"HDS sintética del material de muestra", "pts_code":"PTS-QA-CARP",
            "pts_version":"1","pts_folio":"3ca8abfc-5a8d-561a-8538-e072f6c7830d",
            "pts_title":"Procedimiento de trabajo seguro","technical_owner":"Paula Ejemplo, supervisora",
            "control_references":"Planos de muestra y verificación de segregación, estabilidad y herramientas.",
            "pts_scope":"Preparación, corte, armado y montaje de componentes de madera en taller y frente.",
            "stop_conditions":"Detener si falla una protección; supervisión verifica antes de reanudar.",
            "work_closeout":"Retirar residuos, revisar fijaciones y dejar el frente en condiciones seguras.",
            "epp_items":"1 Casco de Seguridad; 1 Lentes de Seguridad; 1 Guantes de Seguridad; 1 Calzado de Seguridad",
            "epp_delivered_by":"Paula Ejemplo, supervisora","epp_reason":"Entrega inicial",
            "epp_specs":"Referencias de modelo y certificación ficticias para revisión, no para entrega real.",
            "induction_company":"Mandante Modelo SpA","induction_duration":"45 minutos",
            "induction_topics":"Acceso por portería, segregación de frentes, vías de tránsito, orden y aseo, emergencia y reporte de incidentes.",
            "declaration_evidence":"Bitácora de portería de noviembre 2026, caso ficticio."}}
    # Dates correspond to the illustrative events, not actual signatures.
    for i,(code,name) in enumerate(zip(ORDER,NAMES),1):
        data=deepcopy(base)
        if code=="sworn_declaration": data["worker"]={};data["role"]=""
        if code=="transfer_addendum": data["event"]["date"]="2027-01-14"
        if code=="extension_addendum": data["event"]["date"]="2027-01-28"
        form=initial(code,data,"Montaje de componentes de madera" if code=="pts" else "")
        form.header="EJEMPLO FICTICIO · SOLO PARA REVISIÓN"
        if code=="irl":
            source=catalog_reference()
            integrate(form,code,import_reference(code, data["role"], source), source=source)
            records,_=_references(code,data["role"],source)
            hds=next(b for b in form.blocks if b.section==SECTIONS[code][3])
            chem=next(r["sections"] for r in records if r["kind"]=="SUSTANCIAS")
            hds.text="\n\n".join(f"{label}:\n{value}" for label,value in zip(PRODUCT,chem))
            for b in form.blocks:
                if b.kind=="table":
                    for row in b.rows[1:]:
                        if not row[2].strip() and not row[3].strip():
                            row[2]=CARPINTERO_ROW40_DRAFT["risk_suggestion"]
                            row[3]=CARPINTERO_ROW40_DRAFT["controls_suggestion"]
        elif code=="pts":
            apply_profile(form,technical_profile(data["role"]))
        result=status(code,form)
        if not result["can_issue"]:
            raise ValueError((code,result))
        pdf=render_document(code,form)
        path=out/f"{i:02}_{name}.pdf";path.write_bytes(pdf)
        with fitz.open(path) as proof: print(path.name,len(proof))
    regulation=render_regulation({"name":base["employer"]["name"],"rut":base["employer"]["rut"],
        "specialty":base["extra"]["specialty"],"address":base["extra"]["employer_address"]+", Concepción",
        "email":base["extra"]["employer_email"],"administrator":"Organismo de ejemplo","other_measures":"Canal confidencial QA","complaint_contact":"Persona designada de ejemplo"},
        fewer_than_ten=True)
    (out/"11_Reglamento_Interno.pdf").write_bytes(regulation)

if __name__=="__main__":
    import sys
    generate(Path(sys.argv[1]))
