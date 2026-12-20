export type Field = {key:string;label:string;type:string;required?:boolean};
export type Catalog = {code:string;area:string;title:string;fields:Field[]};
export type Block = {kind:"text"|"table";title:string;text:string;rows:string[][]};
export type Content = {title:string;header:string;footer:string;values:Record<string,string>;blocks:Block[];extra_fields?:Field[]};
export const textBlock=():Block=>({kind:"text",title:"Nuevo apartado",text:"",rows:[]});
export const tableBlock=():Block=>({kind:"table",title:"Nueva tabla",text:"",rows:[["Actividad","Riesgo","Control"],["","",""]]});
export function pasteTable(text:string):string[][]{
  const lines=text.replace(/\r\n/g,"\n").replace(/\n$/,"").split("\n");
  const parsed=lines.map(line=>line.split("\t"));
  const width=Math.max(...parsed.map(r=>r.length));
  if(width>12||parsed.length>200||parsed.some(row=>row.some(cell=>cell.length>5000)))throw new Error("Máximo 200 filas, 12 columnas y 5.000 caracteres por celda.");
  return parsed.map(row=>Array.from({length:width},(_,i)=>row[i]||""));
}
