import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import {
  Bell,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  LogOut,
  Mail,
  Network,
  Plus,
  Search,
  ShieldCheck,
  Settings,
  UserCircle,
  Users,
} from "lucide-react";
import { request, type Profile } from "./api";
import {
  change,
  net,
  type Account,
  type Notices,
} from "./networkApi";
import { Badge, dateTime, Drawer, errorText, labels } from "./NetworkUI";
import "./network.css";
import "./network-accounts.css";
import PersonAvatar from "./PersonAvatar";

type AccessLink = {
  activation_path: string;
  expires_at: string;
  email_delivered: boolean;
};
export function NetworkAccountMenu({
  user,
  logout,
  openNetwork,
  openSettings,
  openUsersSignal,
}: {
  user: Profile;
  logout: () => void;
  openNetwork?: () => void;
  openSettings?: () => void;
  openUsersSignal?: number;
}) {
  const [profile, setProfile] = useState<Account | null>(null),
    [menu, setMenu] = useState(false),
    [bell, setBell] = useState(false);
  const [panel, setPanel] = useState<"profile" | "users" | "create" | "">("");
  const [notices, setNotices] = useState<Notices | null>(null);
  const [error, setError] = useState(""), [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const load = useCallback(async () => {
    try {
      const [p, n] = await Promise.all([
        net<Account>("/profile"),
        net<Notices>("/notifications"),
      ]);
      setProfile(p);
      setNotices(n);
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => {
    void load();
    const timer = window.setInterval(() => {
      if (!document.hidden) void load();
    }, 7000);
    const update = () => void load();
    window.addEventListener("galant-network-changed", update);
    return () => {
      clearInterval(timer);
      window.removeEventListener("galant-network-changed", update);
    };
  }, [load]);
  useEffect(() => {
    const close = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) {
        setMenu(false);
        setBell(false);
      }
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMenu(false);
        setBell(false);
      }
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", escape);
    };
  }, []);
  function open(kind: "profile" | "users" | "create") {
    setMenu(false);
    setBell(false);
    setPanel(kind);
    setError("");
    setNotice("");
  }
  useEffect(() => {
    if (!openUsersSignal || user.role !== "admin") return;
    setMenu(false);
    setBell(false);
    setPanel("users");
  }, [openUsersSignal, user.role]);

  async function saveProfile(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      setProfile(
        await change<Account>(
          "/profile",
          {
            name: d.get("name"),
            title: d.get("title"),
            notifications: d.get("notifications") === "on",
          },
          "PUT",
        ),
      );
      setNotice("Perfil guardado.");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="nw nw-account-tools" ref={ref}>
      <div className="nw-notification-anchor">
        <button
          className="nw-icon nw-bell"
          aria-label={notices ? "Notificaciones: " + notices.unread + " sin leer" : "Notificaciones"}
          aria-expanded={bell}
          onClick={() => {
            setBell(!bell);
            setMenu(false);
          }}
        >
          <Bell size={19} />
          {notices && notices.unread > 0 && (
            <span>{notices.unread > 99 ? "99+" : notices.unread}</span>
          )}
        </button>
        {bell && (
          <div className="nw-popover nw-notices">
            <div className="nw-row">
              <h3>Notificaciones</h3>
              <button
                className="nw-icon"
                title="Marcar todas como leídas"
                aria-label="Marcar todas como leídas"
                onClick={() =>
                  void change("/notifications/all/read")
                    .then(load)
                    .catch((err) => setError(errorText(err)))
                }
              >
                <Check size={17} />
              </button>
            </div>
            {!notices && <p role="status">{error || "Consultando notificaciones…"}</p>}
            {notices && !notices.rows.length && (
              <p className="nw-muted">No hay notificaciones nuevas.</p>
            )}
            {notices?.rows.map((n) => (
              <button
                key={n.id}
                className={"nw-notice " + (!n.read ? "unread" : "")}
                onClick={() => {
                  setBell(false);
                  window.location.hash =
                    "red/" + n.resource_type + "/" + n.resource_id;
                  openNetwork?.();
                  void change("/notifications/" + n.id + "/read")
                    .then(load)
                    .catch((err) => setError(errorText(err)));
                }}
              >
                <b>{n.title}</b>
                <small>{dateTime(n.created_at)}</small>
              </button>
            ))}
          </div>
        )}
      </div>
      <button
        className="nw-profile-trigger"
        aria-label="Menú de usuario"
        aria-expanded={menu}
        onClick={() => {
          setMenu(!menu);
          setBell(false);
        }}
      >
        <PersonAvatar name={user.email} size="md" className="galant-person-avatar--on-dark" />
        <span>
          <b>{profile?.name || (error ? user.email : "\u00a0")}</b>
          <small>{labels[user.role] || user.role}</small>
        </span>
        <ChevronDown size={14} />
      </button>
      {menu && (
        <div className="nw-popover nw-user-popover">
          <p>{user.email}</p>
          <button onClick={() => void open("profile")}>
            <UserCircle size={17} />
            Mi perfil
          </button>
          {user.role === "admin" && (
            <>
              <button onClick={() => void open("create")}>
                <Plus size={17} />
                Crear cuenta
              </button>
              <button onClick={() => void open("users")}>
                <Users size={17} />
                Administrar usuarios
              </button>
              <button
                onClick={() => {
                  setMenu(false);
                  openSettings?.();
                }}
              >
                <Settings size={17} />
                Configuración general
              </button>
            </>
          )}
          <button onClick={logout}>
            <LogOut size={17} />
            Cerrar sesión
          </button>
        </div>
      )}
      {error && !panel && (
        <div className="nw-account-error" role="alert">
          {error}
          <button
            className="nw-btn"
            onClick={() => {
              setError("");
              void load();
            }}
          >
            Reintentar
          </button>
        </div>
      )}
      {user.role === "admin" && (panel === "users" || panel === "create") && (
        <AccountWorkspace
          actorId={user.id}
          startCreating={panel === "create"}
          onClose={() => setPanel("")}
          onAccountSaved={() => void load()}
        />
      )}
      {panel === "profile" && (
        <Drawer title="Mi perfil" onClose={() => setPanel("")}>
          {error && <p role="alert" className="nw-error">{error}</p>}
          {notice && <p role="status" className="nw-success">{notice}</p>}
          {profile && (
            <form className="nw-form" onSubmit={(e) => void saveProfile(e)}>
              <label>
                Nombre completo
                <input
                  name="name"
                  defaultValue={profile.name}
                  required
                  minLength={2}
                  maxLength={180}
                />
              </label>
              <label>
                Cargo
                <input
                  name="title"
                  defaultValue={profile.title}
                  maxLength={180}
                />
              </label>
              <p>
                {profile.email} · <Badge value={profile.role} />
              </p>
              <label className="nw-check">
                <input
                  name="notifications"
                  type="checkbox"
                  defaultChecked={profile.notifications}
                />
                Recibir notificaciones internas
              </label>
              <button className="nw-btn nw-primary" disabled={busy}>
                {busy ? "Guardando…" : "Guardar perfil"}
              </button>
              <a href="#recuperar-clave" onClick={() => setPanel("")}>
                Recuperar o cambiar mi contraseña
              </a>
            </form>
          )}
        </Drawer>
      )}
    </div>
  );
}

const roleDescriptions: Record<string, string> = {
  preventionist: "Acceso exclusivo a JAVIERA, dentro de la organización. El administrador elige qué acciones habilitar.",
  admin: "Acceso completo a GALANT y a la gestión de usuarios.",
  resident: "Consulta de la Red de Obras. Las operaciones se limitan a las obras y registros autorizados.",
  administrative: "Consulta de asistencia y gestión laboral en las obras asignadas.",
  ine_supervisor: "Consulta INE. Puede registrar cifras solo en sus obras para el mes actual y el anterior, si está autorizado.",
  doc_reviewer: "Consulta de plantillas delegadas. Las decisiones requieren una designación vigente.",
};

type AccountOptions = {
  sites: { id: string; name: string }[];
  permissions: Record<string, { id: string; label: string; description: string }[]>;
};

type AccountChanges = {
  name: string;
  title: string;
  role: string;
  enabled: boolean;
  email?: string;
  site_ids: string[];
  permissions: string[];
  can_award: boolean;
  can_review_network: boolean;
  expected_revision?: string;
};

function AccountWorkspace({ actorId, startCreating, onClose, onAccountSaved }: {
  actorId: string;
  startCreating: boolean;
  onClose: () => void;
  onAccountSaved: () => void;
}) {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [options, setOptions] = useState<AccountOptions | null>(null);
  const [selectedId, setSelectedId] = useState(startCreating ? "new" : "");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [confirmStatus, setConfirmStatus] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [link, setLink] = useState<AccessLink | null>(null);
  const [showDirectory, setShowDirectory] = useState(!startCreating);
  const listRequest = useRef(0);
  const formHeading = useRef<HTMLHeadingElement>(null);
  const feedback = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    const requestId = ++listRequest.current;
    try {
      const [rows, catalog] = await Promise.all([
        net<Account[]>("/users"),
        net<AccountOptions>("/users/options"),
      ]);
      if (requestId !== listRequest.current) return;
      setAccounts(rows);
      setOptions(catalog);
      setSelectedId((current) => current || rows[0]?.id || "new");
    } catch (cause) {
      if (requestId === listRequest.current) setError(errorText(cause));
    }
  }, []);

  useEffect(() => {
    void refresh();
    return () => { listRequest.current++; };
  }, [refresh]);

  useEffect(() => {
    if (error || notice || confirmStatus || link) feedback.current?.scrollIntoView({ block: "nearest" });
  }, [error, notice, link]);

  const target = accounts.find((account) => account.id === selectedId);
  const creating = selectedId === "new";
  const ownAccount = target?.id === actorId;
  const roleIsCurrent = !!target && !!options && Object.hasOwn(options.permissions, target.role);
  const visible = accounts.filter((account) => (
    (filter === "all" || account.enabled === (filter === "active")) &&
    [account.name, account.email, account.title, labels[account.role] || account.role]
      .some((value) => value.toLocaleLowerCase("es-CL").includes(query.trim().toLocaleLowerCase("es-CL")))
  ));

  function canLeave() {
    return !busy && (!dirty || window.confirm("Hay cambios sin guardar. ¿Quieres descartarlos?"));
  }
  function select(id: string) {
    if (id !== selectedId && !canLeave()) return;
    if (id !== selectedId) {
      setSelectedId(id);
      setDirty(false);
      setConfirmStatus(false);
      setError("");
      setNotice("");
      setLink(null);
    }
    setShowDirectory(false);
    requestAnimationFrame(() => formHeading.current?.focus());
  }
  function updateAccount(account: Account) {
    setAccounts((rows) => [...rows.filter((row) => row.id !== account.id), account]
      .sort((a, b) => a.email.localeCompare(b.email, "es-CL")));
    setSelectedId(account.id);
    setDirty(false);
    onAccountSaved();
  }
  async function save(body: AccountChanges) {
    if (target && body.email &&
      !window.confirm("El cambio de correo revocará las sesiones, enlaces y contraseña actuales. ¿Quieres guardar el nuevo correo?")) return;
    if (body.role === "admin" && target?.role !== "admin" &&
      !window.confirm("El rol Administrador da acceso completo a GALANT y a la gestión de otras cuentas. ¿Confirmas el rol?")) return;
    setBusy(true);
    setError("");
    setNotice("");
    setLink(null);
    try {
      if (target) {
        const updated = await change<Account>("/users/" + target.id, body, "PATCH");
        updateAccount(updated);
        setNotice(updated.email !== target.email
          ? "Correo actualizado. Genera un enlace de acceso para que la persona establezca su contraseña."
          : "Cuenta guardada.");
      } else {
        const created = await change<AccessLink & { user: Account }>("/users", body);
        updateAccount(created.user);
        setLink(created);
        setNotice("Cuenta creada para " + created.user.email + ".");
        setQuery("");
        setFilter("all");
      }
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }
  async function changeStatus(account: Account) {
    setBusy(true);
    setError("");
    setNotice("");
    setLink(null);
    try {
      const updated = await change<Account>("/users/" + account.id + "/status", {
        enabled: !account.enabled, expected_revision: account.revision,
      }, "PATCH");
      updateAccount(updated);
      setConfirmStatus(false);
      setNotice(updated.enabled
        ? "Cuenta reactivada. La persona puede volver a iniciar sesión."
        : "Cuenta dada de baja. Se revocaron sus sesiones y enlaces de acceso.");
    } catch (cause) {
      setError(errorText(cause));
      setConfirmStatus(false);
    } finally {
      setBusy(false);
    }
  }
  async function issueLink(account: Account) {
    setBusy(true);
    setError("");
    setNotice("");
    setLink(null);
    try {
      setLink(await change<AccessLink>("/users/" + account.id + "/access-link"));
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }
  const fullLink = link ? window.location.origin + link.activation_path : "";
  const invitationEmail = link && target ? "mailto:" + encodeURIComponent(target.email).replace(/%40/g,"@") + "?subject=" + encodeURIComponent("Activa tu cuenta de GALANT") + "&body=" + encodeURIComponent("Hola " + target.name + ",\n\nTe envío el enlace para establecer tu contraseña y acceder a GALANT.\n\n" + fullLink + "\n\nEl enlace es de un solo uso y vence el " + dateTime(link.expires_at) + ".\n\nSaludos.") : "";
  return (
    <Drawer title="Administrar usuarios" eyebrow="GALANT POST · CONFIGURACIÓN" wide
      className="nw-accounts-drawer" onClose={() => { if (canLeave()) onClose(); }}>
      {!options ? (
        error ? <>
          <p role="alert" className="nw-error">{error}</p>
          <button type="button" className="nw-btn" onClick={() => { setError(""); void refresh(); }}>Reintentar</button>
        </> : <p role="status">Cargando usuarios y obras…</p>
      ) : (
        <div className={"nw-accounts-layout " + (showDirectory ? "nw-accounts-show-list" : "nw-accounts-show-editor")}>
          <aside className="nw-accounts-directory" aria-label="Directorio de usuarios">
            <div className="nw-accounts-directory-top">
              <div className="nw-accounts-directory-heading">
                <h3>Usuarios <span>{accounts.length}</span></h3>
                <button type="button" className="nw-btn nw-primary" disabled={busy} onClick={() => select("new")}>
                  <Plus size={16} /> Crear cuenta
                </button>
              </div>
              <label className="nw-accounts-search">
                <Search size={16} aria-hidden="true" />
                <input type="search" aria-label="Buscar usuarios" placeholder="Nombre, correo o rol"
                  value={query} onChange={(event) => setQuery(event.target.value)} />
              </label>
              <label className="nw-accounts-filter">
                Estado
                <select value={filter} onChange={(event) => setFilter(event.target.value)}>
                  <option value="all">Todas las cuentas</option>
                  <option value="active">Activas</option>
                  <option value="inactive">Dadas de baja</option>
                </select>
              </label>
            </div>
            <ul className="nw-accounts-list">
              {visible.map((account) => (
                <li key={account.id}>
                  <button type="button" disabled={busy} className="nw-account-entry" aria-current={selectedId === account.id || undefined}
                    onClick={() => select(account.id)}>
                    <PersonAvatar name={account.name || account.email} size="md" />
                    <span className="nw-account-entry-text">
                      <strong>{account.name || account.email}{account.id === actorId && <small> · Tú</small>}</strong>
                      <span>{account.email}</span>
                      <span>{labels[account.role] || account.role} · {account.enabled ? "Activa" : "Dada de baja"}</span>
                    </span>
                    <ChevronRight size={16} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
            {!visible.length && <p className="nw-accounts-empty">No hay cuentas que coincidan con la búsqueda.</p>}
          </aside>
          <section className="nw-accounts-editor" aria-label="Edición de cuenta">
            <button type="button" className="nw-btn nw-accounts-back" disabled={busy}
              onClick={() => setShowDirectory(true)}>Volver a usuarios</button>
            <div className="nw-accounts-editor-heading">
              <div>
                <h3 ref={formHeading} tabIndex={-1}>{creating ? "Crear cuenta" : target?.name || target?.email}</h3>
                {target && <p>{target.email} {ownAccount && <span>· Tu cuenta</span>}</p>}
              </div>
              {target && <span className={"nw-account-state" + (target.enabled ? " is-active" : "")}>
                {target.enabled ? "Activa" : "Dada de baja"}
              </span>}
            </div>
            <div ref={feedback} className="nw-accounts-feedback">
            {error && <div role="alert" className="nw-error">{error}
              <button type="button" className="nw-btn" disabled={busy} onClick={() => {
                if (!canLeave()) return;
                setDirty(false);
                setSelectedId("");
                setError("");
                void refresh();
              }}>Recargar cuentas</button>
            </div>}
            {notice && <p role="status" className="nw-success">{notice}</p>}
            {link && (
              <div className="nw-callout nw-accounts-link">
                <b>{link.email_delivered ? "Invitación enviada por correo" : "Invitación lista para enviar"}</b>
                <p>{target?.email ? "Destinatario: "+target.email+" · " : ""}Es de un solo uso. Vence el {dateTime(link.expires_at)}.</p>
                {!link.email_delivered&&<p>No se confirmó el envío automático. Abre tu aplicación de correo con el mensaje preparado o copia el enlace para enviarlo personalmente.</p>}
                <div>
                  <input aria-label="Enlace de acceso" value={fullLink} readOnly onFocus={(event) => event.target.select()} />
                  <button type="button" className="nw-btn" onClick={() => void navigator.clipboard.writeText(fullLink)
                    .then(() => setNotice("Enlace copiado."))
                    .catch(() => setNotice("Selecciona el enlace y cópialo."))}>
                    <Copy size={15} /> Copiar enlace
                  </button>
                  {invitationEmail&&<a className="nw-btn" href={invitationEmail}><Mail size={16}/> Preparar correo</a>}
                </div>
              </div>
            )}
            </div>
            {target && (
              <div className="nw-accounts-access">
                <button type="button" className="nw-btn" disabled={busy || !target.enabled || !roleIsCurrent}
                  onClick={() => void issueLink(target)}><Mail size={16} /> Enviar o renovar invitación</button>
                {!ownAccount && (
                  <button type="button" className={"nw-btn" + (target.enabled ? " nw-account-danger" : "")}
                    disabled={busy || (!target.enabled && !roleIsCurrent)}
                    onClick={() => { if (canLeave()) setConfirmStatus(true); }}>
                    {target.enabled ? "Dar de baja" : "Reactivar cuenta"}
                  </button>
                )}
              </div>
            )}
            {confirmStatus && target && (
              <div className="nw-callout nw-account-confirm">
                <b>{target.enabled ? "¿Dar de baja esta cuenta?" : "¿Reactivar esta cuenta?"}</b>
                <p>{target.enabled
                  ? "Se cerrarán sus sesiones y se invalidarán sus enlaces. La cuenta y su historial quedarán disponibles para una futura reactivación."
                  : "La cuenta recuperará el acceso con el rol, los permisos y las obras guardados."}</p>
                <div className="nw-row">
                  <button type="button" className="nw-btn" disabled={busy} onClick={() => setConfirmStatus(false)}>Cancelar</button>
                  <button type="button" className={"nw-btn " + (target.enabled ? "nw-account-danger" : "nw-primary")}
                    disabled={busy} onClick={() => void changeStatus(target)}>
                    {target.enabled ? "Confirmar baja" : "Confirmar reactivación"}
                  </button>
                </div>
              </div>
            )}
            {(target || creating) && <AccountForm key={target ? target.id + target.revision : "new"}
              options={options} target={target} ownAccount={ownAccount} onSave={save}
              onChange={() => setDirty(true)} busy={busy || confirmStatus} />}
          </section>
        </div>
      )}
    </Drawer>
  );
}

function AccountForm({ options, target, ownAccount, onSave, onChange, busy }: {
  options: AccountOptions;
  target?: Account;
  ownAccount: boolean;
  onSave: (body: AccountChanges) => Promise<void>;
  onChange: () => void;
  busy: boolean;
}) {
  const roleOptions = options.permissions;
  const [role, setRole] = useState(target?.role ?? "resident");
  const [sites, setSites] = useState(target?.site_ids || []);
  const [permissions, setPermissions] = useState(
    target?.permissions ?? roleOptions.resident.map(({ id }) => id),
  );
  const [canReviewNetwork, setCanReviewNetwork] = useState(target?.can_review_network || false);
  const [canAward, setCanAward] = useState(target?.can_award || false);
  const siteScoped = ["resident", "administrative", "ine_supervisor"].includes(role);
  const validRole = Object.hasOwn(roleOptions, role);

  return (
    <form className="nw-form nw-account-form" onChangeCapture={onChange} onSubmit={(event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const email = String(data.get("email")).trim().toLowerCase();
      void onSave({
        name: String(data.get("name")), title: String(data.get("title")), role,
        enabled: target?.enabled ?? true,
        site_ids: siteScoped ? sites : target?.role === role ? target.site_ids : [],
        permissions, can_award: role === "resident" && canAward,
        can_review_network: role === "resident" && canReviewNetwork,
        ...(email !== target?.email.toLowerCase() ? { email } : {}),
        expected_revision: target?.revision,
      });
    }}>
      <fieldset disabled={busy}>
        <legend>Datos de la cuenta</legend>
        <div className="nw-account-fields">
          <label>Nombre completo<input name="name" defaultValue={target?.name} required minLength={2} maxLength={180} /></label>
          <label>Correo electrónico<input name="email" type="email" defaultValue={target?.email} required readOnly={ownAccount} maxLength={255} /></label>
          <label>Cargo (opcional)<input name="title" defaultValue={target?.title} maxLength={180} /></label>
        </div>
      </fieldset>
      <div className="nw-account-policy">
        <fieldset disabled={busy}>
          <legend>Rol y alcance</legend>
          <label>Rol base
            <select value={role} disabled={ownAccount} onChange={(event) => {
              const next = event.target.value;
              setRole(next);
              const available = roleOptions[next].map(({ id }) => id);
              setPermissions(target ? available.filter((id) => target.permissions.includes(id)) : available);
              setCanAward(next === target?.role && target.can_award);
              setCanReviewNetwork(next === target?.role && !!target.can_review_network);
            }}>
              {!validRole && <option value={role}>Perfil anterior ({role})</option>}
              {Object.keys(roleOptions).map((key) => <option value={key} key={key}>{labels[key] || key}</option>)}
            </select>
          </label>
          <p className="nw-muted">{roleDescriptions[role] || "Selecciona un rol vigente para guardar los cambios de esta cuenta."}</p>
          {siteScoped && (
            <>
              <b>Obras asignadas <span className="nw-muted">({sites.length})</span></b>
              <div className="nw-account-sites" aria-label="Obras asignadas" role="group">
                {options.sites.map((site) => (
                  <label className="nw-check nw-account-check" key={site.id}>
                    <input type="checkbox" checked={sites.includes(site.id)} onChange={(event) => {
                      const checked = event.target.checked;
                      setSites((old) => checked ? [...old, site.id] : old.filter((id) => id !== site.id));
                    }} />
                    {site.name}
                  </label>
                ))}
                {!options.sites.length && <p className="nw-muted">Todavía no hay obras en la organización.</p>}
              </div>
              {!sites.length && <p className="nw-muted">Selecciona al menos una obra.</p>}
            </>
          )}
        </fieldset>
        <fieldset disabled={busy}>
          <legend>Permisos individuales</legend>
          {role === "admin" ? <div className="nw-account-fixed-permissions"><ShieldCheck size={21} />
            <p>Los permisos de administración están incluidos en este rol.</p></div>
            : validRole && <>
              <p className="nw-muted">Marca las acciones que puede realizar esta cuenta dentro de su rol.</p>
              {role==="preventionist"&&<p className="nw-muted">Ver proyecto JAVIERA es necesario para habilitar las otras acciones. No tendrá acceso a otros módulos ni a usuarios.</p>}
              <div className="nw-account-permissions">
                {roleOptions[role].map((permission) => (
                  <label className="nw-check nw-account-check" key={permission.id}>
                    <input type="checkbox" checked={permissions.includes(permission.id)} disabled={role==="preventionist"&&permission.id!=="javiera_view"&&!permissions.includes("javiera_view")} onChange={(event) => {
                      const checked = event.target.checked;
                      setPermissions((old) => role==="preventionist"&&permission.id==="javiera_view"&&!checked?[]:checked ? [...old, permission.id] : old.filter((id) => id !== permission.id));
                    }} />
                    <span><strong>{permission.label}</strong><small>{permission.description}</small></span>
                  </label>
                ))}
                {role === "resident" && (<>
                  <label className="nw-check nw-account-check">
                    <input type="checkbox" checked={canReviewNetwork} onChange={(event) => setCanReviewNetwork(event.target.checked)} />
                    <span><strong>Supervisar prospectos</strong><small>Habilita la supervisión de Red de Obras dentro de sus obras asignadas.</small></span>
                  </label>
                  <label className="nw-check nw-account-check">
                    <input type="checkbox" checked={canAward} onChange={(event) => setCanAward(event.target.checked)} />
                    <span><strong>Confirmar adjudicaciones</strong><small>Autoriza adjudicaciones en sus obras asignadas.</small></span>
                  </label>
                </>)}
              </div>
            </>}
        </fieldset>
      </div>
      <div className="nw-account-save">
        {target && <small>Los cambios de acceso revocan las sesiones y los enlaces vigentes.</small>}
        <button className="nw-btn nw-primary" disabled={busy || !validRole || (siteScoped && !sites.length)}>
          {target ? "Guardar cuenta" : "Crear cuenta e invitación"}
        </button>
      </div>
    </form>
  );
}

export function NetworkPasswordScreen({
  hash,
  done,
}: {
  hash: string;
  done: () => void;
}) {
  const token = hash.startsWith("#establecer-clave=")
    ? hash.slice("#establecer-clave=".length)
    : "";
  const [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      if (token) {
        if (d.get("password") !== d.get("confirm"))
          throw new Error("Las contraseñas no coinciden");
        await request("/auth/network-password", {
          method: "POST",
          body: JSON.stringify({ token, password: d.get("password") }),
        });
        setNotice("Contraseña establecida. Ya puedes iniciar sesión.");
      } else {
        const result = await request<{ message: string }>(
          "/auth/forgot-password",
          { method: "POST", body: JSON.stringify({ email: d.get("email") }) },
        );
        setNotice(result.message);
      }
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="nw nw-auth">
      <section>
        <Network size={36} />
        <span className="nw-eyebrow">GALANT POST</span>
        <h1>{token ? "Establece tu contraseña" : "Recupera tu acceso"}</h1>
        <form className="nw-form" onSubmit={(e) => void submit(e)}>
          {token ? (
            <>
              <label>
                Nueva contraseña (mínimo 6 caracteres)
                <input
                  type="password"
                  name="password"
                  minLength={6}
                  maxLength={256}
                  required
                  autoComplete="new-password"
                />
              </label>
              <label>
                Confirma la contraseña
                <input
                  type="password"
                  name="confirm"
                  minLength={6}
                  required
                  autoComplete="new-password"
                />
              </label>
            </>
          ) : (
            <label>
              Correo electrónico
              <input type="email" name="email" required autoComplete="email" />
            </label>
          )}
          {error && (
            <p className="nw-error" role="alert">
              {error}
            </p>
          )}
          {notice && (
            <p className="nw-success" role="status">
              {notice}
            </p>
          )}
          <button
            className="nw-btn nw-primary"
            disabled={busy || (!!token && !!notice)}
          >
            {busy
              ? "Procesando…"
              : token
                ? "Establecer contraseña"
                : "Solicitar enlace"}
          </button>
        </form>
        <button className="nw-btn" onClick={done}>
          Volver a GALANT
        </button>
      </section>
    </main>
  );
}
