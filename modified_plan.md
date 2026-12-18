# SessionSentry AI | Chrome extension and session protection plan

**Status — local academic prototype.** See the [extension and browser tests](extension/README.md) and [backend setup](backend/README.md). Local tests use synthetic accounts and an isolated SMTP inbox. [Google sender setup](docs/google-email-setup.md) is documented for a later integration.

**Demo goal** — Sign in to a sample student portal, trigger an unusual session, and watch the Chrome extension explain what changed. Confirm the activity by email within two minutes to keep working, deny it to sign out immediately, or let the timer expire. Prove the old session fails, sign back in, and mark a mistaken block from the extension.

**Research question** — Can adding Isolation Forest to explainable rules detect more unusual sessions without increasing unnecessary sign-outs? Measure both detection and the cost of interrupting legitimate users.

| If the portal observes… | What happens to that session |
|---|---|
| One unfamiliar browser | Record the change and keep access open. |
| A burst of activity and an unexpected export | Pause access. Email the owner and allow two minutes to respond. |
| **This was me** before time runs out | Continue the session. The user can retry the held action. |
| **Block this session** or no decision by the deadline | Revoke access and require a new login. |
| Several independent warning signs crossing the critical threshold | Revoke immediately and email the owner an explanation. |

Jump to the [architecture](#2-architecture), [scoring rules](#explainable-scoring), [extension screens](#5-extension-experience), [build milestones](#7-build-order-and-team) or [demo script](#five-minute-demonstration).

## 1. What we protect

Build one small portal with a profile, course list, mock grades and a sample transcript export. Use synthetic records and two Chrome profiles signed in to the same test account. Each profile gets its own session. This gives the audience a clear way to see that one session lost access while the other stayed signed in.

- **Chrome extension** — the main user interface for login, live status, notifications, statistics, session controls and feedback.
- **Flask application** — serves the portal, handles authentication, observes authenticated actions, scores behavior and enforces access. The portal and extension share the same account and browser session.
- **Email** — an independent way for the owner to decide from another device. Use a verified address or a preconfigured test inbox. Someone controlling the flagged session cannot approve it from the popup.

“Blocked” means that a specific portal session has been revoked. The user signs in to the portal again in that Chrome profile. Their Chrome account, other sites, other portal sessions and preference cookies stay intact. A new website would need its own integration for server-side revocation. No browser-wide cookie deletion or monitoring of unrelated browsing.

## 2. Architecture

```mermaid
flowchart LR
    subgraph Chrome["Chrome profile"]
        UI["React popup and full dashboard"] <--> SW["Manifest V3 service worker"]
        SW --> N["Badge and notification"]
        Site["Student portal tab"]
    end
    Site <-->|"HTTPS and session cookie"| API["Flask API and session guard"]
    SW <-->|"Status, history and actions"| API
    API --> Events["Allowed portal events"]
    Events --> Score["Rolling features, rules and Isolation Forest"]
    Score --> Policy["Decision policy"]
    Policy --> DB[("PostgreSQL")]
    API <--> DB
    Worker["Python worker"] <--> DB
    Worker --> Mail["SMTP or local test inbox"]
    Mail --> Owner["Owner review page"]
    Owner -->|"Explicit decision"| API
    Train["Offline training and evaluation"] -->|"Versioned model"| Score
```

| Component | Implementation choice | Why it earns its place |
|---|---|---|
| Extension | Manifest V3, React, Vite, TypeScript | One build with a compact popup and a full extension page. Share API types, charts and session state. |
| Portal and review page | Small Flask templates and JavaScript | Demonstrate real protected actions and a mobile-friendly email decision without a second dashboard. |
| API and scoring | Flask blueprints, SQLAlchemy, Flask-Migrate, scikit-learn | Score inside the API so the triggering sensitive action can be stopped before it runs. |
| Persistence | PostgreSQL | Store session state, deadlines, evidence, decisions and pending mail across restarts. |
| Background work | One separate Python process using the same backend package and database | Deliver email, settle overdue challenges and recover unfinished jobs without Redis or a separate ML service. |
| Demo environment | Docker Compose for API, worker, PostgreSQL and Mailpit. Load the built extension unpacked in Chrome. | Repeatable offline demonstration with a visible inbox. Use real SMTP and a reachable HTTPS review page for a phone demo. |

### Chrome integration

1. The popup opens the portal's sign-in page in a tab. Flask verifies the password, creates an opaque session and sets a host-only `HttpOnly` cookie. On return, the popup calls the session endpoint. Show the account and current profile's session only after the server confirms it.
2. Give the extension host access to the configured portal host only. Use `notifications` and `alarms` for alerts and background refresh. Bundle all scripts locally. Skip `cookies`, `history`, `webRequest`, broad tab access and content scripts. Flask already sees the relevant activity, including requests from another profile without the extension.
3. The service worker makes credentialed requests to fixed API routes. Validate message senders and payloads. Never accept an arbitrary fetch URL. Test cookie sharing in the target Chrome profile early. If privacy settings prevent it, show a connection warning and a link to the portal. Never ask users to disable privacy protections or copy a token. See [Chrome network requests](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests) and [extension cookie behavior](https://developer.chrome.com/docs/extensions/develop/concepts/storage-and-cookies).
4. Refresh on popup open, dashboard focus and user actions. While visible, poll every five seconds and every two seconds during a challenge. Use a periodic background alarm for best-effort badge updates and deduplicate notifications by incident ID. The portal handles a block immediately on its next response. Avoid counting polls as behavior.
5. Derive the displayed countdown from the server's time and deadline. On reconnect, reload authoritative state. Chrome may [stop an idle worker](https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle) or [delay alarms during sleep](https://developer.chrome.com/docs/extensions/reference/api/alarms). Neither is responsible for enforcing the two minutes.

## 3. From portal activity to a decision

### Request pipeline

1. **Authenticate.** Validate the cookie against the server record, enforce expiry, revocation, pending restrictions and ownership, then validate the requested action.
2. **Observe.** Map the request to an allowed category such as `courses`, `grades` or `export`. Capture timestamp, coarse browser family, network prefix and action type. Exclude static files, status polling, sign-in, review and demo controls.
3. **Compare.** Include the attempted action in a rolling 60-second window and compare it with prior trusted sessions. Use earlier completed responses for error ratios. Keep the current session out of its own baseline.
4. **Score before side effects.** Under a per-session transaction lock, recheck state, compute features and persist any incident and decision. Deny or hold the triggering request before exporting data or changing records. Recheck authorization at commit for concurrent sensitive writes.
5. **Respond.** Return success, a restricted response or a sign-in requirement. Store the outcome once. On approval the user can retry the original action manually. Never replay a held action automatically.

### Explainable scoring

These are starting values for a reproducible demo. Freeze them before the final test run and report any adjustments made on validation data. Award each rule once per window.

| Evidence shown to the user | Initial rule | Points |
|---|---|---:|
| New browser family | Absent from trusted history | 15 |
| Rapid network change | At least two prefix changes in 60 seconds | 20 |
| Request burst | At least 20 portal actions in 60 seconds and above the user's usual 95th percentile | 30 |
| Unusual resource access | First transcript export after at least five trusted sessions without one | 25 |
| Unusual navigation | Direct export request without a preceding grades view in this session | 10 |

Use at least five trusted sessions for personalized rules. With insufficient history, mark those signals unknown, use a conservative fixed burst threshold of 30 and show **Learning your usual activity**. Seed the demo account with clearly labeled synthetic history. A browser family is only a rough signal. Avoid precise location, fingerprinting, typed content and mouse tracking.

Train Isolation Forest offline on normal synthetic windows. Use the same feature code at training and inference for action count, distinct categories, prior error ratio, elapsed time, network changes, browser novelty, export novelty and navigation sequence. Rank abnormality against a held-out normal validation set, with lower [model scores](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html) ranked as more unusual. Add 10 points at or above the 99th percentile, 5 at or above the 95th and zero otherwise. Missing or incompatible model means rules only, with a visible diagnostic.

**Displayed risk = min(100, rule points + model points).** It is a ranking, never a percentage chance of compromise. Evaluate the policy from the top down.

| Condition | Response | What the user sees |
|---|---|---|
| At least 90 **rule points** including both burst and unusual resource access | Revoke immediately. Queue an informational email. | Critical block, evidence and sign-in link |
| Combined score at least 60 with at least two triggered rules | Restrict the session and send one email challenge | Pending verification and countdown |
| Combined score 30–59, or higher without enough evidence | Allow, record one warning and show the explanation | Warning with review option |
| Below 30 | Allow and update statistics | Protected |

**Worked example.** A familiar browser makes 22 requests in a minute, then attempts its first export directly. Burst (30), unfamiliar resource (25) and unusual navigation (10) give 65. The export pauses for email review even if the model is offline. Adding a new browser (15) and rapid network changes (20) raises the rule total to 100 and blocks immediately. A new browser alone scores 15.

Group repeated warnings in the same window. Permit only one open challenge per session. After approval, record the reviewed event range and allow one manual retry of the same action on the same resource in that session within five minutes. Recheck ownership and critical rules. New risk signals override the retry. Never promote unreviewed incidents into trusted training data.

## 4. The two-minute email and revocation contract

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Sending: High risk
    Active --> Revoked: Critical or manual block
    Sending --> Pending: Mail accepted
    Sending --> Revoked: Delivery handoff failed
    Pending --> Active: Owner confirms before deadline
    Pending --> Revoked: Owner denies or deadline reached
    Pending --> Revoked: Manual block or logout
    Revoked --> [*]
```

1. **Restrict immediately.** In one transaction record the incident, hold the session and enqueue mail. While sending or pending, allow only minimal status, logout and the independent review flow. Hide private dashboard data. Normal session expiry and manual revocation always take priority.
2. **Start the clock.** Send to the account's previously verified email, never an address submitted by the flagged browser. On SMTP acceptance, store `sent_at` and `deadline_at = sent_at + 120 seconds` using database time. SMTP acceptance cannot guarantee inbox delivery. If handoff fails, retry within a total 15-second dispatch budget, then revoke with reason `email_unavailable`. Distinguish this from user silence. Enforce the dispatch limit even if the worker stops.
3. **Ask for an explicit decision.** Include portal name, time, broad browser information, reasons and a **Review activity** link. The review page shows the remaining time and two buttons, **This was me** and **Block this session**. Opening the email, link previews, read receipts, reply text and closing a notification never count as consent.
4. **Validate the decision.** Use a random, single-use challenge secret bound to one incident and session. Store its keyed digest only. Generate it at dispatch, keep it out of job payloads and logs, and invalidate superseded links on retry. Use a fixed HTTPS origin, a URL fragment removed immediately by the review page, no third-party assets and `Referrer-Policy: no-referrer`. Only an explicit POST with the secret can decide. No cookie from the flagged browser is sufficient. Apply rate limits and origin checks. See [OWASP token guidance](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html) and [CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).
5. **Resolve once.** Lock session and challenge in a consistent order, then compare current database time with the deadline. Before the deadline, approval releases the hold and denial revokes immediately. At or after the deadline, timeout wins. A worker checks due rows every second. Every protected request and decision also checks overdue state so a stopped worker cannot extend access. Expired, superseded and already resolved challenges cannot reactivate a session.
6. **Require a fresh login.** Mark the session revoked, invalidate its token hash, record the reason and reject further protected requests with `401`. Keep the non-secret session ID for history. The next response to the affected browser expires only the matching portal cookie using the original name, path and domain scope with `Max-Age=0`. Never send a cookie deletion to the separate email reviewer or another profile. A closed browser can retain a useless cookie until it reconnects. The backend already denies it. See [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) and [MDN cookie removal](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Cookies).

For example, mail accepted at **14:00:05 UTC** expires at **14:02:05 UTC**. An approval processed at 14:02:04 can succeed. One processed at 14:02:05 cannot. A new login creates a new secret and session ID. Feedback never restores the old one.

## 5. Extension experience

| Screen | Content and actions |
|---|---|
| Welcome and login | Explain the protected site and collected data. Offer **Sign in**, **Create test account** and connection troubleshooting. Return to the current session after login. |
| Popup | Show portal, account, protection state, score out of 100, top two reasons and last sync. Offer **Open dashboard** and **Sign out**. During a hold show only the deadline, email instructions and **End session**. After a block show **Sign in again**. |
| Overview | Choose 24 hours or 7 days. Show active sessions now, portal actions, challenges, distinct sessions blocked and reported false positives. Plot risk over time with incident markers and a text summary. |
| Sessions | Highlight **This browser**. List browser family, start, last activity, risk and state. Filter active, pending, blocked and expired. Confirm before revoking another session. |
| Incident details | Display observed vs usual activity, rule points, model contribution, timeline, email result, block reason and whether the action ran. Link each block to its original evidence. |
| Feedback | After fresh login, select **This was me — false positive**, **Unrecognized activity** or **Unsure**. Allow one editable review per incident per owner. Show the saved label and time. Never unblock or retrain automatically. |
| Privacy and settings | Show masked verified email, notification status, retention, coverage, demo mode and sign-out. Local notification preferences cannot disable server enforcement. |

**Metric definitions.** Count security blocks separately from ordinary logout, manual sign-out and expiry. Split blocks by critical risk, denial, timeout and mail failure. Show reported false positives as a count and share of reviewed security blocks, alongside the number still unreviewed. Display “No reviews yet” for an empty denominator. A timeout alone does not establish an attack.

**UI acceptance.** Use keyboard-accessible controls, visible focus, text alongside colors, and plain-language evidence such as “22 actions in one minute, usually 3–6.” Test the narrow popup, full dashboard and phone review link. Include loading, empty, offline, permission denied, expired link and already decided states. Clear private views on logout or restriction. Never show stale data as live protection.

## 6. Data and API contracts

Reuse the README's five core entities with migrations. Keep lifecycle state separate from user feedback.

| Record | Essential changes |
|---|---|
| `users` | Add verified email timestamp. Use Argon2id password hashes. Seed verified identities only in the demo environment. |
| `sessions` | Keep keyed token digest, browser family, coarse network, activity and expiry. Add sending/pending states, current score, revocation reason and time. Permit clearing the digest on revocation. |
| `session_events` | Store approved action category, timestamp and response outcome. Index session and time. Record held attempts separately from completed actions. |
| `anomalies` | One incident with evidence snapshot, rule and model scores, versions, chosen action and final outcome. |
| `alert_feedback` | Owner, incident, label and timestamps. Enforce unique owner/incident pairs. |
| `challenges` | Incident, session, digest, state, dispatch limit, sent time, deadline and decision time. Unique open challenge per session and index on due time. |
| `mail_jobs` and `audit_events` | Durable delivery jobs with retry count, lease and idempotency key. Store timestamped security transitions without secrets or email bodies. |

All routes below use `/api`. Scope every authenticated query to the account resolved from the cookie. Public IDs are never session secrets.

| Routes | Purpose |
|---|---|
| `POST /auth/register`, `POST /auth/verify-email`, `POST /auth/login`, `POST /auth/logout` | Create account, verify email with a separate one-time code before first login, issue a fresh session, end current session |
| `GET /session/status` | State, server time, deadline and permitted popup fields. Return minimal data while restricted. |
| `GET /summary?range=7d`, `GET /sessions`, `GET /events` | Aggregate statistics, owned session inventory and paginated history |
| `DELETE /sessions/{id}` | Revoke an owned session and cancel pending decisions |
| `GET /incidents`, `GET /incidents/{id}`, `PUT /incidents/{id}/feedback` | Filter incidents, explain a decision and save an owner review |
| `POST /review/status`, `POST /review/decision` | Inspect a challenge or submit allow/block using the email secret in the body. Status cannot approve. |

Use HTTPS, secure cookie flags, CSRF protection for cookie-authenticated writes, explicit trusted origins, login rate limits and generic authentication errors. Prevent caching sensitive responses. Never log credentials, raw cookies, review links, request bodies, full URLs or exact IPs. Start with seven days of raw events and 30 days of incident summaries and feedback. Purge expired secrets promptly and reset synthetic data between presentations.

## 7. Build order and team

```text
extension/   manifest, worker, popup, dashboard, shared UI and API client
backend/     Flask portal, review page, API, policy, worker, migrations and tests
ml/          synthetic generator, shared features, training, evaluation and model metadata
demo/        seed data, scenario runner, reset command and presentation checklist
docs/        threat model, API contract, diagrams and evaluation report
compose.yaml
.env.example
```

| Milestone | Build | Exit test |
|---|---|---|
| 1. Prove session control | Portal login, database, session guard, extension login/status and manual revocation | Sign in on profiles A and B. Revoke B from A. B gets a 401, A still works and B can sign in again. |
| 2. Prove the two-minute flow | Restricted state, email worker, Mailpit, review page and timeout | Exercise approval, denial and a real 120-second timeout with Chrome closed. Verify audit times. |
| 3. Detect behavior | Instrument portal actions, build windows, add rules and explainable incidents | Trigger warning, hold and immediate block through normal demo actions. Verify a held export never ran. |
| 4. Complete extension | Dashboard, trends, notifications, history, filters and feedback | Recover after a block, report a false positive and reconcile the counters with database records. |
| 5. Evaluate AI | Generate independent datasets, train model, compare baselines and test fallback | Reproduce the results from a clean seed. Show where ML changes decisions and where it fails. |
| 6. Rehearse | Compose startup, reset script, security tests, report and backup recording | A teammate can reproduce the demo from the written checklist without editing the database. |

**Team of four.** Member 1 owns the portal, authentication and session guard. Member 2 owns the extension and accessibility. Member 3 owns features, rules, model and evaluation. Member 4 owns migrations, challenge delivery, timeout handling and Compose. Share integration tests. A fifth member can own QA, the threat model and rehearsal.

**Scope cut.** Keep the original secure sessions, event history, hybrid detector, audit trail and feedback. Drop the separate React website dashboard, maps, global browsing collection, admin console, streaming infrastructure and automatic retraining. If time runs short, cut chart variations and real SMTP setup before cutting enforcement tests or the baseline comparison.

## 8. Evidence for evaluation and presentation

### Tests that demonstrate the security claim

- **Boundary and race tests** — use an injected clock for 119, 120 and 121 seconds. Race approval against timeout and manual revocation. Verify one terminal outcome, no duplicate blocks and no late revival.
- **Failure tests** — stop the worker before dispatch and after SMTP acceptance, restart it, simulate a delayed inbox, close Chrome and disable notifications. Confirm restrictions persist and overdue requests fail.
- **Isolation tests** — use two profiles and two separate accounts. Check ownership, unchanged preference cookies, a rejected old session, a distinct new session and no cross-account history or feedback access.
- **Review tests** — preview a link, submit twice, use an expired link and try approval using only the held session. None may grant unauthorized access.
- **Detection tests** — cover normal browsing, a legitimate study rush, a new browser alone, a changed network, an unusual export, missing model and incomplete history. Confirm dashboard polling never inflates the score.

### Research results to produce

Generate labeled normal and anomalous scenarios independently of the scoring rules. Include legitimate lookalikes. Split by account before generating windows to avoid leakage. Train on normal training sessions, tune on validation data and freeze the final policy before testing. Save the seed, dataset counts, class balance, thresholds and model version.

Compare rules alone, Isolation Forest alone in offline evaluation, and the hybrid on the same held-out sessions. For each, classify a session as flagged if any window crosses its validation-selected challenge threshold. Report precision, recall, F1, false-positive rate, confusion matrix and median time to detection. Separately report legitimate sessions challenged, legitimate sessions revoked, mail failures and time from deadline to recorded revocation. Use known synthetic labels for the false-positive rate. Keep user feedback separate.

### Five-minute demonstration

**Rehearsal setup.** Freeze the demo account's baseline for the entire run. Seed at least five familiar sessions with no exports and a 95th percentile below 20 actions per minute. Defer baseline updates until after the presentation. Keep each scenario in a fresh session so reviewed actions and windows cannot carry over. Show the actual model bonus separately.

| Scenario | Scripted actions in one minute | Expected rule points |
|---|---|---:|
| Email challenge | Familiar browser and stable network. Make 19 course views, then request a transcript directly as action 20. | 30 + 25 + 10 = 65 |
| Immediate block | New browser family. Make 19 course views, changing network prefix once. Switch prefix a second time on the direct export at action 20. | 15 + 20 + 30 + 25 + 10 = 100 |

The critical scenario deliberately crosses the burst and network thresholds on the export itself. Crossing them earlier could trigger the email hold before the critical action.

| Time | Demonstration | Evidence on screen |
|---|---|---|
| 0:00–0:40 | Open profiles A and B and the extension. Show normal portal usage. | Two sessions, normal history and an explanation of coverage |
| 0:40–1:20 | Trigger the 65-point scenario in B. Approve in the test inbox. | Export held, email delivered, explicit approval and successful manual retry |
| 1:20–3:20 | Start a fresh session in B, trigger another challenge and leave it unanswered. Close B after mail acceptance. | While the real clock runs, show the incident in A, the detection comparison and why one signal is insufficient |
| 3:20–4:10 | Reopen B after the displayed deadline. Show the denied request, sign back in and report a mistaken block. | Revocation timestamp, fresh session, updated feedback count and A still active |
| 4:10–5:00 | Run the critical scenario in the new session. | Immediate block without a countdown, evidence breakdown and audit trail |

For the closed-browser demonstration, configure the test profile to restore the portal tab and retain its unexpired cookie, or show the server-side rejection with an integration test alongside the audit record. Browser closure alone is not evidence of revocation. The scenario runner may supply synthetic network and browser categories only in an isolated demo build. It must use the real scoring and enforcement path, never write a desired score or block directly.

**Definition of done** — A reviewer can reproduce all three email outcomes and the immediate block, verify that only the intended session lost access, inspect the reasons, submit feedback after reauthentication and rerun the model comparison. Report measured results and limitations honestly, including delayed mail, compromised inboxes and the gap between synthetic behavior and real account takeover.
