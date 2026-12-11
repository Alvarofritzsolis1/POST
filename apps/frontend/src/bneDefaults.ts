import type {Requirement} from "./networkApi";
import {tradeFor} from "./networkRecruitmentCatalog";
export type Choice={id:number;codigo?:string;nombre:string};
export type Defaults={salary:number;hours:number;today:string;suggested_start:string};
export type Preparation={editorial?:{title:string;description:string;original_title:string;original_description:string}|null;public_location:string;location:{commune:string;region:string}|null;site_hint:{commune:string;region:string}|null;location_source:string;defaults:Record<string,string|number>;revision:number;can_remember:boolean;conditions?:{start?:string;start_source?:string;experience?:number;salary?:number;contract_kind?:string;manual_trade:boolean}};
const norm=(s:string)=>s.slice(0,256).normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
function unique(options:Choice[]|undefined,match:(o:Choice)=>boolean):string|undefined{
 const list=(options||[]).filter(match);return list.length===1?String(list[0].id):undefined;
}
// Ordered exact aliases; IDs always resolved against the official environment catalog.
const aliases:Record<string,string[]>={
 albanileria:["albaniles y mamposteros","albanil","albaniles"],
 carpinteria:["carpinteros de armar y de blanco","carpinteros de obra","carpinteros de armar y de obra","carpinteros de armar y de obra de construccion","carpintero de obra","carpintero","carpinteros"],
 pintura:["pintores y empapeladores","pintores de construccion","pintor de construccion","pintor","pintores"],
 gasfiteria:["fontaneros e instaladores de tuberias","gasfiter","fontanero","gasfiteros"],
 electricidad:["electricistas de obras y afines","electricista","electricistas"],
 ceramica:["soladores y colocadores de baldosas","colocadores de baldosas","ceramista","colocador de baldosas"],
 enfierradura:["armadores de estructuras de hormigon armado","enfierrador","fierrero","armador de hierro"],
 hormigon:["operarios en cemento armado enfoscadores y afines","hormigonero"],
 moldajes:["carpinteros encofradores","encofradores","carpintero de moldaje","carpintero encofrador","encofrador"],
 tabiqueria:["instaladores de tabiques","tabiqueros","tabiquero","instaladores de paneles de yeso"],
 yeso:["yeseros","yesero","yeseros y escayolistas"],
 estuco:["estuqueros","estuquero","revocadores"],
 techumbre:["techadores","techero","techadores y otros trabajadores de la construccion"],
 impermeabilizacion:["impermeabilizadores","impermeabilizador","aisladores"],
 soldadura:["soldadores y oxicortadores","soldador","soldadores"],
 "estructuras-metalicas":["montadores de estructuras metalicas","montadores de estructuras de acero","montador de estructuras metalicas"],
 ventanas:["instaladores de ventanas","cristaleros","vidrieros","ventanero"],
 puertas:["instaladores de puertas","instalador de puertas","carpinteros de armar y de blanco","carpinteros de obra"],
 pisos:["soladores y colocadores de baldosas","instaladores de pisos","colocadores de pisos"],
 climatizacion:["mecanicos montadores de instalaciones de refrigeracion y climatizacion","mecanicos de refrigeracion y climatizacion","instaladores de aire acondicionado"],
 excavaciones:["operadores de maquinas de movimiento de tierras y afines","operadores de excavadoras","operador de excavadora"],
 "movimiento-tierra":["operadores de maquinas de movimiento de tierras y afines","operadores de maquinaria de movimiento de tierras"],
 pavimentacion:["pavimentadores","pavimentador","operadores de maquinas de pavimentacion"],
 jardineria:["jardineros y horticultores","jardineros","jardinero"],
 paisajismo:["jardineros y horticultores","paisajistas","paisajista"],
 terminaciones:["otros operarios de la construccion y afines no clasificados bajo otros epigrafes","trabajadores de terminaciones"]
};
function firstExact(options:Choice[]|undefined,names:string[]):string|undefined{
 for(const name of names){const matches=(options||[]).filter(o=>norm(o.nombre)===norm(name));if(matches.length===1)return String(matches[0].id);}
 return undefined;
}
function occupation(options:Choice[]|undefined,specialty:string){
 const trade=tradeFor(specialty);
 return firstExact(options,[specialty,...(aliases[trade?.id||norm(specialty)]||[])]);
}
export function incompatibleLevel(name:string,manual:boolean):boolean{
 return manual&&/ejecutiv|gerent|directiv|direccion|jefatura|supervisor|alta gerencia|administrativ|secretari|oficinista|profesional/.test(norm(name));
}
function operationalLevel(options:Choice[]|undefined):string|undefined{
 const choices=(options||[]).filter(o=>!incompatibleLevel(o.nombre,true));
 return firstExact(choices,["Operario","Operativo","Trabajador","Trabajadores","Operarios","Maestro","Personal operativo","Trabajador no calificado","Trabajador calificado","Obrero"])
   ||unique(choices,o=>/^(trabajador(?:es)?(?: as)? |operario(?:s)? |operativo )/.test(norm(o.nombre)));
}
export function contractChoice(options:Choice[]|undefined,kind:string|undefined){
 const names:Record<string,string[]>={obra:["Contrato por obra o faena","Por obra o faena","Obra o faena","Contrato por obra","Contrato por faena","Contrato por obra o faena determinada","Por obra o faena determinada","Obra o faena determinada"],fijo:["Contrato a plazo fijo","Contrato plazo fijo","Plazo fijo"],indefinido:["Contrato indefinido","Indefinido"]};
 return firstExact(options,names[kind||""]||[]);
}
function regionMatch(options:Choice[]|undefined,region:string){
 const n=norm(region),exact=unique(options,o=>norm(o.nombre)===n);
 if(exact)return exact;
 const simplified=(s:string)=>norm(s).replace(/^region (de la |del |de )?/,"").replace(/^la /,"");
 const names:Record<string,string[]>={"libertador general bernardo o higgins":["o higgins","libertador general bernardo o higgins"],"metropolitana de santiago":["metropolitana","metropolitana de santiago"],"aysen del general carlos ibanez del campo":["aysen","aisen","aysen del general carlos ibanez del campo"],"magallanes y de la antartica chilena":["magallanes","magallanes y de la antartica chilena"],"biobio":["biobio","bio bio"]};
 const wanted=simplified(n);
 return unique(options,o=>simplified(o.nombre)===wanted||(names[wanted]||[]).includes(simplified(o.nombre)));
}
export function salaryRange(options:Choice[],salary:number):string|undefined{
 const matches=options.filter(o=>{const label=o.nombre.slice(0,256).toLowerCase();const n=label.split(/[^0-9.]+/).map(s=>s.split(".").join("")).filter(s=>s.length>=5&&s.length<=10).map(Number);
 return /^S(0[1-9]|1[0-4])$/.test(o.codigo||"")&&(n.length===2?n[0]<=salary&&salary<=n[1]:n.length===1&&(/menor|inferior|menos de/.test(label)?salary<n[0]:/o más|o mas|superior|desde/.test(label)?salary>=n[0]:false));});
 return matches.length===1?matches[0].codigo:undefined;
}
export const codedFields=["idOcupacion","idNivelCargo","idDiasPublicacion","idTipoContrato","idTipoJornada","codigoRangoSalarial","idRegion","idComuna"];
export function autoBneFields(req:Requirement,d:Defaults,options:Record<string,Choice[]>,old:Record<string,string>,prep?:Preparation|null):Record<string,string>{
 const out:Record<string,string>={};const saved=prep?.defaults||{};const conditions=prep?.conditions;
 const put=(key:string,val:string|undefined)=>{if(!old[key]&&val!==undefined&&val!=="")out[key]=val;};
 const label=(key:string,value:unknown)=>typeof value==="string"?unique(options[key],o=>norm(o.nombre)===norm(value)):undefined;
 put("salary_clp",String(conditions?.salary??Math.max(d.salary,Number(saved.salary)||0)));
 put("weekly_hours",String(d.hours));
 put("fechaInicioPublicacion",d.today);
 const start=conditions?.start||(!req.start_date_pending?req.start_date:"");
 if(start&&start>=d.today)put("fechaIncorporacion",start);
 put("idOcupacion",label("occupations",saved.occupation)||occupation(options.occupations,req.specialty));
 const rememberedLevel=typeof saved.level==="string"&&!incompatibleLevel(saved.level,!!conditions?.manual_trade)?label("levels",saved.level):undefined;
 put("idNivelCargo",rememberedLevel||(conditions?.manual_trade?operationalLevel(options.levels):undefined));
 // Default to obra/faena for a new draft, but never override an explicit employment condition.
 put("idTipoContrato",contractChoice(options.contracts,conditions?.contract_kind||"obra"));
 if(typeof conditions?.experience==="number")put("experienciaRequerida",String(conditions.experience));
 else if(typeof saved.experience==="number")put("experienciaRequerida",String(saved.experience));
 put("idTipoJornada",unique(options.schedules,o=>["jornada completa","completa","tiempo completo"].includes(norm(o.nombre))));
 // BNE requires a duration; choose the shortest supported period covering the worksite's request deadline.
 const duration=req.start_date_pending||req.deadline===req.start_date?14:Math.ceil((Date.parse(req.deadline)-Date.parse(d.today))/86400000)+1;
 const days=[1,3,5,7,14,21,28,35,42,49,56,63];
 const wanted=Number.isFinite(duration)&&duration>0?Math.min(63,duration):14;
 const idx=days.findIndex(x=>x>=wanted)+1;
 put("idDiasPublicacion",unique(options.days,o=>o.id===idx));
 put("codigoRangoSalarial",salaryRange(options.salary||[],Number(old.salary_clp||out.salary_clp||d.salary)));
 if(prep?.location){
   const region=regionMatch(options.regions,prep.location.region);
   put("idRegion",region);
   if(region && (old.idRegion||out.idRegion)===region)put("idComuna",label("communes",prep.location.commune));
 }
 return out;
}
