import type {Catalog,Content,Field} from "./javiera-studio-types";

export type BatchDraft={id:string;code:string;revision:number;content:Content;provenance?:{format?:{role:string;activity:string}|null;reference?:{role:string}|null};status:{hds_suggestion?:string;can_issue:boolean;is_issued?:boolean;issued_folio?:string|null;missing_fields:string[];errors:string[];missing_blocks:number[];missing_sections?:string[];locked_fields?:string[];warnings?:string[]}};
export type BatchDossier={id:string;revision:number;site_id?:string;person_rut?:string;company_name:string;person_name:string|null;site_name:string;relationship?:string;shared?:{role?:string}};
export type BatchItem={key:string;dossier:BatchDossier;draft:BatchDraft;label:string;role:string};
export type Pending={id:string;field:Field;label:string;scope:string;targets:BatchItem[];value:string;error:string};
export const companyCodes=["pts","sworn_declaration","induction","company_regulation"];
export const categories=[
  {id:"empresa",label:"Empresa",codes:["pts","induction","company_regulation","sworn_declaration"]},
  {id:"prevencion",label:"Prevención",codes:["irl","ppe_delivery","internal_rules_receipt","pts_receipt"]},
  {id:"subcontratos",label:"Subcontratos",codes:["labor_contract","transfer_addendum","extension_addendum"]},
];
export const isWorkerDocument=(code:string)=>code!=="induction"&&!companyCodes.includes(code);
export const IRL_ADMIN_FIELDS=new Set(["event.effective_start_date","event.work_front","event.risk_matrix","event.preventive_program","event.instructor","event.emergency_plan","event.hds_reference","extra.principal_company","extra.principal_rut","extra.direct_contractor","extra.direct_contractor_rut"]);
export const HDS_ABSENT="Sin productos ni sustancias aplicables: ausencia confirmada para las tareas informadas.";
export const HDS_ABSENT_REFERENCE="No aplica: ausencia de productos y sustancias aplicables confirmada en la faena.";
export const HDS_VERIFIED_REFERENCE="Antecedentes del cargo contrastados con productos y HDS vigentes de la faena.";
export const normalized=(v:string)=>v.normalize("NFD").replace(/[\u0300-\u036f]/g,"").trim().toLowerCase();
const common=new Set(["extra.employer_address","extra.employer_commune","extra.employer_city","extra.employer_email","extra.employer_phone","extra.representative_name","extra.representative_rut","extra.representative_nationality","extra.site_address","extra.principal_company","extra.principal_rut","extra.regulation_type","extra.regulation_effective_date","extra.regulation_reference","extra.contract_city","extra.specialty"]);
const prevention=new Set(["event.risk_matrix","event.preventive_program","event.work_front","event.emergency_plan","event.hds_reference","event.instructor"]);
const personal=/^extra\.(worker_|afp$|health_provider$|bank_account$)/;

// Do not share actual event dates, signature/receipt evidence, contract conditions,
// custom fields, or conflicting values between independent people.
export function pendingGroups(items:BatchItem[],catalog:Catalog[]):Pending[]{
  const rows=new Map<string,Pending>();
  for(const item of items){
    const d=item.draft;
    if(d.status.is_issued)continue;
    const fields=[...(catalog.find(c=>c.code===d.code)?.fields||[]),...(d.content.extra_fields||[])];
    for(const f of fields){
      const errors=d.status.errors.filter(e=>e.startsWith(f.key+":"));
      if(!d.status.missing_fields.includes(f.key)&&!errors.length)continue;
      if(d.status.locked_fields?.includes(f.key)||f.key==="role"||f.key==="event.pts_code"||f.key==="event.pts_version")continue;
      if(d.code==="irl"&&f.key!=="event.hds_reference"&&IRL_ADMIN_FIELDS.has(f.key)&&!(/^extra\.(principal_|direct_contractor)/.test(f.key)&&item.dossier.relationship==="subcontractor"))continue;
      if(d.code==="pts_receipt"&&f.key==="event.pts_folio")continue; // verified choice, not free text
      const value=d.content.values[f.key]||"";
      const sharedEmergency=d.code==="irl"&&f.key==="event.emergency_plan"&&!!d.content.values["event.work_front"];
      const scope=f.key==="event.hds_reference"?item.label+" · HDS individual":sharedEmergency?"Emergencias · "+d.content.values["event.work_front"]:common.has(f.key)?"Empresa y obra":personal.test(f.key)?item.label:
        prevention.has(f.key)&&item.role?"Prevención · "+item.role:item.label+" · "+d.content.title;
      // Emergency plans are front-specific across roles. Other prevention is shared
      // only within same role and front, and only for the
      // same document type. Nonempty conflicting values never merge.
      const grouping=f.key==="event.hds_reference"?item.key:sharedEmergency?"emergency:"+normalized(d.content.values["event.work_front"]):common.has(f.key)?"company":personal.test(f.key)?item.dossier.id:
        prevention.has(f.key)&&item.role?d.code+":"+normalized(item.role)+":"+normalized(d.content.values["event.work_front"]||""):item.key;
      const id=JSON.stringify([grouping,f.key,value,errors.join(" ")]);
      const old=rows.get(id);
      if(old)old.targets.push(item);
      else rows.set(id,{id,field:f,label:f.label,scope,targets:[item],value,error:errors.map(e=>e.slice(f.key.length+1).trim()).join(" ")});
    }
  }
  return [...rows.values()].sort((a,b)=>Number(b.scope==="Empresa y obra")-Number(a.scope==="Empresa y obra"));
}


