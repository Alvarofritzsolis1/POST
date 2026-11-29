"""Add durable documentary checks without altering issued documents."""
from ..javiera_v166_models import JavieraQualityCheck

MIGRATION_ID = "javiera_quality_checks_20261129"


def upgrade(connection):
    JavieraQualityCheck.__table__.create(bind=connection, checkfirst=True)
