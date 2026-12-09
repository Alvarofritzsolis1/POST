from ..network_models import NetworkBneWorksiteDefaults
MIGRATION_ID = "network_bne_worksite_defaults"

def upgrade(connection):
    NetworkBneWorksiteDefaults.__table__.create(connection,checkfirst=True)
