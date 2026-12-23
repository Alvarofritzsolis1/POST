import {Fragment, useState} from "react";
import type {Catalog, Content} from "./javiera-studio-types";

const names:Record<string,string>={
  declaration:"Constancia de recepción",notice:"Normas de seguridad",intro:"Introducción",employer:"Empleadora",worker:"Trabajador",service:"Funciones",
  hours:"Jornada",pay:"Pago",plazo_fijo:"Plazo fijo",indefinido:"Indefinido",obra_faena:"Obra o faena",
  attendance:"Asistencia",safety:"Seguridad",rules:"Reglamento",additional:"Otros pactos",
  copies:"Ejemplares",original:"Contrato original",transfer:"Traslado",prevention:"Prevención",
  extension:"Prórroga",terms:"Vigencia",recipient:"Destinataria",reason:"Motivo",evidence:"Registros",
  manual:"Instrucciones en papel",coordination:"Coordinación de faena"
};
const normalize=(text:string)=>text.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim();

export default function JavieraWording({onField,suggestions,config,content,onChange,templateRole}:{
  onField?:(key:string)=>void;suggestions?:string[];config:Catalog;content:Content;onChange:(next:Content)=>void;templateRole?:string;
}){
  const [query,setQuery]=useState("");
  const style=content.style||{};
  const changeStyle=(next:Content["style"])=>onChange({...content,style:{...style,...next}});
  const defaults=config.wording||{};
  const labels=Object.fromEntries(config.fields.map(f=>[f.key,f.label]));
  const [group,setGroup]=useState("");
  const entries=Object.entries(defaults).map(([key,text])=>{
    const parts=text.split(/\{\{([a-z_.]+)\}\}/);
    const fields=parts.filter((_,i)=>i%2===1);
    const original=parts.filter((_,i)=>i%2===0);
    const segments=content.wording?.[key]||original;
    const title=key.endsWith("_title");
    const base=key.replace(/_title$/,"");
    const label=key.startsWith("rule.")?"Norma "+(Number(key.split(".")[1])+1):
      key.startsWith("duties.")?"Obligaciones del trabajador":key.startsWith("basis.")?"Marco normativo":
      key.startsWith("signature.")?"Firma · "+text:key.startsWith("column.")?"Columna · "+text:
      key.startsWith("group.")?"Sección · "+text:(title?"Título · ":"")+(names[base]||labels[key]||text);
    const category=/^(sign\.|signature\.|duties\.|declaration$)/.test(key)?"Firmas y recepción":
      /^(rule\.|notice$|basis\.)/.test(key)?"Normas":
      /^(risk\.|product[s]?\.|job\.)/.test(key)?"Puesto y riesgos":
      /^(column\.|manual$)/.test(key)?"Equipos":
      names[base]?"Redacción":"Títulos y datos";
    return {key,label,fields,segments,original,category};
  });
  const groups=[...new Set(entries.map(row=>row.category))];
  const rows=entries.filter(row=>(!group||group===row.category)&&
    normalize([row.label,...row.original,...row.fields.map(k=>labels[k])].join(" ")).includes(normalize(query)));
  function setText(key:string,next?:string[]){
    const wording={...content.wording};
    if(next)wording[key]=next;
    else delete wording[key];
    onChange({...content,wording});
  }
  return <>
    <details className="js-block js-wording">
      <summary>Apariencia del PDF</summary>
      <div className="js-fields">
        {config.code!=="irl"?<>
          <label className="js-form-label">Letra<select value={style.family||""} onChange={e=>changeStyle({family:e.target.value||null})}>
            <option value="">Original</option><option value="serif">Clásica</option><option value="sans-serif">Moderna</option>
          </select></label>
          <label className="js-form-label">Tamaño del texto<select value={style.size||""} onChange={e=>changeStyle({size:Number(e.target.value)||null})}>
            <option value="">Original</option>{[9,10,11,12,13,14].map(n=><option key={n} value={n}>{n} pt</option>)}
          </select></label>
          <label className="js-form-label">Alineación del título<select value={style.align||""} onChange={e=>changeStyle({align:e.target.value||null})}>
            <option value="">Original</option><option value="left">Izquierda</option><option value="center">Centro</option><option value="right">Derecha</option>
          </select></label>
        </>:<p>El IRL ajusta la letra al espacio de cada página. La vista previa requiere la matriz y los apartados completos.</p>}
        <label className="js-form-label">Color de títulos<input type="color" value={style.accent||"#182f42"} onChange={e=>changeStyle({accent:e.target.value})}/></label>
      </div>
      <button onClick={()=>onChange({...content,style:{}})}>Restaurar apariencia</button>
    </details>
    {templateRole!==undefined&&config.equipment&&<section className="js-block">
      <h3>Equipos sugeridos</h3>
      <p>Un equipo por línea. La persona marca lo que recibe en papel.</p>
      <label className="js-form-label">Lista para {templateRole||"todos los cargos"}
        <textarea rows={6} placeholder="Usar sugerencias automáticas por cargo" value={(content.equipment?.length?content.equipment:suggestions||[]).join("\n")}
          onChange={e=>onChange({...content,equipment:e.target.value.split("\n")})}/>
      </label>
      <button onClick={()=>onChange({...content,equipment:[]})}>Usar sugerencias automáticas</button>
    </section>}
    <details className="js-block js-wording">
      <summary>Editar textos, títulos y etiquetas de firma</summary>
      <p>Escribe directamente en los recuadros. {onField?"Toca una etiqueta azul para revisar ese dato.":"Las etiquetas azules se completan al preparar cada borrador."}</p>
      <div className="js-inline" role="group" aria-label="Filtrar por sección">
        {["",...groups].map(value=><button key={value} aria-pressed={group===value}
          className={group===value?"primary":""} onClick={()=>{setQuery("");setGroup(value)}}>{value||"Todo"}</button>)}
      </div>
      <input type="search" aria-label="Buscar texto del formato" placeholder="Buscar, por ejemplo firma" value={query} onChange={e=>setQuery(e.target.value)}/>
      {!rows.length&&<p>Sin coincidencias. Prueba con otra palabra.</p>}
      {rows.map(({key,label,fields,segments,original})=><div className="js-copy-row" key={key}>
        <div className="js-inline"><strong>{label}</strong>
          {content.wording?.[key]&&<button onClick={()=>setText(key)}>Restaurar</button>}
        </div>
        <div className="js-sentence">{segments.map((value,i)=><Fragment key={i}>
          <textarea rows={1} aria-label={label+(fields.length?" · texto "+(i+1):"")}
            placeholder={fields.length?"+":label} maxLength={5000} value={value}
            style={{width:!fields.length||value.length>55?"100%":Math.max(4,value.length+3)+"ch"}}
            onChange={e=>{
              const next=segments.map((s,j)=>i===j?e.target.value:s);
              setText(key,next.every((v,j)=>v===original[j])?undefined:next);
            }}/>
          {fields[i]&&(onField&&labels[fields[i]]?
            <button className="js-auto-field" onClick={()=>onField(fields[i])}>{labels[fields[i]]} ↗</button>:
            <span>{labels[fields[i]]||fields[i]}</span>)}
        </Fragment>)}</div>
      </div>)}
    </details>
  </>;
}
