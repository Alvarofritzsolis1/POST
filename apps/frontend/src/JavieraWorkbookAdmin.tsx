import {useCallback, useEffect, useMemo, useRef, useState} from "react";
import type {CSSProperties} from "react";
import {ArrowLeft, Check, Download, FileSpreadsheet, FileText, History, Layers3, Save, ShieldCheck, Undo2, Redo2, Upload, Eye, Settings2, RefreshCw, Search, CircleAlert, ChevronLeft, ChevronRight} from "lucide-react";
import {ApiError,request} from "./api";
import "./javiera-workbook.css";
import {formatReview} from "./javiera-format-review";
import {parseSheetClipboard} from "./javiera-sheet-paste";

type SheetInfo={name:string;purpose:string;formulas:number;cells:number;merged:string[];dependencies:string[];print_areas:string[]};
type Revision={id:string;revision:number;sha256:string;original_sha256:string;reason:string;created_at:string;author_id:string;inventory:{sheet_count:number;formula_count:number;media_count:number;emf_count:number;print_area_count:number;sheets:SheetInfo[];matrix_pending?:{sheet:string;row:number;role:string;columns:string[]}[]}};
type Workspace={current:Revision|null;publications:Record<string,string>;engine:{name:string;available:boolean;max_parallel:number};documents:{code:string;sheet:string}[]};
type Cell={cell:string;row:number;value:string;formula:string|null;calculated?:boolean;style:string;type:string};
type Grid={name:string;cells:Cell[];styles:CSSProperties[];merged:string[];columns:{min:string;max:string;width:string}[];heights:Record<string,string>;last_row:number;start:number;count:number};
type CellFormat={bold?:boolean;italic?:boolean;font_size?:number;fill_color?:string;align?:"left"|"center"|"right"|"justify";wrap?:boolean};
type Edit={format?:CellFormat;cell:string;value?:string|number;formula?:string;style_from?:string;row_height?:number};
type Dossier={id:string;revision:number;worker_name?:string;employer_name?:string};
type Plan={sha256:string;counts:Record<string,number>};
type Reset={id:string;sha256:string;counts:Record<string,number>;created_at:string;restored:boolean};
type Validation={code:string;result:{pages:number;elapsed_ms:number;images:number;formulas_checked:number}};
type MatrixFinding={role:string;scope:"IRL"|"PTS";matrix:"IRL"|"PTS"|"PUESTOS";cell:string;code:string;message:string;severity:"error"|"warning"};
type PreventiveAudit={roles_total:number;blocking_count:number;warning_count:number;findings:MatrixFinding[];sha256:string;recovery?:{available:boolean;cells:string[]}};
const titles:Record<string,string>={labor_contract:"Contrato de trabajo",transfer_addendum:"Anexo de traslado",extension_addendum:"Anexo de prórroga",sworn_declaration:"Declaración jurada",internal_rules_receipt:"Reglamento interno",ppe_delivery:"Entrega de EPP",irl:"Información de riesgos laborales",pts:"Procedimiento de trabajo seguro",pts_receipt:"Entrega de PTS",induction:"Inducción de prevención"};
const matrixSheets:Record<string,string>={IRL:"MATRIZ IRL",PTS:"MATRIZ PTS",PUESTOS:"Matriz IRL Optimizada",PERFILES:"MATRIZ DESCRIPCION DE CARGO IRL",SUSTANCIAS:"Base_Datos_Sustancias"};
const matrixNames:Record<string,string>={IRL:"Actividades y riesgos",PTS:"Procedimientos seguros",PUESTOS:"Condiciones de trabajo",PERFILES:"Descripción del cargo",SUSTANCIAS:"Productos y sustancias"};
const message=(e:unknown)=>e instanceof Error?e.message:String(e);
const searchable=(text:string)=>text.toLowerCase().normalize("NFD").replace(/\p{M}/gu,"");
function textLabel(value:string){
 const first=value.trim().split(/\r?\n/,1)[0];
 if(/^(?:horario|jornada)\b/i.test(first))return "Horario y jornada";
 if(/\b(?:firma|firmas)\b/i.test(first)&&first.length<50)return first;
 if(first.length<=60)return first;
 const end=first.lastIndexOf(" ",58);
 return first.slice(0,end>15?end:58)+"…";
}
function formatCss(format?:CellFormat):CSSProperties{
 if(!format)return {};
 return {...(format.bold!==undefined?{fontWeight:format.bold?"bold":"normal"}:{}),...(format.italic!==undefined?{fontStyle:format.italic?"italic":"normal"}:{}),...(format.font_size?{fontSize:format.font_size}:{}),...(format.fill_color?{backgroundColor:format.fill_color}:{}),...(format.align?{textAlign:format.align}:{})};
}
function columnNumber(value:string){return [...value].reduce((n,c)=>n*26+c.charCodeAt(0)-64,0);}
function columnName(value:number){let out="";for(let n=value;n;n=Math.floor((n-1)/26))out=String.fromCharCode(65+(n-1)%26)+out;return out;}
function address(value:string){const m=/^([A-Z]+)(\d+)$/.exec(value);return m?{col:columnNumber(m[1]),row:Number(m[2])}:{col:1,row:1};}
async function fetchPdf(path:string,body:unknown){
 const csrf=document.cookie.split("; ").find(v=>v.startsWith("galant_post_csrf="))?.split("=")[1]||"";
 const response=await fetch("/api/v1/javiera/workbook"+path,{method:"POST",credentials:"include",headers:{"Content-Type":"application/json","X-CSRF-Token":csrf},body:JSON.stringify(body)});
 if(!response.ok){
  const data=await response.json().catch(()=>null),detail=data?.detail;
  if(typeof detail==="string")throw new Error(detail);
  const missing=Array.isArray(detail?.missing)&&detail.missing.length?"Falta en el expediente: "+detail.missing.join(", ")+".":"";
  const errors=Array.isArray(detail?.errors)?detail.errors.join(". "):"";
  throw new Error([detail?.reason||"No se pudo generar la vista previa.",missing,errors].filter(Boolean).join(" "));
 }
 return URL.createObjectURL(await response.blob());
}
async function openPdf(path:string,body:unknown){
 const url=await fetchPdf(path,body);
 window.open(url,"_blank","noopener,noreferrer");window.setTimeout(()=>URL.revokeObjectURL(url),120000);
}

export default function JavieraWorkbookAdmin({onBack,onDesign}:{onBack:()=>void;onDesign?:(documentCode:string)=>void}){
 const [state,setState]=useState<Workspace|null>(null),[tab,setTab]=useState<"templates"|"matrices"|"versions">("templates");
 const [releaseVersion,setReleaseVersion]=useState<string>("…");
 useEffect(()=>{void request<{version:string}>("/version").then(v=>setReleaseVersion(v.version)).catch(()=>setReleaseVersion("no disponible"));},[]);
 const [advanced,setAdvanced]=useState(false);
 const [documentQuery,setDocumentQuery]=useState(""),[textQuery,setTextQuery]=useState("");
 const [code,setCode]=useState("labor_contract"),[sheet,setSheet]=useState("Contrato Imprimible"),[grid,setGrid]=useState<Grid|null>(null);
 const [start,setStart]=useState(1),[selected,setSelected]=useState(""),[input,setInput]=useState(""),[formulaMode,setFormulaMode]=useState(false);
 const [inputDirty,setInputDirty]=useState(false);
 const [conflict,setConflict]=useState(false);
 const [reloadKey,setReloadKey]=useState(0);
 const [jump,setJump]=useState<string|null>(null);
 const pendingFocus=useRef<{sheet:string;cell:string}|null>(null);
 const [clauseDraft,setClauseDraft]=useState<string|null>(null);
 const [editHistory,setEditHistory]=useState<Record<string,Edit>[]>([{}]),[cursor,setCursor]=useState(0),[reason,setReason]=useState("");
 const [revisions,setRevisions]=useState<Revision[]>([]),[roleIndex,setRoleIndex]=useState<Record<string,Record<string,number[]>>>({});
 const [cargo,setCargo]=useState(""),[matrix,setMatrix]=useState("IRL");
 const [error,setError]=useState(""),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false),[loading,setLoading]=useState(false);
 const [dossiers,setDossiers]=useState<Dossier[]>([]),[dossier,setDossier]=useState("");
 const [plan,setPlan]=useState<Plan|null>(null),[resets,setResets]=useState<Reset[]>([]),[resetReason,setResetReason]=useState("");
 const [validations,setValidations]=useState<Validation[]>([]);
 const [preventiveAudit,setPreventiveAudit]=useState<PreventiveAudit|null>(null);
 const recoveryAttempted=useRef(new Set<string>());
 const current=state?.current,edits=editHistory[cursor],dirty=Object.keys(edits).length>0||clauseDraft!==null||inputDirty;
 const [preview,setPreview]=useState<{url:string;key:string}|null>(null);
 const [previewError,setPreviewError]=useState("");
 const previewKey=[current?.id,code,dossier].join("/");
 useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview.url);},[preview]);
 useEffect(()=>{setTextQuery("");},[tab,sheet,start]);
 useEffect(()=>{setPreview(null);setPreviewError("");},[previewKey,tab]);
 const path=current?"/javiera/workbook/"+current.id:"";
 const refresh=useCallback(async()=>{
  const s=await request<Workspace>("/javiera/workbook");setState(s);
  if(s.current){
   const [history,index,inspection]=await Promise.all([request<Revision[]>("/javiera/workbook/revisions"),request<Record<string,Record<string,number[]>>>("/javiera/workbook/"+s.current.id+"/roles"),request<PreventiveAudit>("/javiera/workbook/"+s.current.id+"/audit/preventive")]);
   setRevisions(history);setRoleIndex(index);setPreventiveAudit(inspection);
  }else setPreventiveAudit(null);
 },[]);
 useEffect(()=>{void refresh().catch(e=>setError(message(e)));},[refresh]);
 useEffect(()=>{if(!current)return;let active=true;setLoading(true);setError("");
  request<Grid>(path+"/sheet?name="+encodeURIComponent(sheet)+"&start="+start+"&count=55").then(g=>{if(active){setGrid(g);setSelected("");setInput("");}}).catch(e=>{if(active){setGrid(null);setError(message(e));}}).finally(()=>{if(active)setLoading(false);});
  return()=>{active=false;};
 },[path,sheet,start,current?.id,reloadKey]);
 useEffect(()=>{
  const target=pendingFocus.current;
  if(!advanced||loading||!target||grid?.name!==target.sheet||grid.start!==start)return;
  const field=document.querySelector<HTMLTextAreaElement>('[data-cell="'+target.cell+'"]');
  if(field){field.focus();pendingFocus.current=null;}
 },[advanced,grid,loading,start]);
 useEffect(()=>{if(tab==="templates"&&current){void request<Dossier[]>("/javiera/dossiers").then(setDossiers).catch(e=>setError(message(e)));return;}if(tab!=="versions")return;
  void Promise.all([request<Reset[]>("/javiera/workbook/reset/history").then(setResets),request<Dossier[]>("/javiera/dossiers").then(setDossiers),current?request<Validation[]>(path+"/validations").then(setValidations):Promise.resolve()]).catch(e=>setError(message(e)));
 },[tab,path,current?.id]);
 useEffect(()=>{const handler=(e:BeforeUnloadEvent)=>{if(dirty){e.preventDefault();e.returnValue="";}};window.addEventListener("beforeunload",handler);return()=>window.removeEventListener("beforeunload",handler);},[dirty]);
 useEffect(()=>{
  // Automatically recover only verified, exact blank cells from the
  // previously supplied correction workbook. One revision per source id.
  if(!current||!preventiveAudit?.recovery?.available||busy||dirty||loading)return;
  if(current.sha256!==preventiveAudit.sha256)return;
  if(recoveryAttempted.current.has(current.id))return;
  recoveryAttempted.current.add(current.id);
  setBusy(true);
  void request<{corrected_cells:string[];revision:number}>(
   "/javiera/workbook/"+current.id+"/repair-known-gaps",{
    method:"POST",body:JSON.stringify({
      expected_revision:current.revision,
      confirmation:"CREAR_BORRADOR_PREVENTIVO",
    }),
   }).then(async result=>{
     clear();
     await refresh();
     setNotice("Se recuperaron automáticamente "+result.corrected_cells.length+
       " campos de las matrices del Excel anterior, conservando el formato original.");
   }).catch(async e=>{
     if(e instanceof ApiError&&e.status===409){
       await refresh();
     }else{
       setError("No se pudo recuperar el Excel automáticamente: "+message(e));
     }
   }).finally(()=>setBusy(false));
 },[current?.id,current?.sha256,preventiveAudit?.sha256,
    preventiveAudit?.recovery?.available,busy,dirty,loading,refresh]);

 const mutateMany=(changes:Edit[])=>{const next={...edits};for(const edit of changes)next[edit.cell]={...next[edit.cell],...edit,format:{...next[edit.cell]?.format,...edit.format}};if(Object.keys(next).length>500){setError("Esta revisión supera 500 celdas. Guarda los cambios actuales antes de continuar.");return;}setEditHistory(old=>[...old.slice(0,cursor+1),next]);setCursor(cursor+1);setNotice("");};
 const mutate=(edit:Edit)=>mutateMany([edit]);
 const clear=()=>{setEditHistory([{}]);setCursor(0);setReason("");setClauseDraft(null);setInputDirty(false);setConflict(false);};
 function navigate(next:()=>void){if(busy||loading)return;if(dirty){setError("Hay cambios pendientes. Guarda la revisión o descártalos antes de cambiar de hoja.");return;}setError("");next();}
 function chooseDoc(next:string){navigate(()=>{setAdvanced(false);setCode(next);setSheet(state?.documents.find(d=>d.code===next)?.sheet||"");setStart(1);});}
 function chooseMatrix(kind:string,role=cargo){navigate(()=>{setTab("matrices");setAdvanced(false);setMatrix(kind);setSheet(matrixSheets[kind]);setStart(Math.max(1,(roleIndex[role]?.[kind]?.[0]||2)-1));});}
 async function action(fn:()=>Promise<void>){setBusy(true);setError("");setNotice("");try{await fn();}catch(e){setError(message(e));}finally{setBusy(false);}}
 async function upload(file:File){await action(async()=>{const form=new FormData();form.append("file",file);await request("/javiera/workbook/import?expected_revision="+(current?.revision||0),{method:"POST",body:form});clear();await refresh();setNotice("Excel importado. Original preservado. Los formatos disponibles se han registrado automáticamente.");});}
 async function save(){if(!current)return;await action(async()=>{
  try{await request(path+"/edit",{method:"POST",body:JSON.stringify({expected_revision:current.revision,sheet,reason,edits:Object.values(edits)})});}
  catch(e){if(e instanceof ApiError&&e.status===409)setConflict(true);throw e;}
  clear();await refresh();setNotice("Revisión guardada y formatos actualizados. Las fórmulas se recalcularán antes de generar PDF.");
 });}
 function downloadDraft(){
  const copy={workbook_id:current?.id,revision:current?.revision,sheet,reason,edits:Object.values(edits),pending_cell:inputDirty?{cell:selected,content:input,formula:formulaMode}:null,pending_clause:clauseDraft};
  const url=URL.createObjectURL(new Blob([JSON.stringify(copy,null,2)],{type:"application/json"}));
  const link=document.createElement("a");link.href=url;link.download="JAVIERA-cambios-pendientes.json";link.click();window.setTimeout(()=>URL.revokeObjectURL(url),60000);
 }
 function applyInput(){if(!selected)return;mutate(formulaMode?{cell:selected,formula:input.replace(/^=/,"")}:{cell:selected,value:input});setInputDirty(false);}
 const cellMap=useMemo(()=>new Map(grid?.cells.map(c=>[c.cell,c])||[]),[grid]);
 const mergeMap=useMemo(()=>{
  const map=new Map<string,{rows:number;cols:number}>(),hidden=new Set<string>(),locked=new Set<string>();
  for(const range of grid?.merged||[]){
   const [first,last]=range.split(":"),a=address(first),b=address(last||first);
   if(b.row<start||a.row>=start+55)continue;
   const anchor=a.row<start?columnName(a.col)+start:first;
   map.set(anchor,{rows:Math.min(b.row,start+54)-Math.max(a.row,start)+1,cols:b.col-a.col+1});
   if(a.row<start)locked.add(anchor);
   for(let r=Math.max(a.row,start);r<=Math.min(b.row,start+54);r++)for(let c=a.col;c<=Math.min(b.col,48);c++){
    const ref=columnName(c)+r;if(ref!==anchor)hidden.add(ref);
   }
  }
  return {map,hidden,locked};
 },[grid,start]);
 const maxCol=Math.min(48,Math.max(4,...(grid?.cells.map(c=>address(c.cell).col)||[4])));
 const rows=Array.from({length:Math.max(0,Math.min(55,(grid?.last_row||1)-start+1))},(_,i)=>start+i);
 const selectedCell=cellMap.get(selected),selectedEdit=edits[selected];
 useEffect(()=>{
  if(!selected||inputDirty)return;
  const cell=cellMap.get(selected),edit=edits[selected];
  setInput(edit?.formula!==undefined?"="+edit.formula:cell?.formula?"="+cell.formula:edit?.value!==undefined?String(edit.value):cell?.value||"");
 },[cursor,selected,cellMap,edits,inputDirty]);
 const textParts=clauseDraft===null?[]:[...clauseDraft.matchAll(/"(?:[^"]|"")*"/g)].filter(m=>m[0].length>16);
 function pasteCells(coordinate:string,text:string){
  try{
   const origin=address(coordinate),values=parseSheetClipboard(text),changes:Edit[]=[];
   for(const [dr,row] of values.entries())for(const [dc,value] of row.entries()){
    const ref=columnName(origin.col+dc)+(origin.row+dr);
    if(origin.col+dc>maxCol||origin.row+dr>=start+55)throw new Error("El pegado supera la página visible. Pega un bloque más pequeño.");
    if(mergeMap.hidden.has(ref)||mergeMap.locked.has(ref))throw new Error("El pegado cruza celdas combinadas. Pega en las celdas principales por separado.");
    if(cellMap.get(ref)?.formula||edits[ref]?.formula!==undefined)throw new Error("El pegado incluye una fórmula protegida en "+ref+". No se aplicó ningún cambio.");
    changes.push({cell:ref,value:cellMap.get(ref)?.type==="n"&&/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value)?Number(value):value});
   }
   mutateMany(changes);setError("");setNotice(changes.length+" celdas pegadas. Revisa y guarda la revisión.");
  }catch(e){setError(message(e));}
 }
 function formatSelected(format:CellFormat){if(selected)mutate({cell:selected,format});}
 const onMatrix=tab==="matrices";
 const roleRows=new Set(cargo ? (roleIndex[cargo]?.[matrix] || []) : []);
 const editableEntries=(grid?.cells||[]).filter(cell=>!cell.calculated&&!cell.formula
  &&cell.type!=="n"&&cell.value.trim()&&!mergeMap.hidden.has(cell.cell)&&!mergeMap.locked.has(cell.cell)
  &&(!onMatrix||roleRows.has(cell.row)));
 const visibleEntries=editableEntries.filter(cell=>searchable(cell.cell+" "+cell.value+" "+(edits[cell.cell]?.value??"")).includes(searchable(textQuery.trim())));
 const editCount=Object.keys(edits).length;
 const emptyEdits=editableEntries.filter(cell=>edits[cell.cell]?.value!==undefined&&!String(edits[cell.cell].value).trim());
 const needsReason=editCount>0&&reason.trim().length<10;
 const canSaveEasy=editCount>0&&!needsReason&&!emptyEdits.length&&!busy&&!loading;
 const currentDocument=state?.documents.find(doc=>doc.code===code);
 const documentStatus=state?.publications[code]===current?.id?"Disponible para generar":state?.publications[code]?"Usa una versión anterior":"Sin habilitar";
 const filteredDocuments=(state?.documents||[]).filter(doc=>searchable(titles[doc.code]||doc.code).includes(searchable(documentQuery.trim())));
 const matrixGaps=preventiveAudit?.findings.filter(finding=>finding.severity==="error"&&finding.role===cargo&&finding.matrix===matrix)||[];
 const numberedPage=Math.floor((start-1)/55)+1;
 function goToFinding(finding:MatrixFinding){
  navigate(()=>{
   setTab("matrices");setAdvanced(true);setCargo(finding.role);setMatrix(finding.matrix);setSheet(matrixSheets[finding.matrix]);
   const row=Number(finding.cell.match(/\d+/)?.[0]||2);
   setStart(Math.floor((row-1)/55)*55+1);setJump(finding.cell);
   if(/^[A-Z]{1,3}[1-9]\d*$/.test(finding.cell))pendingFocus.current={sheet:matrixSheets[finding.matrix],cell:finding.cell};
  });
 }
 const easyView=<section className="jw-easy" aria-label={onMatrix?"Editor de matriz":"Editor de formato"} aria-busy={loading}>
  <header className="jw-easy-head">
   <div>
    <div className="jw-editor-context">{onMatrix?"Matriz por cargo":"Formato de documento"}{!onMatrix&&<span className={"jw-document-state "+(state?.publications[code]===current?.id?"ready":"")}>{documentStatus}</span>}</div>
    <h2>{onMatrix?matrixNames[matrix]+(cargo?" · "+cargo:""):titles[code]||sheet}</h2>
    <p>{onMatrix?"Completa los antecedentes de la matriz para el cargo seleccionado.":"Edita los textos de la plantilla. El nombre, RUT y demás datos de una persona se completan en su expediente."}</p>
   </div>
   <div className="jw-format-actions">
    {!onMatrix&&<button type="button" onClick={()=>document.getElementById("jw-format-preview")?.focus()}><Eye size={16}/> Ir a vista previa</button>}
    {!onMatrix&&onDesign&&<button type="button" disabled={busy||dirty||loading} onClick={()=>navigate(()=>onDesign(code))}><Layers3 size={16}/> Diseñar formatos</button>}
   </div>
  </header>
  {onMatrix&&!!matrixGaps.length&&<div className="jw-review-block" role="status"><CircleAlert size={18}/><div>
   <strong>{matrixGaps.length} {matrixGaps.length===1?"pendiente en esta matriz":"pendientes en esta matriz"}</strong>
   <ul>{matrixGaps.map((finding,index)=><li key={finding.cell+index}><button type="button" disabled={busy||dirty||loading} onClick={()=>goToFinding(finding)}>{finding.cell} · {finding.message}</button></li>)}</ul>
  </div></div>}
  {!onMatrix&&formatReview[code]&&<details className="javiera-content-review"><summary>Qué revisar en el contenido</summary><p>{formatReview[code]}</p></details>}
  <div className="jw-format-content">
   <div className="jw-section-heading">
    <div><h3>{onMatrix?"Antecedentes editables":"Textos de la plantilla"}</h3>
    {!!grid&&!loading&&(!onMatrix||!!cargo)&&<p>{editableEntries.length} {editableEntries.length===1?"texto editable":"textos editables"} en esta página</p>}</div>
    {!!editableEntries.length&&!loading&&<label className="jw-search"><span className="jw-sr">Buscar texto en esta página</span><Search size={17}/><input type="search" value={textQuery} onChange={e=>setTextQuery(e.target.value)} placeholder="Buscar en esta página"/></label>}
   </div>
   {loading?<p role="status">Abriendo contenido…</p>:onMatrix&&!cargo?<div className="jw-format-empty">Elige un cargo para ver sus antecedentes y pendientes.</div>:!grid?<div className="jw-format-empty">No se pudo abrir el contenido de esta hoja.</div>:visibleEntries.length?
    <div className="jw-easy-fields">{visibleEntries.map(cell=>{
     const value=String(edits[cell.cell]?.value??cell.value),empty=emptyEdits.includes(cell),changed=value!==cell.value;
     const name=textLabel(cell.value),id="jw-format-"+cell.cell,description=id+"-state";
     return <div className={"jw-text-card"+(cell.value.length>140?" full":"")+(empty?" missing":changed?" changed":"")} key={cell.cell}>
      <div className="jw-text-card-title"><label htmlFor={id}>{name}</label></div>
      <textarea id={id} rows={Math.max(2,Math.min(7,Math.ceil(cell.value.length/76)))} value={value}
       onChange={e=>mutate({cell:cell.cell,value:e.target.value})} disabled={busy}
       aria-invalid={empty||undefined} aria-describedby={changed?description:undefined}/>
      {changed&&<div className="jw-text-card-footer"><span id={description}>{empty?"Texto vacío. Complétalo o restáuralo.":"Modificado"}</span>
       <button type="button" disabled={busy} onClick={()=>{const next={...edits};delete next[cell.cell];setEditHistory(old=>[...old.slice(0,cursor+1),next]);setCursor(cursor+1);}}>Restaurar texto</button>
      </div>}
     </div>;
    })}</div>:<div className="jw-format-empty">{textQuery?"No hay coincidencias en esta página.":"Esta página no tiene textos editables. Puedes revisar las fórmulas desde Administración avanzada."}</div>}
   {!!grid&&(!onMatrix||!!cargo)&&grid.last_row>55&&<div className="jw-easy-pages">
    <span>Página {numberedPage} de {Math.ceil(grid.last_row/55)} · Filas {start}–{Math.min(start+54,grid.last_row)}</span>
    <button type="button" disabled={start===1||dirty||busy||loading} onClick={()=>setStart(Math.max(1,start-55))}><ChevronLeft size={15}/> Anterior</button>
    <button type="button" disabled={start+55>grid.last_row||dirty||busy||loading} onClick={()=>setStart(start+55)}>Siguiente <ChevronRight size={15}/></button>
   </div>}
  </div>
  {!onMatrix&&<section id="jw-format-preview" tabIndex={-1} className="jw-easy-preview" aria-label="Vista previa PDF">
   <div><h3>Comprobar el PDF</h3><p>{dirty?"Guarda o descarta los cambios para comprobar el formato.":dossiers.length?"Usa un expediente guardado para comprobar el texto, los datos y la impresión.":"Guarda un expediente en Javiera para comprobar este formato con sus datos."}</p></div>
   {!!dossiers.length&&<div className="jw-preview-controls"><label>Expediente<select aria-label="Expediente" value={dossier} onChange={e=>{setDossier(e.target.value);setPreview(null);}} disabled={busy}>
    <option value="">Seleccionar expediente</option>{dossiers.map(item=><option key={item.id} value={item.id}>{[item.worker_name,item.employer_name].filter(Boolean).join(" · ")||"Expediente "+item.id.slice(0,8)} · rev. {item.revision}</option>)}
   </select></label><button type="button" disabled={!dossier||busy||dirty||loading||!currentDocument} onClick={()=>void action(async()=>{
    setPreviewError("");setPreview(null);
    try{
     const url=await fetchPdf("/"+current?.id+"/preview",{code,dossier_id:dossier});
     setPreview({url,key:previewKey});
    }catch(error){setPreviewError(message(error));}
   })}><Eye size={16}/> Generar vista previa</button></div>}
   {previewError&&<div className="jw-error" role="alert"><CircleAlert size={17}/>{previewError}</div>}
   {!dirty&&preview?.key===previewKey&&<a href={preview.url} target="_blank" rel="noopener noreferrer"><FileText size={16}/> Abrir PDF generado</a>}
  </section>}
  <div className={"jw-easy-save"+(dirty?" pending":"")}>
   <div className="jw-save-status" aria-live="polite">
    {dirty?<CircleAlert size={17}/>:<Check size={17}/>}
    <div><strong>{dirty?editCount+" "+(editCount===1?"cambio sin guardar":"cambios sin guardar"):"Sin cambios pendientes"}</strong>
     {emptyEdits.length>0&&<p>{emptyEdits.length} {emptyEdits.length===1?"texto quedó vacío":"textos quedaron vacíos"}. Completa o restaura los campos marcados.</p>}
     {emptyEdits.length>0&&textQuery&&<button type="button" onClick={()=>setTextQuery("")}>Quitar filtro para revisar</button>}
    </div>
   </div>
   {dirty&&<>
    <label>Motivo del cambio <input value={reason} onChange={e=>setReason(e.target.value)} placeholder="Ej. Actualizar el horario del contrato"
     aria-describedby="jw-reason-help" required disabled={busy}/><small id="jw-reason-help">{needsReason?"Faltan "+(10-reason.trim().length)+" caracteres.":"Se guardará en el historial."}</small></label>
    <div className="jw-save-actions"><button type="button" disabled={busy} onClick={()=>{clear();setSelected("");setInput("");}}>Descartar</button>
    <button type="button" className="jw-primary" disabled={!canSaveEasy} onClick={()=>void save()}><Save size={16}/> Guardar revisión</button></div>
   </>}
  </div>
 </section>;
 const gridView=<fieldset disabled={busy||loading||!grid} className="jw-editor" aria-busy={loading}>
  <div className="jw-editor-heading"><div><span className="jw-overline">HOJA ORIGINAL</span><h2>{sheet.trim()}</h2></div><span className="jw-tag">{dirty?"Cambios sin guardar":"Revisión "+(current?.revision||1)}</span></div>
  <div className="jw-toolbar"><button disabled={!cursor||busy||inputDirty} onClick={()=>setCursor(cursor-1)} title="Deshacer" aria-label="Deshacer"><Undo2 size={16}/></button><button disabled={cursor===editHistory.length-1||busy||inputDirty} onClick={()=>setCursor(cursor+1)} title="Rehacer" aria-label="Rehacer"><Redo2 size={16}/></button><span className="jw-toolbar-divider"/><span><i className="jw-dot editable"/> Editable</span><span><i className="jw-dot calculated"/> Fórmula</span><span className="jw-grow"/><button disabled={busy||dirty} onClick={()=>void action(async()=>{setGrid(await request<Grid>(path+"/calculate-sheet",{method:"POST",body:JSON.stringify({sheet,start,count:55,dossier_id:dossier||null})}));setNotice("Fórmulas recalculadas por Calc. El Excel maestro conserva su revisión.");})}><RefreshCw size={14}/> Recalcular</button><a href={"/api/v1"+path+"/download"}><Download size={15}/> Excel</a></div>
  <div className="jw-format-toolbar" aria-label="Formato de celda">
   <button aria-label="Negrita" disabled={!selected} aria-pressed={selectedEdit?.format?.bold??grid?.styles[Number(selectedCell?.style||0)]?.fontWeight==="bold"} onClick={()=>formatSelected({bold:!(selectedEdit?.format?.bold??grid?.styles[Number(selectedCell?.style||0)]?.fontWeight==="bold")})}><b>N</b><span className="jw-sr">Negrita</span></button>
   <button aria-label="Cursiva" disabled={!selected} aria-pressed={selectedEdit?.format?.italic??grid?.styles[Number(selectedCell?.style||0)]?.fontStyle==="italic"} onClick={()=>formatSelected({italic:!(selectedEdit?.format?.italic??grid?.styles[Number(selectedCell?.style||0)]?.fontStyle==="italic")})}><i>C</i><span className="jw-sr">Cursiva</span></button>
   <label>Tamaño<input type="number" min="6" max="72" key={selected+cursor} defaultValue={selectedEdit?.format?.font_size||Number(grid?.styles[Number(selectedCell?.style||0)]?.fontSize)||11} disabled={!selected} onBlur={e=>{const n=Number(e.target.value);if(n>=6&&n<=72&&n!==(selectedEdit?.format?.font_size||Number(grid?.styles[Number(selectedCell?.style||0)]?.fontSize)||11))formatSelected({font_size:n});}}/></label>
   <label>Alineación<select disabled={!selected} value={selectedEdit?.format?.align||grid?.styles[Number(selectedCell?.style||0)]?.textAlign||"left"} onChange={e=>formatSelected({align:e.target.value as CellFormat["align"]})}><option value="left">Izquierda</option><option value="center">Centro</option><option value="right">Derecha</option><option value="justify">Justificar</option></select></label>
   <label>Fondo<input type="color" disabled={!selected} value={selectedEdit?.format?.fill_color||String(grid?.styles[Number(selectedCell?.style||0)]?.backgroundColor||"#ffffff")} onChange={e=>formatSelected({fill_color:e.target.value})}/></label>
   <span>Selecciona una celda para editar. Puedes pegar un bloque desde Excel.</span>
  </div>
  <div className="jw-formula-bar"><input className="jw-cell-address" aria-label="Ir a celda" placeholder="A1" value={jump??selected} onChange={e=>setJump(e.target.value.toUpperCase())} onKeyDown={e=>{if(e.key!=="Enter")return;e.preventDefault();const ref=jump??selected;if(!/^[A-Z]{1,3}[1-9]\d{0,5}$/.test(ref)){setError("Indica una celda válida, por ejemplo B12.");return;}const target=address(ref);if(target.col>maxCol){setError("La columna está fuera de la cuadrícula visible.");return;}const page=Math.floor((target.row-1)/55)*55+1;if(page!==start){navigate(()=>{setStart(page);setJump(null);});return;}document.querySelector<HTMLTextAreaElement>('[data-cell="'+ref+'"]')?.focus();setJump(null);}}/><b>ƒx</b><input aria-label="Contenido de la celda seleccionada" value={input} disabled={!selected||!!selectedCell?.formula&&!formulaMode} onChange={e=>{setInput(e.target.value);setInputDirty(true);}} onKeyDown={e=>{if(e.key==="Enter"&&selected)applyInput();}}/>
   {selectedCell?.formula&&!formulaMode?<><button onClick={()=>setClauseDraft(selectedEdit?.formula||selectedCell.formula||"")}>Editar texto</button><button onClick={()=>{setFormulaMode(true);setInput("="+(selectedEdit?.formula||selectedCell.formula));}}>Fórmula</button></>:<button disabled={!selected} onClick={applyInput}><Check size={15}/><span className="jw-sr">Aplicar contenido</span></button>}</div>
  {inputDirty&&<p className="jw-input-pending" role="status">Contenido pendiente: presiona Enter o Aplicar contenido para incluirlo en la revisión.</p>}
  {clauseDraft!==null&&<section className="jw-clause-editor" aria-label="Edición de cláusulas"><h3>Editar el texto del documento</h3><p>Las referencias a empresa, trabajador y matrices se conservan dentro del Excel.</p>{textParts.length?textParts.map((part,index)=><label key={index}>Texto {index+1}<textarea rows={3} value={part[0].slice(1,-1).replaceAll('""','"')} onChange={e=>setClauseDraft(clauseDraft.slice(0,part.index)+'"'+e.target.value.replaceAll('"','""')+'"'+clauseDraft.slice((part.index||0)+part[0].length))}/></label>):<p>Esta fórmula no contiene párrafos editables. Su contenido procede de otra celda o matriz.</p>}<div><button className="jw-primary" disabled={!textParts.length} onClick={()=>{mutate({cell:selected,formula:clauseDraft});setInput('='+clauseDraft);setClauseDraft(null);}}>Aplicar textos</button><button onClick={()=>setClauseDraft(null)}>Cerrar</button></div></section>}
  <div className="jw-grid-scroll" onKeyDown={e=>{if(!inputDirty&&(e.ctrlKey||e.metaKey)&&e.key==="z"){e.preventDefault();setCursor(v=>e.shiftKey?Math.min(editHistory.length-1,v+1):Math.max(0,v-1));}}}>
   {loading?<div className="jw-loading"><RefreshCw size={22}/> Abriendo la hoja original…</div>:grid&&<table className="jw-grid" aria-label={"Excel: "+sheet.trim()}><colgroup><col style={{width:36}}/>{Array.from({length:maxCol},(_,i)=>{const d=grid.columns.find(c=>Number(c.min)<=i+1&&Number(c.max)>=i+1);return <col key={i} style={{width:Math.min(340,Math.max(95,Number(d?.width||16)*7))}}/>;})}</colgroup><thead><tr><th/>{Array.from({length:maxCol},(_,i)=><th key={i}>{columnName(i+1)}</th>)}</tr></thead><tbody>
    {rows.map(row=><tr key={row}><th scope="row">{row}</th>{Array.from({length:maxCol},(_,i)=>{const coordinate=columnName(i+1)+row;if(mergeMap.hidden.has(coordinate))return null;const cell=cellMap.get(coordinate),merge=mergeMap.map.get(coordinate),edit=edits[coordinate],computed=!!cell?.formula;const value=edit?.value!==undefined?String(edit.value):cell?.value||"";return <td key={coordinate} rowSpan={merge?.rows} colSpan={merge?.cols} className={(computed?"jw-calculated ":"")+(edit?"jw-modified ":"")+(selected===coordinate?"jw-selected":"")} style={{...grid.styles[Number(cell?.style||0)],...formatCss(edit?.format)}}>
      <textarea data-cell={coordinate} onPaste={e=>{const text=e.clipboardData.getData("text/plain");if(!computed&&(text.includes("\t")||text.includes("\n"))){e.preventDefault();pasteCells(coordinate,text);}}} aria-label={(computed?"Fórmula ":"Celda ")+coordinate} title={computed?"Celda calculada. Usa la barra de fórmulas para modificar su cálculo.":"Editar contenido"} readOnly={computed||mergeMap.locked.has(coordinate)} value={mergeMap.locked.has(coordinate)?"Continuación de celda combinada":value||computed&&"ƒx · Se recalcula al generar"||""} style={{height:Math.min(400,Math.max(30,Number(grid.heights[String(row)]||24)*1.25))}} onFocus={e=>{if(mergeMap.locked.has(coordinate))return;if(inputDirty){setError("Aplica el contenido pendiente con Enter o el botón Aplicar antes de cambiar de celda.");e.target.blur();return;}setSelected(coordinate);setFormulaMode(false);setInput(edit?.formula?"="+edit.formula:computed?"="+cell?.formula:value);}} onChange={e=>{const value=e.target.value;mutate({cell:coordinate,value:cell?.type==="n"&&/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value)?Number(value):value});setInput(value);}}/>
     </td>;})}</tr>)}
   </tbody></table>}
  </div>
  <div className="jw-sheet-footer"><span><FileSpreadsheet size={14}/>{grid?.name.trim()||sheet.trim()}</span><div><button disabled={start===1||dirty||loading} onClick={()=>setStart(Math.max(1,start-55))}>Anterior</button><span>Filas {start}–{Math.min(start+54,grid?.last_row||start)}</span><button disabled={!grid||start+55>grid.last_row||dirty||loading} onClick={()=>setStart(start+55)}>Siguiente</button></div></div>
  <div className="jw-save-area"><label>Motivo de la revisión<input value={reason} onChange={e=>setReason(e.target.value)} placeholder="Describe el cambio para el historial"/></label><button className="jw-primary" disabled={!Object.keys(edits).length||clauseDraft!==null||inputDirty||reason.trim().length<10||busy} onClick={()=>void save()}><Save size={16}/>{busy?"Guardando…":"Guardar revisión"}</button>{dirty&&<button disabled={busy} onClick={()=>{clear();setSelected("");setInput("");}}>Descartar cambios</button>}</div>
  <details className="jw-format"><summary>Ajustar formato de la celda seleccionada</summary><div><label>Copiar estilo de otra celda<input placeholder="Por ejemplo A2" disabled={!selected} onBlur={e=>{if(selected&&/^[A-Z]{1,3}[1-9]\d*$/.test(e.target.value))mutate({cell:selected,style_from:e.target.value});}}/></label><label>Alto de la fila (pt)<input type="number" min="10" max="409" disabled={!selected} onBlur={e=>{const n=Number(e.target.value);if(selected&&n>=10&&n<=409)mutate({cell:selected,row_height:n});}}/></label></div></details>
 </fieldset>;
 return <main className="jw-app" onKeyDown={e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="s"){e.preventDefault();if(!busy&&Object.keys(edits).length&&reason.trim().length>=10&&clauseDraft===null&&!inputDirty&&(advanced||!emptyEdits.length))void save();else setError("Completa los textos marcados y el motivo del cambio antes de guardar.");}}}>
  <header className="jw-header"><button className="jw-back" onClick={()=>navigate(onBack)}><ArrowLeft size={17}/> Volver a GALANT</button><div className="jw-title"><small>GALANT · PROYECTO JAVIERA</small><h1>Documentos y matrices</h1><p>Modifica textos y datos. El Excel conserva fórmulas, imágenes y formatos.</p></div><span className="jw-version">v{releaseVersion}</span></header>
  <nav className="jw-tabs" aria-label="Configuración de Javiera">{([["templates",FileText,"Documentos"],["matrices",Layers3,"Matrices y cargos"],["versions",History,"Administración avanzada"]] as const).map(([id,Icon,title])=><button key={id} className={tab===id?"active":""} aria-current={tab===id?"page":undefined} onClick={()=>navigate(()=>{setAdvanced(false);setTab(id);if(id==="templates"){setSheet(state?.documents.find(d=>d.code===code)?.sheet||"Contrato Imprimible");setStart(1);}if(id==="matrices"){setSheet(matrixSheets[matrix]);setStart(Math.max(1,(roleIndex[cargo]?.[matrix]?.[0]||2)-1));}})}><Icon size={17}/>{title}</button>)}</nav>
  {error&&<div className="jw-error" role="alert">{error}{!grid&&current&&<button disabled={busy||loading} onClick={()=>setReloadKey(n=>n+1)}>Reintentar abrir hoja</button>}</div>}{notice&&<div className="jw-success" role="status"><Check size={17}/>{notice}</div>}
  {conflict&&<section className="jw-conflict" role="status"><p>La revisión cambió mientras editabas. Tus cambios siguen aquí. Guarda una copia antes de abrir la revisión actual.</p><button onClick={downloadDraft}>Guardar copia de mis cambios</button><button disabled={busy} onClick={()=>void action(async()=>{clear();await refresh();setReloadKey(n=>n+1);setNotice("Revisión actual abierta. Revisa la copia de los cambios si la descargaste.");})}>Descartar cambios y abrir revisión actual</button></section>}
  {!state?<div className="jw-empty">Cargando el espacio de trabajo…</div>:!current?<section className="jw-empty"><div className="jw-empty-icon"><FileSpreadsheet size={34}/></div><h2>Comienza con tu Excel maestro</h2><p>Importa <b>galant proyect.xlsx</b> para conservar sus hojas, fórmulas y diseños originales. Los documentos generados comenzarán vacíos.</p><label className="jw-upload jw-primary"><Upload size={17}/>{busy?"Importando…":"Importar Excel maestro"}<input type="file" accept=".xlsx" disabled={busy} onChange={e=>{const f=e.target.files?.[0];if(f)void upload(f);e.target.value="";}}/></label><small>Archivo privado · hasta 12 MB · sin macros</small></section>:
  <>
   <div className="jw-summary"><div><span className="jw-excel-mark"><FileSpreadsheet size={20}/></span><div><strong>Excel maestro</strong><small>Revisión {current.revision} · {current.inventory.sheet_count} hojas</small></div></div>
    {tab!=="matrices"&&preventiveAudit&&(preventiveAudit.blocking_count>0||preventiveAudit.warning_count>0)&&
     <button type="button" className="jw-audit-link" onClick={()=>chooseMatrix(matrix,cargo)} disabled={dirty||busy||loading}><CircleAlert size={15}/>{preventiveAudit.blocking_count?preventiveAudit.blocking_count+" pendientes en matrices":preventiveAudit.warning_count+" observaciones en matrices"}</button>}
   </div>
   {tab==="matrices"&&preventiveAudit&&preventiveAudit.findings.length>0&&<details className="jw-audit-details">
    <summary>{preventiveAudit.blocking_count} pendientes · {preventiveAudit.warning_count} observaciones · {preventiveAudit.roles_total} cargos revisados</summary>
    <ul>{preventiveAudit.findings.map((finding,i)=><li key={finding.role+finding.cell+i}><button type="button" onClick={()=>goToFinding(finding)} disabled={busy||dirty||loading}><span>{finding.severity==="error"?"Pendiente":"Observación"}</span> {finding.role} · {finding.cell} · {finding.message}</button></li>)}</ul>
   </details>}
   {tab==="templates"&&<>
    <div className="jw-workspace jw-simplified"><aside className="jw-documents jw-format-nav" aria-label="Elegir documento"><div className="jw-side-title">Documentos <span>{state.documents.length}</span></div>
      <label className="jw-search"><span className="jw-sr">Buscar documento</span><Search size={16}/><input type="search" value={documentQuery} onChange={e=>setDocumentQuery(e.target.value)} placeholder="Buscar documento"/></label>
      <label className="jw-mobile-documents">Documento<select aria-label="Documento" value={code} onChange={e=>chooseDoc(e.target.value)} disabled={busy||loading}>{state.documents.map(doc=><option key={doc.code} value={doc.code}>{titles[doc.code]||doc.code}</option>)}</select></label>
      {!filteredDocuments.length&&<p className="jw-doc-none">No hay documentos que coincidan.</p>}
      {filteredDocuments.map(doc=><button key={doc.code} aria-current={code===doc.code?"true":undefined} className={code===doc.code?"chosen":""} onClick={()=>chooseDoc(doc.code)}><FileText size={17}/><span>{titles[doc.code]||doc.code}<small>{state.publications[doc.code]===current.id?"Disponible para generar":state.publications[doc.code]?"Usa una versión anterior":"Sin habilitar"}</small></span></button>)}
      {advanced&&<div className="jw-aux"><label>Hoja del Excel<select value={sheet} onChange={e=>navigate(()=>{setSheet(e.target.value);setStart(1);})}>{current.inventory.sheets.map(s=><option key={s.name}>{s.name}</option>)}</select></label></div>}
    </aside>{advanced?<div className="jw-advanced-wrap"><button type="button" onClick={()=>{if(!dirty)setAdvanced(false);else setError("Guarda o descarta los cambios antes de salir.");}}><ArrowLeft size={15}/> Volver al editor sencillo</button>{gridView}</div>:easyView}</div>
   </>}
   {tab==="matrices"&&<><section className="jw-matrix-heading"><div><h2>Información del cargo y sus matrices</h2><p>Selecciona un cargo y modifica sus datos; las fórmulas y relaciones se conservarán.</p></div><label>Cargo o especialidad<select aria-label="Cargo o especialidad" value={cargo} onChange={e=>{const role=e.target.value;navigate(()=>{setCargo(role);setSheet(matrixSheets[matrix]);setStart(Math.max(1,(roleIndex[role]?.[matrix]?.[0]||2)-1));});}}><option value="">Todos los cargos</option>{Object.keys(roleIndex).sort().map(role=><option key={role}>{role}</option>)}</select></label></section><div className="jw-workspace"><aside className="jw-documents"><div className="jw-side-title">MATRICES ORIGINALES</div>{Object.keys(matrixSheets).map(kind=><button key={kind} className={matrix===kind?"chosen":""} onClick={()=>chooseMatrix(kind)}><Layers3 size={17}/><span>{matrixNames[kind]}<small>{cargo?(roleIndex[cargo]?.[kind]?.length||0)+" filas vinculadas":matrixSheets[kind]}</small></span></button>)}<p className="jw-side-note">Se utiliza la clave exacta del cargo en el Excel. Mantén los antecedentes técnicos y preventivos correctos.</p></aside>{advanced?<div className="jw-advanced-wrap"><button type="button" onClick={()=>{if(!dirty)setAdvanced(false);else setError("Guarda o descarta los cambios antes de salir.");}}><ArrowLeft size={15}/> Volver al editor sencillo</button>{gridView}</div>:easyView}</div></>}
   {tab==="versions"&&<div className="jw-settings">
    <section className="jw-panel jw-wide"><h2><Settings2 size={20}/> Herramientas del archivo maestro</h2><p>Consulta celdas, fórmulas y ajustes de impresión de la plantilla publicada.</p>
     <button type="button" disabled={busy||loading} onClick={()=>navigate(()=>{setTab("templates");setAdvanced(true);setSheet(state.documents.find(doc=>doc.code===code)?.sheet||sheet);setStart(1);})}><FileSpreadsheet size={16}/> Abrir cuadrícula del maestro</button>
    </section>
    <section className="jw-panel"><h2><ShieldCheck size={20}/> Documentos y pruebas</h2><p>Los formatos del Excel maestro quedan disponibles automáticamente. GALANT verifica cada PDF antes de emitirlo.</p><div className="jw-two"><label>Expediente para vista previa<select aria-label="Expediente para vista previa" value={dossier} onChange={e=>setDossier(e.target.value)}><option value="">Selecciona un expediente guardado</option>{dossiers.map(d=><option value={d.id} key={d.id}>Expediente {d.id.slice(0,8)} · revisión {d.revision}</option>)}</select></label><label>Documento<select value={code} onChange={e=>setCode(e.target.value)}>{state.documents.map(d=><option value={d.code} key={d.code}>{titles[d.code]}</option>)}</select></label></div><button disabled={!dossier||busy} onClick={()=>void action(async()=>{await openPdf("/"+current.id+"/preview",{code,dossier_id:dossier});setValidations(await request<Validation[]>(path+"/validations"));setNotice("Vista previa generada y recálculo comprobado. El formato está disponible sin aprobación adicional.");})}><Eye size={16}/> Comprobar PDF</button>
     <div className="jw-publish" aria-live="polite">
       <h3>PDF verificados automáticamente</h3>
       {validations.length===0?<p>Los PDF se comprueban al generar una vista previa o emitir un documento. No necesitas aprobar formatos nuevamente.</p>:
         validations.map(v=><p key={v.code}><b>{titles[v.code]}</b> · {v.result.pages} páginas · {v.result.formulas_checked} fórmulas comprobadas</p>)}
     </div>
    </section>
    <section className="jw-panel"><h2><History size={20}/> Historial del Excel</h2><p>Restaurar crea una revisión nueva. Los documentos emitidos conservan su versión original.</p>{revisions.map(r=><div className="jw-revision" key={r.id}><div><strong>Revisión {r.revision}</strong><small>{new Date(r.created_at).toLocaleString("es-CL")}</small><p>{r.reason}</p><code title={r.sha256}>SHA256 {r.sha256.slice(0,16)}…</code></div>{r.id===current.id?<span className="jw-tag">Actual</span>:<button disabled={busy} onClick={()=>void action(async()=>{await request("/javiera/workbook/"+r.id+"/restore",{method:"POST",body:JSON.stringify({expected_revision:current.revision,reason:"Restauración administrativa de la revisión "+r.revision})});clear();await refresh();setNotice("Versión recuperada como nueva revisión pendiente de publicación.");})}>Restaurar</button>}</div>)}<details><summary>Inventario técnico verificable</summary><div className="jw-inventory">{current.inventory.sheets.map(s=><p key={s.name}><b>{s.name}</b> · {s.formulas} fórmulas · {s.merged.length} combinaciones · {s.print_areas.length} áreas de impresión</p>)}</div></details><div className="jw-engine"><Settings2 size={16}/>{state.engine.name} · {state.engine.available?"Disponible":"Pendiente de instalación"}</div><label className="jw-upload"><Upload size={16}/> Importar otro Excel como revisión nueva<input type="file" accept=".xlsx" disabled={busy} onChange={e=>{const f=e.target.files?.[0];if(f)void upload(f);e.target.value="";}}/></label></section>
    <section className="jw-panel jw-reset"><h2><RefreshCw size={20}/> Empezar con documentos vacíos</h2><p>Archiva los expedientes y PDF anteriores de Javiera después de crear y verificar un respaldo. Conserva las empresas, trabajadores, obras y los documentos sujetos a conservación.</p><button disabled={busy} onClick={()=>void action(async()=>{setPlan(await request<Plan>("/javiera/workbook/reset/plan"));})}>Preparar limpieza de Javiera</button>{plan&&<div className="jw-reset-plan"><p><b>{plan.counts.dossier} expedientes · {plan.counts.issue} PDF generados · {plan.counts.history} documentos anteriores</b></p><p>La operación es reversible y afecta exclusivamente a Javiera.</p><label>Motivo del reinicio<input value={resetReason} onChange={e=>setResetReason(e.target.value)} placeholder="Por ejemplo: comenzar con el nuevo Excel maestro"/></label><button disabled={busy||resetReason.trim().length<10} onClick={()=>void action(async()=>{const result=await request<{backup_sha256:string}>("/javiera/workbook/reset/execute",{method:"POST",body:JSON.stringify({plan_sha256:plan.sha256,reason:resetReason})});setPlan(null);setResets(await request<Reset[]>("/javiera/workbook/reset/history"));setDossiers([]);setDossier("");await refresh();setNotice("Javiera reiniciada. Respaldo verificado: "+result.backup_sha256.slice(0,20)+"…");})}>Respaldar y vaciar documentos de Javiera</button></div>}{resets.map(r=><div className="jw-revision" key={r.id}><div><strong>Reinicio {new Date(r.created_at).toLocaleDateString("es-CL")}</strong><small>Respaldo SHA256 {r.sha256.slice(0,16)}…</small></div><button disabled={r.restored||busy} onClick={()=>void action(async()=>{await request("/javiera/workbook/reset/"+r.id+"/restore",{method:"POST"});setResets(await request<Reset[]>("/javiera/workbook/reset/history"));await refresh();setNotice("Expedientes y documentos anteriores restaurados.");})}>{r.restored?"Restaurado":"Restaurar documentos"}</button></div>)}</section>

   </div>}
  </>}
  <footer className="jw-footer"><ShieldCheck size={14}/> Archivos privados por organización. Generar un PDF no registra firmas, recepciones ni capacitaciones.</footer>
 </main>;
}
