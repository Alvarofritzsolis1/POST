"""Persist personal contractor shortlists by worksite."""
from ..facebook_crm_models import FacebookDirectoryInterest

MIGRATION_ID = "directory_interests"


def upgrade(connection):
    FacebookDirectoryInterest.__table__.create(bind=connection, checkfirst=True)
