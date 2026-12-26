"""Parsed records, import summaries, saved layouts and the cross-case index."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_RECORDS = {
    "cdr_records": """msisdn text NOT NULL, other_party text NOT NULL, direction text, call_type text,
        start_ts timestamptz NOT NULL, duration_s integer, imei text, imsi text, cell_id text, tower text""",
    "ipdr_sessions": """subscriber_id text, private_ip text, private_port integer, public_ip text,
        public_port integer, dest_ip text, dest_port integer, start_ts timestamptz NOT NULL, end_ts timestamptz,
        bytes_up bigint, bytes_down bigint""",
    "caf_subscribers": """msisdn text NOT NULL, name text, father_spouse text, dob date, address text,
        id_type text, id_number text, iccid text, imei_activation text, activation_date date, operator text,
        circle text""",
    "bank_transactions": """account_no text, txn_ts timestamptz NOT NULL, narration text, debit numeric(18,2),
        credit numeric(18,2), balance numeric(18,2), mode text, counterparty_name text, counterparty_acct text,
        counterparty_vpa text, reference_no text""",
    "other_documents": "text text NOT NULL",
}


def upgrade() -> None:
    run = op.get_bind().exec_driver_sql
    # case_id first: row-level security and every query filter on it
    provenance = """case_id uuid NOT NULL REFERENCES cases (id), file_id uuid NOT NULL REFERENCES files (id),
        row_no integer NOT NULL, page_no integer, raw text NOT NULL"""
    for table, columns in _RECORDS.items():
        run(f"CREATE TABLE {table} ({provenance}, {columns})")
        run(f"CREATE INDEX {table}_case ON {table} (case_id, file_id, row_no)")
    run("CREATE INDEX cdr_other ON cdr_records (case_id, other_party)")
    run("CREATE INDEX cdr_time ON cdr_records (case_id, start_ts)")
    run("CREATE INDEX bank_time ON bank_transactions (case_id, txn_ts)")
    run("CREATE INDEX other_text ON other_documents USING gin (to_tsvector('simple', text))")

    run("""CREATE TABLE import_runs (
        file_id uuid PRIMARY KEY REFERENCES files (id), case_id uuid NOT NULL REFERENCES cases (id),
        job_id uuid NOT NULL REFERENCES jobs (id), rows_read integer NOT NULL, rows_ok integer NOT NULL,
        rows_rejected integer NOT NULL, warnings jsonb NOT NULL, header jsonb, sample jsonb NOT NULL,
        finished_at timestamptz NOT NULL)""")
    run("""CREATE TABLE rejected_rows (
        case_id uuid NOT NULL REFERENCES cases (id), file_id uuid NOT NULL REFERENCES files (id),
        row_no integer NOT NULL, page_no integer, reason text NOT NULL, raw text NOT NULL)""")
    run("CREATE INDEX rejected_file ON rejected_rows (case_id, file_id, row_no)")
    run("""CREATE TABLE entity_index (
        owner_id uuid NOT NULL REFERENCES users (id), case_id uuid NOT NULL REFERENCES cases (id),
        file_id uuid NOT NULL REFERENCES files (id), kind text NOT NULL, value_norm text NOT NULL,
        row_no integer NOT NULL, page_no integer, hits integer NOT NULL)""")
    run("CREATE INDEX entity_value ON entity_index (owner_id, kind, value_norm)")
    run("CREATE INDEX entity_file ON entity_index (case_id, file_id)")
    run("""CREATE TABLE layouts (
        owner_id uuid NOT NULL REFERENCES users (id), record_type record_type NOT NULL, header jsonb NOT NULL,
        column_map jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (owner_id, record_type, header))""")

    case_tables = [*_RECORDS, "import_runs", "rejected_rows", "entity_index"]
    for table in case_tables:
        run(f"GRANT SELECT, INSERT, DELETE ON {table} TO app_rw")
        run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        run(f"CREATE POLICY own_rows ON {table} TO app_rw USING (case_id IN (SELECT id FROM cases))")  # noqa: S608 - fixed table names
    run("GRANT SELECT, INSERT, UPDATE ON layouts TO app_rw")
    run("ALTER TABLE layouts ENABLE ROW LEVEL SECURITY")
    run("CREATE POLICY own_layouts ON layouts TO app_rw USING (owner_id = current_officer())")
    # A drive can get a new letter. The app checks every hash before it moves the records.
    run("GRANT UPDATE (folder) ON files TO app_rw")
    # The background worker has no officer of its own: it learns only which jobs wait, and for whom.
    run("""CREATE FUNCTION pending_jobs() RETURNS TABLE (job_id text, officer_id text)
        LANGUAGE sql SECURITY DEFINER SET search_path = public AS
        $$ SELECT id::text, created_by::text FROM jobs
           WHERE kind = 'parse' AND status IN ('queued', 'running') ORDER BY created_at, id $$""")
    run("REVOKE ALL ON FUNCTION pending_jobs() FROM PUBLIC")
    run("GRANT EXECUTE ON FUNCTION pending_jobs() TO app_rw")
