"""Add an opt-in polling cursor without modifying existing offers."""
from ..network_models import NetworkBneSyncState

MIGRATION_ID = "network_bne_sync_state"

def upgrade(connection):
    NetworkBneSyncState.__table__.create(bind=connection, checkfirst=True)
