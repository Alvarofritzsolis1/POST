import {useId, useState} from "react";
import {MapPin, Minus, Plus} from "lucide-react";

// Approximate commune centers from the Red de Obras master. Locations represent
// declared service areas and never represent a contractor's address.
const CENTERS = new Set(["talcahuano","hualpen","concepcion","san pedro de la paz","chiguayante","coronel"]);
const normalize = (name: string) => name.normalize("NFD").replace(/\p{Diacritic}/gu, "").trim().toLowerCase();

export default function ContractorCommuneMap({communes, selected, select, withoutCommune}:{
  communes: Record<string,number>; selected:string; select:(area:string)=>void; withoutCommune:number;
}) {
  const mapId = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const [zoom,setZoom] = useState(1);
  const [heat,setHeat] = useState(false);
  const groups = Object.entries(communes).sort(([a],[b]) => a.localeCompare(b,"es"));
  const markerCount = groups.filter(([name]) => CENTERS.has(normalize(name))).length;
  return <section className="nw-contractor-map" aria-label="Mapa por comuna">
    <div className="nw-contractor-map-toolbar">
      <div><strong>Mapa por comuna</strong><small>Esquema de comunas · No GPS</small></div>
      <div className="nw-row nw-wrap">
        <button className="nw-btn" type="button" aria-pressed={!heat} onClick={()=>setHeat(false)}>Esquema</button>
        <button className="nw-btn" type="button" aria-pressed={heat} onClick={()=>setHeat(true)}>Calor</button>
        <button className="nw-btn" type="button" aria-label="Alejar mapa" disabled={zoom<=1} onClick={()=>setZoom(value=>value-0.25)}><Minus size={15}/></button>
        <button className="nw-btn" type="button" aria-label="Acercar mapa" disabled={zoom>=1.75} onClick={()=>setZoom(value=>value+0.25)}><Plus size={15}/></button>
      </div>
    </div>
    <div className={"nw-contractor-map-canvas nw-map-zoom-"+Math.round((zoom-1)*4)+(heat ? " nw-contractor-map-heat" : "")}>
      <svg className="nw-map-terrain" viewBox="0 0 680 550" preserveAspectRatio="none" aria-hidden="true" style={{transform: `scale(${zoom})`}}>
        <defs><pattern id={mapId+"blocks"} width="26" height="26" patternUnits="userSpaceOnUse" patternTransform="rotate(22)"><path d="M0 0H26V26" fill="none" stroke="#fff" strokeWidth="2" opacity=".75"/></pattern></defs>
        <rect width="680" height="550" fill="#e5ebe1"/>
        <path d="M0 0H285L282 48 224 66 222 113 191 157 169 184 190 212 146 254 159 290 117 341 102 386 118 412 85 469 104 550H0Z" fill="#b6d9e5"/>
        <path d="M160 550Q188 454 251 359T389 269Q470 269 547 316T680 421" stroke="#b4d8e5" strokeWidth="37" fill="none"/>
        <path d="M328 0L370 68 344 112 390 164 427 119 476 149 516 65 575 83 620 20 680 0V245L612 226 563 161 526 204 483 180 444 213 402 172 365 193 331 151 300 105Z M680 310L614 335 584 393 628 443 680 420Z M357 409L414 371 448 445 399 520 301 550Z" fill="#d5e5cf"/>
        <path d="M214 86L297 51 352 179 421 182 483 246 537 381 480 402 386 344 286 383 240 491 118 486 150 365 195 303 179 221Z" fill={"url(#"+mapId+"blocks)"}/>
        <path d="M245 38L253 110 264 182 265 270 204 349 157 470 145 550M266 182L343 213 425 236 476 292 510 385 564 470M425 236L485 160 567 102 680 81M265 302L330 328 390 347 510 385M214 140L320 131 367 180 425 236M154 470L258 441 319 492 373 550" stroke="#c6cec2" strokeWidth="7" fill="none" strokeLinecap="round"/>
        <path d="M245 38L253 110 264 182 265 270 204 349 157 470 145 550M266 182L343 213 425 236 476 292 510 385 564 470M425 236L485 160 567 102 680 81M265 302L330 328 390 347 510 385M214 140L320 131 367 180 425 236M154 470L258 441 319 492 373 550" stroke="#fffdf5" strokeWidth="5" fill="none" strokeLinecap="round"/>
        <text x="43" y="160" fill="#4c8aa0" fontSize="13" letterSpacing="3" transform="rotate(-90 43 160)">PACÍFICO</text><text x="365" y="320" fill="#5e94a8" fontSize="11" transform="rotate(-18 365 320)">Río Biobío</text>
      </svg>
      {markerCount ? groups.map(([name,count]) => {
        const center = normalize(name);
        if (!CENTERS.has(center)) return null;
        return <button type="button" key={name}
          className={"nw-contractor-marker nw-marker-"+center.replaceAll(" ","-")+(count>=5 ? " nw-marker-many" : "")}
          aria-label={name + ", " + count + (count === 1 ? " ficha" : " fichas")} aria-pressed={selected===name} title={name}
          onClick={()=>select(selected===name ? "" : name)}>{count}<span className="nw-marker-name" aria-hidden="true">{name}</span></button>;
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
