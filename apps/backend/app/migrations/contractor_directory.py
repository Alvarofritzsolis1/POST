"""Add directory storage without modifying existing rows."""
from ..facebook_crm_models import FacebookRemovedContact, FacebookDirectoryNote

MIGRATION_ID = "contractor_directory"

def upgrade(connection):
    for model in (FacebookRemovedContact, FacebookDirectoryNote):
        model.__table__.create(bind=connection, checkfirst=True)
