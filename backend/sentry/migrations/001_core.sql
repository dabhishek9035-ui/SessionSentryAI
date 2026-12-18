CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text UNIQUE NOT NULL,
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL,
    verified_at timestamptz,
    verify_digest text UNIQUE,
    verify_until timestamptz,
    fixed_baseline jsonb
);

CREATE TABLE sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users,
    token_digest text UNIQUE,
    browser text NOT NULL,
    network inet NOT NULL,
    started_at timestamptz NOT NULL,
    last_seen timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    state text NOT NULL CHECK (state IN ('active','sending','pending','revoked','expired')),
    ended_at timestamptz,
    reason text,
    risk smallint NOT NULL DEFAULT 0 CHECK (risk BETWEEN 0 AND 100),
    trusted boolean NOT NULL DEFAULT false,
    CHECK ((state IN ('revoked','expired')) = (token_digest IS NULL))
);
CREATE INDEX sessions_owner ON sessions(user_id,started_at DESC);
CREATE INDEX sessions_due ON sessions(expires_at) WHERE token_digest IS NOT NULL;

CREATE TABLE session_events (
    id bigserial PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES sessions,
    at timestamptz NOT NULL,
    action text NOT NULL,
    network inet NOT NULL,
    status integer NOT NULL,
    risk smallint NOT NULL
);
CREATE INDEX events_window ON session_events(session_id,at DESC);

CREATE TABLE incidents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES sessions,
    at timestamptz NOT NULL,
    score smallint NOT NULL,
    evidence jsonb NOT NULL,
    action text NOT NULL CHECK (action IN ('warn','challenge','critical')),
    outcome text NOT NULL,
    resolved_at timestamptz,
    retry_used boolean NOT NULL DEFAULT false
);
CREATE INDEX incident_history ON incidents(session_id,at DESC);

CREATE TABLE challenges (
    incident_id uuid PRIMARY KEY REFERENCES incidents,
    session_id uuid NOT NULL REFERENCES sessions,
    dispatch_until timestamptz NOT NULL,
    digest text UNIQUE,
    sent_at timestamptz,
    deadline timestamptz,
    decided_at timestamptz,
    result text,
    CHECK ((result IS NULL) = (decided_at IS NULL))
);
CREATE UNIQUE INDEX one_open ON challenges(session_id) WHERE result IS NULL;
CREATE INDEX challenge_due ON challenges((coalesce(deadline,dispatch_until))) WHERE result IS NULL;

CREATE TABLE mail_jobs (
    id bigserial PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users,
    incident_id uuid UNIQUE REFERENCES incidents,
    kind text NOT NULL CHECK (kind IN ('verify','challenge','critical')),
    available_at timestamptz NOT NULL,
    attempts integer NOT NULL DEFAULT 0,
    lease uuid,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','cancelled','failed'))
);
CREATE INDEX mail_due ON mail_jobs(available_at) WHERE status='queued';
CREATE UNIQUE INDEX one_verification ON mail_jobs(user_id) WHERE kind='verify' AND status='queued';

CREATE TABLE alert_feedback (
    incident_id uuid PRIMARY KEY REFERENCES incidents,
    owner_id uuid NOT NULL REFERENCES users,
    label text NOT NULL CHECK (label IN ('false_positive','unrecognized','unsure')),
    updated_at timestamptz NOT NULL
);

CREATE TABLE audit_events (
    id bigserial PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES sessions,
    at timestamptz NOT NULL,
    event text NOT NULL
);
CREATE INDEX audit_history ON audit_events(session_id, at);

CREATE TABLE rate_limits (
    bucket text PRIMARY KEY,
    until_at timestamptz NOT NULL,
    hits integer NOT NULL
);
