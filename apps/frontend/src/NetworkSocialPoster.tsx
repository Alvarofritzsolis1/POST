import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useState } from "react";
import { Camera, ImagePlus, MapPin, RefreshCw, Pencil } from "lucide-react";
import "./network-social-poster.css";
import { change } from "./networkApi";
import { errorText } from "./NetworkUI";
import { normalizeTrade, recruitmentPhotos, recruitmentTone, tradeFor } from "./networkRecruitmentCatalog";

export type SocialPosterHandle = {
  exportJpeg: () => Promise<string>;
  reviewedContent: () => { caption: string; image: string };
};
type Props = {
  specialty: string;
  publicLocation: string;
  siteId: string;
  requirementId?: string;
  savedImage?: string;
  start: string;
  publicSummary?: string;
  enabled: boolean;
  compact?: boolean;
};

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const picture = new Image();
    picture.crossOrigin = "anonymous";
    picture.onload = () => resolve(picture);
    picture.onerror = () => reject(new Error("No se pudo preparar la fotografía. Selecciona otra o sube una propia."));
    picture.src = src;
  });
}
function cover(ctx: CanvasRenderingContext2D, img: HTMLImageElement, zoom: number, vertical: number) {
  const scale = Math.max(1080 / img.naturalWidth, 1350 / img.naturalHeight) * zoom;
  const w = img.naturalWidth * scale, h = img.naturalHeight * scale;
  ctx.drawImage(img, (1080 - w) / 2, (1350 - h) * vertical, w, h);
}
function shrink(ctx: CanvasRenderingContext2D, value: string, max: number, desired: number, min = 38) {
  let size = desired;
  while (size > min) {
    ctx.font = "900 " + size + "px Arial, sans-serif";
    if (ctx.measureText(value).width <= max) break;
    size -= 2;
  }
  return size;
}
function format(date: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return "Por confirmar";
  return date.slice(8, 10) + "/" + date.slice(5, 7) + "/" + date.slice(0, 4);
}
const SocialPoster = forwardRef<SocialPosterHandle, Props>(function SocialPoster(
  { specialty, publicLocation, publicSummary = "", siteId, requirementId, savedImage, start, enabled, compact = false }, ref,
) {
  const category = tradeFor(specialty)?.id ?? normalizeTrade(specialty);
  const candidates = useMemo(() => recruitmentPhotos(specialty), [specialty]);
  const [choice, setChoice] = useState(0);
  const [uploaded, setUploaded] = useState("");
  const [uploadedRole, setUploadedRole] = useState("");
  const [tone, setTone] = useState<"teal" | "blue" | "copper">("teal");
  const [zoom, setZoom] = useState(1.12);
  const [vertical, setVertical] = useState(0.48);
  const [preview, setPreview] = useState("");
  const [previewKey, setPreviewKey] = useState("");
  const [error, setError] = useState("");
  const [mobile, setMobile] = useState(false);
  const [editImage, setEditImage] = useState(false);
  const [usingSaved, setUsingSaved] = useState(Boolean(savedImage));
  const [savedLoad, setSavedLoad] = useState<{src: string; ok: boolean} | null>(null);
  const [captionResult, setCaptionResult] = useState({ key: "", value: "", error: "" });
  const captionKey = JSON.stringify([siteId, requirementId, specialty, publicLocation, publicSummary, start]);
  const currentCaption = captionResult.key === captionKey ? captionResult.value : "";
  const captionError = captionResult.key === captionKey ? captionResult.error : "";
  const displayedSavedImage = usingSaved ? savedImage : undefined;
  const savedReady = savedLoad?.src === displayedSavedImage && savedLoad?.ok === true;
  const savedFailed = savedLoad?.src === displayedSavedImage && savedLoad?.ok === false;

  useEffect(() => {
    if (!enabled || !siteId || specialty.trim().length < 2 || publicLocation.trim().length < 3) return;
    let active = true;
    const timer = window.setTimeout(() => {
      void change<{caption: string}>("/requirements/public-preview", {
        site_id: siteId, requirement_id: requirementId, specialty: specialty.trim(), public_location: publicLocation.trim(),
        public_summary: publicSummary.trim(), start: start || null,
      }).then(({caption}) => {
        if (active) setCaptionResult({key: captionKey, value: caption, error: ""});
      }).catch((cause: unknown) => {
        if (active) setCaptionResult({key: captionKey, value: "", error: errorText(cause)});
      });
    }, 300);
    return () => { active = false; window.clearTimeout(timer); };
  }, [captionKey, enabled, publicLocation, publicSummary, requirementId, siteId, specialty, start]);
  const photo = (uploadedRole === category ? uploaded : "") || (choice >= 0 && candidates.length ? candidates[choice % candidates.length] : "");
  const compositionKey = JSON.stringify([photo, specialty, publicLocation, tone, zoom, vertical]);

  useEffect(() => {
    setChoice(0);
    setUploaded("");
    setTone(recruitmentTone(specialty));
  }, [category]);
  useEffect(() => {
    if (!uploaded) return;
    return () => URL.revokeObjectURL(uploaded);
  }, [uploaded]);
  const compose = useCallback(async () => {
    if (!specialty.trim() || !publicLocation.trim()) {
      throw new Error("Completa el oficio y la comuna o sector aproximado.");
    }
    const image = photo ? await loadImage(photo) : null;
    const canvas = document.createElement("canvas");
    canvas.width = 1080;
    canvas.height = 1350;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("El navegador no permite crear la imagen.");
    ctx.fillStyle = "#123b45";
    ctx.fillRect(0, 0, 1080, 1350);
    if (image) cover(ctx, image, zoom, vertical);
    else {
      // Intentional typography-only artwork, never a misleading stock photograph.
      ctx.fillStyle = tone === "blue" ? "#17345d" : tone === "copper" ? "#674733" : "#15635f";
      ctx.fillRect(0, 0, 1080, 760);
      ctx.strokeStyle = "#ffffff24"; ctx.lineWidth = 3;
      for (let i = -800; i < 1400; i += 120) { ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i + 780, 760); ctx.stroke(); }
      ctx.fillStyle = "#ffffff"; ctx.font = "800 45px Arial, sans-serif";
      ctx.fillText("RED DE OBRAS", 76, 115);
      ctx.font = "900 128px Arial, sans-serif";
      ctx.fillText("TRABAJO", 70, 270);
      ctx.fillText("EN OBRA", 70, 420);
    }
    const gradient = ctx.createLinearGradient(0, 390, 0, 1350);
    const base = tone === "blue" ? "7,27,65" : tone === "copper" ? "48,34,25" : "4,43,48";
    gradient.addColorStop(0, "rgba(" + base + ",0)");
    gradient.addColorStop(0.44, "rgba(" + base + ",0.68)");
    gradient.addColorStop(0.71, "rgba(" + base + ",0.98)");
    gradient.addColorStop(1, "rgba(" + base + ",1)");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 390, 1080, 960);
    ctx.textBaseline = "top";
    ctx.textAlign = "left";
    ctx.fillStyle = "#fff";
    ctx.font = "800 40px Arial, sans-serif";
    ctx.fillText("CONVOCATORIA PARA EMPRESAS", 76, 810);
    ctx.fillStyle = "#73eee0";
    ctx.fillRect(76, 874, 125, 7);
    ctx.fillStyle = "#fff";
    ctx.font = "900 80px Arial, sans-serif";
    ctx.fillText("CONTRATISTAS", 74, 908);
    let role = specialty.trim().toLocaleUpperCase("es-CL");
    const roleSize = shrink(ctx, role, 930, 100, 39);
    ctx.font = "900 " + roleSize + "px Arial, sans-serif";
    if (ctx.measureText(role).width <= 930) {
      ctx.fillText(role, 74, 1014);
    } else {
      // Limit the public artwork to one legible line, without affecting full caption.
      while (role.length > 3 && ctx.measureText(role + "…").width > 900) role = role.slice(0, -1);
      ctx.fillText(role + "…", 74, 1014);
    }
    ctx.fillStyle = "#fff";
    ctx.font = "600 35px Arial, sans-serif";
    const sector = "Sector: " + publicLocation.trim();
    const sectorSize = shrink(ctx, sector, 930, 35, 22);
    ctx.font = "600 " + sectorSize + "px Arial, sans-serif";
    ctx.fillText(sector, 76, 1140);
    ctx.fillStyle = "#61e3d7";
    ctx.fillRect(76, 1234, 929, 2);
    ctx.fillStyle = "#fff";
    ctx.font = "800 31px Arial, sans-serif";
    ctx.fillText("ESCRÍBENOS POR MENSAJE PRIVADO", 76, 1260);
    const data = canvas.toDataURL("image/jpeg", 0.84);
    if (data.length > 3_333_359) throw new Error("La imagen excede el límite, reduce su tamaño.");
    return data;
  }, [photo, specialty, publicLocation, tone, zoom, vertical]);

  const generatedImage = previewKey === compositionKey ? preview : "";
  useImperativeHandle(ref, () => ({
    exportJpeg: compose,
    reviewedContent: () => {
      if (!currentCaption || (displayedSavedImage ? !savedReady : !generatedImage)) {
        throw new Error("Revisa el texto y espera que se prepare la imagen antes de publicar.");
      }
      return {caption: currentCaption, image: displayedSavedImage ? "" : generatedImage};
    },
  }), [compose, currentCaption, displayedSavedImage, generatedImage, savedReady]);
  useEffect(() => {
    if (!enabled || displayedSavedImage || !specialty.trim() || !publicLocation.trim()) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      void compose().then((value) => {
        if (!cancelled) { setPreview(value); setPreviewKey(compositionKey); setError(""); }
      }).catch((cause: unknown) => {
        if (!cancelled) { setPreview(""); setError(cause instanceof Error ? cause.message : "No se pudo generar la imagen."); }
      });
    }, 250);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [compose, displayedSavedImage, enabled, compositionKey, publicLocation, specialty]);

  function upload(file?: File) {
    if (!file) return;
    if (!["image/png", "image/jpeg"].includes(file.type) || file.size > 8_000_000) {
      setError("Usa un JPG o PNG de hasta 8 MB."); return;
    }
    setUploadedRole(category);
    setUploaded(URL.createObjectURL(file));
    setError("");
  }
  if (!enabled) return null;
  return (
    <div className={"nsp" + (compact ? " nsp-compact" : "")}>
      <div className="nsp-heading">
        <div><strong>{compact ? "Vista previa del anuncio" : "Imagen automática"}</strong>
          <small>{compact ? "Actualizada con los datos del formulario" : "Se prepara a partir del oficio y el sector público"}</small></div>
        {compact ? <button type="button" className="nsp-edit-button" onClick={() => { setEditImage(!editImage); if (!editImage) setUsingSaved(false); }}
          aria-expanded={editImage}><Pencil size={14}/> {editImage ? "Cerrar edición" : "Editar fotografía"}</button>
          : <span>1080 × 1350 · 4:5</span>}
      </div>
      <div className="nsp-layout">
        <div className={"nsp-editor" + (compact && !editImage ? " nsp-editor-collapsed" : "")}>
          <div className="nsp-gallery">
            {savedImage && <button type="button" onClick={() => { setUsingSaved(true); setEditImage(false); }}>
              Recuperar imagen guardada
            </button>}
            {candidates.map((src, index) => (
              <button type="button" key={src} aria-label={"Fotografía " + (index + 1)}
                aria-pressed={!uploaded && choice === index}
                className={!uploaded && choice === index ? "selected" : ""}
                onClick={() => { setChoice(index); setUploaded(""); }}>
                <img src={src} alt={"Fotografía " + (index + 1) + " para la especialidad"} />
              </button>
            ))}
            <button type="button" aria-pressed={!uploaded && choice === -1} onClick={() => { setChoice(-1); setUploaded(""); }}>Diseño sin foto</button>
            <label className="nsp-upload"><ImagePlus size={20}/> Subir foto
              <input type="file" accept="image/jpeg,image/png" onChange={(e) => upload(e.target.files?.[0])}/>
            </label>
          </div>
          <label>Estilo de colores
            <select value={tone} onChange={(e) => setTone(e.target.value as "teal" | "blue" | "copper")}>
              <option value="teal">Verde petróleo · recomendado</option>
              <option value="blue">Azul profesional</option>
              <option value="copper">Cobre industrial</option>
            </select>
          </label>
          <label>Acercar fotografía
            <input type="range" min="1" max="1.85" step="0.05" value={zoom}
              onChange={(e) => setZoom(Number(e.target.value))}/>
          </label>
          <label>Ajustar encuadre
            <input type="range" min="0" max="1" step="0.05" value={vertical}
              onChange={(e) => setVertical(Number(e.target.value))}/>
          </label>
          <p>La fotografía debe corresponder al oficio y no contener marcas ni rostros sin autorización. Puedes reemplazarla por una propia.</p>
          <button type="button" className="nsp-reset" onClick={() => {
            setChoice(0); setUploaded(""); setZoom(1.12); setVertical(0.48); setTone(recruitmentTone(specialty));
          }}><RefreshCw size={14}/> Restablecer</button>
        </div>
        <div className="nsp-right">
          <div className="nsp-switch">
            <strong>Simulación del feed de Facebook</strong>
            <div><button type="button" className={!mobile ? "active" : ""} onClick={() => setMobile(false)}>Escritorio</button>
              <button type="button" className={mobile ? "active" : ""} onClick={() => setMobile(true)}>Móvil</button></div>
          </div>
          <div className={"nsp-facebook" + (mobile ? " mobile" : "")}>
            <div className="nsp-fbhead"><span className="nsp-profile"><Camera size={16}/></span><span><b>Página de Facebook</b><small>Vista previa · Público</small></span><b className="nsp-more">···</b></div>
            <div className="nsp-caption">
              <strong className="nsp-copy-headline">¡Buscamos contratistas de {specialty.trim().toLowerCase() || "…"}!</strong>
              <p className="nsp-work-summary">{publicSummary.trim() || "El resumen de las labores aparecerá aquí."}</p>
              <div className="nsp-facts" aria-label="Datos de la convocatoria">
                <span><MapPin size={13} aria-hidden="true"/> {publicLocation || "Ubicación por confirmar"}</span>
                {start && <span>Inicio: {format(start)}</span>}
              </div>
              <p className="nsp-copy-cta">¿Realizas estos trabajos? Escríbenos por mensaje privado.</p>
              <details className="nsp-caption-more"><summary>Ver el texto exacto para Facebook</summary>
                <pre>{currentCaption || captionError || "Completa el oficio y la ubicación para preparar el texto."}</pre>
              </details>
            </div>
            {displayedSavedImage || generatedImage ? <>
              <img key={displayedSavedImage || "generated"} className="nsp-poster"
                src={displayedSavedImage || generatedImage} alt={"Anuncio para " + specialty + " en " + publicLocation}
                onLoad={displayedSavedImage ? () => setSavedLoad({src: displayedSavedImage, ok: true}) : undefined}
                onError={displayedSavedImage ? () => setSavedLoad({src: displayedSavedImage, ok: false}) : undefined} />
              {savedFailed && <p role="alert" className="nsp-error">La imagen guardada no se pudo cargar. Usa Editar fotografía para reemplazarla.</p>}
            </> :
              <div className="nsp-empty">{error || (specialty.trim() && publicLocation.trim() ? "Generando imagen…" : "Completa el oficio y la comuna o sector aproximado.")}</div>}
            <div className="nsp-reactions"><span>♡ Me gusta</span><span>▤ Comentar</span><span>↗ Compartir</span></div>
          </div>
          {!photo && specialty.trim() && <p className="nsp-disclaimer">Diseño sin fotografía. Puedes subir una foto del oficio en Editar fotografía.</p>}
          {error && <p role="alert" className="nsp-error">{error}</p>}
          <p className="nsp-disclaimer"><MapPin size={13}/> En Facebook solo aparecerá la ubicación aproximada, nunca el nombre interno de la obra.</p>
        </div>
      </div>
    </div>
  );
});
export default SocialPoster;
