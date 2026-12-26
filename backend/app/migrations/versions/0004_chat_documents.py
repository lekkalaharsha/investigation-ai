"""Case chat, templates and generated documents."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run = op.get_bind().exec_driver_sql
    run("""CREATE TABLE chat_messages (
        id bigserial PRIMARY KEY, case_id uuid NOT NULL REFERENCES cases (id),
        role text NOT NULL CHECK (role IN ('officer', 'assistant')), body text NOT NULL,
        meta jsonb NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL)""")
    run("CREATE INDEX chat_case ON chat_messages (case_id, id)")
    run("""CREATE TABLE templates (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_id uuid NOT NULL REFERENCES users (id),
        name text NOT NULL, kind text NOT NULL CHECK (kind IN ('report', 'letter', 'email')),
        content bytea NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (owner_id, name))""")
    run("""CREATE TABLE documents (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), case_id uuid NOT NULL REFERENCES cases (id),
        name text NOT NULL, kind text NOT NULL, version integer NOT NULL, format text NOT NULL,
        sha256 text NOT NULL, author text NOT NULL, created_at timestamptz NOT NULL,
        UNIQUE (case_id, name, version, format))""")
    # No UPDATE or DELETE: a conversation and a generated document are part of the record.
    for table in ("chat_messages", "documents"):
        run(f"GRANT SELECT, INSERT ON {table} TO app_rw")
        run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        run(f"CREATE POLICY own_rows ON {table} TO app_rw USING (case_id IN (SELECT id FROM cases))")  # noqa: S608 - fixed table names
    run("GRANT USAGE ON SEQUENCE chat_messages_id_seq TO app_rw")
    run("GRANT SELECT, INSERT, UPDATE ON templates TO app_rw")
    run("ALTER TABLE templates ENABLE ROW LEVEL SECURITY")
    run("CREATE POLICY own_templates ON templates TO app_rw USING (owner_id = current_officer())")
