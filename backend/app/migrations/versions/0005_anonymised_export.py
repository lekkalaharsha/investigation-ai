"""The one path by which an admin's export reads case data (FR-15.6)."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run = op.get_bind().exec_driver_sql
    # Runs as the schema owner, past row-level security, but only for a signed-in admin. The rows go
    # straight into the anonymiser; no route returns them as they are.
    run("""CREATE FUNCTION rows_for_anonymising(record_table text) RETURNS SETOF jsonb
        LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM users WHERE id = current_officer() AND role = 'admin' AND active) THEN
                RAISE EXCEPTION 'admin only';
            END IF;
            IF record_table NOT IN ('cdr_records', 'ipdr_sessions', 'caf_subscribers', 'bank_transactions') THEN
                RAISE EXCEPTION 'unknown table';
            END IF;
            RETURN QUERY EXECUTE format('SELECT to_jsonb(t) FROM %%I t ORDER BY case_id, file_id, row_no', record_table);
        END $$""")
    run("REVOKE ALL ON FUNCTION rows_for_anonymising(text) FROM PUBLIC")
    run("GRANT EXECUTE ON FUNCTION rows_for_anonymising(text) TO app_rw")
