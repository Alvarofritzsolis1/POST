"""Additive BNE TEST publication records."""
from ..network_models import NetworkBnePublication

MIGRATION_ID = "network_bne_publications"

def upgrade(connection):
    NetworkBnePublication.__table__.create(bind=connection, checkfirst=True)
