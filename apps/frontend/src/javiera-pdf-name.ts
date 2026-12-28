// Human-readable local downloads; identifiers never contain path separators.
export function pdfName(title: string, identity: string): string {
  const clean=(value:string,limit:number)=>value.replace(/[<>:"/\\|?*\u0000-\u001f\u007f]/g," ")
    .replace(/\s+/g," ").trim().replace(/^[. ]+|[. ]+$/g,"").slice(0,limit).replace(/[. ]+$/g,"");
  return [clean(title,90)||"Documento",clean(identity,95)].filter(Boolean).join(" - ")+".pdf";
}
