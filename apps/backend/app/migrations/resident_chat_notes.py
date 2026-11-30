"""Add isolated requirement chat notes without altering Messenger records."""
from sqlalchemy import inspect
from ..network_models import NetworkCandidateChatNote

MIGRATION_ID = "resident_chat_notes"


def upgrade(connection):
    inspector = inspect(connection)
    for table in ("network_requirements", "facebook_leads", "users"):
        if not inspector.has_table(table):
            raise RuntimeError("Missing chat note parent: " + table)
    NetworkCandidateChatNote.__table__.create(bind=connection, checkfirst=True)
