"""Persist edited BNE drafts without altering historical recruitment data."""
from sqlalchemy import inspect, text
MIGRATION_ID = "network_bne_drafts"
def upgrade(connection):
    columns = {c["name"] for c in inspect(connection).get_columns("network_bne_publications")}
    if "draft_data" not in columns:
        connection.execute(text("ALTER TABLE network_bne_publications ADD COLUMN draft_data JSON"))
    if "draft_revision" not in columns:
        connection.execute(text("ALTER TABLE network_bne_publications ADD COLUMN draft_revision INTEGER NOT NULL DEFAULT 0"))
    if "draft_requirement_version" not in columns:
        connection.execute(text("ALTER TABLE network_bne_publications ADD COLUMN draft_requirement_version INTEGER"))
