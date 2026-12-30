"""Document visibility: organization boundary plus immutable author."""
from sqlalchemy import select, true

from .models import AuditEvent
from .javiera_studio_models import JavieraStudioDraft


def private_scope(user, author_column):
    return true() if user.role == "admin" else author_column == user.id


def draft_scope(user):
    # updated_by changes on edits. The creation audit event does not.
    if user.role == "admin":
        return true()
    return select(AuditEvent.id).where(
        AuditEvent.org_id == user.org_id,
        AuditEvent.resource_id == JavieraStudioDraft.id,
        AuditEvent.action == "javiera.studio.created",
        AuditEvent.user_id == user.id,
    ).exists()


def author_allowed(user, author):
    return user.role == "admin" or author == user.id
