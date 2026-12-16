from alembic import op

from store import accounts, gateway_events, metadata, orders, policies, reminders, rules, sessions

revision = "0002_operations"
down_revision = "0001_booking"
tables = [accounts, sessions, rules, policies, reminders, orders, gateway_events]


def upgrade():
    metadata.create_all(op.get_bind(), tables=tables)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=tables)
