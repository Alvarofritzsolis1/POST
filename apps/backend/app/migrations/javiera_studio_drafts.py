"""Add the native studio draft store without changing existing tables."""
from ..javiera_studio_models import JavieraStudioDraft

MIGRATION_ID = "javiera_native_studio_drafts_20261220"


def upgrade(connection):
    JavieraStudioDraft.__table__.create(bind=connection, checkfirst=True)
