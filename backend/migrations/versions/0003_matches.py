from alembic import op

from store import activity, arrivals, identities, invites, metadata, queue, series, staff

revision = "0003_matches"
down_revision = "0002_operations"
tables = [activity, arrivals, identities, invites, queue, series, staff]


def upgrade():
    metadata.create_all(op.get_bind(), tables=tables)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=tables)
