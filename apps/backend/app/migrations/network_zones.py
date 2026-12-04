"""Independent Red de Obras zones and their worksite assignments."""
from ..network_models import NetworkWorksiteZone, NetworkZone

MIGRATION_ID = "network_zones"


def upgrade(connection):
    for model in (NetworkZone, NetworkWorksiteZone):
        model.__table__.create(bind=connection, checkfirst=True)
