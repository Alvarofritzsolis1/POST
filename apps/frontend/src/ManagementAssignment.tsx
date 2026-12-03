import {useEffect,useState} from "react";
import {net,change} from "./networkApi";
import {errorText} from "./NetworkUI";

type Assignment = {owner_id:string|null;revision:string;management_hours:number;resident_hours:number};
type Data = {assignment:Assignment|null;eligible:{id:string;name:string}[]};
export default function ManagementAssignment({id}:{id:string}) {
  const [data,setData]=useState<Data|null>(null);
  const [owner,setOwner]=useState("");
  const [management,setManagement]=useState(48);
  const [resident,setResident]=useState(24);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const path="/requirements/"+encodeURIComponent(id)+"/management-assignment";
  function apply(value:Data) {
    setData(value);setOwner(value.assignment?.owner_id??"");
    setManagement(value.assignment?.management_hours??48);setResident(value.assignment?.resident_hours??24);
  }
  useEffect(()=>{let live=true;net<Data>(path).then(value=>{if(live)apply(value);}).catch(e=>{if(live)setError(errorText(e));});return()=>{live=false;};},[path]);
  return <details className="nwc-track"><summary>Responsable y metas de gestión</summary>
    {data && <form className="nwc-trackfields" onSubmit={async e=>{
      e.preventDefault();if(busy)return;const form=e.currentTarget;setBusy(true);setError("");setNotice("");
      try{apply(await change<Data>(path,{owner_id:owner||null,revision:data.assignment?.revision??null,management_hours:management,resident_hours:resident},"PUT"));setNotice("Responsable y metas guardados");window.dispatchEvent(new CustomEvent("galant-network-form-saved",{detail:form}));window.dispatchEvent(new Event("galant-network-changed"));}
      catch(e){setError(errorText(e));}finally{setBusy(false);}
    }}>
      <label>Responsable de gestión<select value={owner} onChange={e=>setOwner(e.target.value)}>
        <option value="">Sin asignar</option>
        {owner&&!data.eligible.some(p=>p.id===owner)&&<option value={owner} disabled>Asignación ya no vigente</option>}
        {data.eligible.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
      </select></label>
      <label>Meta de gestión (horas corridas)<input type="number" min={1} max={720} required value={management} onChange={e=>setManagement(Number(e.target.value))}/></label>
      <label>Meta de decisión de obra (horas corridas)<input type="number" min={1} max={720} required value={resident} onChange={e=>setResident(Number(e.target.value))}/></label>
      <button className="nw-btn" type="submit" disabled={busy}>Guardar responsable y metas</button>
      <p>Metas propuestas: 48 h de gestión y 24 h de decisión de obra. No modifican la fecha límite de la solicitud.</p>
    </form>}
    {notice&&<p role="status">{notice}</p>}{error&&<p role="alert" className="nwc-error">{error}</p>}
  </details>;
}
