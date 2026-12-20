"""Add immutable reusable native design revisions."""
from ..javiera_studio_models import JavieraStudioFormatRevision

MIGRATION_ID = "javiera_native_studio_formats_20261220"


def upgrade(connection):
    JavieraStudioFormatRevision.__table__.create(bind=connection, checkfirst=True)
