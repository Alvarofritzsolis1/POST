import {useEffect, useRef, useState} from "react";
import {getDocument, GlobalWorkerOptions, type PDFDocumentProxy, type RenderTask} from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import "./javiera-pdf-viewer.css";

GlobalWorkerOptions.workerSrc = workerUrl;

type PageReview = {page:number; possible_overlap:boolean; min_font_pt:number|null; text_margins_pt:number[]|null};
type Props = {url:string; title:string; warnings:string[]; pageDetails:PageReview[]; onReady?:()=>void; onError?:(message:string)=>void};

function PdfPage({document, page, width, zoom, onError}:{document:PDFDocumentProxy; page:number; width:number; zoom?:number; onError?:(message:string)=>void}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState("");
  useEffect(()=>{if(error)onError?.(error);},[error,onError]);
  useEffect(() => {
    let active = true;
    let render:RenderTask|undefined;
    setError("");
    async function draw() {
      try {
        const source = await document.getPage(page);
        if (!active || !canvas.current) return;
        const viewport = source.getViewport({scale:zoom ?? width / source.getViewport({scale:1}).width});
        const ratio = Math.min(window.devicePixelRatio || 1, 2);
        const target = canvas.current;
        target.width = Math.ceil(viewport.width * ratio);
        target.height = Math.ceil(viewport.height * ratio);
        target.style.width = `${viewport.width}px`;
        target.style.height = `${viewport.height}px`;
        render = source.render({canvas:target, viewport, transform:[ratio,0,0,ratio,0,0]});
        await render.promise;
      } catch (failure) {
        if (active && !(failure instanceof Error && failure.name === "RenderingCancelledException")) {
          setError("No se pudo visualizar esta página. Puedes abrir el PDF completo.");
        }
      }
    }
    void draw();
    return () => {active = false; render?.cancel();};
  }, [document, page, width, zoom]);
  return <>{error && <p role={onError?undefined:"alert"}>{error}</p>}<canvas ref={canvas} role="img" aria-label={`Página ${page} de ${document.numPages}`}/></>;
}

export default function JavieraPdfViewer({url, title, warnings, pageDetails, onReady, onError}:Props) {
  const [document, setDocument] = useState<PDFDocumentProxy|null>(null);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [fit, setFit] = useState(true);
  const [width, setWidth] = useState(600);
  const [error, setError] = useState("");
  useEffect(()=>{if(document)onReady?.();},[document,onReady]);
  useEffect(()=>{if(error)onError?.(error);},[error,onError]);
  const [fullscreen, setFullscreen] = useState(false);
  const root = useRef<HTMLElement>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const printFrame = useRef<HTMLIFrameElement>(null);
  const [printReady, setPrintReady] = useState(false);
  useEffect(() => {
    setDocument(null); setPage(1); setZoom(1); setFit(true); setError(""); setPrintReady(false);
    const task = getDocument({url, useSystemFonts:true});
    let active = true;
    void task.promise.then(result => {if (active) setDocument(result);}).catch(() => {
      if (active) setError("No se pudo cargar el visor. Abre o descarga el PDF para revisarlo.");
    });
    return () => {active = false; void task.destroy();};
  }, [url]);
  useEffect(() => {
    if (!viewport.current) return;
    const observer = new ResizeObserver(entries => setWidth(Math.max(100, entries[0].contentRect.width - 24)));
    observer.observe(viewport.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const update = () => setFullscreen(window.document.fullscreenElement === root.current);
    window.document.addEventListener("fullscreenchange", update);
    return () => window.document.removeEventListener("fullscreenchange", update);
  }, []);
  async function toggleFullscreen() {
    try {
      if (fullscreen) await window.document.exitFullscreen();
      else await root.current?.requestFullscreen();
    } catch {setError("El navegador no permitió activar pantalla completa.");}
  }
  function print() {
    try {
      printFrame.current?.contentWindow?.focus();
      printFrame.current?.contentWindow?.print();
    } catch {setError("Abre el PDF para imprimirlo desde el navegador.");}
  }
  const review = pageDetails.find(item => item.page === page);
  return <section className="jv-pdf-viewer" aria-label="Visor PDF multipágina" ref={root}>
    <div className="jv-pdf-toolbar" role="group" aria-label="Controles del PDF">
      <button type="button" disabled={!document || page === 1} onClick={() => setPage(value => value - 1)}>Anterior</button>
      <label>Página <input aria-label="Página del PDF" type="number" min={1} max={document?.numPages || 1} value={page}
        onChange={event => setPage(Math.max(1, Math.min(document?.numPages || 1, Number(event.target.value) || 1)))}/></label>
      <span aria-live="polite">de {document?.numPages || "…"}</span>
      <button type="button" disabled={!document || page === document.numPages} onClick={() => setPage(value => value + 1)}>Siguiente</button>
      <label>Zoom <select aria-label="Zoom del PDF" value={fit ? "fit" : String(zoom)} onChange={event => {
        setFit(event.target.value === "fit");
        if (event.target.value !== "fit") setZoom(Number(event.target.value));
      }}>
        <option value="fit">Ajustar al ancho</option>
        {[0.5,0.75,1,1.25,1.5,2].map(value => <option key={value} value={value}>{value * 100}%</option>)}
      </select></label>
      {window.document.fullscreenEnabled && <button type="button" onClick={() => void toggleFullscreen()}>{fullscreen ? "Salir de pantalla completa" : "Pantalla completa"}</button>}
      <a href={url} download={`${title}.pdf`}>Descargar borrador</a>
      <button type="button" disabled={!printReady} onClick={print}>Imprimir</button>
      <a href={url} target="_blank" rel="noreferrer">Abrir PDF</a>
    </div>
    {error && <p role={onError?undefined:"alert"}>{error}</p>}
    {!document && !error && <p role="status">Cargando páginas…</p>}
    <div className="jv-pdf-body">
      {document && <nav className="jv-pdf-thumbnails" aria-label="Miniaturas de páginas">
        {Array.from({length:document.numPages}, (_, index) => index + 1).map(number => <button key={number} type="button"
          aria-label={`Ir a página ${number}`} aria-current={page === number ? "page" : undefined} onClick={() => setPage(number)}>
          <PdfPage document={document} page={number} width={96} onError={setError}/><span>{number}</span>
        </button>)}
      </nav>}
      <div className="jv-pdf-page" ref={viewport}>{document && <PdfPage key={page} document={document} page={page} width={width} zoom={fit ? undefined : zoom} onError={setError}/>}</div>
    </div>
    {review && <div className="jv-pdf-review" role="status">
      <strong>Revisión de página {page}</strong>
      {review.possible_overlap && <p>Posible superposición de texto. Revisa la presentación.</p>}
      {review.min_font_pt !== null && review.min_font_pt < 7 && <p>Texto inferior a 7 puntos. Comprueba su legibilidad.</p>}
      {review.text_margins_pt && Math.min(...review.text_margins_pt) < 9 && <p>Texto próximo al borde. Comprueba los márgenes de impresión.</p>}
    </div>}
    {warnings.length > 0 && <details className="jv-pdf-review"><summary>Advertencias del documento</summary><ul>{warnings.map(warning => <li key={warning}>{warning}</li>)}</ul></details>}
    <iframe ref={printFrame} className="jv-pdf-print" title="PDF para impresión" src={url} onLoad={() => setPrintReady(true)}/>
  </section>;
}
