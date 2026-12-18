import { useState, useCallback, useEffect, useRef } from "react";
import {
  ShieldCheck,
  Clock3,
  WifiOff,
  ArrowUpRight,
  LogOut,
} from "lucide-react";
import {
  site,
  fetchAPI,
  type Status,
  type Reply,
  type RequestData,
} from "./types";
import "@fontsource-variable/manrope/index.css";
import "./style.css";
export const ext = location.protocol === "chrome-extension:";
export const call = (
  path: string,
  method = "GET",
  body?: RequestData["body"],
  csrf?: string,
): Promise<Reply<any>> => {
  const message = { path, method, body, csrf };
  return (
    ext ? chrome.runtime.sendMessage(message) : fetchAPI("", message)
  ).catch(() => ({ status: 0, data: {} }));
};
export const stamp = (d: string | number) =>
  new Date(d).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export const time = (d: string) =>
  new Date(d).toLocaleTimeString(undefined, {
    hour: "numeric",
    minute: "2-digit",
    second: "2-digit",
  });
export const human = (name: string) =>
  name.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
export const titles: Record<string, string> = {
  timeout: "No email response",
  critical: "Critical risk",
  denied: "Blocked by email",
  email_unavailable: "Email unavailable",
  manual: "Ended manually",
  warned: "Risk warning",
  approved: "Confirmed by email",
  sending: "Sending email",
  pending: "Awaiting review",
  logout: "Signed out",
  false_positive: "False positive",
  unrecognized: "Unrecognized activity",
  unsure: "Unsure",
  direct_export: "Skipped grades view",
  burst: "Request burst",
  new_browser: "New browser family",
  unusual_export: "First transcript export",
  network_changes: "Rapid network changes",
};
export const nameOf = (s: string) => titles[s] || human(s);
export const blocked = (s: string) =>
  ["timeout", "critical", "denied", "email_unavailable"].includes(s);
export function Brand() {
  return (
    <div className="brand">
      <span>
        <ShieldCheck size={23} />
      </span>
      SessionSentry
    </div>
  );
}
export function useSession() {
  const [status, set] = useState<Status | null>(),
    [offline, setOffline] = useState(false),
    [ended, setEnded] = useState(false);
  const seq = useRef(0),
    prior = useRef(false);
  const refresh = useCallback(async () => {
    const id = ++seq.current,
      r = await call("session/status");
    if (id !== seq.current) return;
    setOffline(![200, 401].includes(r.status));
    if (r.status === 200) {
      set(r.data);
      prior.current = true;
      setEnded(false);
    } else if (r.status === 401) {
      set(null);
      if (prior.current) setEnded(true);
    } else set(undefined);
  }, []);
  useEffect(() => {
    const focus = () => {
      if (!document.hidden) void refresh();
    };
    focus();
    const timer = setInterval(
      focus,
      status && status.state !== "active" ? 2000 : 5000,
    );
    window.addEventListener("focus", focus);
    document.addEventListener("visibilitychange", focus);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", focus);
      document.removeEventListener("visibilitychange", focus);
    };
  }, [refresh, status?.state]);
  const logout = async () => {
    if (status) {
      const r = await call("auth/logout", "POST", {}, status.csrf);
      if (r.status === 200) {
        prior.current = false;
        set(null);
      }
      await refresh();
    }
  };
  return { status, offline, refresh, logout, ended };
}
export function Clock({ s }: { s: Pick<Status, "server_time" | "deadline"> }) {
  const [left, set] = useState<number>();
  useEffect(() => {
    if (!s.deadline) return;
    const end =
      performance.now() + Date.parse(s.deadline) - Date.parse(s.server_time);
    const step = () =>
      set(Math.max(0, Math.ceil((end - performance.now()) / 1000)));
    step();
    const id = setInterval(step, 250);
    return () => clearInterval(id);
  }, [s.server_time, s.deadline]);
  return (
    <div className="timer">
      {left === undefined
        ? "—"
        : Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0")}
    </div>
  );
}
export function Gate({ session }: { session: ReturnType<typeof useSession> }) {
  const { status: s, offline, refresh, logout, ended } = session;
  if (offline)
    return (
      <section className="center">
        <WifiOff size={38} />
        <h2>Connection lost</h2>
        <p>Start the API at {site} and check site access in Chrome.</p>
        <button onClick={refresh}>Try again</button>
        <a href={site} target="_blank" rel="noreferrer">
          Open portal
        </a>
      </section>
    );
  if (s === undefined)
    return (
      <section className="center" role="status">
        Checking your session…
      </section>
    );
  if (!s)
    return (
      <section className="center">
        <div className="emblem">
          <ShieldCheck size={48} />
        </div>
        <h2>{ended ? "Session ended" : "Student portal"}</h2>
        <p>
          {ended
            ? "Sign in again to see your session history."
            : "Review sign-ins, risk signals and blocks for your student portal account."}
        </p>
        <a
          className="button primary"
          href={site}
          target="_blank"
          rel="noreferrer"
        >
          Sign in <ArrowUpRight />
        </a>
        <a target="_blank" rel="noreferrer" href={site + "/#register"}>
          Create test account
        </a>
        <small>
          Only portal activity, browser family and a coarse network prefix are
          monitored. Already signed in? Check extension site access.
        </small>
      </section>
    );
  return (
    <section className="center hold">
      <Clock3 size={36} />
      <h2>Access paused</h2>
      {s.deadline ? (
        <>
          <Clock s={s} />
          <p>
            Check your email to confirm or block this session. Without a
            response you’ll be signed out at {time(s.deadline)}.
          </p>
        </>
      ) : (
        <p>Sending a verification email…</p>
      )}
      <button className="danger" onClick={logout}>
        <LogOut />
        End session
      </button>
    </section>
  );
}
