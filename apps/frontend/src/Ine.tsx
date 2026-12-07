import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Profile } from "./api";
import { hasAccountPermission, request } from "./api";
import {
  ArrowLeft, BarChart3, BookOpenText, Check, CheckCircle2, ChevronRight, Clock3,
  Download, FileSpreadsheet, History, Info, LockKeyhole, Pencil, Plus,
  RefreshCw, Save, Search, ShieldCheck, UploadCloud, X,
} from "lucide-react";
import "./ine.css";

type Field = "cct" | "cesp" | "ind" | "th" | "tm";
type Counts = Record<Field, number | null>;
type Tab = "registro" | "analisis" | "historico" | "auditoria" | "respaldo";
type Site = { id: string; name: string };
type SheetRow = Counts & {
  id: string | null; period: string; site_id: string | null;
  site_name: string; supervisor: string; complete: boolean;
  editable: boolean; version: number; source_sheet: string; source_row: number;
  source_status: string | null; source_total: string | number | null;
  source_percent: string | number | null;
  excel_total?: number | null; excel_percent?: number | null; excel_total_formula?: string | null; excel_percent_formula?: string | null;
  excel_total_status?: string; excel_percent_status?: string; excel_ratio_basis?: string | null; excel_ratio_denominator?: number | null;
};
type Configuration = {
  role: string; current_month: string; previous_month: string;
  sites: Site[]; available_periods: string[];
  source: { name: string; sha256: string; id: string } | null;
};
type Log = {
  id: string; actor_name: string; action: string; period: string; site_name: string;
  previous: Record<string, unknown>; current: Record<string, unknown>; created_at: string;
};
type Archive = { sheets: { id: string; name: string; rows: number }[] };
type ArchiveSheet = {
  name: string; rows: { row: number; cells: Record<string, unknown>; formulas?: Record<string, string> }[];
};

const fields: { key: Field; label: string; hint: string; color: string }[] = [
  { key: "cct", label: "CCT", hint: "Contratistas permanentes", color: "blue" },
  { key: "cesp", label: "CESP", hint: "Contratistas esporádicos", color: "cyan" },
  { key: "ind", label: "IND", hint: "Independientes", color: "amber" },
  { key: "th", label: "TH", hint: "Trabajadores hombres", color: "indigo" },
  { key: "tm", label: "TM", hint: "Trabajadoras mujeres", color: "rose" },
];
const fmtNumber = (value: number) => value.toLocaleString("es-CL");
const errText = (value: unknown) => value instanceof Error ? value.message : String(value);
const readValue = (value: string) => value.trim() === "" ? null : Number(value);
const emptyFields = (): Record<Field, string> => ({ cct: "", cesp: "", ind: "", th: "", tm: "" });
const monthLabel = (period: string) => {
  const [year, month] = period.split("-").map(Number);
  if (!year || !month || month < 1 || month > 12) return period;
  return new Intl.DateTimeFormat("es-CL", { month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(Date.UTC(year, month - 1, 1)));
};
const monthsShort = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
const rowKey = (row: SheetRow) => row.id || "site:" + row.site_id;
const sumFields = (row: Counts, names: Field[]) => names.reduce((sum, key) => sum + (row[key] || 0), 0);
const reported = (row: Counts) => fields.some(col => row[col.key] !== null);
const changedFields = (log: Log) => Object.keys(log.current).filter(key => log.previous[key] !== log.current[key]);

function checkCounts(values: Record<Field, string>): Counts {
  const output = {} as Counts;
  for (const col of fields) {
    const value = readValue(values[col.key]);
    if (value !== null && (!Number.isSafeInteger(value) || value < 0 || value > 1000000)) {
      throw new Error(col.label + ": ingresa un número entero entre 0 y 1.000.000.");
    }
    output[col.key] = value;
  }
  return output;
}

async function downloadFile(path: string, filename: string) {
  const response = await fetch("/api/v1" + path, { credentials: "include", cache: "no-store" });
  if (!response.ok) throw new Error("No se pudo descargar el archivo. Vuelve a intentarlo.");
  const objectUrl = URL.createObjectURL(await response.blob());
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}
function percent(numerator: number, denominator: number) {
  return denominator === 0 ? 0 : Math.round(numerator / denominator * 100);
}
function sheetGroup(name: string) {
  const v = name.trim().toUpperCase();
  if (/^(?:[1-9]|1[0-2])$/.test(v)) return "2026";
  if (/17\b|2017/.test(v)) return "2017";
  if (/18\b|2018/.test(v)) return "2018";
  if (/19\b|2019/.test(v)) return "2019";
  if (/20\b|2020/.test(v)) return "2020";
  return "Anteriores / otros";
}
function columnIndex(column: string) {
  return column.split("").reduce((n, letter) => n * 26 + letter.charCodeAt(0) - 64, 0);
}

export default function Ine({ user, version, onBack, logout }: {
  user: Profile; version?: string | null; onBack?: () => void; logout?: () => void;
}) {
  const admin = user.role === "admin";
  const supervisor = user.role === "ine_supervisor";
  const canWrite = admin || (supervisor && hasAccountPermission(user, "ine_write"));
  const [tab, setTab] = useState<Tab>(canWrite ? "registro" : "historico");
  const [config, setConfig] = useState<Configuration | null>(null);
  const [period, setPeriod] = useState("");
  const [rows, setRows] = useState<SheetRow[]>([]);
  const [drafts, setDrafts] = useState<Record<string, Record<Field, string>>>({});
  const [archive, setArchive] = useState<Archive | null>(null);
  const [preview, setPreview] = useState<ArchiveSheet | null>(null);
  const [selectedSheet, setSelectedSheet] = useState("");
  const [archiveFilter, setArchiveFilter] = useState("Todas");
  const [archiveSearch, setArchiveSearch] = useState("");
  const [audit, setAudit] = useState<Log[]>([]);
  const [search, setSearch] = useState("");
  const [rowFilter, setRowFilter] = useState("all");
  const [ownerFilter,setOwnerFilter]=useState("");
  const [busy, setBusy] = useState("");
  const [loading, setLoading] = useState(true);
  const [monthError,setMonthError]=useState("");
  const [analysisMetric,setAnalysisMetric]=useState<Metric>("contractors");
  const [analysisSite,setAnalysisSite]=useState("");
  const [analysisOwner,setAnalysisOwner]=useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [expandedRow, setExpandedRow] = useState("");
  const monthRequest = useRef(0);
  const [newName, setNewName] = useState("");
  const [newSiteId, setNewSiteId] = useState("");
  const [newCounts, setNewCounts] = useState<Record<Field, string>>(emptyFields);
  const [editingDetails, setEditingDetails] = useState("");
  const [detailName, setDetailName] = useState("");
  const [detailSupervisor, setDetailSupervisor] = useState("");
  const [upload, setUpload] = useState<File | null>(null);
  const [uploadYear, setUploadYear] = useState(2026);

  const loadConfig = useCallback(async () => {
    const result = await request<Configuration>("/ine/config");
    setConfig(result);
    setPeriod(previous => previous || result.current_month);
    return result;
  }, []);
  const loadMonth = useCallback(async (target: string) => {
    const sequence = ++monthRequest.current;
    const result = await request<{ rows: SheetRow[] }>("/ine/rows?period=" + encodeURIComponent(target));
    if (sequence !== monthRequest.current) return;
    setRows(result.rows);
    setDrafts({});
  }, []);
  const loadArchive = useCallback(async () => {
    const result = await request<Archive>("/ine/archive");
    setArchive(result);
    if (!selectedSheet && result.sheets.length) {
      const first = result.sheets.find(sheet => sheet.name === "10") || result.sheets[result.sheets.length - 1];
      setSelectedSheet(first.id);
    }
  }, [selectedSheet]);
  const loadAudit = useCallback(async () => {
    if (admin) setAudit(await request<Log[]>("/ine/history?limit=250"));
  }, [admin]);
  useEffect(() => {
    let active = true;
    void loadConfig().catch(e => { if (active) setError(errText(e)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [loadConfig]);
  useEffect(() => {
    if (!period) return;
    let active = true;
    setLoading(true); setMonthError("");
    void loadMonth(period)
      .catch(e => { if (active) {setMonthError(errText(e));setRows([]);} })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [period, loadMonth]);
  useEffect(() => {
    if ((tab === "historico" || tab === "respaldo") && archive === null) {
      void loadArchive().catch(e => setError(errText(e)));
    }
    if (tab === "auditoria" && admin) void loadAudit().catch(e => setError(errText(e)));
  }, [tab, archive, admin, loadArchive, loadAudit]);
  useEffect(() => {
    if (!selectedSheet || tab !== "historico") return;
    let active = true;
    setBusy("sheet");
    setPreview(null);
    void request<ArchiveSheet>("/ine/archive/" + encodeURIComponent(selectedSheet))
      .then(result => { if (active) setPreview(result); })
      .catch(e => { if (active) setError(errText(e)); })
      .finally(() => { if (active) setBusy(""); });
    return () => { active = false; setBusy(previous=>previous==="sheet"?"":previous); };
  }, [selectedSheet, tab]);

  const filteredRows = useMemo(() => rows.filter(row => {
    if (search && !(row.site_name + " " + row.supervisor).toLocaleLowerCase("es-CL")
      .includes(search.toLocaleLowerCase("es-CL"))) return false;
    if (ownerFilter && (row.supervisor.trim()||"Sin responsable definido")!==ownerFilter) return false;
    if (rowFilter === "pending" && row.complete) return false;
    if (rowFilter === "complete" && !row.complete) return false;
    if (rowFilter === "editable" && !row.editable) return false;
    return true;
  }), [rows, search, rowFilter, ownerFilter]);

  const tally = useMemo(() => {
    const totalReported = rows.filter(reported).length;
    const contractors = rows.reduce((n, r) => n + sumFields(r, ["cct", "cesp", "ind"]), 0);
    const workers = rows.reduce((n, r) => n + sumFields(r, ["th", "tm"]), 0);
    return {
      totalReported, contractors, workers,
      complete: rows.filter(row => row.complete).length,
      pending: rows.filter(row => !row.complete).length,
      editable: rows.filter(row => row.editable).length,
    };
  }, [rows]);

  function value(row: SheetRow, field: Field) {
    return drafts[rowKey(row)]?.[field] ?? (row[field] === null ? "" : String(row[field]));
  }
  function dirty(row: SheetRow) {
    const draft = drafts[rowKey(row)];
    return !!draft && fields.some(col => readValue(draft[col.key]) !== row[col.key]);
  }
  function setValue(row: SheetRow, field: Field, next: string) {
    setDrafts(previous => {
      const key = rowKey(row);
      const initial = Object.fromEntries(fields.map(col => [
        col.key, row[col.key] === null ? "" : String(row[col.key]),
      ])) as Record<Field, string>;
      return { ...previous, [key]: { ...(previous[key] || initial), [field]: next } };
    });
  }
  function pasteRow(row: SheetRow, index: number, text: string) {
    const normalized=text.replace(/\r\n/g,"\n").replace(/\n$/,"");
    if(!normalized.includes("\t")&&!normalized.includes("\n"))return false;
    const pieces=normalized.split("\t");
    if(normalized.includes("\n")||pieces.length>fields.length-index){setError("Pega una sola fila, con hasta cinco cifras desde la casilla seleccionada.");return true;}
    if(pieces.some(part=>part.trim()!==""&&(!/^\d+$/.test(part.trim())||Number(part)>1000000))){setError("El rango contiene valores inválidos. No se cambió ninguna casilla.");return true;}
    setDrafts(old=>{const current=Object.fromEntries(fields.map(c=>[c.key,value(row,c.key)])) as Record<Field,string>;pieces.forEach((part,i)=>{current[fields[index+i].key]=part.trim();});return {...old,[rowKey(row)]:current};});
    setError("");return true;
  }
  async function saveRow(row: SheetRow) {
    if (busy || !row.editable || loading) return;
    const key = rowKey(row);
    setBusy(key); setError(""); setNotice("");
    try {
      const data = checkCounts(Object.fromEntries(fields.map(col => [
        col.key, value(row, col.key),
      ])) as Record<Field, string>);
      if (row.id) {
        await request("/ine/rows/" + row.id, {
          method: "PUT", body: JSON.stringify({ ...data, version: row.version }),
        });
      } else if (row.site_id) {
        await request("/ine/rows", {
          method: "POST", body: JSON.stringify({ ...data, version: 0, site_id: row.site_id, period }),
        });
      } else {
        throw new Error("Primero crea o vincula la obra.");
      }
      await Promise.all([loadMonth(period), loadConfig()]);
      setNotice("Cambios guardados. El Excel original permanece intacto.");
    } catch (e) { setError(errText(e)); }
    finally { setBusy(""); }
  }
  async function linkRow(row: SheetRow, siteId: string) {
    if (!row.id || !admin) return;
    setBusy(rowKey(row)); setError("");
    try {
      await request("/ine/rows/" + row.id + "/link", {
        method: "PUT", body: JSON.stringify({ site_id: siteId || null }),
      });
      await loadMonth(period);
      setNotice("La vinculación se guardó sin modificar la hoja original.");
    } catch (e) { setError(errText(e)); }
    finally { setBusy(""); }
  }
  async function saveDetails(row: SheetRow) {
    if (!row.id || !admin) return;
    setBusy("details:" + row.id); setError("");
    try {
      await request("/ine/rows/" + row.id + "/details", {
        method: "PUT",
        body: JSON.stringify({ version: row.version, site_name: detailName, supervisor: detailSupervisor }),
      });
      setEditingDetails("");
      await loadMonth(period);
      setNotice("Datos de la obra actualizados. Se conservó el original y se registró la modificación.");
    } catch (e) { setError(errText(e)); }
    finally { setBusy(""); }
  }
  async function createManual() {
    if (!admin) return;
    setBusy("new"); setError(""); setNotice("");
    try {
      const result = await request<SheetRow>("/ine/rows/manual", {
        method: "POST",
        body: JSON.stringify({
          period, site_name: newName, site_id: newSiteId || null, version: 0,
          ...checkCounts(newCounts),
        }),
      });
      setShowNew(false);
      setNewName("");
      setNewSiteId("");
      setNewCounts(emptyFields());
      setSearch("");
      setRowFilter("all");
      await Promise.all([loadMonth(period), loadConfig()]);
      setNotice("Nueva obra creada: " + result.site_name + ". Ya puedes modificarla como administrador.");
    } catch (e) { setError(errText(e)); }
    finally { setBusy(""); }
  }
  async function importExcel() {
    if (!upload || !admin) return;
    const data = new FormData();
    data.append("file", upload);
    data.append("year", String(uploadYear));
    setBusy("import"); setError(""); setNotice("");
    try {
      const result = await request<{ sheets: number; transcribed_rows: number }>("/ine/import", {
        method: "POST", body: data,
      });
      setArchive(null);
      setPreview(null);
      setSelectedSheet("");
      await Promise.all([loadConfig(), loadMonth(period)]);
      setUpload(null);
      setNotice("Se transcribieron " + result.sheets + " hojas y " + result.transcribed_rows +
        " filas mensuales. El archivo original no se modificó.");
    } catch (e) { setError(errText(e)); }
    finally { setBusy(""); }
  }

  const tracking = period >= "2026-11" && !!config && period <= config.current_month;
  const sheets = (archive?.sheets || []).filter(sheet =>
    (archiveFilter === "Todas" || sheetGroup(sheet.name) === archiveFilter) &&
    (!archiveSearch.trim() || sheet.name.toLocaleLowerCase("es-CL")
      .includes(archiveSearch.trim().toLocaleLowerCase("es-CL"))));
  const sheetGroups = ["Todas", ...new Set((archive?.sheets || []).map(sheet => sheetGroup(sheet.name)))];
  const columns = [...new Set((preview?.rows || []).flatMap(line => Object.keys(line.cells)))]
    .sort((a, b) => columnIndex(a) - columnIndex(b));
  const missingCount = rows.reduce((sum, row) =>
    sum + fields.filter(col => row[col.key] === null).length, 0);
  const filledCount = rows.length * fields.length - missingCount;
  const fieldProgress = percent(filledCount, rows.length * fields.length);
  const chosen = rows.find(row => rowKey(row) === expandedRow);
  const hasUnsaved = rows.some(dirty) || !!(showNew&&(newName.trim()||newSiteId||fields.some(c=>newCounts[c.key]!==""))) || !!(chosen&&editingDetails&&(detailName!==chosen.site_name||detailSupervisor!==chosen.supervisor));
  useEffect(()=>{if(!hasUnsaved)return;const handler=(event:BeforeUnloadEvent)=>{event.preventDefault();event.returnValue="";};window.addEventListener("beforeunload",handler);return()=>window.removeEventListener("beforeunload",handler);},[hasUnsaved]);
  const allowLeave=()=>{if(hasUnsaved){setError("Guarda o descarta los cambios antes de continuar.");return false;}return !busy;};
  const ownerName = (row: SheetRow) => row.supervisor.trim() || "Sin responsable definido";
  const assignedNames = [...new Set(rows.map(ownerName))].sort((a,b)=>a.localeCompare(b,"es-CL"));
  const ownerStatus = assignedNames.map(name => {
    const assigned = rows.filter(row => ownerName(row) === name);
    return {name,total:assigned.length,pending:assigned.filter(row=>!row.complete).length};
  }).sort((a,b)=>b.pending-a.pending || a.name.localeCompare(b.name,"es-CL"));
  const selectOwnerPending = (name:string) => {
    setSearch("");setOwnerFilter(name);setRowFilter("pending");
  };
  const openRow = (row: SheetRow) => {
    if (!row.editable || busy || loading) return;
    if (hasUnsaved && (!chosen || rowKey(chosen) !== rowKey(row))) {
      setError("Guarda los cambios de la obra seleccionada antes de continuar."); return;
    }
    setExpandedRow(rowKey(row)); setEditingDetails("");
    window.setTimeout(() => {
      const input = document.getElementById("ine-cell-" + rowKey(row) + "-" +
        (fields.find(col => row[col.key] === null)?.key || "cct"));
      input?.focus({preventScroll:true});
      input?.scrollIntoView({behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block:"nearest"});
    }, 60);
  };
  const changeTab = (next: Tab) => { if (busy==="sheet"&&!hasUnsaved){setError("");setNotice("");setTab(next);return;} if(allowLeave()){setError("");setNotice("");setTab(next);} };
  const gotoMonth = (next: string) => {
    if (!next || next === period || busy) return;
    if (!allowLeave()) return;
    if(next.slice(0,4)!==period.slice(0,4)){setAnalysisSite("");setAnalysisOwner("");}
    ++monthRequest.current;
    setError("");setNotice("");setMonthError("");
    setLoading(true); setRows([]); setPeriod(next); setExpandedRow(""); setEditingDetails("");
    setRowFilter("all"); setSearch(""); setOwnerFilter("");
  };

  return <main className="ine ine-v2051 ine-simplified ine-analytics-ux">
    <header className="ine-simple-header">
      <div className="ine-simple-heading">
        {onBack && <button className="ine-back" type="button" onClick={()=>{if(allowLeave())onBack();}}>
          <ArrowLeft size={15}/> Volver a GALANT</button>}
        <h1>INE</h1><small className="ine-release">{version}</small>
      </div>
      <div className="ine-simple-user">
        <span>{admin ? <ShieldCheck size={15}/> : <LockKeyhole size={15}/>}
          {admin ? "Administrador" : supervisor ? "Supervisor INE" : "Consulta"}</span>
        {logout && <button type="button" onClick={()=>{if(allowLeave())logout();}}>Cerrar sesión</button>}
      </div>
    </header>

    {error && <div className="ine-alert ine-error" role="alert">{error}
      <button type="button" onClick={() => setError("")} aria-label="Cerrar error"><X size={16}/></button></div>}
    {notice && <div className="ine-alert ine-success" role="status">{notice}
      <button type="button" onClick={() => setNotice("")} aria-label="Cerrar aviso"><X size={16}/></button></div>}

    <div className="ine-simple-toolbar">
      <div className="ine-period-controls">
        <label>Mes<select aria-label="Seleccionar mes" disabled={!period||!!busy} value={period.slice(5,7)} onChange={event=>gotoMonth(period.slice(0,4)+"-"+event.target.value)}>{Array.from({length:12},(_,i)=><option key={i} value={String(i+1).padStart(2,"0")}>{new Intl.DateTimeFormat("es-CL",{month:"long",timeZone:"UTC"}).format(new Date(Date.UTC(2026,i,1)))}</option>)}</select></label>
        <label>Año<select aria-label="Seleccionar año" disabled={!period||!!busy} value={period.slice(0,4)} onChange={event=>gotoMonth(event.target.value+period.slice(4))}>{Array.from({length:300},(_,i)=>2199-i).map(y=><option key={y} value={String(y)}>{y}</option>)}</select></label>
      </div>
      {config && <div className="ine-simple-date-actions">
        <button type="button" className={period === config.current_month ? "selected" : ""}
          onClick={() => gotoMonth(config.current_month)}>Mes actual</button>
        <button type="button" className={period === config.previous_month ? "selected" : ""}
          onClick={() => gotoMonth(config.previous_month)}>Mes anterior</button>
      </div>}
      <button type="button" className="ine-simple-refresh" disabled={!period || loading || !!busy}
        onClick={() => { if (!allowLeave()) return; setLoading(true);setMonthError("");void loadMonth(period).catch(e=>{setMonthError(errText(e));setRows([]);}).finally(()=>setLoading(false)); }}>
        <RefreshCw size={15}/> Actualizar</button>
    </div>
    {period && <div className="ine-ux-months" aria-label="Meses del año">
      {monthsShort.map((label, index) => {
        const target = period.slice(0,4) + "-" + String(index+1).padStart(2,"0");
        return <button type="button" key={target} aria-pressed={period===target} disabled={!!busy}
          onClick={() => gotoMonth(target)}>{label}</button>;
      })}
    </div>}
    <nav className="ine-simple-tabs" aria-label="Secciones INE">
      <button type="button" className={tab === "registro" ? "selected" : ""}
        aria-current={tab==="registro"?"page":undefined} onClick={()=>changeTab("registro")}><FileSpreadsheet size={16}/> Rellenar y consultar</button>
      <button type="button" className={tab === "analisis" ? "selected" : ""}
        aria-current={tab==="analisis"?"page":undefined} onClick={()=>changeTab("analisis")}><BarChart3 size={16}/> Análisis y evolución</button>
      <button type="button" className={tab === "historico" ? "selected" : ""}
        onClick={()=>changeTab("historico")}><BookOpenText size={16}/> Histórico del Excel</button>
      {admin && <button type="button" className={tab === "auditoria" ? "selected" : ""}
        onClick={()=>changeTab("auditoria")}><History size={16}/> Registro de cambios</button>}
      {admin && <button type="button" className={tab === "respaldo" ? "selected" : ""}
        onClick={()=>changeTab("respaldo")}><Download size={16}/> Respaldos</button>}
    </nav>

    {tab === "registro" && <>
      {!config?.source && !loading && <div className="ine-source-banner">
        <div><Info size={18}/><span><strong>El Excel original aún no se ha importado.</strong>
          {" "}Solo aparecen las obras ya registradas en GALANT.</span></div>
        {admin && <button type="button" onClick={()=>changeTab("respaldo")}>
          Importar Excel <ChevronRight size={15}/></button>}
      </div>}

      {tracking && <section className="ine-compact-summary">
        <button type="button" disabled={hasUnsaved} aria-pressed={rowFilter==="all"} onClick={()=>setRowFilter("all")}>Obras <b>{rows.length}</b></button>
        <button type="button" disabled={hasUnsaved} aria-pressed={rowFilter==="complete"} onClick={()=>setRowFilter("complete")}>Completas <b>{tally.complete}</b></button>
        <button type="button" disabled={hasUnsaved} aria-pressed={rowFilter==="pending"} onClick={()=>setRowFilter("pending")}>Por rellenar <b>{tally.pending}</b></button>
        <div>Campos informados · {filledCount}/{rows.length*5} <b>{rows.length?fieldProgress+"%":"—"}</b><div className="ine-compact-track"><i style={{width:fieldProgress+"%"}}/></div></div>
      </section>}
      <details className="ine-compact-help"><summary><Info size={14}/> Ayuda y permisos</summary><p>{admin ? "Puedes editar cualquier mes y obra." : canWrite ? "Puedes revisar todos los meses, pero editar solo tus obras del mes actual y anterior." : "Consulta de solo lectura para tu perfil."} Las casillas vacías no se cuentan como cero.</p></details>

      {chosen && chosen.editable && editingDetails && <section id="ine-quick-editor" className="ine-simple-editor">
        <div className="ine-section-head">
          <div><span className="ine-eyebrow">EDICIÓN RÁPIDA</span>
            <h2>{chosen.site_name}</h2><p>Nombre, responsable y vínculo de la obra.</p></div>
          <button type="button" className="ine-simple-close" onClick={() => {if(hasUnsaved&&!window.confirm("¿Descartar los cambios de edición?"))return;setDrafts({});setError("");setEditingDetails("");}}><X size={16}/> Cerrar</button>
        </div>
        {admin && chosen.id && <div className="ine-details-access">
          <button type="button" className="ine-text-action" onClick={() => {
            if (editingDetails === chosen.id) setEditingDetails("");
            else { setDetailName(chosen.site_name); setDetailSupervisor(chosen.supervisor); setEditingDetails(chosen.id || ""); }
          }}><Pencil size={14}/> Editar nombre, supervisor o vínculo</button>
          {editingDetails === chosen.id && <div className="ine-details-editor">
            <label>Nombre de la obra<input value={detailName} maxLength={200}
              onChange={event => setDetailName(event.target.value)}/></label>
            <label>Supervisor<input value={detailSupervisor} maxLength={180}
              onChange={event => setDetailSupervisor(event.target.value)}/></label>
            <label>Vincular a GALANT<select value={chosen.site_id || ""}
              onChange={event => void linkRow(chosen, event.target.value)}>
              <option value="">Sin vincular</option>{config?.sites.map(site =>
                <option value={site.id} key={site.id}>{site.name}</option>)}</select></label>
            <button type="button" className="ine-save" disabled={!!busy || !detailName.trim()}
              onClick={() => void saveDetails(chosen)}><Save size={15}/> Guardar</button>
          </div>}
        </div>}

      </section>}

      {admin && showNew && <section className="ine-new-record ine-simple-new">
        <div className="ine-section-head"><div><span className="ine-eyebrow">ADMINISTRADOR</span>
          <h2>Agregar una obra</h2><p>También puedes crear registros de meses anteriores.</p></div>
          <button type="button" className="ine-simple-close" onClick={() => {if(!hasUnsaved||window.confirm("¿Descartar la nueva obra sin guardar?")){setShowNew(false);setNewName("");setNewSiteId("");setNewCounts(emptyFields());setError("");}}}><X size={15}/> Cerrar</button></div>
        <div className="ine-new-grid">
          <label>Obra GALANT (opcional)<select value={newSiteId} onChange={event => {
            const id = event.target.value; setNewSiteId(id);
            const site = config?.sites.find(item => item.id === id);
            if (site) setNewName(site.name);
          }}><option value="">Sin vincular</option>
            {config?.sites.map(site => <option value={site.id} key={site.id}>{site.name}</option>)}</select></label>
          <label>Nombre de la obra<input value={newName} maxLength={200}
            placeholder="Nombre de la obra" onChange={event => setNewName(event.target.value)}/></label>
        </div>
        <div className="ine-new-counts">{fields.map(col => <label key={col.key}>
          <span>{col.label}</span><input type="number" min={0} max={1000000} step={1}
            value={newCounts[col.key]} placeholder="Pendiente"
            onChange={event => setNewCounts(previous => ({...previous, [col.key]: event.target.value}))}/>
        </label>)}</div>
        <div className="ine-new-actions"><small>Los valores sin información se dejan vacíos.</small>
          <button type="button" className="ine-save" disabled={!newName.trim() || !!busy}
            onClick={() => void createManual()}><Plus size={15}/> Crear obra</button></div>
      </section>}

      <section id="ine-all-rows" className="ine-all-rows">
        <div className="ine-dashboard-section-head">
          <div><h2>{rowFilter==="pending"?"Obras por rellenar":rowFilter==="complete"?"Obras completas":"Todas las obras"}</h2></div>
          {admin && <button type="button" className="ine-primary-action" disabled={hasUnsaved||!!busy} onClick={() => {
            setShowNew(true);
            window.setTimeout(() => document.querySelector(".ine-simple-new")?.scrollIntoView({behavior:"smooth"}), 50);
          }}><Plus size={15}/> Agregar obra</button>}
        </div>
        {tracking && !loading && !monthError && ownerStatus.length>0 && <div className="ine-owner-strip" role="region" aria-label="Pendientes por responsable" tabIndex={0}>
          <button type="button" aria-pressed={rowFilter==="pending"&&!ownerFilter} disabled={hasUnsaved||!!busy} onClick={()=>selectOwnerPending("")}><span>Todos</span><b>{tally.pending}/{rows.length}</b></button>
          {ownerStatus.map(o=><button key={o.name} type="button" className={o.pending===0?"done":""} aria-pressed={rowFilter==="pending"&&ownerFilter===o.name} disabled={hasUnsaved||!!busy} onClick={()=>selectOwnerPending(o.name)}><span>{o.name}</span><b>{o.pending}/{o.total}</b><small>pendientes</small></button>)}
        </div>}
        <div className="ine-all-filters">
          <label className="ine-search"><Search size={16}/>
            <input type="search" disabled={hasUnsaved} value={search} onChange={event => setSearch(event.target.value)}
              placeholder="Buscar obra o supervisor" aria-label="Buscar obra o supervisor"/></label>
          <div className="ine-filter-buttons">
            {(tracking ? [["all","Todas"],["pending","Por rellenar"],["complete","Completas"]] : [["all","Todas"]]).map(([key,label]) =>
              <button type="button" key={key} className={rowFilter===key?"selected":""} disabled={hasUnsaved}
                onClick={()=>setRowFilter(key)}>{label}</button>)}
          </div>
          <select aria-label="Responsable" disabled={hasUnsaved} value={ownerFilter} onChange={e=>setOwnerFilter(e.target.value)}><option value="">Todos los responsables</option>{assignedNames.map(n=><option key={n}>{n}</option>)}</select><span className="ine-table-count">{filteredRows.length} obras</span>
        </div>
        <div className="ine-table-wrap" tabIndex={0} role="region" aria-label="Registro de obras, desplazamiento horizontal"><table className="ine-control-table" aria-label="Registro mensual de obras">
          <thead><tr><th scope="col">Obra / responsable</th>{tracking && <><th>Estado</th><th>Avance</th></>}
            {fields.map(col=><th scope="col" key={col.key} title={col.hint}>{col.label}</th>)}<th>Total Excel</th><th>% IND Excel</th><th scope="col">Acciones</th></tr></thead>
          <tbody>{filteredRows.map(row=>{
            const filled=fields.filter(col=>row[col.key]!==null).length;
            const editing = expandedRow === rowKey(row) && row.editable;
            return <tr key={rowKey(row)} className={(tracking ? row.complete ? "ine-ux-done" : reported(row) ? "ine-ux-part" : "ine-ux-empty" : "") + (editing ? " ine-ux-editing" : "")}>
              <th scope="row" className="ine-row-name"><strong>{row.site_name}</strong><small>{row.supervisor || "—"}</small></th>
              {tracking && <><td><span className={"ine-table-status "+(row.complete?"done":reported(row)?"part":"empty")}>
                {row.complete?<><CheckCircle2 size={13}/> Completa</>:reported(row)?"En progreso":"Por rellenar"}</span>{!row.complete&&<div className="ine-missing-fields" aria-label={"Faltan: "+fields.filter(col=>row[col.key]===null).map(col=>col.hint).join(", ")}>{fields.filter(col=>row[col.key]===null).map(col=><span key={col.key} title={col.hint}>{col.label}</span>)}</div>}</td>
              <td><div className="ine-table-progress"><span style={{width:(filled/5*100)+"%"}}/></div><small>{filled}/5</small></td></>}
              {fields.map((col,index)=><td className={tracking && row[col.key]===null?"ine-null":""} key={col.key}>
                {editing ? <input className={"ine-ux-cell " + (tracking && value(row,col.key)==="" ? "missing" : "")}
                  id={"ine-cell-"+rowKey(row)+"-"+col.key} type="number" min={0} max={1000000} step={1}
                  aria-label={col.hint+" de "+row.site_name} placeholder="—" disabled={!!busy}
                  value={value(row,col.key)} onChange={event=>setValue(row,col.key,event.target.value)}
                  onPaste={event=>{if(pasteRow(row,index,event.clipboardData.getData("text/plain")))event.preventDefault();}}
                  onKeyDown={event=>{
                    if(event.key==="Enter"){event.preventDefault();const next=fields[index+1];
                      if(next) document.getElementById("ine-cell-"+rowKey(row)+"-"+next.key)?.focus();
                      else if(dirty(row)&&!busy) void saveRow(row);}
                  }}/> : row[col.key]===null?"—":fmtNumber(row[col.key]??0)}</td>)}
              <td title={row.excel_total_formula||"Sin fórmula disponible"}>{row.excel_total==null?"—":fmtNumber(row.excel_total)}</td><td title={row.excel_percent_formula||"Sin fórmula disponible"}>{row.excel_percent==null?"—":ratioLabel(row.excel_percent)}</td><td><div className="ine-ux-actions">{row.editable ? editing ? <>
                <button type="button" className="ine-save" disabled={!!busy || !dirty(row)} onClick={()=>void saveRow(row)}>
                  <Save size={14}/>{busy===rowKey(row)?"Guardando…":"Guardar"}</button>
                <button type="button" className="ine-table-edit" disabled={!!busy} onClick={()=>{if(dirty(row)&&!window.confirm("¿Descartar las cifras sin guardar?"))return;setDrafts(old=>{const copy={...old};delete copy[rowKey(row)];return copy;});setError("");setExpandedRow("");setEditingDetails("");}}>Cerrar</button>
                {admin && row.id && <button type="button" className="ine-table-edit" disabled={!!busy || dirty(row)} onClick={()=>{setDetailName(row.site_name);setDetailSupervisor(row.supervisor);setEditingDetails(row.id || "");window.setTimeout(()=>document.getElementById("ine-quick-editor")?.scrollIntoView({block:"nearest"}),50);}}>Datos de obra</button>}
                </> : <button type="button" className="ine-table-edit" disabled={!!busy || loading} onClick={()=>openRow(row)}>Rellenar <Pencil size={13}/></button>
                : <LockKeyhole size={14} color="#94a3b8"/>}</div></td>
            </tr>;
          })}</tbody></table>
          {!filteredRows.length && <div className="ine-simple-empty" role="status"><Info size={22}/><span>{loading?"Cargando obras…":monthError?"No se pudo consultar el mes. "+monthError:rows.length?"No hay obras que coincidan con la búsqueda.":"No hay registros para este mes."}</span></div>}
        </div>
      </section>
    </>}

    {tab === "analisis" && period && <IneAnalytics key={period.slice(0,4)} period={period} rows={rows} loadingMonth={loading} monthError={monthError} metric={analysisMetric} setMetric={setAnalysisMetric} site={analysisSite} setSite={setAnalysisSite} owner={analysisOwner} setOwner={setAnalysisOwner} onMonth={gotoMonth}/>}
    {tab === "historico" && <section className="ine-panel ine-history-library">
      <div className="ine-section-head"><div><span className="ine-eyebrow">CONSULTA DE SOLO LECTURA</span>
        <h2>Histórico del Excel</h2><p>Consulta cualquier hoja original. No se modifican sus cifras ni fórmulas.</p></div>
        <span className="ine-history-lock"><LockKeyhole size={14}/> Solo lectura</span></div>
      {archive?.sheets.length ? <div className="ine-archive-layout">
        <aside className="ine-archive-sidebar">
          <div className="ine-archive-search"><Search size={15}/><input type="search"
            value={archiveSearch} onChange={event=>setArchiveSearch(event.target.value)}
            placeholder="Buscar hoja" aria-label="Buscar hoja"/></div>
          <select aria-label="Filtrar año" value={archiveFilter} onChange={event=>setArchiveFilter(event.target.value)}>
            {sheetGroups.map(group=><option key={group} value={group}>{group}</option>)}</select>
          <p>{archive.sheets.length} hojas disponibles</p>
          <div className="ine-sheet-list">{sheets.map(sheet=><button type="button" key={sheet.id}
            className={selectedSheet===sheet.id?"selected":""} onClick={()=>setSelectedSheet(sheet.id)}>
            <span><BookOpenText size={13}/>{sheet.name}</span></button>)}</div>
        </aside>
        <div className="ine-archive-main">
          {busy==="sheet"||!preview?<div className="ine-loading">Cargando hoja…</div>:<>
            <div className="ine-archive-heading"><div><span>EXCEL ORIGINAL</span><h3>{preview.name}</h3>
              <p>{preview.rows.length} filas con contenido</p></div><span><LockKeyhole size={14}/> Protegido</span></div>
            <div className="ine-table-scroll ine-historic-scroll"><table className="ine-original-table">
              <thead><tr><th>Fila</th>{columns.map(col=><th key={col}>{col}</th>)}</tr></thead>
              <tbody>{preview.rows.map(line=><tr key={line.row}><th>{line.row}</th>
                {columns.map(col=>{
                  const val=line.cells[col],display=val==null?"":String(val);
                  return <td key={col} title={line.formulas?.[col]||display}
                    className={(display.startsWith("#")?"ine-error-cell ":"")+
                    (line.formulas?.[col]?"ine-formula-cell":"")}>{display}</td>;
                })}</tr>)}</tbody></table></div>
            <p className="ine-footnote"><Info size={14}/> Las fórmulas del Excel se conservan. Puede haber errores presentes en el archivo original.</p>
          </>}
        </div>
      </div>:<div className="ine-simple-empty"><BookOpenText size={26}/>
        <strong>Histórico pendiente de cargar</strong><span>El administrador debe importar el Excel original una vez.</span>
        {admin&&<button type="button" className="ine-primary-action" onClick={()=>changeTab("respaldo")}>Ir a importar</button>}
      </div>}
    </section>}

    {tab === "auditoria" && admin && <section className="ine-panel">
      <div className="ine-section-head"><div><span className="ine-eyebrow">SOLO ADMINISTRADORES</span>
        <h2>Registro de cambios</h2><p>Quién modificó una obra, cuándo y qué cifras cambiaron.</p></div>
        <span className="ine-history-lock"><ShieldCheck size={14}/> Privado</span></div>
      {audit.length?<div className="ine-history">{audit.map(log=><article key={log.id}>
        <div><b>{log.actor_name}</b><time>{new Date(log.created_at).toLocaleString("es-CL",{timeZone:"America/Santiago"})}</time></div>
        <p>{log.site_name} · {monthLabel(log.period)} · {log.action==="create"?"Nuevo registro":log.action==="link"?"Vinculación":log.action==="details"?"Datos de obra":"Modificación"}</p>
        {changedFields(log).map(field=><div className="ine-diff" key={field}>
          <strong>{field.toUpperCase()}</strong><span>{String(log.previous[field]??"Vacío")}</span>
          <ChevronRight size={13}/><b>{String(log.current[field]??"Vacío")}</b></div>)}</article>)}</div>:
        <div className="ine-simple-empty"><Info size={23}/><span>Todavía no se registran cambios.</span></div>}
    </section>}

    {tab === "respaldo" && admin && <section className="ine-panel ine-backup-panel">
      <div className="ine-section-head"><div><span className="ine-eyebrow">ARCHIVOS</span>
        <h2>Excel original y respaldo</h2><p>El archivo original se conserva intacto. Los cambios se guardan en GALANT.</p></div></div>
      <div className="ine-archive-actions">
        <div className="ine-archive-card"><BookOpenText size={24}/><h3>Excel original</h3>
          <p>{config?.source?.name || "Todavía no se ha importado."}</p>
          {config?.source&&<button type="button" onClick={()=>void downloadFile("/ine/original","INE-original-sin-modificaciones.xlsx").catch(e=>setError(errText(e)))}>
            <Download size={15}/> Descargar original</button>}</div>
        <div className="ine-archive-card"><Download size={24}/><h3>Respaldo de GALANT</h3>
          <p>Descarga las cifras registradas del año {period.slice(0,4)}.</p>
          <button type="button" onClick={()=>void downloadFile("/ine/export?year="+period.slice(0,4),
            "GALANT-INE-respaldo-"+period.slice(0,4)+".xlsx").catch(e=>setError(errText(e)))}>
            <Download size={15}/> Descargar respaldo</button></div>
      </div>
      {!config?.source&&<section className="ine-import"><h3>Importar el Excel original</h3>
        <p>Solo una vez. El archivo original se conserva sin modificaciones y todas sus hojas podrán consultarse.</p>
        <div className="ine-import-form">
          <label>Año<input type="number" min={1900} max={2199} value={uploadYear}
            onChange={event=>setUploadYear(Number(event.target.value))}/></label>
          <label>Archivo .xlsx<input type="file" accept=".xlsx"
            onChange={event=>setUpload(event.target.files?.[0]||null)}/></label>
          <button type="button" disabled={!upload||!!busy} onClick={()=>void importExcel()}>
            <UploadCloud size={15}/>{busy==="import"?"Transcribiendo…":"Transcribir sin modificar"}</button>
        </div></section>}
    </section>}
  </main>;
}



type Metric=Field|"contractors"|"workers"|"share"|"excel_total"|"excel_percent";
const labels:Record<Metric,string>={cct:"Permanentes",cesp:"Esporádicos",ind:"Independientes",th:"Hombres",tm:"Mujeres",contractors:"Total 3 categorías",workers:"Total trabajadores",share:"% IND de las 3 categorías",excel_total:"Total obra Excel",excel_percent:"% IND Excel"};
const colors:Record<Metric,string>={cct:"#2468a9",cesp:"#078783",ind:"#9254bc",th:"#435db9",tm:"#bb4e85",contractors:"#167f77",workers:"#435db9",share:"#9254bc",excel_total:"#147658",excel_percent:"#a06318"};
const metrics=Object.keys(labels) as Metric[];
const ratioLabel=(v:number)=>new Intl.NumberFormat("es-CL",{style:"percent",maximumFractionDigits:2}).format(v);
const formatMetric=(v:number|null,m:Metric)=>v===null?"—":m==="share"||m==="excel_percent"?ratioLabel(v):fmtNumber(v);
function chartScale(values:number[],metric:Metric){
  const ratio=metric==="share"||metric==="excel_percent";
  const peak=Math.max(0,...values);
  if(ratio){const max=Math.max(1,Math.ceil(peak));return {max,ticks:[0,.25,.5,.75,1].map(f=>max*f)};}
  const rough=Math.max(1,peak/4),power=10**Math.floor(Math.log10(rough)),step=([1,2,5,10].find(x=>x*power>=rough)||10)*power;
  const max=Math.max(step,Math.ceil(peak/step)*step);
  return {max,ticks:Array.from({length:Math.round(max/step)+1},(_,i)=>i*step)};
}
function observed(r:SheetRow,m:Metric):number|null{
  if(m==="excel_total"||m==="excel_percent")return r[m]??null;
  if(m==="share"){const total=observed(r,"contractors");return total!==null&&total>0&&r.ind!==null?r.ind/total:null;}
  if(m==="contractors"||m==="workers"){const keys:Field[]=m==="contractors"?["cct","cesp","ind"]:["th","tm"];return keys.every(k=>r[k]!==null)?sumFields(r,keys):null;}
  return r[m];
}
function aggregate(data:SheetRow[],m:Metric):number|null{
  if(m==="excel_percent"){
    if(data.length===1)return observed(data[0],m);
    const active=data.filter(reported);
    if(!active.length||active.some(r=>r.excel_ratio_basis==null||r.excel_ratio_denominator==null||r.excel_percent==null||r.ind==null))return null;
    if(new Set(active.map(r=>r.excel_ratio_basis)).size!==1)return null;
    const denominator=active.reduce((n,r)=>n+(r.excel_ratio_denominator??0),0);
    return denominator>0?active.reduce((n,r)=>n+(r.ind??0),0)/denominator:null;
  }
  if(m==="share"){const eligible=data.filter(r=>observed(r,"contractors")!==null);const total=eligible.reduce((n,r)=>n+(observed(r,"contractors")??0),0);return total?eligible.reduce((n,r)=>n+(r.ind??0),0)/total:null;}
  const values=data.map(r=>observed(r,m)).filter((v):v is number=>v!==null);
  return values.length?values.reduce((n,v)=>n+v,0):null;
}
function IneAnalytics({period,rows,loadingMonth,monthError,metric,setMetric,site,setSite,owner,setOwner,onMonth}:{period:string;rows:SheetRow[];loadingMonth:boolean;monthError:string;metric:Metric;setMetric:(m:Metric)=>void;site:string;setSite:(s:string)=>void;owner:string;setOwner:(s:string)=>void;onMonth:(p:string)=>void}){
  const [compare,setCompare]=useState<string[]>([]);
  const [showAnnual,setShowAnnual]=useState(false);
  const [history,setHistory]=useState<Record<string,SheetRow[]>>({}),[historyError,setHistoryError]=useState(""),[waiting,setWaiting]=useState(true);
  const year=period.slice(0,4),periods=monthsShort.map((_,i)=>year+"-"+String(i+1).padStart(2,"0"));
  const identity=(r:SheetRow)=>r.site_id?"site:"+r.site_id:"name:"+r.site_name.trim().toLocaleUpperCase("es-CL");
  useEffect(()=>{let active=true;setWaiting(true);setHistoryError("");
    const controller=new AbortController();
    void (async()=>{const targets=Array.from({length:12},(_,i)=>year+"-"+String(i+1).padStart(2,"0"));let valid:Record<string,SheetRow[]>={};for(let i=0;i<targets.length&&active;i+=3){const batch=await Promise.allSettled(targets.slice(i,i+3).map(async p=>{const result=await request<{rows:SheetRow[]}>("/ine/rows?period="+encodeURIComponent(p),{signal:controller.signal});return [p,result.rows] as const;}));if(!active)return;valid={...valid,...Object.fromEntries(batch.flatMap(r=>r.status==="fulfilled"?[r.value]:[]))};setHistory(valid);}if(active){setHistoryError(Object.keys(valid).length<12?"Algunos meses no pudieron consultarse.":"");setWaiting(false);}})();return()=>{active=false;controller.abort();};},[year]);
  useEffect(()=>{if(!loadingMonth&&!monthError)setHistory(previous=>({...previous,[period]:rows}));},[period,rows,loadingMonth,monthError]);
  const all=[...Object.values(history).flat(),...rows],sites=Array.from(new Map(all.map(r=>[identity(r),r])).values()).sort((a,b)=>a.site_name.localeCompare(b.site_name,"es-CL")),owners=[...new Set(all.map(r=>r.supervisor.trim()||"Sin responsable definido"))].sort();
  const scope=(data:SheetRow[])=>data.filter(r=>(!site||identity(r)===site)&&(!owner||(r.supervisor.trim()||"Sin responsable definido")===owner));
  const selected=scope(monthError?[]:loadingMonth?history[period]||[]:rows),monthly=periods.map(p=>scope(p===period?monthError?[]:loadingMonth?history[p]||[]:rows:history[p]||[])),series:Metric[]=metric==="contractors"?["cct","cesp","ind","contractors"]:[metric];
  const trend=(data:SheetRow[],m:Metric)=>aggregate(metric==="contractors"?data.filter(r=>observed(r,"contractors")!==null):data,m);
  const points=monthly.map(data=>aggregate(data,metric)),{max,ticks}=chartScale(monthly.flatMap(data=>series.map(m=>trend(data,m)??0)),metric),index=periods.indexOf(period),now=points[index]??null,prev=points[index-1]??null,delta=now!==null&&prev!==null?now-prev:null;
  const comparison=compare.map(key=>({key,name:sites.find(r=>identity(r)===key)?.site_name||key,values:periods.map(p=>aggregate((p===period?(monthError?[]:loadingMonth?history[p]||[]:rows):history[p]||[]).filter(r=>identity(r)===key),metric))}));
  const {max:compareMax,ticks:compareTicks}=chartScale(comparison.flatMap(s=>s.values.map(v=>v??0)),metric);
  const compareColors=["#2563a8","#078783","#9254bc"];
  const ranked=selected.map(r=>({r,v:observed(r,metric)})).filter((x):x is {r:SheetRow;v:number}=>x.v!==null).sort((a,b)=>b.v-a.v),rankMax=Math.max(1,...ranked.map(x=>x.v));
  return <section className="ine-ux-analysis ine-pro-analysis">
    <div className="ine-ux-chart-head"><div><h2>Análisis · {monthLabel(period)}</h2><p>{monthError?"No se pudo consultar el mes":loadingMonth?"Actualizando mes…":selected.filter(reported).length+"/"+selected.length+" obras con datos"}</p></div><label>Obra<select aria-label="Obra" value={site} onChange={e=>setSite(e.target.value)}><option value="">Todas las obras</option>{sites.map(r=><option key={identity(r)} value={identity(r)}>{r.site_name}</option>)}</select></label><label>Responsable<select aria-label="Responsable" value={owner} onChange={e=>setOwner(e.target.value)}><option value="">Todos</option>{owners.map(n=><option key={n}>{n}</option>)}</select></label><button className="ine-table-edit" onClick={()=>{setSite("");setOwner("");}}>Limpiar filtros</button></div>
    <div className="ine-pro-kpis">{metrics.map(m=><button key={m} data-metric={m} type="button" aria-pressed={metric===m} style={{borderLeftColor:colors[m]}} onClick={()=>setMetric(m)}><span>{labels[m]}</span><b>{formatMetric(aggregate(selected,m),m)}</b><small>{m==="excel_percent"&&selected.length!==1?"Ponderado si la base coincide; no total oficial":selected.filter(r=>observed(r,m)!==null).length+"/"+selected.length+" obras con cifra"}</small></button>)}</div>
    <section className="ine-simple-chart"><h3>Evolución {year} · {labels[metric]}</h3>{metric==="contractors"&&<p className="ine-analysis-caption">Solo obras con las tres categorías informadas.</p>}{waiting&&<p role="status">Cargando meses…</p>}{historyError&&<p role="alert">{historyError}</p>}
    <div className="ine-pro-legend">{series.map(m=><span key={m} style={{color:colors[m]}}>● {labels[m]}</span>)}</div>
    <div className="ine-ux-line-scroll"><svg viewBox="0 0 760 245" role="img" aria-label={"Evolución "+labels[metric]}>
    {ticks.map(v=><g key={v}><line x1="55" x2="735" y1={200-v/max*165} y2={200-v/max*165} stroke="#dce5ec"/><text data-axis-tick="true" x="48" y={204-v/max*165} textAnchor="end" fontSize="11" fill="#475569">{formatMetric(v,metric)}</text></g>)}
    {index>=0&&<rect x={60+index*59-18} y="22" width="36" height="180" rx="6" fill="#e9f1f7"/>}
    {series.map(m=>monthly.map((data,i)=>{const v=trend(data,m),p=i?trend(monthly[i-1],m):null,x=60+i*59;return v===null?null:<g key={m+i}>{p!==null&&<line x1={x-59} y1={200-p/max*165} x2={x} y2={200-v/max*165} stroke={colors[m]} strokeWidth={m==="contractors"?3:2}/>}<circle cx={x} cy={200-v/max*165} r={i===index?5:3.5} fill={colors[m]}><title>{monthsShort[i]} · {labels[m]}: {formatMetric(v,m)}</title></circle></g>}))}
    {monthsShort.map((n,i)=><text key={n} x={60+i*59} y="224" fontSize="11" fill="#475569" textAnchor="middle">{n}</text>)}</svg></div>
    <div className="ine-ux-month-values">{periods.map((p,i)=><button key={p} type="button" aria-pressed={p===period} onClick={()=>onMonth(p)}><span>{monthsShort[i]}</span><b>{formatMetric(points[i],metric)}</b></button>)}</div>
    <div className="ine-ux-insights"><strong>Lectura del período</strong><p>{now===null?"Sin cifra comparable para "+monthLabel(period):delta===null?"Sin cifra del mes inmediatamente anterior.":metric==="share"||metric==="excel_percent"?"Variación: "+(delta*100).toFixed(2)+" puntos porcentuales.":"Variación: "+(delta>0?"+":"")+fmtNumber(delta)+(prev?" ("+(delta/prev*100).toFixed(1)+"%).":".")}</p><details><summary>Cómo se calculan las cifras</summary><p>La cobertura de obras puede variar. El % Excel consolidado se pondera solo si todas las obras informadas comparten una misma base verificable; no representa necesariamente el total oficial de la hoja.</p></details></div></section>
    <section className="ine-simple-chart ine-compare"><h3>Comparar obras · {labels[metric]}</h3><p>Elige hasta tres obras para ver sus cifras en paralelo, sin cambiar la selección principal.</p><div className="ine-compare-controls">{[0,1,2].map(i=><label key={i}>Obra {i+1}<select aria-label={"Comparar obra "+(i+1)} value={compare[i]||""} onChange={e=>setCompare(old=>{const next=[old[0]||"",old[1]||"",old[2]||""];next[i]=e.target.value;return next;})}><option value="">Sin seleccionar</option>{sites.filter(r=>!compare.includes(identity(r))||compare[i]===identity(r)).map(r=><option key={identity(r)} value={identity(r)}>{r.site_name}</option>)}</select></label>)}</div>{comparison.some(s=>s.key)&&<><div className="ine-pro-legend">{comparison.map((s,i)=>s.key&&<span key={s.key} style={{color:compareColors[i]}}>● {s.name}</span>)}</div><div className="ine-ux-line-scroll"><svg viewBox="0 0 760 245" role="img" aria-label="Comparación anual entre obras">{compareTicks.map(v=><g key={v}><line x1="55" x2="735" y1={200-v/compareMax*165} y2={200-v/compareMax*165} stroke="#dce5ec"/><text data-axis-tick="true" x="48" y={204-v/compareMax*165} textAnchor="end" fontSize="11" fill="#475569">{formatMetric(v,metric)}</text></g>)}{comparison.map((s,j)=>s.key&&s.values.map((v,i)=>v===null?null:<g key={s.key+i}>{i>0&&s.values[i-1]!==null&&<line x1={60+(i-1)*59} y1={200-(s.values[i-1]??0)/compareMax*165} x2={60+i*59} y2={200-v/compareMax*165} stroke={compareColors[j]} strokeWidth="2"/>}<circle cx={60+i*59} cy={200-v/compareMax*165} r="4" fill={compareColors[j]}><title>{s.name} · {monthsShort[i]}: {formatMetric(v,metric)}</title></circle></g>))}{monthsShort.map((n,i)=><text key={n} x={60+i*59} y="224" fontSize="11" fill="#475569" textAnchor="middle">{n}</text>)}</svg></div><div className="ine-table-scroll" tabIndex={0} role="region" aria-label="Valores de comparación"><table className="ine-stats"><thead><tr><th scope="col">Obra</th>{monthsShort.map(m=><th scope="col" key={m}>{m}</th>)}</tr></thead><tbody>{comparison.filter(s=>s.key).map(s=><tr key={s.key}><th scope="row">{s.name}</th>{s.values.map((v,i)=><td key={i}>{formatMetric(v,metric)}</td>)}</tr>)}</tbody></table></div></>}</section>
    <section className="ine-simple-chart"><button type="button" className="ine-table-edit" aria-expanded={showAnnual} onClick={()=>setShowAnnual(v=>!v)}>{showAnnual?"Ocultar":"Ver"} matriz anual por obra</button>{showAnnual&&<><h3>Mapa de cifras · {labels[metric]}</h3><p>Selecciona una cifra para consultar esa obra y ese mes. Los meses sin datos no se consideran cero.</p><div className="ine-table-scroll" tabIndex={0} role="region" aria-label="Matriz anual"><table className="ine-stats ine-heatmap"><thead><tr><th scope="col">Obra</th>{monthsShort.map(m=><th key={m} scope="col">{m}</th>)}</tr></thead><tbody>{sites.filter(r=>!owner||(r.supervisor.trim()||"Sin responsable definido")===owner).map(r=><tr key={identity(r)}><th scope="row">{r.site_name}</th>{periods.map((p,i)=>{const data=(p===period?(monthError?[]:loadingMonth?history[p]||[]:rows):history[p]||[]).filter(x=>identity(x)===identity(r)),v=data.length===1?observed(data[0],metric):null;return <td key={p}><button type="button" className={v===null?"ine-heat-empty":"ine-heat-value"} aria-label={r.site_name+" · "+monthsShort[i]+" · "+formatMetric(v,metric)} style={v===null?undefined:{backgroundColor:"rgba(22,127,119,"+(0.08+0.35*Math.min(1,v/Math.max(1,max)))+")"}} onClick={()=>{setSite(identity(r));onMonth(p);}}>{formatMetric(v,metric)}</button></td>})}</tr>)}</tbody></table></div></>}</section>
    <div className="ine-ux-analysis-grid"><section className="ine-simple-chart"><h3>Comparación por obra</h3>{ranked.length?ranked.map(({r,v})=><button key={rowKey(r)} type="button" className="ine-ux-bar-row ine-ux-rank" onClick={()=>setSite(identity(r))}><span>{r.site_name}</span><div><i style={{width:v/rankMax*100+"%",background:colors[metric]}}/></div><b>{formatMetric(v,metric)}</b></button>):<p>Sin cifras comparables.</p>}</section>
    <section className="ine-simple-chart"><h3>Composición de las tres categorías</h3>{(["cct","cesp","ind"] as Field[]).map(m=>{const complete=selected.filter(r=>observed(r,"contractors")!==null),total=aggregate(complete,"contractors"),v=aggregate(complete,m);return <button key={m} className="ine-ux-bar-row ine-ux-rank" type="button" onClick={()=>setMetric(m)}><span>{labels[m]}</span><div><i style={{width:total&&v!==null?v/total*100+"%":"0%",background:colors[m]}}/></div><b>{formatMetric(v,m)}</b></button>})}<p>Solo obras con las tres categorías informadas.</p></section></div>
    <section className="ine-simple-chart"><h3>Detalle por obra · cálculos y origen</h3><div className="ine-table-scroll"><table className="ine-stats"><thead><tr><th>Obra</th>{metrics.map(m=><th key={m}>{labels[m]}</th>)}<th>Fórmulas I / J</th></tr></thead><tbody>{selected.map(r=><tr key={rowKey(r)}><td><button className="ine-table-edit" type="button" onClick={()=>setSite(identity(r))}>{r.site_name}</button></td>{metrics.map(m=><td key={m}>{formatMetric(observed(r,m),m)}</td>)}<td><details><summary>{r.source_sheet||"Sin origen"} · {r.source_row||"—"}</summary><div>I: {r.excel_total_formula||"No disponible"} · {r.excel_total_status||"Sin origen"}</div><div>J: {r.excel_percent_formula||"No disponible"} · {r.excel_percent_status||"Sin origen"}</div><div>Original I: {String(r.source_total??"—")} · J: {String(r.source_percent??"—")}</div></details></td></tr>)}</tbody></table></div><p>Fórmulas no verificables y divisiones por cero: sin cifra. El Excel original no cambia.</p></section>
  </section>;
}
