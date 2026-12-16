from alembic import op

from store import bookings, courts, ledger, metadata, players, slots

original = [courts, slots, bookings, players, ledger]

revision = "0001_booking"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    metadata.create_all(connection, tables=original)
    if connection.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        op.execute("""
            ALTER TABLE bookings ADD CONSTRAINT active_court_booking
            EXCLUDE USING gist (court_id WITH =, int8range(starts, ends, '[)') WITH &&)
            WHERE (status IN ('held', 'confirmed', 'blocked'))
        """)
        op.execute("""
            CREATE FUNCTION prevent_ledger_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Ledger entries are append-only';
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER append_only_ledger BEFORE UPDATE OR DELETE ON ledger
            FOR EACH ROW EXECUTE FUNCTION prevent_ledger_mutation()
        """)


def downgrade():
    connection = op.get_bind()
    metadata.drop_all(connection, tables=original)
    if connection.dialect.name == "postgresql":
        op.execute("DROP FUNCTION prevent_ledger_mutation()")
