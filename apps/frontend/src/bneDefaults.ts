import type {Requirement} from "./networkApi";
type Choice={id:number;codigo?:string;nombre:string};
type Defaults={salary:number;hours:number;today:string;suggested_start:string};
const norm=(s:string)=>s.slice(0,256).normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
function unique(options:Choice[]|undefined,match:(o:Choice)=>boolean):string|undefined{
 const list=(options||[]).filter(match);return list.length===1?String(list[0].id):undefined;
}
export function salaryRange(options:Choice[],salary:number):string|undefined{
 const matches=options.filter(o=>{const label=o.nombre.slice(0,256).toLowerCase();const n=label.split(/[^0-9.]+/).map(s=>s.split(".").join("")).filter(s=>s.length>=5&&s.length<=10).map(Number);
 return /^S(0[1-9]|1[0-4])$/.test(o.codigo||"")&&(n.length===2?n[0]<=salary&&salary<=n[1]:n.length===1&&(/menor|inferior|menos de/.test(label)?salary<n[0]:/o más|o mas|superior|desde/.test(label)?salary>=n[0]:false));});
 return matches.length===1?matches[0].codigo:undefined;
}
export function autoBneFields(req:Requirement,d:Defaults,options:Record<string,Choice[]>,old:Record<string,string>):Record<string,string>{
 const out:Record<string,string>={};
 const put=(key:string,val:string|undefined)=>{if(!old[key]&&val)out[key]=val;};
 put("salary_clp",String(d.salary));
 put("weekly_hours",String(d.hours));
 put("fechaInicioPublicacion",d.suggested_start);
 if(!req.start_date_pending&&req.start_date>=d.suggested_start)put("fechaIncorporacion",req.start_date);
 put("idOcupacion",unique(options.occupations,o=>norm(o.nombre)===norm(req.specialty)));
 put("idTipoJornada",unique(options.schedules,o=>["jornada completa","completa","tiempo completo"].includes(norm(o.nombre))));
 put("idDiasPublicacion",unique(options.days,o=>o.id===5)); // documented 14 days, editable
 put("codigoRangoSalarial",salaryRange(options.salary||[],Number(old.salary_clp||d.salary)));
 // Only exact, unambiguous location matches. A private site name is not a commune.
 const location=norm(req.public_location||"");
 if(location){
  put("idRegion",unique(options.regions,o=>norm(o.nombre)===location));
  put("idComuna",unique(options.communes,o=>norm(o.nombre)===location));
 }
 return out;
}
