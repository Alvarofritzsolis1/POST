import { useEffect, useRef, type ReactNode } from "react";
import { X, Network } from "lucide-react";

export const errorText = (e: unknown) =>
  e instanceof Error ? e.message : String(e);
export const number = (n: number) =>
  n.toLocaleString("es-CL", { maximumFractionDigits: 3 });
export const dateText = (value: string) =>
  new Intl.DateTimeFormat("es-CL", {
    dateStyle: "medium",
    timeZone: "America/Santiago",
  }).format(new Date(value.length === 10 ? value + "T12:00:00-03:00" : value));
export const dateTime = (value: string) =>
  new Intl.DateTimeFormat("es-CL", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: "America/Santiago",
  }).format(new Date(value));
export const todayISO = () =>
  new Intl.DateTimeFormat("sv-SE", {
    timeZone: "America/Santiago",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
export const labels: Record<string, string> = {
  low: "Baja",
  normal: "Normal",
  high: "Alta",
  urgent: "Urgente",
  draft: "Borrador",
  published: "Publicado",
  cancelled: "Cancelado",
  archived: "Retirado de la red",
  deleted: "Eliminado",
  none: "Sin adjudicaciones",
  full: "Totalmente adjudicado",
  partial: "Parcial",
  pending: "Pendiente",
  allocated: "Totalmente adjudicada",
  completed: "Finalizado",
  in_progress: "En ejecución",
  estimated: "Disponibilidad estimada",
  confirmed: "Disponibilidad confirmada",
  discarded: "Descartada",
  committed: "Capacidad comprometida",
  few_pending: "Pocas partidas pendientes",
  ending: "Próximo a finalizar",
  finished: "Finalizado",
  unconfirmed: "Por confirmar",
  total: "Capacidad total",
  interested: "Interés registrado",
  contacted: "Contacto iniciado",
  evaluating: "Evaluación de disponibilidad",
  proposed: "Propuesta pendiente de aprobación",
  approved: "Propuesta aprobada",
  documents_pending: "Habilitación documental pendiente",
  documents_complete: "Habilitación documental completada",
  rejected: "Rechazado",
  assigned: "Adjudicado",
  ready: "Habilitado para ejecución",
  revoked: "Revocado",
  resident: "Residente",
  admin: "Administrador",
  preventionist: "Prevencionista",
  administrative: "Administrativo",
  ine_supervisor: "Supervisor INE",
  doc_reviewer: "Revisor documental",
};
export function Badge({ value }: { value: string }) {
  return (
    <span className={"nw-badge nw-" + value}>{labels[value] || value}</span>
  );
}
export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="nw-empty">
      <Network size={32} />
      <h3>{title}</h3>
      <p>
        {children ||
          "Las publicaciones y coordinaciones de tu organización aparecerán aquí."}
      </p>
    </div>
  );
}
export function Drawer({
  title,
  onClose,
  children,
  wide = false,
  workspace = false,
  quick = false,
  protectUnsaved = false,
  eyebrow = "GALANT POST · RED DE OBRAS",
  className = "",
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  workspace?: boolean;
  quick?: boolean;
  protectUnsaved?: boolean;
  eyebrow?: string;
  className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const dirty = useRef(false);
  // Workspace forms have independent lifetimes. A saved evaluation is replaced
  // by its new version; a removed form must not block the entire drawer.
  const dirtyWorkspace = useRef(new Set<HTMLElement>());
  function markDirty(target: HTMLElement) {
    if (!workspace) { dirty.current = true; return; }
    if (!target.closest(".nwc-track")) return;
    const form = target.closest<HTMLElement>("form") ?? target.closest<HTMLElement>(".nwc-track");
    if (form) dirtyWorkspace.current.add(form);
  }
  const chatDraftDirty = useRef(false);
  function safeClose() {
    const pendingWorkspace = [...dirtyWorkspace.current].some(node => ref.current?.contains(node));
    if (protectUnsaved && (dirty.current || pendingWorkspace || chatDraftDirty.current) &&
      !window.confirm("Hay cambios sin guardar. ¿Quieres salir y descartarlos?")) return;
    onClose();
  }
  const previous = useRef<HTMLElement | null>(null);
  useEffect(() => {
    const updateDraft = (event: Event) => {
      chatDraftDirty.current = (event as CustomEvent<boolean>).detail === true;
    };
    window.addEventListener("galant-network-chat-draft", updateDraft);
    return () => window.removeEventListener("galant-network-chat-draft", updateDraft);
  }, []);
  useEffect(() => {
    const clearDirty = () => {
      if (!workspace) dirty.current = false;
      else for (const node of dirtyWorkspace.current) {
        if (node.matches("form.nwc-followup-form") || !ref.current?.contains(node)) dirtyWorkspace.current.delete(node);
      }
    };
    const savedForm = (event: Event) => {
      const node = (event as CustomEvent<HTMLElement>).detail;
      if (node && ref.current?.contains(node)) dirtyWorkspace.current.delete(node);
    };
    window.addEventListener("galant-network-form-saved", savedForm);
    window.addEventListener("galant-network-follow-up-saved", clearDirty);
    return () => {
      window.removeEventListener("galant-network-follow-up-saved", clearDirty);
      window.removeEventListener("galant-network-form-saved", savedForm);
    };
  }, [workspace]);
  useEffect(() => {
    previous.current = document.activeElement as HTMLElement | null;
    ref.current?.showModal();
    return () => {
      ref.current?.close();
      previous.current?.focus();
    };
  }, []);
  return (
    <dialog
      className={"nw nw-drawer" + (wide ? " nw-drawer--wide" : "") + (quick ? " nw-drawer--quick" : "") + (workspace ? " nw-drawer--workspace" : "") + (className ? " " + className : "")}
      ref={ref}
      aria-label={title}
      onInputCapture={(event) => markDirty(event.target as HTMLElement)}
      onChangeCapture={(event) => markDirty(event.target as HTMLElement)}
      onClickCapture={(event) => {
        if ((event.target as HTMLElement).closest(".nw-quick-chip-row button, .nw-quick-priority-btn, .nq-part-chips button")) {
          dirty.current = true;
        }
      }}
      onCancel={(e) => {
        e.preventDefault();
        safeClose();
      }}
    >
      <div className="nw-drawer-heading">
        <div>
          <span className="nw-eyebrow">{eyebrow}</span>
          <h2>{title}</h2>
        </div>
        <button
          type="button"
          className="nw-icon"
          aria-label="Cerrar panel"
          onClick={safeClose}
        >
          <X />
        </button>
      </div>
      <div className="nw-drawer-body">{children}</div>
    </dialog>
  );
}
