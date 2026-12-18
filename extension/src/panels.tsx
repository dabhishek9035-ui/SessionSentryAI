import { useEffect, useState, useRef } from "react";
import { Bell, Monitor, Clock3, LogOut } from "lucide-react";
import { nameOf, blocked, stamp } from "./shared";
import type { Incident, Session, Status, Summary } from "./types";
export function Trend({
  summary,
  items,
  range,
  now,
}: {
  summary: Summary;
  items: Incident[];
  range: string;
  now: string;
}) {
  const count = range === "24h" ? 25 : 29,
    step = range === "24h" ? 3600000 : 6 * 3600000;
  const end = Math.floor(Date.parse(now) / 3600000) * 3600000 + 3600000;
  const start = end - count * step,
    cutoff = Date.parse(now) - (count - 1) * step;
  const bins = Array.from({ length: count }, (_, n) => {
    const a = start + n * step,
      b = a + step;
    const rows = summary.trend.filter(
      (r) => Date.parse(r.hour) >= a && Date.parse(r.hour) < b,
    );
    const hits = items.filter(
      (i) =>
        Date.parse(i.at) >= a &&
        Date.parse(i.at) < b &&
        Date.parse(i.at) >= cutoff,
    );
    return {
      a: Math.max(a, cutoff),
      risk: Math.max(0, ...rows.map((r) => r.peak)),
      total: rows.reduce((x, r) => x + r.actions, 0),
      hits,
    };
  });
  const [index, set] = useState<number>();
  const peak = Math.max(0, ...bins.map((b) => b.risk)),
    selected = index !== undefined ? bins[index] : undefined;
  return (
    <section className="paper trend">
      <div className="row">
        <h2>Risk over time</h2>
        <small>Peak {peak} / 100</small>
      </div>
      <div className="plot">
        {[100, 75, 50, 25, 0].map((y) => (
          <div className="line" key={y} style={{ bottom: y + "%" }}>
            <small>{y}</small>
          </div>
        ))}
        {bins.map(({ risk, hits, total, a }, i) => (
          <button
            key={i}
            aria-label={stamp(a) + ", " + total + " actions, peak " + risk}
            onFocus={() => set(i)}
            onBlur={() => set(undefined)}
            onMouseEnter={() => set(i)}
            onMouseLeave={() => set(undefined)}
            onClick={() => {
              if (hits.length) location.hash = "Incidents/" + hits[0].id;
              else set(i);
            }}
          >
            <span style={{ height: risk + "%", minHeight: total ? 3 : 0 }}>
              {hits.length > 0 && <i />}
            </span>
          </button>
        ))}
      </div>
      <div className="row axis">
        <small>{range === "24h" ? "24h ago" : "7d ago"}</small>
        <small>{range === "24h" ? "12h ago" : "3.5d ago"}</small>
        <small>Now</small>
      </div>
      <small>
        {selected
          ? stamp(selected.a) +
            " · " +
            selected.total +
            " actions · Peak " +
            selected.risk +
            " · " +
            selected.hits.length +
            " incidents"
          : summary.portal_actions
            ? "Peak risk per " +
              (range === "24h" ? "hour" : "6 hours") +
              " · Orange dots open incidents"
            : "No activity recorded in this period"}
      </small>
    </section>
  );
}
export function SessionList({
  data,
  incidents,
  revoke,
  busy,
}: {
  data: Session[];
  incidents: Incident[];
  revoke: (id: string) => Promise<boolean>;
  busy: boolean;
}) {
  const [filter, choose] = useState("All"),
    [target, set] = useState<Session>();
  const modal = useRef<HTMLDialogElement>(null);
  const shown = data.filter(
    (s) =>
      filter === "All" ||
      (filter === "Blocked"
        ? blocked(s.reason)
        : filter === "Pending"
          ? ["pending", "sending"].includes(s.state)
          : filter === "Ended"
            ? s.state === "revoked" && !blocked(s.reason)
            : s.state === filter.toLowerCase()),
  );
  return (
    <section className="paper">
      <div className="row">
        <h2>Portal sessions</h2>
        <select
          aria-label="Filter sessions"
          value={filter}
          onChange={(e) => choose(e.target.value)}
        >
          {["All", "Active", "Pending", "Blocked", "Expired", "Ended"].map(
            (k) => (
              <option key={k}>{k}</option>
            ),
          )}
        </select>
      </div>
      {!shown.length && <p>No matching sessions.</p>}
      {shown.map((s) => {
        const incident = incidents.find(
          (i) => i.session_id === s.id && blocked(i.outcome),
        );
        return (
          <article className="item session" key={s.id}>
            <Monitor />
            <div className="grow">
              <b>
                {s.browser} {s.current_session ? "· This browser" : ""}
              </b>
              <small>
                Started {stamp(s.started_at)} · Last action {stamp(s.last_seen)}
              </small>
              <small>
                {s.id.slice(0, 8)} · Risk {s.risk}/100
              </small>
            </div>
            <span
              className={
                "pill " +
                (blocked(s.reason)
                  ? "red"
                  : s.state === "active"
                    ? "green"
                    : "")
              }
            >
              {nameOf(s.reason || s.state)}
            </span>
            {incident ? (
              <a href={"#Incidents/" + incident.id}>Review</a>
            ) : (
              !s.reason && (
                <button
                  onClick={() => {
                    set(s);
                    modal.current?.showModal();
                  }}
                >
                  End session
                </button>
              )
            )}
          </article>
        );
      })}
      <dialog ref={modal}>
        <h2>End this session?</h2>
        <p>
          {target?.current_session ? "This browser" : target?.browser} will need
          to sign in again. Other sessions stay active.
        </p>
        <div className="row">
          <button autoFocus onClick={() => modal.current?.close()}>
            Cancel
          </button>
          <button
            className="danger"
            disabled={busy}
            onClick={async () => {
              if (target && (await revoke(target.id))) modal.current?.close();
            }}
          >
            Confirm sign out
          </button>
        </div>
      </dialog>
    </section>
  );
}
export function Details({
  item: i,
  save,
  busy,
}: {
  item: Incident;
  save: (label: string) => Promise<boolean>;
  busy: boolean;
}) {
  const e = i.evidence,
    [label, set] = useState(i.label || ""),
    [saved, done] = useState(false);
  return (
    <div className="grid reverse">
      <section className="paper">
        <div className="row">
          <h2>{nameOf(i.outcome)}</h2>
          <b>{i.score} / 100</b>
        </div>
        <p>
          {stamp(i.at)} · Session {i.session_id.slice(0, 8)}
        </p>
        <h3>
          {nameOf(e.resource)}{" "}
          {i.action === "warn" ? "completed" : "held before execution"}
        </h3>
        <p>
          {e.features.actions} actions in 60 seconds.{" "}
          {e.baseline.samples >= 5
            ? "Usual peak (95th percentile) " + e.baseline.p95 + "."
            : "Still learning your baseline."}{" "}
          {e.features.changes} network changes.
        </p>
        {Object.entries(e.rules).map(([rule, n]) => (
          <div className="item row" key={rule}>
            <b>{nameOf(rule)}</b>
            <span>+{n}</span>
          </div>
        ))}
        <div className="item row">
          {e.model_version
            ? "Isolation Forest · " + e.model_version
            : "Rules only"}
          <b>+{e.model_points}</b>
        </div>
        <small>Risk is capped at 100. It is not a probability.</small>
        <hr />
        <h3>Was this you?</h3>
        {!i.resolved_at ? (
          <p>Feedback opens after a decision.</p>
        ) : (
          <>
            {["false_positive", "unrecognized", "unsure"].map((k) => (
              <label className="option" key={k}>
                <input
                  type="radio"
                  name="feedback"
                  checked={label === k}
                  onChange={() => {
                    set(k);
                    done(false);
                  }}
                />
                {k === "false_positive"
                  ? "This was me — false positive"
                  : nameOf(k)}
              </label>
            ))}
            <button
              className="primary"
              disabled={!label || busy}
              onClick={async () => done(await save(label))}
            >
              Save feedback
            </button>
            <p role="status">
              {saved ? "Feedback saved. " : ""}
              {i.label && nameOf(i.label) + " · " + stamp(i.updated_at)}
            </p>
            <small>Feedback never restores access.</small>
          </>
        )}
      </section>
      <section className="paper timeline">
        <h2>Session timeline</h2>
        <p>Email · {i.mail_status ? nameOf(i.mail_status) : "Not required"}</p>
        {i.timeline.map((t, index) => (
          <div key={index} className="item">
            <Clock3 />
            <div>
              <b>{nameOf(t.event)}</b>
              <small>{stamp(t.at)}</small>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
export function Preferences({ s, logout }: { s: Status; logout: () => void }) {
  const [muted, set] = useState<boolean>(),
    [permission, perm] = useState("");
  useEffect(() => {
    chrome.storage.local.get("muted").then((r) => set(!!r.muted));
    chrome.notifications.getPermissionLevel().then(perm);
  }, []);
  return (
    <section className="paper prefs">
      <h2>Privacy and alerts</h2>
      <div className="item">
        <Bell />
        <div className="grow">
          <b>Chrome notifications</b>
          <small>
            {permission === "denied"
              ? "Disabled by Chrome. Check browser permissions."
              : "Email verification and session controls stay active."}
          </small>
        </div>
        <input
          type="checkbox"
          aria-label="Chrome notifications"
          disabled={muted === undefined || permission !== "granted"}
          checked={muted === false && permission === "granted"}
          onChange={(e) => {
            const next = !e.currentTarget.checked;
            set(next);
            void chrome.storage.local
              .set({ muted: next })
              .catch(() => set(!next));
          }}
        />
      </div>
      <h3>Verified email</h3>
      <p>
        {s.email[0]}•••@{s.email.split("@")[1]}
      </p>
      <h3>Coverage</h3>
      <p>
        Student portal only · {s.demo ? "Local demo" : "Connected"} ·{" "}
        {s.model === "loaded" ? "Rules and Isolation Forest" : "Rules only"}
      </p>
      <h3>Data retention</h3>
      <p>
        Portal actions, browser family and coarse network changes inform your
        risk score. Action records expire after 7 days. Incident history and
        feedback expire after 30 days.
      </p>
      <button className="danger" onClick={logout}>
        <LogOut />
        Sign out
      </button>
    </section>
  );
}
