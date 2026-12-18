# SessionSentry AI

**AI-Assisted Account Takeover Detection Through Authenticated Session
Behavior**

SessionSentry AI is a research-oriented cybersecurity mini-project that
monitors authenticated web sessions, identifies suspicious behavioral
changes, and presents explainable risk alerts to users or security
administrators.

The project combines secure web application development, session
monitoring, behavioral analytics, and machine-learning-based anomaly
detection. It is designed for a team of **4--5 members** and is suitable
for an academic prototype.

> **Working prototype.** Start with the [Chrome extension guide](extension/README.md)
> and [backend runbook](backend/README.md) for installation and tests.
> The [revised plan](modified_plan.md) describes the current portal and email
> review flow. The sections below preserve the original design for reference.

------------------------------------------------------------------------

## Table of Contents

-   [1. Problem Statement](#1-problem-statement)
-   [2. Objectives](#2-objectives)
-   [3. Scope and Key Features](#3-scope-and-key-features)
-   [4. Technology Stack](#4-technology-stack)
-   [5. System Architecture](#5-system-architecture)
-   [6. Project Structure](#6-project-structure)
-   [7. Database Design](#7-database-design)
-   [8. Development Setup](#8-development-setup)
-   [9. Configuration](#9-configuration)
-   [10. Backend API Design](#10-backend-api-design)
-   [11. Behavioral Analytics and ML](#11-behavioral-analytics-and-ml)
-   [12. Security Design](#12-security-design)
-   [13. Testing and Evaluation](#13-testing-and-evaluation)
-   [14. Team Responsibilities](#14-team-responsibilities)
-   [15. Development Roadmap](#15-development-roadmap)
-   [16. Running the Project](#16-running-the-project)
-   [17. Research and Documentation](#17-research-and-documentation)
-   [18. Limitations and Future
    Enhancements](#18-limitations-and-future-enhancements)
-   [19. Contribution Guidelines](#19-contribution-guidelines)
-   [20. License](#20-license)

------------------------------------------------------------------------

## 1. Problem Statement

Traditional authentication systems primarily verify a user's identity at
login. However, a legitimate authenticated session may later be misused
if an attacker obtains a valid session token or account credentials.
This creates an account takeover risk that may not be detected by
login-time authentication alone.

SessionSentry AI focuses on activity **after authentication**. It
records privacy-conscious session metadata and behavioral events,
compares current activity with historical patterns, and raises alerts
when activity appears unusual.

Examples of signals include:

-   A new or unusual device or browser.
-   A sudden change in network or approximate location.
-   An unusual request rate or burst of activity.
-   Access to resources that are atypical for the account.
-   A change in navigation or interaction patterns.

An individual signal is not proof of an attack. The system combines
explainable rules and an anomaly-detection model to estimate risk and
provide reasons for review.

## 2. Objectives

1.  Implement secure user authentication and server-managed session
    lifecycle controls.
2.  Record relevant session events without collecting passwords, tokens,
    or unnecessary personal data.
3.  Build behavioral features from authenticated session activity.
4.  Detect unusual sessions using a hybrid rule-based and
    machine-learning approach.
5.  Generate explainable alerts with risk scores and supporting signals.
6.  Provide a dashboard to review active sessions, event history, and
    alerts.
7.  Evaluate detection quality using controlled, synthetic test
    scenarios.

## 3. Scope and Key Features

### Core features

-   User registration, login, and logout.
-   Secure, revocable sessions.
-   Session inventory showing current and previous sessions.
-   Session event collection (timestamp, route category, method,
    response status, and coarse client metadata).
-   Behavioral feature extraction.
-   Rule-based risk checks.
-   Isolation Forest anomaly scoring.
-   Explainable alerts with severity, evidence, and status.
-   Dashboard for session and alert review.
-   Audit trail for important security actions.

### Out of scope for the first release

-   Real-world offensive testing against third-party systems.
-   Automatic account blocking based only on an ML score.
-   Collection of raw passwords, authentication cookies, or full session
    tokens.
-   Precise GPS tracking or invasive device fingerprinting.
-   Claims of production-grade detection accuracy.

The first release should be a controlled academic prototype using test
accounts and synthetic or consent-based data.

## 4. Technology Stack

  -----------------------------------------------------------------------
  Layer                   Selected technology     Purpose
  ----------------------- ----------------------- -----------------------
  Frontend                React + Vite            Login, session
                                                  dashboard, alert review

  Backend                 Python + Flask          REST API,
                                                  authentication, session
                                                  lifecycle

  Database                PostgreSQL              Users, sessions,
                                                  events, alerts,
                                                  feedback

  ORM / migrations        SQLAlchemy +            Data access and schema
                          Flask-Migrate           evolution

  ML                      Python, pandas,         Feature engineering and
                          scikit-learn, joblib    Isolation Forest

  Validation              Marshmallow or Pydantic Request validation

  Testing                 pytest, Flask test      Unit and integration
                          client, React Testing   tests
                          Library                 

  Deployment              Docker Compose          Reproducible local
  (development)                                   environment

  Version control         Git + GitHub            Collaboration and
                                                  review
  -----------------------------------------------------------------------

Use a supported Python release (3.11 or newer), a current Node.js LTS
release, and a supported PostgreSQL release. Pin exact dependency
versions in lock or requirements files before team-wide development.

## 5. System Architecture

The application uses a modular architecture. The React client
communicates with the Flask API. The API authenticates requests, manages
sessions, writes security events, and invokes the risk-scoring module.
PostgreSQL stores the source records and generated alerts.

``` mermaid
flowchart TD
    U[User / Test Account] --> FE[React Frontend]
    FE -->|HTTPS REST + secure cookie| API[Flask REST API]
    API --> AUTH[Authentication and Session Service]
    API --> LOG[Session Event Logger]
    AUTH --> DB[(PostgreSQL)]
    LOG --> DB
    LOG --> FEAT[Feature Extraction]
    FEAT --> HYBRID[Hybrid Risk Engine]
    HYBRID --> RULES[Explainable Rules]
    HYBRID --> ML[Isolation Forest Model]
    RULES --> SCORE[Risk Aggregation]
    ML --> SCORE
    SCORE --> DB
    DB --> API
    API --> DASH[Session and Alert Dashboard]
```

### Request and detection flow

1.  A user signs in using the login form.
2.  The backend verifies the password hash and creates a server-side
    session.
3.  The session identifier is sent using a secure, HttpOnly cookie.
4.  Authenticated requests are checked against the session store.
5.  A logging component records approved metadata for selected requests.
6.  Feature extraction aggregates events into session-level behavioral
    features.
7.  Rules and the ML model produce signals and a risk score.
8.  The backend stores an alert when configured thresholds are crossed.
9.  The dashboard displays the alert and the evidence behind it.
10. A user or administrator can acknowledge, dismiss, or investigate the
    alert; high-risk sessions may be revoked according to explicit
    policy.

### Architectural decision

For the mini-project, keep the ML component as a Python module called by
the Flask application or a background worker. A separate ML microservice
can be introduced later if deployment or scaling requires it. Avoid
unnecessary microservices in the first milestone.

## 6. Project Structure

``` text
session-sentry-ai/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── extensions.py
│   │   ├── models/
│   │   │   ├── user.py
│   │   │   ├── session.py
│   │   │   ├── session_event.py
│   │   │   ├── anomaly.py
│   │   │   └── alert_feedback.py
│   │   ├── routes/
│   │   │   ├── auth.py
│   │   │   ├── sessions.py
│   │   │   ├── events.py
│   │   │   └── anomalies.py
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── session_service.py
│   │   │   ├── event_service.py
│   │   │   └── risk_service.py
│   │   ├── security/
│   │   │   ├── decorators.py
│   │   │   ├── csrf.py
│   │   │   └── rate_limits.py
│   │   └── ml/
│   │       ├── features.py
│   │       ├── rules.py
│   │       ├── model.py
│   │       └── scoring.py
│   ├── migrations/
│   ├── tests/
│   ├── requirements.txt
│   └── run.py
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   ├── context/
│   │   ├── pages/
│   │   ├── hooks/
│   │   ├── utils/
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── public/
│   ├── package.json
│   └── vite.config.js
├── ml/
│   ├── data/
│   │   ├── sample/
│   │   └── generated/
│   ├── notebooks/
│   ├── scripts/
│   │   ├── generate_sample_data.py
│   │   ├── train_model.py
│   │   └── evaluate_model.py
│   ├── artifacts/
│   │   └── .gitkeep
│   └── requirements.txt
├── database/
│   ├── schema.sql
│   └── seed.sql
├── docs/
│   ├── architecture.md
│   ├── er-diagram.md
│   ├── api-specification.md
│   ├── threat-model.md
│   └── test-plan.md
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

Keep generated model files, real user logs, secrets, and local database
volumes out of Git. Commit only safe sample data and reproducible
training scripts.

## 7. Database Design

### 7.1 Entities

  -----------------------------------------------------------------------
  Entity                  Important fields        Purpose
  ----------------------- ----------------------- -----------------------
  `users`                 `id`, `email`,          Account identity
                          `password_hash`,        
                          `created_at`,           
                          `is_active`             

  `sessions`              `id`, `user_id`,        Server-managed sessions
                          `token_hash`,           
                          `created_at`,           
                          `last_seen_at`,         
                          `expires_at`,           
                          `revoked_at`,           
                          `ip_prefix`,            
                          `user_agent_family`,    
                          `status`                

  `session_events`        `id`, `session_id`,     Security-relevant
                          `occurred_at`,          activity
                          `event_type`,           
                          `route_group`,          
                          `http_method`,          
                          `status_code`,          
                          `ip_prefix`,            
                          `user_agent_family`,    
                          `metadata`              

  `anomalies`             `id`, `session_id`,     Detection output
                          `detected_at`,          
                          `model_version`,        
                          `risk_score`,           
                          `severity`, `reasons`,  
                          `status`                

  `alert_feedback`        `id`, `anomaly_id`,     Feedback for evaluation
                          `reviewer_user_id`,     and tuning
                          `label`, `comment`,     
                          `created_at`            
  -----------------------------------------------------------------------

### 7.2 Entity relationship diagram

``` mermaid
erDiagram
    USERS ||--o{ SESSIONS : owns
    SESSIONS ||--o{ SESSION_EVENTS : generates
    SESSIONS ||--o{ ANOMALIES : receives
    ANOMALIES ||--o{ ALERT_FEEDBACK : reviewed_by
    USERS ||--o{ ALERT_FEEDBACK : submits

    USERS {
        uuid id PK
        varchar email UK
        varchar password_hash
        timestamptz created_at
        boolean is_active
    }
    SESSIONS {
        uuid id PK
        uuid user_id FK
        varchar token_hash
        timestamptz created_at
        timestamptz last_seen_at
        timestamptz expires_at
        timestamptz revoked_at
        varchar status
    }
    SESSION_EVENTS {
        bigserial id PK
        uuid session_id FK
        timestamptz occurred_at
        varchar event_type
        varchar route_group
        varchar http_method
        integer status_code
        jsonb metadata
    }
    ANOMALIES {
        uuid id PK
        uuid session_id FK
        timestamptz detected_at
        varchar model_version
        numeric risk_score
        varchar severity
        jsonb reasons
        varchar status
    }
    ALERT_FEEDBACK {
        bigserial id PK
        uuid anomaly_id FK
        uuid reviewer_user_id FK
        varchar label
        text comment
        timestamptz created_at
    }
```

### 7.3 Initial PostgreSQL schema

The following is a starter schema. In the application, use migrations to
manage future changes.

``` sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(254) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    ip_prefix INET,
    user_agent_family VARCHAR(120),
    status VARCHAR(20) NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'revoked', 'expired'))
);

CREATE INDEX idx_sessions_user_created
    ON sessions(user_id, created_at DESC);
CREATE INDEX idx_sessions_active
    ON sessions(user_id, status) WHERE status = 'active';

CREATE TABLE session_events (
    id BIGSERIAL PRIMARY KEY,
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    event_type VARCHAR(60) NOT NULL,
    route_group VARCHAR(120),
    http_method VARCHAR(10),
    status_code INTEGER,
    ip_prefix INET,
    user_agent_family VARCHAR(120),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX idx_events_session_time
    ON session_events(session_id, occurred_at DESC);

CREATE TABLE anomalies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    model_version VARCHAR(80) NOT NULL,
    risk_score NUMERIC(6,5) NOT NULL CHECK (risk_score >= 0 AND risk_score <= 1),
    severity VARCHAR(20) NOT NULL
        CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'acknowledged', 'dismissed', 'resolved'))
);

CREATE INDEX idx_anomalies_session_time
    ON anomalies(session_id, detected_at DESC);

CREATE TABLE alert_feedback (
    id BIGSERIAL PRIMARY KEY,
    anomaly_id UUID NOT NULL REFERENCES anomalies(id) ON DELETE CASCADE,
    reviewer_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    label VARCHAR(30) NOT NULL
        CHECK (label IN ('true_positive', 'false_positive', 'uncertain')),
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

**Important:** Store only a cryptographic hash of a randomly generated
session secret, never the raw cookie value. The `token_hash` column is
not a password hash; generate a high-entropy random secret and hash it
with a server-side keyed HMAC or a suitable cryptographic hash. Keep the
HMAC key outside the database. Do not put tokens, passwords, request
bodies, or sensitive query parameters in event metadata.

## 8. Development Setup

### Prerequisites

Install:

-   Git
-   Python 3.11+
-   Node.js LTS and npm
-   PostgreSQL, or Docker Desktop / Docker Engine with Compose
-   Visual Studio Code or another IDE

### Clone the repository

``` bash
git clone https://github.com/<your-team>/session-sentry-ai.git
cd session-sentry-ai
```

### Backend environment

``` bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

``` bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Install dependencies:

``` bash
pip install Flask Flask-SQLAlchemy Flask-Migrate Flask-WTF
pip install psycopg[binary] python-dotenv argon2-cffi
pip install scikit-learn pandas numpy joblib
pip install pytest pytest-cov
pip freeze > requirements.txt
```

### Frontend environment

From the repository root:

``` bash
cd frontend
npm create vite@latest . -- --template react
npm install
npm install axios react-router-dom
npm install -D vitest @testing-library/react @testing-library/jest-dom
```

### PostgreSQL

Create a development database and a least-privilege application role. Do
not use the PostgreSQL superuser as the application account.

Example using `psql` as a database administrator:

``` sql
CREATE ROLE sessionsentry_app LOGIN PASSWORD 'replace-with-a-local-secret';
CREATE DATABASE sessionsentry OWNER sessionsentry_app;
```

Use a unique local password and do not commit it.

## 9. Configuration

Create a local `.env` file from `.env.example`. Never commit `.env`.

``` dotenv
FLASK_ENV=development
SECRET_KEY=replace-with-a-long-random-secret
DATABASE_URL=postgresql+psycopg://sessionsentry_app:replace-me@localhost:5432/sessionsentry
SESSION_HMAC_KEY=replace-with-a-separate-random-key
FRONTEND_ORIGIN=http://localhost:5173
SESSION_TTL_HOURS=8
```

Generate independent secrets rather than reusing a password:

``` bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use one generated value for `SECRET_KEY` and a different one for
`SESSION_HMAC_KEY`.

Recommended `.gitignore` entries:

``` gitignore
.env
.venv/
__pycache__/
.pytest_cache/
node_modules/
dist/
ml/artifacts/*
!ml/artifacts/.gitkeep
ml/data/generated/*
*.log
```

In production, use HTTPS, secure cookie settings, a managed secret
store, and a production WSGI server. For local HTTP development, the
`Secure` cookie flag may need a development-only configuration; never
disable it in production.

## 10. Backend API Design

Suggested initial endpoints:

  --------------------------------------------------------------------------------------
  Method            Endpoint                         Authentication    Description
  ----------------- -------------------------------- ----------------- -----------------
  `POST`            `/api/auth/register`             No                Create a test
                                                                       account

  `POST`            `/api/auth/login`                No                Authenticate and
                                                                       create a session

  `POST`            `/api/auth/logout`               Yes               Revoke current
                                                                       session

  `GET`             `/api/auth/me`                   Yes               Return current
                                                                       account summary

  `GET`             `/api/sessions`                  Yes               List the current
                                                                       user's sessions

  `DELETE`          `/api/sessions/{id}`             Yes               Revoke one of the
                                                                       user's sessions

  `GET`             `/api/events`                    Yes               View permitted
                                                                       event history

  `GET`             `/api/anomalies`                 Yes               List alerts for
                                                                       the current user

  `PATCH`           `/api/anomalies/{id}`            Yes               Update alert
                                                                       review status

  `POST`            `/api/anomalies/{id}/feedback`   Yes               Submit review
                                                                       feedback
  --------------------------------------------------------------------------------------

### Backend implementation conventions

-   Use SQLAlchemy models and Flask blueprints.
-   Validate every request and return consistent JSON errors.
-   Scope session and alert queries to the authenticated user; never
    trust a user ID supplied by the browser.
-   Use parameterized ORM queries.
-   Add rate limits to registration and login.
-   Use generic login error messages to avoid account enumeration.
-   Set cookies with `HttpOnly`, `Secure` (outside local HTTP
    development), and an appropriate `SameSite` policy.
-   Add CSRF protection for cookie-authenticated state-changing
    requests.
-   Rotate the session secret after login and privilege changes.
-   Revoke server-side session records on logout.
-   Do not log credentials, cookies, authorization headers, or raw
    request bodies.

### Authentication design note

For this project, prefer an opaque, high-entropy server-managed session
cookie over a home-grown JWT design. Store only a keyed hash of the
session secret in PostgreSQL and check the session record on
authenticated requests. This makes logout and session revocation
straightforward. If JWTs are later required for a research comparison,
implement them as a separate documented experiment with strict
verification and revocation handling.

## 11. Behavioral Analytics and ML

### 11.1 Feature engineering

Start with one feature row per session. Possible features:

  -----------------------------------------------------------------------
  Feature                             Description
  ----------------------------------- -----------------------------------
  `session_duration_seconds`          Elapsed time between session
                                      creation and last activity

  `event_count`                       Number of recorded events

  `unique_route_count`                Number of distinct route groups
                                      visited

  `requests_per_minute`               Average request frequency

  `failed_response_ratio`             Fraction of events with selected
                                      error responses

  `new_device_flag`                   Whether the browser family is new
                                      for this account

  `network_change_count`              Number of observed network-prefix
                                      changes

  `unusual_hour_flag`                 Whether activity occurs outside the
                                      account's learned time range
  -----------------------------------------------------------------------

Avoid treating IP changes or location differences as conclusive
evidence. Mobile networks, VPNs, proxies, and travel can cause
legitimate changes. Use coarse network metadata and document its
limitations.

### 11.2 Hybrid detection

The first research baseline should combine:

1.  **Rule-based signals:** explicit, explainable checks such as a new
    browser family, unusually high request rate, or rapid network
    changes.
2.  **Isolation Forest:** an unsupervised model trained on session
    feature vectors.
3.  **Risk aggregation:** normalize and combine signals into a score
    between 0 and 1.
4.  **Alert explanation:** store the reasons that contributed to the
    score.

The ML model should support analyst review, not independently prove
malicious activity. Initially, alert-only behavior is safer than
automatic session termination.

### 11.3 Example training script

Create `ml/scripts/train_model.py`:

``` python
from pathlib import Path
import joblib
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = [
    "session_duration_seconds",
    "event_count",
    "unique_route_count",
    "requests_per_minute",
    "failed_response_ratio",
    "new_device_flag",
    "network_change_count",
    "unusual_hour_flag",
]

data_path = Path("ml/data/sample/session_features.csv")
model_path = Path("ml/artifacts/isolation_forest.joblib")

data = pd.read_csv(data_path)
X = data[FEATURES].replace([float("inf"), -float("inf")], pd.NA)
X = X.fillna(0)

pipeline = make_pipeline(
    StandardScaler(),
    IsolationForest(
        n_estimators=200,
        contamination=0.03,
        random_state=42,
    ),
)

pipeline.fit(X)
model_path.parent.mkdir(parents=True, exist_ok=True)
joblib.dump({"model": pipeline, "features": FEATURES, "version": "0.1.0"}, model_path)

print(f"Saved model to {model_path}")
```

The CSV should contain the feature columns listed above. The
contamination parameter is an initial assumption about the fraction of
outliers, not a measured attack rate. Tune it using held-out validation
data and report the chosen value.

### 11.4 Example prediction logic

``` python
import joblib
import pandas as pd

artifact = joblib.load("ml/artifacts/isolation_forest.joblib")
model = artifact["model"]
features = artifact["features"]

def score_session(feature_row: dict) -> dict:
    frame = pd.DataFrame([[feature_row.get(name, 0) for name in features]],
                         columns=features)

    prediction = int(model.predict(frame)[0])  # -1 = outlier, 1 = inlier
    decision = float(model.decision_function(frame)[0])

    # Convert model output into a ranking signal. This is not a calibrated
    # probability; calibrate thresholds on validation data before deployment.
    outlier_signal = max(0.0, min(1.0, 0.5 - decision))

    return {
        "is_outlier": prediction == -1,
        "decision_score": decision,
        "outlier_signal": outlier_signal,
        "model_version": "0.1.0",
    }
```

Combine the model signal with rule outputs in a separate risk-scoring
function. Keep the raw model decision score, rule reasons, model
version, and final risk score so experiments are reproducible.

### 11.5 Evaluation methodology

Create a labeled evaluation set containing normal sessions and
controlled synthetic anomalous patterns. Split data by user or time
where practical to reduce leakage between training and testing.

Report:

-   Precision
-   Recall
-   F1-score
-   Confusion matrix
-   False-positive rate
-   Detection latency
-   Results by scenario (new device, request burst, unusual access
    sequence, etc.)

Compare at least three baselines:

1.  Rules only.
2.  Isolation Forest only.
3.  Hybrid rules + Isolation Forest.

Do not claim a particular accuracy before running the experiment.
Include dataset size, class balance, feature definitions, threshold
selection, and limitations in the report.

## 12. Security Design

Security controls are part of the project, not optional add-ons.

-   **Password storage:** use a modern password hashing library such as
    Argon2id; never store plaintext passwords.
-   **Session secrets:** generate cryptographically random secrets;
    store only a keyed hash server-side.
-   **Cookie protection:** use `HttpOnly`, `Secure`, and an appropriate
    `SameSite` value.
-   **CSRF:** protect state-changing cookie-authenticated endpoints.
-   **XSS:** escape untrusted content and avoid unsafe HTML rendering.
-   **Access control:** ensure users can access only their own sessions
    and alerts; enforce admin roles server-side if an admin role exists.
-   **Rate limiting:** protect login, registration, and sensitive
    endpoints.
-   **Input validation:** validate type, length, format, and allowed
    values.
-   **Transport security:** use HTTPS in deployment.
-   **Audit logging:** record security-relevant actions while excluding
    secrets.
-   **Data minimization:** store coarse network and device information
    only as needed; define retention and deletion rules.
-   **Model security:** validate input features, restrict access to
    model artifacts, and version every model.
-   **Safe response:** do not automatically terminate a session solely
    because an unsupervised model marks it anomalous.

Use the OWASP Session Management Cheat Sheet and OWASP Application
Security Verification Standard as security review references.

## 13. Testing and Evaluation

### Backend tests

-   Registration accepts valid input and rejects invalid input.
-   Login succeeds with valid credentials and fails with invalid
    credentials.
-   Password hashes are stored, not plaintext passwords.
-   Unauthenticated requests receive `401`.
-   Revoked and expired sessions cannot access protected endpoints.
-   A user cannot view or revoke another user's session.
-   CSRF protection is enforced on state-changing cookie-authenticated
    routes.
-   Rate limiting is applied to authentication endpoints.
-   Event logs never contain credentials or session secrets.

### ML tests

-   Feature extraction handles empty and incomplete sessions.
-   Training is deterministic with a fixed random seed.
-   Prediction output is finite and has the expected schema.
-   Synthetic anomalous scenarios receive higher risk rankings than
    comparable baseline sessions.
-   Model artifact loading fails safely if the artifact is missing or
    incompatible.

### Frontend tests

-   Login form validates required fields.
-   API errors are shown without exposing internal details.
-   Protected pages require authenticated state.
-   Session and alert lists render empty, loading, and error states.
-   Session revocation updates the UI after a successful API response.

### Security and integration checks

-   Test SQL injection attempts against authentication and search
    inputs.
-   Test access-control boundaries using two separate test users.
-   Inspect cookies and response headers.
-   Check CORS allowlists and CSRF behavior.
-   Run dependency vulnerability checks.
-   Use only systems and accounts owned by the team or explicitly
    authorized for testing.

## 14. Team Responsibilities

A practical split for a team of 4--5:

  -----------------------------------------------------------------------
  Role                    Main responsibility     Deliverables
  ----------------------- ----------------------- -----------------------
  Member 1 --             Flask API,              Auth routes, session
  Backend/Auth            authentication, session service, API tests
                          lifecycle               

  Member 2 -- Frontend    React pages, dashboard, Login, sessions, alerts
                          API integration         UI

  Member 3 -- AI/ML       Feature engineering,    Training and scoring
                          rules, Isolation        modules, experiment
                          Forest, evaluation      report

  Member 4 --             PostgreSQL schema,      ERD, migrations,
  Database/DevOps         migrations, Docker, CI  compose setup

  Member 5 --             Threat model,           Test plan, security
  Integration/QA (if      integration, test       checklist, final report
  available)              cases, documentation    
  -----------------------------------------------------------------------

For a four-person team, combine database/DevOps with backend or
integration/QA with frontend. Agree on API contracts and database field
names before parallel implementation.

## 15. Development Roadmap

  -----------------------------------------------------------------------
  Milestone               Work                    Completion evidence
  ----------------------- ----------------------- -----------------------
  1\. Design              Confirm architecture,   Reviewed design
                          threat model, ERD, API  documents
                          contract                

  2\. Environment         Repository, virtual     Every member can run
                          environment, React app, the starter app
                          PostgreSQL              

  3\. Backend foundation  Models, migrations,     Auth tests pass
                          registration, login,    
                          logout                  

  4\. Session monitoring  Session inventory,      Events and sessions
                          event middleware,       visible in DB
                          revocation              

  5\. Frontend            Login, dashboard,       UI works against API
                          sessions, alerts        

  6\. Detection baseline  Rules, feature          Reproducible model
                          extraction, Isolation   artifact
                          Forest                  

  7\. Integration         Risk scoring, alert     End-to-end demo works
                          persistence, feedback   

  8\. Evaluation          Synthetic scenarios,    Results and limitations
                          metrics, security       documented
                          checks                  
  -----------------------------------------------------------------------

## 16. Running the Project

The exact commands may change as the team adds configuration and Docker
files. During early development, run each service in a separate
terminal.

### Backend

``` bash
cd backend
# Activate .venv first, then:
pip install -r requirements.txt
flask --app run.py db upgrade
flask --app run.py run --debug --port 5000
```

### Frontend

``` bash
cd frontend
npm install
npm run dev
```

### ML training

From the repository root:

``` bash
python -m pip install -r ml/requirements.txt
python ml/scripts/train_model.py
```

Configure the Vite development proxy so `/api` requests are forwarded to
the Flask server, or configure a strict development CORS allowlist and
CSRF handling. The frontend and backend must agree on cookie and origin
settings.

### Docker

Add and validate `docker-compose.yml` once the backend Dockerfile and
frontend build configuration are ready. Do not assume the services are
container-ready until health checks, database readiness, migrations, and
environment variables have been tested.

## 17. Research and Documentation

The academic contribution should be the evaluation of a hybrid,
explainable detector for unusual authenticated sessions---not simply the
presence of an Isolation Forest library.

Document:

-   Research question and threat model.
-   Dataset source and consent or synthetic-data generation method.
-   Feature definitions and privacy considerations.
-   Baseline models and hybrid scoring design.
-   Train/validation/test split strategy.
-   Threshold selection and evaluation metrics.
-   False positives, false negatives, and limitations.
-   Reproducibility details, including dependency and model versions.

Useful references:

-   [OWASP Session Management Cheat
    Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
-   [OWASP Application Security Verification
    Standard](https://owasp.org/www-project-application-security-verification-standard/)
-   [OWASP Authentication Cheat
    Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
-   [scikit-learn Isolation Forest
    documentation](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html)
-   [Flask documentation](https://flask.palletsprojects.com/)
-   [PostgreSQL documentation](https://www.postgresql.org/docs/)

## 18. Limitations and Future Enhancements

### Initial limitations

-   Synthetic data may not represent real account takeover behavior.
-   New devices and network changes can be legitimate.
-   Unsupervised anomaly scores are not probabilities of compromise.
-   Small datasets can produce unstable thresholds.
-   Coarse IP and user-agent metadata cannot reliably identify a person
    or device.

### Future enhancements

-   Sequence-based behavioral models.
-   Per-user adaptive baselines.
-   Explainability using feature contribution summaries.
-   Alert feedback loops and threshold recalibration.
-   Risk-based step-up authentication.
-   Background workers and streaming event processing.
-   Model drift monitoring and periodic retraining.
-   Role-based security operations dashboard.

## 19. Contribution Guidelines

1.  Create a feature branch from `main`.
2.  Use descriptive commits.
3.  Keep pull requests focused and include test evidence.
4.  Do not commit secrets, real session tokens, private logs, or
    personal data.
5.  Update API documentation and database migrations when contracts
    change.
6.  Require at least one teammate review before merging.

Suggested branch names:

``` text
feature/authentication
feature/session-monitoring
feature/dashboard
feature/anomaly-detection
feature/database-migrations
```

## 20. License

Choose a license before publishing the repository. For an academic
project, confirm the institution's requirements and ensure that all
third-party datasets, packages, and assets are used in accordance with
their licenses.

------------------------------------------------------------------------

**SessionSentry AI --- Detect unusual behavior. Explain the risk.
Protect authenticated sessions.**
