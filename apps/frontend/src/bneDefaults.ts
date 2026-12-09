import type {Requirement} from "./networkApi";
export type Choice={id:number;codigo?:string;nombre:string};
export type Defaults={salary:number;hours:number;today:string;suggested_start:string};
export type Preparation={public_location:string;location:{commune:string;region:string}|null;site_hint:{commune:string;region:string}|null;location_source:string;defaults:Record<string,string|number>;revision:number;can_remember:boolean};
const norm=(s:string)=>s.slice(0,256).normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
function unique(options:Choice[]|undefined,match:(o:Choice)=>boolean):string|undefined{
 const list=(options||[]).filter(match);return list.length===1?String(list[0].id):undefined;
}
const aliases:Record<string,string[]>={
 carpinteria:["carpintero","carpinteros","carpintero de obra","carpinteros de armar y de obra","carpinteros de armar y de obra de construccion"],
 moldaje:["carpintero de moldaje","carpintero encofrador","encofrador","encofradores"],
 fierro:["enfierrador","fierrero","armador de hierro","armadores de estructuras de hormigon armado"],
 enfierradura:["enfierrador","fierrero","armador de hierro","armadores de estructuras de hormigon armado"],
 albanileria:["albanil","albaniles","albaniles y mamposteros"],
 pintura:["pintor","pintores","pintor de construccion","pintores y empapeladores"],
 gasfiteria:["gasfiter","fontanero","fontaneros e instaladores de tuberias"],
 electricidad:["electricista","electricistas","electricistas de obras y afines"],
 ceramica:["ceramista","colocador de baldosas","soladores y colocadores de baldosas"],
 soldadura:["soldador","soldadores","soldadores y oxicortadores"],
 yeso:["yesero","yeseros"], hormigon:["hormigonero","operarios en cemento armado enfoscadores y afines"]
};
function occupation(options:Choice[]|undefined,specialty:string){
 const n=norm(specialty),exact=unique(options,o=>norm(o.nombre)===n);
 if(exact)return exact;
 return unique(options,o=>(aliases[n]||[]).includes(norm(o.nombre)));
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
 const out:Record<string,string>={};const saved=prep?.defaults||{};
 const put=(key:string,val:string|undefined)=>{if(!old[key]&&val!==undefined&&val!=="")out[key]=val;};
 const label=(key:string,value:unknown)=>typeof value==="string"?unique(options[key],o=>norm(o.nombre)===norm(value)):undefined;
 put("salary_clp",String(Math.max(d.salary,Number(saved.salary)||0)));
 put("weekly_hours",String(d.hours));
 put("fechaInicioPublicacion",d.today);
 if(!req.start_date_pending&&req.start_date>=d.today)put("fechaIncorporacion",req.start_date);
 put("idOcupacion",label("occupations",saved.occupation)||occupation(options.occupations,req.specialty));
 put("idNivelCargo",label("levels",saved.level));
 put("idTipoContrato",label("contracts",saved.contract));
 if(typeof saved.experience==="number")put("experienciaRequerida",String(saved.experience));
 put("idTipoJornada",unique(options.schedules,o=>["jornada completa","completa","tiempo completo"].includes(norm(o.nombre))));
 // BNE requires a duration; choose the shortest supported period covering the worksite's request deadline.
 const duration=req.start_date_pending?14:Math.ceil((Date.parse(req.deadline)-Date.parse(d.today))/86400000)+1;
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
