from ..network_models import NetworkBneConnection

MIGRATION_ID = "network_bne_connections"

def upgrade(connection):
    NetworkBneConnection.__table__.create(connection, checkfirst=True)
