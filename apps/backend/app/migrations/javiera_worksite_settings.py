"""Add reusable site metadata without changing the operational worksite table."""
from ..javiera_studio_models import JavieraWorksiteSettings

MIGRATION_ID = "javiera_worksite_document_defaults_20261224"


def upgrade(connection):
    JavieraWorksiteSettings.__table__.create(bind=connection, checkfirst=True)
