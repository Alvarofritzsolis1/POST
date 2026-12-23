import JavieraWording from "./JavieraWording";
import {parseIRLTable,IRL_TABLE_HEADERS} from "./javiera-irl-clipboard";
import {useState,useEffect,useRef} from "react";
import {ClipboardPaste, Plus} from "lucide-react";
import {type Catalog,type Block,type Content,pasteTable,textBlock,tableBlock} from "./javiera-studio-types";

export default function JavieraStudioLayout({onField,suggestions,config,templateRole,content,onChange:commit,allowFields=false,requiredSections=[]}:{onField?:(key:string)=>void;suggestions?:string[];config?:Catalog;templateRole?:string;content:Content;onChange:(next:Content)=>void;allowFields?:boolean;requiredSections?:string[]}){
  const [paste,setPaste]=useState<{index:number;value:string;append:boolean}|null>(null);
  const [error,setError]=useState("");
  const dialog=useRef<HTMLDialogElement>(null);
  const [history,setHistory]=useState<{past:Content[];future:Content[]}>({past:[],future:[]});
  const pasting=!!paste;
  const isIRLTable=(b:Block)=>config?.code==="irl"&&b.kind==="table"&&b.rows[0]?.join("|")===IRL_TABLE_HEADERS.join("|");
  useEffect(()=>{
    const node=dialog.current;
    if(pasting&&node&&!node.open)node.showModal();
    return()=>node?.close();
  },[pasting]);
  const onChange=(next:Content)=>{
    setHistory(h=>({past:[...h.past.slice(-39),content],future:[]}));
    commit(next);
  };
  const restore=(undo:boolean)=>{
    const {past,future}=history;
    const next=undo?past[past.length-1]:future[future.length-1];
    if(!next||paste)return;
    setHistory(undo?{past:past.slice(0,-1),future:[...future,content]}:
                    {past:[...past,content],future:future.slice(0,-1)});
    // Each layout is mounted for one draft and unmounts before data entry.
    commit(next);
  };
  const section=(block:Block)=>block.section||(requiredSections.includes(block.title)?block.title:"");
  const missing=requiredSections.filter(name=>!content.blocks.some(b=>section(b)===name));
  const empty=(block:Block)=>block.kind==="text"?!block.text.trim():!block.rows.slice(1).some(row=>row.some(cell=>cell.trim()));
  const pendingBlocks=content.blocks.filter(block=>!!section(block)&&empty(block)).length;
  const edit=(i:number,p:Partial<Block>)=>onChange({...content,blocks:content.blocks.map((b,j)=>
    i===j?{...b,...(section(b)?{section:section(b)}:{}),...p}:b)});

  const move=(i:number,dir:number)=>{setPaste(null);const blocks=[...content.blocks];const j=i+dir;if(j<0||j>=blocks.length)return;[blocks[i],blocks[j]]=[blocks[j],blocks[i]];onChange({...content,blocks})};
  return <>
    <div className="js-inline" role="group" aria-label="Historial de esta edición">
      <button disabled={!history.past.length||pasting} onClick={()=>restore(true)}>Deshacer</button>
      <button disabled={!history.future.length||pasting} onClick={()=>restore(false)}>Rehacer</button>
      <small>Hasta 40 cambios de diseño en esta edición.</small>
    </div>
    {(missing.length>0||pendingBlocks>0)&&<div className="js-note js-format-pending" role="status">
      <p>{missing.length+pendingBlocks} {(missing.length+pendingBlocks)===1?"apartado obligatorio pendiente":"apartados obligatorios pendientes"}. Completa los campos marcados.</p>
      {missing.map(name=><button key={name} disabled={content.blocks.length>=150}
        onClick={()=>onChange({...content,blocks:[...content.blocks,{...textBlock(),title:name,section:name}]})}>
        Restaurar {name}
      </button>)}
    </div>}
    <div className="js-fields"><label className="js-form-label">Título<input maxLength={220} value={content.title} onChange={e=>onChange({...content,title:e.target.value})}/></label><label className="js-form-label">Encabezado<input maxLength={300} value={content.header} onChange={e=>onChange({...content,header:e.target.value})}/></label></div>
    {config&&<JavieraWording onField={onField} suggestions={suggestions} config={config} content={content} onChange={onChange} templateRole={templateRole}/>}
    {allowFields&&<section className="js-block"><h3>Datos adicionales que deberá completar el usuario</h3><p className="js-muted">Los datos existentes del tipo documental se conservan. Puedes añadir campos propios, obligatorios u opcionales.</p>{(content.extra_fields||[]).map((f,i)=><div className="js-inline" key={f.key}><input aria-label={"Nombre del dato "+(i+1)} aria-invalid={!f.label.trim()} style={{flex:1}} maxLength={120} value={f.label} onChange={e=>onChange({...content,extra_fields:(content.extra_fields||[]).map((x,j)=>i===j?{...x,label:e.target.value}:x)})}/><select aria-label={"Tipo del dato "+(i+1)} style={{width:"auto"}} value={f.type} onChange={e=>onChange({...content,extra_fields:(content.extra_fields||[]).map((x,j)=>i===j?{...x,type:e.target.value}:x)})}><option value="text">Texto</option><option value="textarea">Texto largo</option><option value="date">Fecha</option><option value="month">Mes</option></select><label className="js-checkbox"><input type="checkbox" checked={f.required!==false} onChange={e=>onChange({...content,extra_fields:(content.extra_fields||[]).map((x,j)=>i===j?{...x,required:e.target.checked}:x)})}/> Obligatorio</label><button className="danger" aria-label={"Quitar dato "+f.label} onClick={()=>{
      if(content.values[f.key]&&!window.confirm("¿Quitar el dato y su valor del borrador?"))return;
      const values={...content.values};delete values[f.key];
      onChange({...content,values,extra_fields:(content.extra_fields||[]).filter((_,j)=>i!==j)});
    }}>Quitar</button></div>)}
    <button style={{marginTop:10}} disabled={(content.extra_fields||[]).length>=40} onClick={()=>onChange({...content,extra_fields:[...(content.extra_fields||[]),{key:"custom."+crypto.randomUUID().replaceAll("-","_"),label:"Nuevo dato",type:"text",required:true}]})}><Plus size={14}/> Agregar dato</button></section>}
    {content.blocks.map((b,i)=><section className={"js-block"+(section(b)&&empty(b)?" js-format-empty-block":"")} key={i}>
      {section(b)&&<p>{empty(b)?"Falta contenido · ":"Obligatorio · "}{section(b)}</p>}
      <div className="js-block-header"><input aria-label={"Título apartado "+(i+1)} maxLength={220} value={b.title} onChange={e=>edit(i,{title:e.target.value})}/><button aria-label={"Subir apartado "+(i+1)} disabled={i===0} onClick={()=>move(i,-1)}>↑</button><button aria-label={"Bajar apartado "+(i+1)} disabled={i===content.blocks.length-1} onClick={()=>move(i,1)}>↓</button><button className="danger" disabled={!!section(b)} aria-label={"Quitar apartado "+(i+1)} onClick={()=>{if(!section(b)&&window.confirm("¿Quitar este apartado?")){setPaste(null);onChange({...content,blocks:content.blocks.filter((_,j)=>i!==j)})}}}>Quitar</button></div>
      {b.kind==="text"?<textarea aria-label={b.title||"Contenido"} maxLength={45000} rows={Math.min(18,Math.max(4,Math.ceil(b.text.length/105)))} value={b.text} placeholder="Pega o escribe el contenido…" onChange={e=>edit(i,{text:e.target.value})}/>:<><div className="js-table-wrap"><table aria-label={b.title||"Tabla "+(i+1)}><tbody>{b.rows.map((row,r)=><tr key={r}>{row.map((cell,c)=><td key={c}><textarea aria-label={"Tabla "+(i+1)+", fila "+(r+1)+", columna "+(c+1)} rows={2} maxLength={5000} readOnly={r===0&&isIRLTable(b)} value={cell} onChange={e=>edit(i,{rows:b.rows.map((rr,ri)=>ri===r?rr.map((cc,ci)=>ci===c?e.target.value:cc):rr)})}/></td>)}</tr>)}</tbody></table></div><div className="js-inline"><button onClick={()=>{setError("");setPaste({index:i,value:"",append:false})}}><ClipboardPaste size={16}/> Pegar tabla completa</button><button disabled={b.rows.length>=(isIRLTable(b)?197:200)} onClick={()=>edit(i,{rows:[...b.rows,Array(b.rows[0]?.length||1).fill("")]})}>+ Fila</button><button disabled={isIRLTable(b)||!b.rows.length||b.rows[0].length>=12} onClick={()=>edit(i,{rows:b.rows.map(r=>[...r,""])})}>+ Columna</button><button disabled={b.rows.length<=2} onClick={()=>{if(!b.rows[b.rows.length-1].some(v=>v.trim())||window.confirm("¿Eliminar la última fila con su contenido?"))edit(i,{rows:b.rows.slice(0,-1)})}}>− Última fila</button>
        <button disabled={isIRLTable(b)||(b.rows[0]?.length||0)<=1} onClick={()=>{if(!b.rows.some(r=>r[r.length-1]?.trim())||window.confirm("¿Eliminar la última columna con su contenido?"))edit(i,{rows:b.rows.map(r=>r.slice(0,-1))})}}>− Última columna</button></div></>}
    </section>)}
    {paste&&<dialog ref={dialog} aria-label="Pegar filas y columnas" className="js-paste" style={{margin:"auto",width:"min(95vw, 640px)"}} onCancel={()=>setPaste(null)}><strong>Pegar filas y columnas en {content.blocks[paste.index]?.title}</strong><p>Copia los datos desde Excel. {isIRLTable(content.blocks[paste.index])?"Se conservan cuatro columnas y todas las actividades.":"Se sustituye únicamente la tabla seleccionada."}</p>{isIRLTable(content.blocks[paste.index])&&<label className="js-checkbox"><input type="checkbox" checked={paste.append} onChange={e=>setPaste({...paste,append:e.target.checked})}/> Agregar filas sin sustituir las actuales</label>}<textarea autoFocus aria-label="Filas y columnas de la tabla" rows={6} value={paste.value} onChange={e=>setPaste({...paste,value:e.target.value})}/>{error&&<div className="js-error" role="alert">{error}</div>}<div className="js-actions"><button onClick={()=>setPaste(null)}>Cancelar</button><button className="primary" onClick={()=>{try{const block=content.blocks[paste.index];const parsed=isIRLTable(block)?parseIRLTable(paste.value):pasteTable(paste.value);const rows=paste.append?[...block.rows,...parsed.slice(1)]:parsed;if(isIRLTable(block)&&rows.length>197)throw new Error("La matriz supera las 196 actividades imprimibles.");if(window.confirm((paste.append?"¿Agregar ":"¿Reemplazar por ")+(parsed.length-1)+" filas? Puedes deshacer el cambio.")){edit(paste.index,{rows});setPaste(null)}}catch(e){setError(e instanceof Error?e.message:"Tabla inválida")}}}>Aplicar tabla</button></div></dialog>}
    <div className="js-inline"><button disabled={content.blocks.length>=150} onClick={()=>onChange({...content,blocks:[...content.blocks,textBlock()]})}><Plus size={16}/> Apartado</button><button disabled={content.blocks.length>=150} onClick={()=>onChange({...content,blocks:[...content.blocks,tableBlock()]})}><Plus size={16}/> Tabla</button></div><label className="js-form-label">Pie del documento<input maxLength={300} value={content.footer} onChange={e=>onChange({...content,footer:e.target.value})}/></label>
  </>
}
