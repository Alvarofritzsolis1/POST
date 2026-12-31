import test from "node:test";
import assert from "node:assert/strict";
import {categories,companyCodes,isWorkerDocument,HDS_ABSENT,HDS_ABSENT_REFERENCE,pendingGroups} from "../apps/frontend/src/javiera-batch.ts";
const field=(key)=>({key,label:key,type:"text",required:true});
const keys=["extra.employer_address","extra.worker_address","event.work_front","event.date","event.pts_code","event.pts_version","worker.rut"];
const catalog=[{code:"irl",fields:keys.map(field)},{code:"ppe_delivery",fields:keys.map(field)}];
function item(key,dossier,role="CARPINTERO",values={},code="irl",locked=[]){
  return {key,label:dossier,role,dossier:{id:dossier},draft:{id:key,code,revision:1,content:{title:code,values,blocks:[]},status:{can_issue:false,missing_fields:keys,errors:[],missing_blocks:[],locked_fields:locked}}};
}
test("company facts may be entered once; personal fields stay isolated by worker",()=>{
  const rows=pendingGroups([item("a1","A"),item("a2","A","CARPINTERO",{},"ppe_delivery"),item("b1","B")],catalog);
  assert.equal(rows.filter(x=>x.field.key==="extra.employer_address").length,1);
  assert.equal(rows.find(x=>x.field.key==="extra.employer_address").targets.length,3);
  assert.deepEqual(rows.filter(x=>x.field.key==="extra.worker_address").map(x=>x.targets.length).sort(),[1,2]);
  assert.equal(rows.filter(x=>x.field.key==="event.date").length,3);
});
test("IRL administrative front never appears in pending groups",()=>{
  const rows=pendingGroups([item("a","A"),item("b","B"),item("c","C","ELECTRICO"),item("d","D","CARPINTERO",{"event.work_front":"Otro"}),item("e","E","CARPINTERO",{},"ppe_delivery")],catalog);
  assert.deepEqual(rows.filter(x=>x.field.key==="event.work_front").map(x=>x.targets.length).sort(),[1]);
});
test("locked identity, internal metadata and already issued documents are omitted",()=>{
  const a=item("a","A","CARPINTERO",{},"irl",["worker.rut"]);
  const b=item("b","B");b.draft.status.is_issued=true;
  const rows=pendingGroups([a,b],catalog);
  assert.ok(!rows.some(x=>["event.pts_code","event.pts_version","worker.rut"].includes(x.field.key)));
  assert.ok(rows.every(x=>x.targets.every(t=>t.key==="a")));
});
test("conflicting values never merge even for stable company fields",()=>{
  const a=item("a","A","CARPINTERO",{"extra.employer_address":"uno"});
  const b=item("b","B","CARPINTERO",{"extra.employer_address":"dos"});
  assert.equal(pendingGroups([a,b],catalog).filter(x=>x.field.key==="extra.employer_address").length,2);
});
test("IRL emergency never blocks the batch; the PTS retains its own requirement",()=>{
  const emergency="event.emergency_plan";
  const cat=["irl","pts"].map(code=>({code,fields:[field(emergency)]}));
  const rows=[item("a","A","CARPINTERO",{"event.work_front":"Norte"}),
              item("b","B","ELECTRICO",{"event.work_front":"Norte"}),
              item("c","C","CARPINTERO",{"event.work_front":"Sur"}),
              item("d","D","CARPINTERO",{"event.work_front":"Norte"},"pts")];
  for(const row of rows)row.draft.status.missing_fields=[emergency];
  assert.deepEqual(pendingGroups(rows,cat).map(x=>x.targets.length).sort(),[1]);
});

test("PTS belongs to the company and reception to the worker",()=>{
  assert.deepEqual(categories.filter(c=>c.codes.includes("pts")).map(c=>c.id),["empresa"]);
  assert.deepEqual(categories.filter(c=>c.codes.includes("pts_receipt")).map(c=>c.id),["prevencion"]);
  assert.deepEqual([...companyCodes].sort(),[...categories.find(c=>c.id==="empresa").codes].sort());
  assert.equal(isWorkerDocument("pts"),false);
  assert.equal(isWorkerDocument("pts_receipt"),true);
  assert.match(HDS_ABSENT,/^Sin productos ni sustancias aplicables:/);
  assert.match(HDS_ABSENT_REFERENCE,/^No aplica:/);
});


test("stale IRL metadata and optional receipt folio never become input prompts",()=>{
  const unnecessary=["event.effective_start_date","event.work_front","event.risk_matrix","event.preventive_program","event.instructor","event.emergency_plan","extra.principal_company","extra.principal_rut"];
  const a=item("a","A"),b=item("b","B","HOJALATERO",{},"pts_receipt");
  a.draft.status.missing_fields=unnecessary;
  b.draft.status.missing_fields=["event.pts_folio"];
  assert.deepEqual(pendingGroups([a,b],[{code:"irl",fields:unnecessary.map(field)},{code:"pts_receipt",fields:[field("event.pts_folio")]}]),[]);
});

test("HDS evidence is required when blocked and never copied across IRL chemical sections",()=>{
  const a=item("a","A"),b=item("b","B");
  for(const draft of [a,b]){
    draft.draft.status.errors=["event.hds_reference: registra HDS reales por producto"];
    draft.draft.status.missing_fields=[];
  }
  const rows=pendingGroups([a,b],[{code:"irl",fields:[field("event.hds_reference")]}]);
  assert.equal(rows.length,2);
  assert.ok(rows.every(row=>row.targets.length===1&&row.field.key==="event.hds_reference"));
});

test("all eleven document types are visible in one selection; masters are company scoped",()=>{
  const all=categories.flatMap(c=>c.codes);
  assert.equal(all.length,11);
  assert.equal(new Set(all).size,11);
  for(const code of ["induction","company_regulation"]){
    assert.ok(companyCodes.includes(code));
    assert.equal(isWorkerDocument(code),false);
  }
});

