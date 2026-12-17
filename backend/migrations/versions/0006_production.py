from alembic import op
from store import metadata, external_identities, request_limits, private_matches, match_passes, error_reports

revision = "0006_production"
down_revision = "0005_match_intelligence"
tables = [external_identities, request_limits, private_matches, match_passes, error_reports]


def upgrade():
    metadata.create_all(op.get_bind(), tables=tables)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=tables)
