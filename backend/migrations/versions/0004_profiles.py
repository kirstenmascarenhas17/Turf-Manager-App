from alembic import op

from store import metadata, profiles, player_sessions, memberships

revision = "0004_profiles"
down_revision = "0003_matches"
tables = [profiles, player_sessions, memberships]


def upgrade():
    metadata.create_all(op.get_bind(), tables=tables)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=tables)
