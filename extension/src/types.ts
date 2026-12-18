export const site = "http://127.0.0.1:5000";
export type Status = {
  state: "active" | "pending" | "sending";
  session_id: string;
  server_time: string;
  csrf: string;
  deadline?: string;
  browser?: string;
  challenge_id?: string;
  latest?: {
    id: string;
    action: string;
    outcome: string;
    rules: Record<string, number>;
  };
  email: string;
  score: number;
  model: string;
  learning: boolean;
  demo: boolean;
};
export type Session = {
  id: string;
  browser: string;
  state: string;
  started_at: string;
  last_seen: string;
  reason: string;
  risk: number;
  current_session: boolean;
};
export type Incident = {
  id: string;
  session_id: string;
  at: string;
  score: number;
  action: string;
  outcome: string;
  label: string | null;
  resolved_at: string;
  updated_at: string;
  mail_status: string;
  sent_at?: string;
  deadline?: string;
  timeline: { at: string; event: string }[];
  evidence: {
    rules: Record<string, number>;
    resource: string;
    model_version: string | null;
    model_points: number;
    features: { actions: number; changes: number };
    baseline: { samples: number; p95: number | null };
  };
};
export type Summary = {
  active_sessions: number;
  portal_actions: number;
  challenges: number;
  blocked: number;
  false_positives: number;
  reviewed: number;
  unreviewed: number;
  reported_share: number | null;
  by_reason: Record<string, number>;
  trend: { hour: string; peak: number; actions: number }[];
};
export type EventRow = {
  id: number;
  session_id: string;
  at: string;
  action: string;
  status: number;
  risk: number;
};
export type Reply<T> = { status: number; data: T };
export type RequestData = {
  path: string;
  method?: string;
  body?: Record<string, string>;
  csrf?: string;
};
export async function fetchAPI(
  base: string,
  { path, method = "GET", body, csrf }: RequestData,
): Promise<Reply<any>> {
  const res = await fetch(base + "/api/" + path, {
    method,
    credentials: "include",
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(6000),
    headers:
      method === "GET"
        ? {}
        : {
            "Content-Type": "application/json",
            ...(csrf ? { "X-CSRF-Token": csrf } : {}),
          },
    body: method === "GET" ? undefined : JSON.stringify(body || {}),
  });
  return { status: res.status, data: await res.json() };
}
