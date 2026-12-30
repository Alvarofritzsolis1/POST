export type Field = {key:string;label:string;type:string;required?:boolean;options?:Record<string,string>};
export type Catalog = {wording?:Record<string,string>;roles?:string[];activities?:Record<string,string[]>;equipment?:{common:string[];welding:string[];height:string[]};code:string;area:string;title:string;fields:Field[];required_sections?:string[]};
export type Block = {section?:string;kind:"text"|"table";title:string;text:string;rows:string[][]};
export type Content = {style?:{family?:string|null;size?:number|null;align?:string|null;accent?:string|null};wording?:Record<string,string[]>;equipment?:string[];title:string;header:string;footer:string;values:Record<string,string>;blocks:Block[];extra_fields?:Field[]};
export const textBlock=():Block=>({kind:"text",title:"Nuevo apartado",text:"",rows:[]});
export const tableBlock=():Block=>({kind:"table",title:"Nueva tabla",text:"",rows:[["Actividad","Riesgo","Control"],["","",""]]});
export function pasteTable(text:string):string[][]{
  if(!text.trim())throw new Error("Pega los encabezados y las filas antes de aplicar.");
  // Tab-separated text supports quoted multiline cells and escapes embedded quotes as doubled quotes.
  const rows:string[][]=[];
  let row:string[]=[], cell="", quoted=false, width=0;
  const endCell=()=>{
    if(row.length>=12||cell.length>5000)throw new Error("Máximo 12 columnas y 5.000 caracteres por celda.");
    row.push(cell);cell="";
  };
  const endRow=()=>{
    if(rows.length>=200)throw new Error("La tabla supera las 200 filas. Divídela en varias tablas.");
    endCell();width=Math.max(width,row.length);rows.push(row);row=[];
  };
  const input=text.replace(/\r\n?/g,"\n");
  for(let i=0;i<input.length;i++){
    const ch=input[i];
    if(quoted){
      if(ch!=='"')cell+=ch;
      else if(input[i+1]==='"'){cell+='"';i++}
      else quoted=false;
    }else if(ch==='"'&&!cell)quoted=true;
    else if(ch==="\t")endCell();
    else if(ch==="\n")endRow();
    else cell+=ch;
  }
  if(quoted)throw new Error("Hay una celda con comillas sin cerrar. Revisa la tabla.");
  if(!input.endsWith("\n"))endRow();
  if(!rows.some(r=>r.some(v=>v.trim())))throw new Error("La tabla no contiene datos.");
  return rows.map(r=>Array.from({length:width},(_,i)=>r[i]||""));
}
