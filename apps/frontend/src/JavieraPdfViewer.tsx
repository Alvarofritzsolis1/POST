import {useEffect,useRef,useState} from "react";
import {ChevronLeft,ChevronRight,Download,ExternalLink,FileText,Loader2,Minus,Plus,X,Maximize2} from "lucide-react";
import type {PDFDocumentProxy} from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

export function JavieraLoading({title="Generando documento",detail="Estamos preparando el PDF. Esto puede tomar unos segundos."}:{title?:string;detail?:string}){
  return <div className="jx-loading" role="status" aria-live="polite"><div className="jx-loading-icon"><FileText size={29}/><Loader2 className="jx-spin" size={19}/></div><strong>{title}</strong><p>{detail}</p><div className="jx-progress" aria-hidden="true"><span/></div></div>;
}

function PageThumbnail({pdf,page,active,onClick}:{pdf:PDFDocumentProxy;page:number;active:boolean;onClick:()=>void}){
  const canvas=useRef<HTMLCanvasElement>(null);
  const button=useRef<HTMLButtonElement>(null);
  useEffect(()=>{
    const el=button.current;if(!el)return;
    let live=true;let task:{cancel:()=>void}|undefined;
    const observer=new IntersectionObserver(entries=>{
      if(!entries.some(entry=>entry.isIntersecting))return;
      observer.disconnect();
      void pdf.getPage(page).then(p=>{
        const node=canvas.current;if(!live||!node)return;
        const base=p.getViewport({scale:1});
        const viewport=p.getViewport({scale:94/base.width});
        const ratio=Math.min(window.devicePixelRatio||1,2);
        node.width=Math.ceil(viewport.width*ratio);node.height=Math.ceil(viewport.height*ratio);
        node.style.width=viewport.width+"px";node.style.height=viewport.height+"px";
        const ctx=node.getContext("2d");if(!ctx)return;
        const render=p.render({canvas:node,canvasContext:ctx,viewport,transform:ratio===1?undefined:[ratio,0,0,ratio,0,0]});
        task=render;return render.promise;
      }).catch(()=>undefined);
    },{root:el.parentElement});
    observer.observe(el);
    return()=>{live=false;observer.disconnect();task?.cancel()};
  },[pdf,page]);
  return <button ref={button} title={"Ir a página "+page} aria-label={"Ir a página "+page} className={"jx-page-thumb"+(active?" active":"")} aria-current={active?"page":undefined} onClick={onClick}><canvas ref={canvas} width={94} height={125} aria-hidden="true"/><span>{page}</span></button>
}

export default function JavieraPdfViewer({url,title,filename,onClose,issued=false}:{url:string;title:string;filename:string;onClose:()=>void;issued?:boolean}){
  const dialog=useRef<HTMLDialogElement>(null);
  const viewport=useRef<HTMLDivElement>(null);
  const pageHost=useRef<HTMLDivElement>(null);
  const [pdf,setPdf]=useState<PDFDocumentProxy|null>(null);
  const [page,setPage]=useState(1);
  const [zoom,setZoom]=useState<number|"fit">("fit");
  const [width,setWidth]=useState(700);
  const [rendering,setRendering]=useState(true);
  const [error,setError]=useState("");
  useEffect(()=>{const node=dialog.current;node?.showModal();return()=>{if(node?.open)node.close()}},[]);
  useEffect(()=>{
    let active=true;let task:{destroy:()=>Promise<void>}|undefined;
    setPdf(null);setPage(1);setZoom("fit");setRendering(true);setError("");
    void import("pdfjs-dist").then(async lib=>{
      if(!active)return;
      lib.GlobalWorkerOptions.workerSrc=workerUrl;
      const loader=lib.getDocument({url});
      task=loader;
      const doc=await loader.promise;
      if(active)setPdf(doc);
    }).catch(()=>{if(active){setError("El visor integrado no pudo abrir este PDF. Puedes abrir el archivo original.");setRendering(false);}});
    return()=>{active=false;if(task)void task.destroy().catch(()=>undefined)};
  },[url]);
  useEffect(()=>{
    const node=viewport.current;if(!node)return;
    const observer=new ResizeObserver(()=>setWidth(Math.max(220,node.clientWidth-40)));
    observer.observe(node);return()=>observer.disconnect();
  },[]);
  useEffect(()=>{
    if(!pdf||!pageHost.current)return;
    const host=pageHost.current;
    let active=true;let task:{cancel:()=>void}|undefined;
    setRendering(true);setError("");
    void pdf.getPage(page).then(async p=>{
      if(!active)return;
      const base=p.getViewport({scale:1});
      const scale=zoom==="fit"?Math.min(1.65,width/base.width):zoom/100;
      const view=p.getViewport({scale});
      const canvas=document.createElement("canvas");
      const ratio=Math.min(window.devicePixelRatio||1,2);
      canvas.width=Math.ceil(view.width*ratio);canvas.height=Math.ceil(view.height*ratio);
      canvas.style.width=view.width+"px";canvas.style.height=view.height+"px";
      canvas.setAttribute("role","img");canvas.setAttribute("aria-label","Página "+page+" del PDF");
      host.replaceChildren(canvas);
      const context=canvas.getContext("2d");
      if(!context)throw new Error("Canvas no disponible");
      const render=p.render({canvas,canvasContext:context,viewport:view,transform:ratio===1?undefined:[ratio,0,0,ratio,0,0]});
      task=render;
      await render.promise;
      if(active)setRendering(false);
    }).catch(()=>{if(active){setError("No se pudo dibujar esta página. Abre el documento original.");setRendering(false)}});
    return()=>{active=false;task?.cancel();host.replaceChildren()};
  },[pdf,page,zoom,width]);
  const count=pdf?.numPages||0;
  const go=(n:number)=>setPage(Math.min(Math.max(n,1),count||1));
  const changeZoom=(delta:number)=>setZoom(old=>Math.min(225,Math.max(50,(old==="fit"?100:old)+delta)));
  return <dialog ref={dialog} className="jx-pdf-dialog" aria-label={"Visor de "+title} onCancel={e=>{e.preventDefault();onClose()}}>
    <header className="jx-pdf-head"><div className="jx-pdf-identity"><span className="jx-avatar"><FileText size={20}/></span><div><strong>{title}</strong><small>{issued?"PDF emitido":"Vista previa · documento sin emitir"}</small></div></div><div className="jx-pdf-actions"><a href={url} download={filename}><Download size={17}/> Descargar</a><a href={url} target="_blank" rel="noopener noreferrer"><ExternalLink size={17}/> Abrir / imprimir</a><button type="button" title="Cerrar visor" aria-label="Cerrar visor" onClick={onClose}><X size={21}/></button></div></header>
    <div className="jx-pdf-toolbar" aria-label="Controles de lectura"><button title="Página anterior" aria-label="Página anterior" disabled={page<=1||!pdf} onClick={()=>go(page-1)}><ChevronLeft size={18}/></button><span>Página <strong>{page}</strong> de {count||"…"}</span><button title="Página siguiente" aria-label="Página siguiente" disabled={page>=count||!pdf} onClick={()=>go(page+1)}><ChevronRight size={18}/></button><span className="jx-pdf-divider"/><button aria-label="Alejar" disabled={!pdf||zoom===50} onClick={()=>changeZoom(-25)}><Minus size={18}/></button><span>{zoom==="fit"?"Ajustado":zoom+"%"}</span><button aria-label="Acercar" disabled={!pdf||zoom===225} onClick={()=>changeZoom(25)}><Plus size={18}/></button><button disabled={!pdf} onClick={()=>setZoom("fit")}><Maximize2 size={16}/> Ajustar</button></div>
    <div className="jx-pdf-body"><nav className="jx-pdf-pages" aria-label="Páginas del documento"><small>PÁGINAS</small>{pdf&&Array.from({length:count},(_,i)=><PageThumbnail key={i} pdf={pdf} page={i+1} active={page===i+1} onClick={()=>go(i+1)}/>)}</nav><div ref={viewport} className="jx-pdf-viewport">
      {error&&<div className="jx-pdf-error" role="alert"><p>{error}</p><a href={url} target="_blank" rel="noopener noreferrer">Abrir PDF original</a></div>}{rendering&&!error&&<JavieraLoading title="Preparando vista previa" detail="Cargando las páginas del documento."/>}<div ref={pageHost} className={"jx-page-host"+(rendering?" rendering":"")} hidden={!!error}/>
    </div></div>
    <footer className="jx-pdf-footer"><span>{issued?"El PDF ya fue emitido.":"Una vista previa no acredita emisión ni firma."}</span><button onClick={onClose}>Volver a documentos</button></footer>
  </dialog>
}
