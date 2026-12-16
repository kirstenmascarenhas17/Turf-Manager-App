from alembic import op
from store import metadata, ratings, results, availability

revision = "0005_match_intelligence"
down_revision = "0004_profiles"
tables = [ratings, results, availability]


def upgrade():
    metadata.create_all(op.get_bind(), tables=tables)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=tables)
