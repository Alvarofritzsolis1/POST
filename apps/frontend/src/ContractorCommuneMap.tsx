import {useState} from "react";
import {MapPin, Minus, Plus} from "lucide-react";

// Approximate commune centers from the Red de Obras master. Locations represent
// declared service areas and never represent a contractor's address.
const CENTERS = new Set(["talcahuano","hualpen","concepcion","san pedro de la paz","chiguayante","coronel"]);
const normalize = (name: string) => name.normalize("NFD").replace(/\p{Diacritic}/gu, "").trim().toLowerCase();

export default function ContractorCommuneMap({communes, selected, select, withoutCommune}:{
  communes: Record<string,number>; selected:string; select:(area:string)=>void; withoutCommune:number;
}) {
  const [zoom,setZoom] = useState(1);
  const [heat,setHeat] = useState(false);
  const groups = Object.entries(communes).sort(([a],[b]) => a.localeCompare(b,"es"));
  const markerCount = groups.filter(([name]) => CENTERS.has(normalize(name))).length;
  return <section className="nw-contractor-map" aria-label="Mapa por comuna">
    <div className="nw-contractor-map-toolbar">
      <div><strong>Mapa por comuna</strong><small>Centros comunales aproximados · Gran Concepción</small></div>
      <div className="nw-row nw-wrap">
        <button className="nw-btn" type="button" aria-pressed={!heat} onClick={()=>setHeat(false)}>Esquema</button>
        <button className="nw-btn" type="button" aria-pressed={heat} onClick={()=>setHeat(true)}>Calor</button>
        <button className="nw-btn" type="button" aria-label="Alejar mapa" disabled={zoom<=1} onClick={()=>setZoom(value=>value-0.25)}><Minus size={15}/></button>
        <button className="nw-btn" type="button" aria-label="Acercar mapa" disabled={zoom>=1.75} onClick={()=>setZoom(value=>value+0.25)}><Plus size={15}/></button>
      </div>
    </div>
    <div className={"nw-contractor-map-canvas nw-map-zoom-"+Math.round((zoom-1)*4)+(heat ? " nw-contractor-map-heat" : "")}>
      {markerCount ? groups.map(([name,count]) => {
        const center = normalize(name);
        if (!CENTERS.has(center)) return null;
        return <button type="button" key={name}
          className={"nw-contractor-marker nw-marker-"+center.replaceAll(" ","-")+(count>=5 ? " nw-marker-many" : "")}
          aria-label={name + ", " + count + (count === 1 ? " ficha" : " fichas")} aria-pressed={selected===name} title={name}
          onClick={()=>select(selected===name ? "" : name)}>{count}</button>;
      }) : <p className="nw-contractor-map-empty">Sin resultados ubicados en el esquema del Gran Concepción.</p>}
    </div>
    <div className="nw-contractor-map-legend" aria-label="Comunas de los resultados">
      {groups.map(([name,count]) => <button className="nw-btn" type="button" key={name}
        aria-pressed={selected===name} onClick={()=>select(selected===name ? "" : name)}>
        <MapPin size={14}/> {name} · {count}
      </button>)}
      {selected && <a className="nw-btn" target="_blank" rel="noreferrer"
        href={"https://www.openstreetmap.org/search?query="+encodeURIComponent(selected+", Chile")}>Abrir comuna en OpenStreetMap</a>}
    </div>
    {!!withoutCommune && <small>{withoutCommune} fichas sin comuna declarada</small>}
  </section>;
}
