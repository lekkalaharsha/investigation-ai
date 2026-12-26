"""Cases, the files of their evidence folder, and jobs."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_STATEMENTS = """
CREATE TYPE record_type AS ENUM ('cdr', 'ipdr', 'caf', 'bank', 'other', 'unknown');

CREATE TABLE cases (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES users (id),
    crime_no text NOT NULL CHECK (crime_no = btrim(crime_no) AND crime_no <> ''),
    incident_date date NOT NULL,
    station text NOT NULL,
    district text NOT NULL,
    description text NOT NULL,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    evidence_folder text,
    scan_complete boolean NOT NULL DEFAULT true,
    last_activity_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX cases_crime_no_key ON cases
    (owner_id, lower(district), lower(station), lower(crime_no));

CREATE TABLE files (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases (id),
    folder text NOT NULL,
    rel_path text NOT NULL,
    size bigint NOT NULL,
    mtime timestamptz NOT NULL,
    sha256 char(64),
    first_read_at timestamptz NOT NULL,
    last_checked_at timestamptz NOT NULL,
    kind text NOT NULL,
    detected_type record_type NOT NULL,
    record_type record_type NOT NULL,
    type_corrected_by uuid REFERENCES users (id),
    status text NOT NULL CHECK (status IN
        ('ready', 'needs_ocr', 'unsupported', 'unreadable', 'queued', 'parsed', 'failed')),
    status_reason text,
    integrity text NOT NULL DEFAULT 'ok' CHECK (integrity IN ('ok', 'changed', 'missing', 'unverified')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
COMMENT ON COLUMN files.sha256 IS 'Raw bytes at first read (FR-4.1). A changed file gets a new row.';
COMMENT ON COLUMN files.integrity IS
    'changed: an earlier record that is kept; missing, unverified: could not be compared at the last check';
COMMENT ON COLUMN files.folder IS
    'The evidence folder the file was read from. Records of an earlier folder are kept for going back to it.';
CREATE UNIQUE INDEX files_current_key ON files (case_id, folder, rel_path) WHERE integrity <> 'changed';

CREATE TABLE jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases (id),
    kind text NOT NULL,
    params jsonb NOT NULL,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    checkpoint jsonb NOT NULL DEFAULT '{}',
    attempts integer NOT NULL DEFAULT 0,
    error text,
    created_by uuid NOT NULL REFERENCES users (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX jobs_case ON jobs (case_id, created_at);

-- The app may not rewrite what was recorded at first read: those columns are missing here on purpose.
GRANT SELECT, INSERT, UPDATE ON cases, jobs TO app_rw;
GRANT SELECT, INSERT ON files TO app_rw;
GRANT UPDATE (last_checked_at, record_type, type_corrected_by, status, status_reason, integrity, updated_at)
    ON files TO app_rw;

-- An officer's queries see only their own cases, even if a query forgets to say so.
CREATE FUNCTION current_officer() RETURNS uuid LANGUAGE sql STABLE AS
    $$ SELECT NULLIF(current_setting('app.user_id', true), '')::uuid $$;
ALTER TABLE cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE files ENABLE ROW LEVEL SECURITY;
ALTER TABLE jobs ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_cases ON cases TO app_rw USING (owner_id = current_officer());
CREATE POLICY own_files ON files TO app_rw USING (case_id IN (SELECT id FROM cases));
CREATE POLICY own_jobs ON jobs TO app_rw USING (case_id IN (SELECT id FROM cases));
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(_STATEMENTS)
