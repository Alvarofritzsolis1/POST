"""Additive migration; no existing records are modified."""
from ..network_models import NetworkBneTracking

MIGRATION_ID = "network_bne_tracking"

def upgrade(connection):
    NetworkBneTracking.__table__.create(bind=connection, checkfirst=True)
