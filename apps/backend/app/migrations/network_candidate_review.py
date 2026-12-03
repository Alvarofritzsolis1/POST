"""Add human evaluation and handoff without approving legacy contacts."""

from sqlalchemy import inspect, text

MIGRATION_ID = "network_candidate_review"


def upgrade(connection):
    schema = inspect(connection)
    columns = {column["name"] for column in schema.get_columns("network_candidate_followups")}
    if "review_stage" not in columns:
        connection.execute(text(
            "ALTER TABLE network_candidate_followups ADD COLUMN review_stage VARCHAR(20) NOT NULL DEFAULT 'incomplete'"
        ))
    if "review" not in columns:
        connection.execute(text("ALTER TABLE network_candidate_followups ADD COLUMN review JSON"))
    requirement_columns = {column["name"] for column in schema.get_columns("network_requirements")}
    if "search_outcome" not in requirement_columns:
        connection.execute(text("ALTER TABLE network_requirements ADD COLUMN search_outcome JSON"))
