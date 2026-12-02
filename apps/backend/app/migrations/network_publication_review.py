"""Preserve review intent and resident corrections across restarts."""
from sqlalchemy import inspect, text

MIGRATION_ID = "network_publication_review"


def upgrade(connection):
    schema = inspect(connection)
    if not schema.has_table("network_requirements"):
        return
    columns = {column["name"] for column in schema.get_columns("network_requirements")}
    if "review_requested" not in columns:
        connection.execute(text(
            "ALTER TABLE network_requirements ADD COLUMN review_requested BOOLEAN NOT NULL DEFAULT FALSE"
        ))
    if "return_reason" not in columns:
        connection.execute(text(
            "ALTER TABLE network_requirements ADD COLUMN return_reason TEXT NOT NULL DEFAULT ''"
        ))
