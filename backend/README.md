# SessionSentry backend

Flask JSON API, PostgreSQL and a separate mail and expiry worker. All portal records returned by the API are synthetic. Build the [Chrome extension](../extension/README.md) to serve the student portal at `/` and the email review page at `/review`.

## Run the tests on Windows

Use Python 3.12 and PostgreSQL 16 binaries. No running database or SMTP server is required. Run as a regular user. From the project root in PowerShell, use the following commands.

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-test.txt
$env:PG_BIN = 'C:\Program Files\PostgreSQL\16\bin'
python -m pytest -q
```

Each test run starts an isolated password-protected PostgreSQL cluster in a temporary directory on loopback. It does not use your configured database. The tests bind real loopback HTTP and SMTP sockets. Email stays in memory. The real-time test launches the worker as a separate process, waits through an actual 120-second window, and checks the database decision before a browser reconnects. For a faster development loop use `python -m pytest -q -m "not realtime"`. The boundary tests still cover 119, 120 and 121 seconds with an injected clock.

## Run the backend locally

Use a dedicated empty PostgreSQL database owned by a non-superuser application role. Have a local test SMTP receiver listening on loopback port 1025. It must accept messages for `example.test`. From an activated environment in this folder, configure the same settings for both processes. Set the database URL to your own local connection string. Keep the secret stable across API and worker restarts. Do not commit it.

```powershell
$env:LOCAL_DEMO = '1'
$env:DATABASE_URL = 'postgresql://sentry:replace-me@127.0.0.1:5432/sentry'
$env:SESSION_HMAC_KEY = python -c "import secrets; print(secrets.token_hex(32))"
python -m sentry migrate
python -m sentry.train model.sentrymodel
python -m sentry seed
$worker = Start-Process -FilePath (Get-Command python).Source -ArgumentList '-m','sentry','worker' -WindowStyle Hidden -PassThru
try { python -m sentry serve } finally { if (-not $worker.HasExited) { Stop-Process -Id $worker.Id } }
```

The seed command prompts for a password and creates `student@example.test` with a fixed baseline of eight familiar Chrome sessions. It will not overwrite an account. The API binds to `http://127.0.0.1:5000`. Check `GET /health` for database connectivity and model status. Model training uses deterministic synthetic data. Only load artifacts you trained yourself. Set `MODEL_PATH` to change the default `model.sentrymodel`. Each model is authenticated before deserialization using a signing key derived from `SESSION_HMAC_KEY`. Retrain after rotating the key. Missing, incompatible or incorrectly signed artifacts fall back to rules.

The development server is for local testing only. Outside local demo mode the configuration requires HTTPS portal and review origins, secure cookies and SMTP STARTTLS. Use `PORTAL_ORIGIN`, `REVIEW_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and `MAIL_FROM`. An optional `EXTENSION_ORIGIN` allows one future extension origin. Cross-origin web pages would need a separate CORS policy. The API uses the direct peer IP and ignores forwarded addresses. Review this before deploying behind a proxy.

## API workflow

Send JSON objects on all writes, including an empty object for logout and DELETE. Set `Origin` to the exact configured portal origin, or to the review origin for review calls. Preserve cookies across requests. Authenticated writes require `X-CSRF-Token` from login or session status. Keep it in memory. All routes below start with `/api`.

| Method and route | Body or response |
|---|---|
| POST `/auth/register`, `/auth/login` | Supply `email` and a 12–256 character `password`. Registration queues mail. Login returns `session_id`, `csrf` and an HttpOnly cookie. |
| POST `/auth/verify-email` | Submit the inbox `code` within 15 minutes. Seeded accounts are already verified. |
| GET `/session/status` | State, server time, CSRF token, risk and latest incident. While restricted, only state, time, CSRF token and deadline are returned. |
| POST `/portal/profile`, `/portal/courses`, `/portal/grades`, `/portal/export` | One simulated portal action per request. Only successful actions return resource data. |
| POST `/review/status`, `/review/decision` | Submit `code` from the email fragment. For a decision add `decision` set to `allow` or `block`. These calls need no login cookie. |
| GET `/summary?range=24h` | Use `24h` or `7d` for counts, hourly peak risk, block breakdown and reported false positives. |
| GET `/sessions`, `/events`, `/incidents` | Owner-scoped lists with `limit` and `offset`. Incidents support an optional `outcome` filter. |
| GET `/incidents/{id}` | Evidence, mail status, session audit timeline and feedback. |
| PUT `/incidents/{id}/feedback` | Send `label` as `false_positive`, `unrecognized` or `unsure`. Editing a review never restores access. |
| DELETE `/sessions/{id}`, POST `/auth/logout` | End one owned session or the current one. |

**Email review.** Open the review link from the local test inbox. The page removes the fragment from the address bar, checks the challenge and waits for an explicit choice. Email acceptance starts the window. A delivery failure or missed 15-second dispatch budget signs out the session with a separate reason.

## Reproduce the decisions

- **Challenge.** Using the seeded account with a Chrome user agent, make 19 course calls and one direct export within one minute. Expect HTTP 423 and a single challenge. Approval before the deadline allows a manual retry. Denial or timeout invalidates the credential, and the next protected request returns 401 and expires that cookie.
- **Critical.** Start a fresh session with a Firefox user agent. Submit ten course calls with `{"demo_network":"A"}`, nine with `{"demo_network":"B"}` and the export with `{"demo_network":"C"}` within one minute. These synthetic prefixes are available in loopback demo mode only. The export returns 401 immediately.
- **Recovery.** Log in again. Review the old incident and label it. Compare `/summary` with a second profile of the same account. Manual sign-outs and expiry are excluded from security block counts.

The worker performs cleanup hourly. Events expire after seven days and incident history after 30 days. The tests verify behavior against synthetic accounts. They do not establish real-world detection accuracy or delivery reliability of an external mail provider.
