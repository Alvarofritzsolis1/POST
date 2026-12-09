"""Persist edited BNE drafts without altering historical recruitment data."""
from sqlalchemy import inspect, text
MIGRATION_ID = "network_bne_drafts"
def upgrade(connection):
    columns = {c["name"] for c in inspect(connection).get_columns("network_bne_publications")}
    for name, definition in (
        ("draft_data", "JSON"),
        ("draft_revision", "INTEGER NOT NULL DEFAULT 0"),
        ("draft_requirement_version", "INTEGER"),
    ):
        if name not in columns:
            connection.execute(text("ALTER TABLE network_bne_publications ADD COLUMN " + name + " " + definition))
