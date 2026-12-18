import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowUpRight,
  LogOut,
  RefreshCw,
  ShieldCheck,
  ShieldAlert,
  Settings,
  Activity,
  LayoutGrid,
  Monitor,
  History,
  ChevronRight,
  ExternalLink,
} from "lucide-react";
import {
  Brand,
  Gate,
  useSession,
  call,
  nameOf,
  time,
  stamp,
  blocked,
} from "./shared";
import {
  site,
  type Status,
  type Summary,
  type Session,
  type EventRow,
  type Incident,
} from "./types";
import { Details, Preferences, SessionList, Trend } from "./panels";
const popup = document.body.classList.contains("popup");
const openDashboard = (route = "") =>
  chrome.tabs.create({ url: chrome.runtime.getURL("dashboard.html#" + route) });
const pages = {
  Overview: LayoutGrid,
  Sessions: Monitor,
  Incidents: ShieldAlert,
  Activity: History,
  Settings,
};
type Page = keyof typeof pages;
function Gauge({ score }: { score: number }) {
  return (
    <svg
      className="gauge"
      viewBox="0 0 240 156"
      role="img"
      aria-label={"Risk score " + score + " out of 100"}
    >
      {Array.from({ length: 51 }, (_, i) => (
        <path
          key={i}
          d="M 120 9 v 15"
          transform={"rotate(" + (-110 + i * 4.4) + " 120 115)"}
          strokeWidth="5"
          strokeLinecap="round"
          stroke={
            i <= score / 2
              ? score < 30
                ? "#176f62"
                : score < 60
                  ? "#c37c18"
                  : "#c64737"
              : "#dce4f4"
          }
        />
      ))}
      <text
        x="120"
        y="108"
        textAnchor="middle"
        fontSize="62"
        fontWeight="800"
        fill="#182342"
      >
        {score}
      </text>
      <text
        x="120"
        y="134"
        textAnchor="middle"
        fontSize="13"
        fontWeight="700"
        fill="#56627c"
      >
        RISK / 100
      </text>
    </svg>
  );
}
function Risk({ s }: { s: Status }) {
  const warn = s.score >= 30,
    Icon = warn ? ShieldAlert : ShieldCheck;
  return (
    <div className="instrument">
      <Gauge score={s.score} />
      <div className={"pill " + (warn ? "amber" : "green")}>
        <Icon />
        {warn ? "Elevated risk" : "Low risk"}
      </div>
      <p>
        {s.latest?.outcome === "approved"
          ? "Activity confirmed by email"
          : warn && s.latest
            ? Object.keys(s.latest.rules).slice(0, 2).map(nameOf).join(" · ")
            : s.learning
              ? "Learning your usual activity"
              : "No action needed"}
      </p>
    </div>
  );
}
function Popup({ s, logout }: { s: Status; logout: () => void }) {
  return (
    <>
      <div className="row account">
        <div className="mark">
          <Monitor />
        </div>
        <div className="grow">
          <b>Student portal</b>
          <small>{s.email}</small>
        </div>
        <button className="icon" aria-label="Sign out" onClick={logout}>
          <LogOut />
        </button>
      </div>
      <Risk s={s} />
      <button className="primary" onClick={() => openDashboard()}>
        Open dashboard
        <ArrowUpRight />
      </button>
      <div className="row footer">
        <small>Synced {time(s.server_time)}</small>
        <a href={site} target="_blank" rel="noreferrer">
          Open portal
        </a>
      </div>
    </>
  );
}
type Data = {
  summary: Summary;
  sessions: Session[];
  incidents: Incident[];
  events: EventRow[];
  detail?: Incident;
};
function Dashboard({
  s,
  logout,
  refresh,
}: {
  s: Status;
  logout: () => void;
  refresh: () => Promise<void>;
}) {
  const [hash, setHash] = useState(location.hash),
    [range, setRange] = useState("24h"),
    [attempt, reload] = useState(0);
  const [error, setError] = useState(""),
    [data, setData] = useState<Data>(),
    [busy, setBusy] = useState(false);
  const [route, id] = hash.slice(1).split("/");
  const page: Page = Object.hasOwn(pages, route) ? (route as Page) : "Overview";
  const detail = page === "Incidents" && id;
  useEffect(() => {
    const handler = () => {
      setData(undefined);
      setHash(location.hash);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", handler);
    return () => window.removeEventListener("hashchange", handler);
  }, []);
  useEffect(() => {
    let current = true;
    async function read(path: string) {
      const r = await call(path);
      if (r.status !== 200) {
        if ([401, 423].includes(r.status)) void refresh();
        throw Error(
          r.status === 404
            ? "This incident is unavailable."
            : "Could not sync activity. Check your connection.",
        );
      }
      return r.data;
    }
    async function list(path: string) {
      const all = [];
      for (let offset = 0; current; offset += 100) {
        const { items } = await read(path + "?limit=100&offset=" + offset);
        all.push(...items);
        if (items.length < 100) break;
      }
      return all;
    }
    async function load() {
      try {
        const [summary, sessions, incidents, events, item] = await Promise.all([
          page === "Overview" ? read("summary?range=" + range) : undefined,
          page === "Sessions" || page === "Overview" ? list("sessions") : [],
          ["Sessions", "Overview", "Incidents"].includes(page) && !detail
            ? list("incidents")
            : [],
          page === "Activity" ? list("events") : [],
          detail ? read("incidents/" + id) : undefined,
        ]);
        if (current) {
          setError("");
          setData({ summary, sessions, incidents, events, detail: item });
        }
      } catch (e) {
        if (current) {
          setError((e as Error).message);
          setData(undefined);
        }
      }
    }
    void load();
    return () => {
      current = false;
    };
  }, [page, id, range, s.server_time, attempt]);
  const sync = async () => {
    await refresh();
    reload((i) => i + 1);
  };
  async function write(
    path: string,
    method: string,
    body?: Record<string, string>,
  ) {
    setBusy(true);
    const res = await call(path, method, body, s.csrf);
    if (res.status !== 200) {
      setError("Change was not saved. Refresh and try again.");
      setBusy(false);
      return false;
    }
    await sync();
    setBusy(false);
    return true;
  }
  return (
    <div className="shell">
      <aside>
        <Brand />
        <nav>
          {Object.entries(pages).map(([p, Icon]) => (
            <a
              key={p}
              href={"#" + p}
              aria-current={page === p ? "page" : undefined}
            >
              <Icon />
              {p}
            </a>
          ))}
        </nav>
        <div className="bottom">
          <a href={site} target="_blank" rel="noreferrer">
            Student portal <ExternalLink />
          </a>
          <hr />
          <div className="row">
            <div className="avatar">{s.email[0].toUpperCase()}</div>
            <div className="grow">
              <b>My account</b>
              <small title={s.email}>{s.email}</small>
            </div>
            <button className="icon" onClick={logout} aria-label="Sign out">
              <LogOut />
            </button>
          </div>
        </div>
      </aside>
      <main className="workspace">
        <header className="row">
          <div className="eyebrow">
            <span className="dot" />
            Student portal {s.demo ? " / Local demo" : ""}
          </div>
          <button className="sync" onClick={sync}>
            <RefreshCw />
            Synced {time(s.server_time)}
          </button>
        </header>
        <div className="row title">
          <h1>{detail ? "Incident details" : page}</h1>
          {page === "Overview" && (
            <div className="segment">
              {["24h", "7d"].map((k) => (
                <button
                  key={k}
                  aria-pressed={range === k}
                  onClick={() => {
                    if (k !== range) {
                      setData(undefined);
                      setRange(k);
                    }
                  }}
                >
                  {k === "24h" ? "24 hours" : "7 days"}
                </button>
              ))}
            </div>
          )}
          {detail && <a href="#Incidents">All incidents</a>}
        </div>
        {error && (
          <p role="alert">
            {error} <button onClick={sync}>Retry</button>
          </p>
        )}
        {!data && !error && <p role="status">Loading activity…</p>}
        {data && page === "Overview" && (
          <Overview s={s} data={data} range={range} />
        )}
        {data && page === "Sessions" && (
          <SessionList
            data={data.sessions}
            incidents={data.incidents}
            revoke={(id) => write("sessions/" + id, "DELETE")}
            busy={busy}
          />
        )}
        {data &&
          page === "Incidents" &&
          (data.detail ? (
            <Details
              key={id}
              item={data.detail}
              busy={busy}
              save={(label) =>
                write("incidents/" + id + "/feedback", "PUT", { label })
              }
            />
          ) : (
            <Incidents items={data.incidents} />
          ))}
        {data && page === "Activity" && (
          <section className="paper">
            <h2>Portal actions</h2>
            <p>Last seven days · {data.events.length} recorded</p>
            {data.events.map((e) => (
              <div className="item" key={e.id}>
                <Activity />
                <div className="grow">
                  <b>{nameOf(e.action)}</b>
                  <small>
                    {stamp(e.at)} · {e.session_id.slice(0, 8)}
                  </small>
                </div>
                <span>
                  {e.status === 200
                    ? "Completed"
                    : e.status === 423
                      ? "Held"
                      : "Blocked"}
                </span>
                <b>{e.risk} / 100</b>
              </div>
            ))}
            {!data.events.length && <p>No portal actions yet.</p>}
          </section>
        )}
        {page === "Settings" && <Preferences s={s} logout={logout} />}
      </main>
    </div>
  );
}
function Overview({
  data,
  s,
  range,
}: {
  data: Data;
  s: Status;
  range: string;
}) {
  const a = data.summary;
  const metrics = [
    ["Active now", a.active_sessions, Monitor],
    ["Portal actions", a.portal_actions, Activity],
    ["Challenges", a.challenges, ShieldCheck],
    ["Blocked sessions", a.blocked, ShieldAlert],
  ] as const;
  return (
    <>
      <div className="metrics paper">
        {metrics.map(([label, n, Icon]) => (
          <div key={label}>
            <div>
              <Icon />
              {label}
            </div>
            <strong>{n}</strong>
          </div>
        ))}
      </div>
      <div className="grid">
        <section className="paper">
          <h2>This browser</h2>
          <Risk s={s} />
        </section>
        <Trend
          summary={a}
          items={data.incidents}
          range={range}
          now={s.server_time}
        />
      </div>
      <div className="grid reverse">
        <Incidents items={data.incidents.slice(0, 4)} recent />
        <section className="paper">
          <h2>Block reviews</h2>
          <strong className="big">{a.false_positives}</strong>
          <b>Reported false positives</b>
          <p>
            {a.reported_share === null
              ? "No reviews yet"
              : Math.round(a.reported_share * 100) +
                "% of " +
                a.reviewed +
                " reviewed blocks"}{" "}
            · {a.unreviewed} unreviewed
          </p>
          {Object.entries(a.by_reason).map(([reason, n]) => (
            <div className="row" key={reason}>
              {nameOf(reason)}
              <b>{n}</b>
            </div>
          ))}
        </section>
      </div>
    </>
  );
}
function Incidents({
  items,
  recent = false,
}: {
  items: Incident[];
  recent?: boolean;
}) {
  const [filter, set] = useState("All");
  const shown = items.filter(
    (i) =>
      filter === "All" ||
      (filter === "Blocked"
        ? blocked(i.outcome)
        : filter === "Unreviewed"
          ? blocked(i.outcome) && !i.label
          : i.action === "challenge"),
  );
  return (
    <section className="paper">
      <div className="row">
        <h2>{recent ? "Recent incidents" : "Incident history"}</h2>
        {recent ? (
          <a href="#Incidents">View all</a>
        ) : (
          <select
            aria-label="Filter incidents"
            value={filter}
            onChange={(e) => set(e.target.value)}
          >
            {["All", "Blocked", "Unreviewed", "Challenges"].map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        )}
      </div>
      {!shown.length && (
        <div className="empty">
          <ShieldCheck />
          <b>No matching incidents</b>
          <small>Warnings and security decisions appear here.</small>
        </div>
      )}
      {shown.map((i) => (
        <a key={i.id} className="item" href={"#Incidents/" + i.id}>
          <span
            className={
              "score " +
              (blocked(i.outcome)
                ? "red"
                : i.outcome === "approved"
                  ? "green"
                  : "amber")
            }
          >
            {i.score}
          </span>
          <div className="grow">
            <b>{nameOf(i.outcome)}</b>
            <small>
              {stamp(i.at)} · {nameOf(i.evidence.resource)}
            </small>
          </div>
          {i.label && <small>{nameOf(i.label)}</small>}
          <ChevronRight />
        </a>
      ))}
    </section>
  );
}
function App() {
  const session = useSession(),
    s = session.status;
  if (!popup && s?.state === "active")
    return (
      <Dashboard
        key={s.session_id}
        s={s}
        logout={session.logout}
        refresh={session.refresh}
      />
    );
  return (
    <main className={popup ? "mini" : "welcome"}>
      <div className="row">
        <Brand />
        {popup && s?.state === "active" && (
          <button
            className="icon"
            aria-label="Settings"
            onClick={() => openDashboard("Settings")}
          >
            <Settings />
          </button>
        )}
      </div>
      {s?.state === "active" ? (
        <Popup s={s} logout={session.logout} />
      ) : (
        <div className={popup ? "" : "paper"}>
          <Gate session={session} />
        </div>
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
