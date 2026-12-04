import {useCallback, useEffect, useState, type FormEvent, type ReactNode} from "react";
import {BriefcaseBusiness, Plus, TrendingUp} from "lucide-react";
import {request} from "./api";
import {change, net, type Catalog} from "./networkApi";
import {errorText} from "./NetworkUI";
import {NetworkConfigurationHistory, WorksiteZone} from "./ProjectWorkflowAnalysis";

type Zone = {id:string;name:string;active:boolean};
type Summary = {zones:Zone[];assignments:Record<string,string>;work_states:Record<string,boolean>;users:number;history:number};
const SECTIONS = ["Obras","Zonas","Usuarios y permisos","Historial","Análisis de proyecto"] as const;
export type ConfigurationSection = typeof SECTIONS[number];

export default function NetworkConfiguration({sites, section, select, refresh, openUsers, analysis}:{
  sites:Catalog["sites"]; section:ConfigurationSection; select:(value:ConfigurationSection)=>void;
  refresh:()=>Promise<void>; openUsers?:()=>void; analysis:ReactNode;
}) {
  const [summary,setSummary]=useState<Summary>();
  const [editor,setEditor]=useState<"work"|"zone"|Zone|null>(null);
  const [name,setName]=useState("");
  const [active,setActive]=useState(true);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const load=useCallback(async()=>{
    setSummary(await net<Summary>("/configuration/summary"));
  },[]);
  useEffect(()=>{void load().catch(reason=>setError(errorText(reason)));},[load]);
  const zones=summary?.zones ?? [];
  const figures=[sites.length, summary?.zones.length, summary?.users, summary?.history];
  function edit(value:"work"|"zone"|Zone) {
    setEditor(value);
    setName(typeof value==="object" ? value.name : "");
    setActive(typeof value==="object" ? value.active : true);
    setError("");
  }
  async function save(event:FormEvent) {
    event.preventDefault();
    if (!editor || busy) return;
    setBusy(true);setError("");
    try {
      if (editor==="work") {
        await request("/admin/sites", {method:"POST",body:JSON.stringify({name:name.trim()})});
      } else if (editor==="zone") {
        await change("/configuration/zones",{name:name.trim(),active});
      } else {
        await change("/configuration/zones/"+editor.id,{name:name.trim(),active},"PUT");
      }
      setEditor(null);
      await Promise.all([load(),refresh()]);
    } catch(reason) {setError(errorText(reason));}
    finally {setBusy(false);}
  }
  async function assign(siteId:string, zoneId:string) {
    setBusy(true);setError("");
    try {
      await change("/configuration/sites/"+siteId+"/zone",{zone_id:zoneId},"PUT");
      await Promise.all([load(),refresh()]);
    } catch(reason) {setError(errorText(reason));}
    finally {setBusy(false);}
  }
  async function setWorkStatus(siteId:string, enabled:boolean) {
    setBusy(true);setError("");
    try {
      await change("/configuration/sites/"+siteId+"/status",{active:enabled},"PUT");
      await Promise.all([load(),refresh()]);
    } catch(reason) {setError(errorText(reason));}
    finally {setBusy(false);}
  }
  return <section className="nw-master-settings" aria-labelledby="nw-settings-title">
    <header className="nw-settings-heading"><div><h2 id="nw-settings-title">Configuración Red de Obras</h2>
      <p>Define la estructura, el acceso y los permisos de cada usuario.</p></div><span>Administrador</span></header>
    <nav className="nw-settings-metrics" aria-label="Secciones de configuración">
      {SECTIONS.map((entry,index)=><button type="button" key={entry} aria-pressed={section===entry}
        aria-label={entry} onClick={()=>{select(entry);setEditor(null);setError("");void load().catch(reason=>setError(errorText(reason)));}}>
        <small>{entry}</small>{index<4 ? <strong>{figures[index] ?? "—"}</strong> : <strong><TrendingUp size={17}/> Indicadores</strong>}
      </button>)}
    </nav>
    {error && <p className="nw-error" role="alert">{error}</p>}
    {section==="Obras" && <>
      <div className="nw-settings-heading"><h3>Obras</h3>
        <button className="nw-btn nw-primary" type="button" onClick={()=>edit("work")}><Plus size={16}/> Nueva obra</button>
      </div>
      {editor==="work" && <form className="nw-settings-editor nw-surface" onSubmit={save}>
        <label>Nombre de la obra<input required minLength={2} maxLength={180} value={name} onChange={e=>setName(e.target.value)}/></label>
        <button className="nw-btn nw-primary" disabled={busy} type="submit">Crear obra</button>
        <button className="nw-btn" type="button" onClick={()=>setEditor(null)}>Cancelar</button>
      </form>}
      {[...zones,{id:"",name:"Obras sin zona",active:true}].map(zone=>{
        const works=sites.filter(site=>(summary?.assignments[site.id] ?? "")===zone.id);
        if (!works.length) return null;
        return <section className="nw-surface nw-settings-group" key={zone.id}>
          <h4>{zone.name}</h4><small>{works.length} {works.length===1 ? "obra" : "obras"}{!zone.active ? " · Zona inactiva" : ""}</small>
          <div className="nw-settings-works">{works.map(site=><article key={site.id}>
            <h5><BriefcaseBusiness size={17}/> {site.name}</h5>
            <small>{site.network_active === false ? "Inactiva para nuevas publicaciones" : "Activa"}</small>
            <div><button className="nw-btn" type="button" disabled={busy || !summary}
              onClick={()=>void setWorkStatus(site.id,summary?.work_states[site.id]===false)}>
              {summary?.work_states[site.id]===false ? "Activar obra" : "Desactivar obra"}
            </button></div>
            <label>Zona de la obra <select aria-label={"Zona de "+site.name} value={zone.id} disabled={busy || !summary}
              onChange={e=>void assign(site.id,e.target.value)}>
              <option value="">Sin zona</option>
              {zones.filter(item=>item.active || item.id===zone.id).map(item=><option key={item.id} value={item.id}>
                {item.name}{item.active ? "" : " · inactiva"}</option>)}
            </select></label>
            <WorksiteZone key={site.id+":"+(site.public_location ?? "")} site={site} refresh={async()=>{await refresh();await load();}}/>
          </article>)}</div>
        </section>;
      })}
      {!sites.length && <p>No hay obras registradas.</p>}
    </>}
    {section==="Zonas" && <>
      <div className="nw-settings-heading"><h3>Zonas</h3>
        <button className="nw-btn nw-primary" type="button" onClick={()=>edit("zone")}><Plus size={16}/> Nueva zona</button>
      </div>
      {editor && editor!=="work" && <form className="nw-settings-editor nw-surface" onSubmit={save}>
        <label>Nombre de la zona<input required minLength={2} maxLength={120} value={name} onChange={e=>setName(e.target.value)}/></label>
        <label><input type="checkbox" checked={active} onChange={e=>setActive(e.target.checked)}/> Zona activa</label>
        <button className="nw-btn nw-primary" disabled={busy} type="submit">Guardar zona</button>
        <button className="nw-btn" type="button" onClick={()=>setEditor(null)}>Cancelar</button>
      </form>}
      {zones.map(zone=><section key={zone.id} className="nw-surface nw-settings-zone">
        <div><h4>{zone.name}</h4><p>{zone.active ? "Activa" : "Inactiva"} · {Object.values(summary?.assignments ?? {}).filter(id=>id===zone.id).length} obras</p></div>
        <button className="nw-btn" type="button" onClick={()=>edit(zone)}>Editar zona</button>
      </section>)}
      {!zones.length && <p>No hay zonas registradas.</p>}
    </>}
    {section==="Usuarios y permisos" && <section><h3>Acceso por obra</h3>
      {openUsers && <button type="button" className="nw-btn" onClick={openUsers}>Administrar usuarios y permisos</button>}
    </section>}
    {section==="Historial" && <NetworkConfigurationHistory/>}
    {section==="Análisis de proyecto" && analysis}
  </section>;
}
