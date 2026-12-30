"""Account-level restrictions layered on top of existing role and worksite checks."""

import re

from fastapi import HTTPException

OPERATIONAL_ROLES = {"resident", "administrative", "ine_supervisor"}
ROLE_PERMISSIONS = {
    "admin": {},
    "preventionist": {
        "javiera_view": ("Ver proyecto JAVIERA", "Consultar el catálogo, documentos emitidos y sus PDF dentro de la organización."),
        "javiera_issue": ("Preparar y emitir documentos", "Crear fichas documentales, preparar borradores y generar PDF; no modifica los registros operativos."),
        "javiera_formats": ("Modificar formatos y matrices", "Editar plantillas, diseños, matrices preventivas y datos documentales de obras existentes."),
    },
    "resident": {
        "requirements_write": ("Gestionar necesidades", "Crear, editar, enviar a revisión y retirar necesidades propias."),
        "capacities_write": ("Gestionar disponibilidades", "Registrar, editar, renovar y retirar disponibilidades propias."),
        "coordination_write": ("Gestionar coordinaciones", "Iniciar coordinaciones y actualizar sus estados permitidos."),
        "messages_send": ("Enviar mensajes internos", "Responder en conversaciones de Red de Obras en las que participa."),
        "candidates_write": ("Dar seguimiento y responder a candidatos", "Actualizar seguimientos y enviar respuestas desde GALANT en fichas autorizadas."),
        "attachments_upload": ("Cargar archivos adjuntos", "Adjuntar documentos a necesidades o conversaciones autorizadas."),
        "galancito_access": ("Usar Galancito", "Consultar al asistente y acceder a sus conversaciones e informes internos."),
    },
    "administrative": {
        "attendance_write": ("Registrar asistencia", "Guardar cambios en los registros de asistencia autorizados."),
        "contracts_create": ("Registrar trabajadores y contratos", "Crear trabajadores y contratos laborales en sus obras."),
        "worker_codes_write": ("Editar códigos de trabajadores", "Actualizar códigos en las asignaciones autorizadas."),
        "ine_read": ("Consultar histórico INE", "Consultar los datos que el perfil tiene autorizados en INE."),
    },
    "doc_reviewer": {
        "review_decide": ("Registrar decisiones documentales", "Aprobar u observar documentos dentro de su designación vigente."),
        "ine_read": ("Consultar histórico INE", "Consultar los datos que el perfil tiene autorizados en INE."),
    },
    "ine_supervisor": {
        "ine_write": ("Registrar datos INE", "Registrar y corregir cifras en las obras asignadas para el mes actual y anterior."),
    },
}


def effective_permissions(role, member):
    allowed = ROLE_PERMISSIONS.get(role, {})
    selected = member.permissions if member and member.permissions is not None else allowed
    result = set(selected).intersection(allowed)
    if role == "preventionist" and "javiera_view" not in result:
        return []
    return sorted(result)


def validate_permissions(role, selected):
    if len(set(selected)) != len(selected) or not set(selected).issubset(ROLE_PERMISSIONS.get(role, {})):
        raise HTTPException(422, "Selecciona permisos únicos y disponibles para el rol")
    if role == "preventionist" and selected and "javiera_view" not in selected:
        raise HTTPException(422, "Activa Ver proyecto JAVIERA antes de conceder otras acciones")


# Explicitly enumerate published JAVIERA endpoints. Unknown routes fail closed.
def preventionist_permission(path, method):
    method = method.upper()
    if path in {"/api/v1/auth/me", "/api/v1/auth/logout"}:
        return None
    if not path.startswith("/api/v1/javiera/"):
        return "__denied__"
    resource = path.removeprefix("/api/v1/javiera/")
    read = method in {"GET", "HEAD"}
    if read and (resource in {"studio/catalog", "v166/history"} or
                 re.fullmatch(r"(?:v166/(?:issues|batches)/[^/]+|issued/[^/]+)/pdf", resource)):
        return "javiera_view"
    if method == "POST" and resource == "v166/issues/download":
        return "javiera_view"  # read-only ZIP; per-folio access and CSRF are still enforced
    if ((read or method == "PUT") and re.fullmatch(r"studio/formats/[^/]+", resource)) or (
            method == "POST" and (resource == "studio/formats/bulk-design" or
                                  re.fullmatch(r"studio/formats/[^/]+/preview", resource))) or (
            resource == "v194/master-matrices" and (read or method == "POST")) or (
            read and resource == "studio/contractor-induction/worksites") or (
            method == "PUT" and re.fullmatch(r"studio/contractor-induction/worksites/[^/]+", resource)):
        return "javiera_formats"
    if read and (resource in {"v166/sources", "v166/dossiers", "v166/dossiers/lookup",
                              "studio/contractor-induction/sources", "studio/contractor-induction/defaults"} or
                 re.fullmatch(r"v166/dossiers/[^/]+(?:/(?:eligibility|quality-history))?", resource) or
                 re.fullmatch(r"studio/dossiers/[^/]+/(?:drafts|issued-pts|regulation)", resource) or
                 re.fullmatch(r"studio/drafts/[^/]+/pdf", resource)):
        return "javiera_issue"
    if method == "POST" and (resource in {"v166/companies", "v166/people", "v166/dossiers",
                                           "studio/contractor-induction/pdf", "studio/contractor-induction/regulation/pdf"} or
                             re.fullmatch(r"v166/(?:companies|people)/[^/]+/refresh-source", resource) or
                             re.fullmatch(r"v166/dossiers/[^/]+/preflight", resource) or
                             re.fullmatch(r"studio/dossiers/[^/]+/(?:drafts|drafts/bulk-common|issue|regulation/pdf)", resource) or
                             re.fullmatch(r"studio/drafts/[^/]+/(?:document-defaults|prevention-context)", resource)):
        return "javiera_issue"
    if method == "PATCH" and re.fullmatch(r"v166/(?:companies|people)/[^/]+", resource):
        return "javiera_issue"
    if method == "PUT" and re.fullmatch(r"studio/drafts/[^/]+", resource):
        return "javiera_issue"
    if method == "DELETE" and re.fullmatch(r"studio/(?:drafts|dossiers)/[^/]+", resource):
        return "javiera_issue"
    return "__denied__"


def request_permission(role, path, method):
    """Classify configurable actions. The caller still checks the original API policy."""
    if role == "preventionist":
        return preventionist_permission(path, method)
    if role == "resident" and path.startswith("/api/v1/network/"):
        resource, *parts = path.removeprefix("/api/v1/network/").split("/")
        if resource == "galancito":
            return "galancito_access"
        if method in {"GET", "HEAD", "OPTIONS"}:
            return None
        if resource == "bne" and parts[:1] == ["requirements"] and (parts[-1:] in (["tracking"], ["sync-candidates"])):
            return "candidates_write"
        if resource == "requirements":
            section = parts[1:2]
            if section == ["candidates"]:
                return "candidates_write" if parts[3:] in (["follow-up"], ["chat"], ["interest"]) else None
            if section in (["facebook"], ["return"], ["search-closure"], ["entry-documents"]):
                return None
            return "requirements_write"
        if resource == "capacities":
            return "capacities_write"
        if resource == "coordinations" or (resource == "conversations" and parts[-1:] == ["participants"]):
            return "coordination_write"
        if resource == "conversations" and parts[-1:] == ["messages"]:
            return "messages_send"
        if resource == "contractors-directory" and (
            method == "POST" or (method == "PUT" and parts[-1:] == ["interest"])
        ):
            return "candidates_write"
        if resource == "attachments":
            return "attachments_upload"
    if role in {"administrative", "doc_reviewer"} and path.startswith("/api/v1/ine/"):
        return "ine_read"
    if method in {"GET", "HEAD", "OPTIONS"}:
        return None
    if role == "administrative":
        if path.startswith(("/api/v1/attendance/", "/api/v1/attendance-v81/")):
            return "attendance_write"
        if path in {"/api/v1/labor/workers", "/api/v1/labor/contracts"}:
            return "contracts_create"
        if path.startswith("/api/v1/labor/workers/") and path.endswith("/code"):
            return "worker_codes_write"
    if role == "doc_reviewer" and path.startswith("/api/v1/javiera/"):
        return "review_decide"
    if role == "ine_supervisor" and path.startswith("/api/v1/ine/"):
        return "ine_write"
    return None
