from sqlalchemy import inspect, text

MIGRATION_ID = "account_permissions"


def upgrade(connection):
    columns = inspect(connection).get_columns("network_members")
    if "permissions" not in {column["name"] for column in columns}:
        connection.execute(text("ALTER TABLE network_members ADD COLUMN permissions JSON"))
