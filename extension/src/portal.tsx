import { useState, useEffect, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  CheckCircle2,
  LogOut,
  BookOpen,
  User,
  FileDown,
  GraduationCap,
} from "lucide-react";
import { Brand, Clock, Gate, call, useSession } from "./shared";
import type { Status } from "./types";
const review = location.pathname === "/review";
const code = review
  ? new URLSearchParams(location.hash.slice(1)).get("code") || ""
  : "";
if (review) history.replaceState(null, "", "/review");
function Review() {
  const [result, set] = useState("Checking review link…"),
    [s, setStatus] = useState<Status>(),
    [busy, setBusy] = useState(false);
  async function decide(decision?: string) {
    setBusy(true);
    const r = await call(
      "review/" + (decision ? "decision" : "status"),
      "POST",
      decision ? { code, decision } : { code },
    );
    if (r.status === 200 && !decision) {
      setStatus(r.data);
      set("");
    } else {
      setStatus(undefined);
      set(
        r.status === 200
          ? r.data.result === "approved"
            ? "Activity confirmed. Return to the portal and retry your action."
            : "Session blocked. A new sign-in is required."
          : r.status === 410 || !code
            ? "This link has expired or was already used."
            : "Unable to verify. Reopen the link from your email.",
      );
    }
    setBusy(false);
  }
  useEffect(() => {
    void decide();
  }, []);
  useEffect(() => {
    if (!s?.deadline) return;
    const id = setTimeout(
      () => void decide(),
      Math.max(500, Date.parse(s.deadline) - Date.parse(s.server_time) + 250),
    );
    return () => clearTimeout(id);
  }, [s]);
  return (
    <section className="paper center">
      <h1>Review activity</h1>
      {s ? (
        <>
          <p>
            Unusual activity in {s.browser} on the student portal. Do you
            recognize it?
          </p>
          <Clock s={s} />
          <button
            disabled={busy}
            className="primary"
            onClick={() => decide("allow")}
          >
            This was me
          </button>
          <button
            disabled={busy}
            className="danger"
            onClick={() => decide("block")}
          >
            Block this session
          </button>
        </>
      ) : (
        <p role="status">{result}</p>
      )}
    </section>
  );
}
function Login({ refresh }: { refresh: () => Promise<void> }) {
  const [mode, change] = useState(
      location.hash === "#register" ? "register" : "login",
    ),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const title =
    mode === "login"
      ? "Sign in"
      : mode === "register"
        ? "Create test account"
        : "Verify email";
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const data = Object.fromEntries(new FormData(e.currentTarget)) as Record<
      string,
      string
    >;
    const r = await call("auth/" + mode, "POST", data);
    if (r.status === 202) change("verify-email");
    else if (r.status === 200 && mode === "login") {
      history.replaceState(null, "", "/");
      await refresh();
    } else if (r.status === 200) {
      change("login");
      setError("Email verified. Sign in to continue.");
    } else
      setError(
        r.status === 429
          ? "Too many attempts. Wait one minute."
          : r.status === 0
            ? "Connection failed. Try again."
            : mode === "verify-email"
              ? "Invalid or expired code. Register again to request another."
              : "Check your email, password and verification status.",
      );
    setBusy(false);
  }
  return (
    <form className="paper form" onSubmit={submit}>
      <div className="eyebrow">Student portal</div>
      <h1>{title}</h1>
      {mode === "verify-email" ? (
        <label>
          Code from your email
          <input name="code" required autoComplete="one-time-code" />
        </label>
      ) : (
        <>
          <label>
            Email
            <input
              type="email"
              autoComplete="email"
              required
              name="email"
              maxLength={254}
            />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              minLength={12}
              maxLength={256}
              required
              autoComplete={
                mode === "login" ? "current-password" : "new-password"
              }
            />
          </label>
          {mode === "register" && (
            <small>Use 12–256 characters and a test email address.</small>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <button disabled={busy} className="primary">
        {busy ? "Please wait…" : title}
      </button>
      <button
        type="button"
        onClick={() => {
          change(mode === "login" ? "register" : "login");
          setError("");
        }}
      >
        {mode === "login" ? "Create test account" : "Back to sign in"}
      </button>
      <small>
        SessionSentry monitors portal actions, browser family and coarse network
        changes for this account only.
      </small>
    </form>
  );
}
function Portal() {
  const session = useSession(),
    s = session.status;
  const [result, set] = useState(""),
    [busy, working] = useState(false);
  useEffect(() => set(""), [s?.session_id, s?.state]);
  if (s === null) return <Login refresh={session.refresh} />;
  if (!s || s.state !== "active")
    return (
      <section className="paper">
        <Gate session={session} />
      </section>
    );
  async function run(action: string) {
    working(true);
    set("");
    const burst = action === "challenge";
    for (let i = 0; i < (burst ? 20 : 1); i++) {
      const r = await call(
        "portal/" + (burst ? (i === 19 ? "export" : "courses") : action),
        "POST",
        {},
        s!.csrf,
      );
      if (r.status !== 200) {
        if (![401, 423].includes(r.status)) set("Action failed. Please retry.");
        break;
      }
      const a = r.data.result;
      set(
        Array.isArray(a)
          ? a.join(" · ")
          : a.transcript ||
              a.name ||
              Object.entries(a)
                .map(([k, v]) => k + " " + v)
                .join(" · "),
      );
    }
    await session.refresh();
    working(false);
  }
  return (
    <section className="paper form">
      <div className="row">
        <div className="eyebrow">Student portal</div>
        <button onClick={session.logout}>
          <LogOut />
          Sign out
        </button>
      </div>
      <h1>Student records</h1>
      <p>{s.email}</p>
      <small>
        Signed in. Open SessionSentry in Chrome to review your sessions.
      </small>
      {s.latest?.outcome === "approved" && (
        <p role="status">
          <CheckCircle2 /> Activity confirmed. Retry the held action manually.
        </p>
      )}
      <div className="pair">
        {(
          [
            ["profile", User],
            ["courses", BookOpen],
            ["grades", GraduationCap],
            ["export", FileDown],
          ] as const
        ).map(([k, Icon]) => (
          <button key={k} disabled={busy} onClick={() => run(k)}>
            <Icon />
            {k === "export"
              ? "Export transcript"
              : k[0].toUpperCase() + k.slice(1)}
          </button>
        ))}
      </div>
      <output>{busy ? "Loading…" : result}</output>
      {s.demo && (
        <>
          <hr />
          <small>
            Local demo · Synthetic records. Use a fresh seeded Chrome session to
            trigger an email review with 19 course views and one direct export.
          </small>
          <button disabled={busy} onClick={() => run("challenge")}>
            Run challenge scenario
          </button>
        </>
      )}
    </section>
  );
}
createRoot(document.getElementById("root")!).render(
  <main className="welcome">
    <Brand />
    {review ? <Review /> : <Portal />}
  </main>,
);
