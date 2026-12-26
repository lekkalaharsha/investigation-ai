"""Users, sessions and the append-only audit log."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_STATEMENTS = """
CREATE TYPE user_role AS ENUM ('io', 'admin');

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    username text NOT NULL,
    password_hash text NOT NULL,
    role user_role NOT NULL,
    active boolean NOT NULL DEFAULT true,
    failed_logins integer NOT NULL DEFAULT 0,
    locked_until timestamptz,
    last_login timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_username_key ON users (lower(username));

CREATE TABLE sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id),
    token_hash text NOT NULL UNIQUE,
    computer_name text NOT NULL,
    started_at timestamptz NOT NULL,
    last_seen_at timestamptz NOT NULL,
    ended_at timestamptz,
    locked boolean NOT NULL DEFAULT false,
    model_release_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE SEQUENCE audit_log_seq;
CREATE TABLE audit_log (
    seq bigint PRIMARY KEY,
    ts timestamptz NOT NULL,
    user_id uuid,
    computer_name text NOT NULL,
    action text NOT NULL,
    case_id uuid,
    source_ref text,
    payload jsonb NOT NULL,
    model_release_id text,
    prev_hash char(64) NOT NULL UNIQUE,
    hash char(64) NOT NULL UNIQUE
);
COMMENT ON TABLE audit_log IS 'Append-only (FR-13.2). No foreign keys: entries outlive everything else.';

CREATE FUNCTION audit_log_is_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only';
END $$;
CREATE TRIGGER audit_log_no_change BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_is_append_only();

GRANT SELECT, INSERT, UPDATE ON users, sessions TO app_rw;
GRANT SELECT, INSERT ON audit_log TO app_audit;
GRANT USAGE ON SEQUENCE audit_log_seq TO app_audit;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(_STATEMENTS)
