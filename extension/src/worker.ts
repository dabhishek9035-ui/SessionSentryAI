import {
  site,
  fetchAPI,
  type RequestData,
  type Reply,
  type Status,
} from "./types";
const allowed = (m: RequestData) => {
  if (typeof m?.path !== "string") return false;
  switch (m.method || "GET") {
    case "GET":
      return /^(session\/status|summary\?range=(24h|7d)|(sessions|events|incidents)\?limit=100&offset=\d{1,6}|incidents\/[a-f0-9-]{36})$/.test(
        m.path,
      );
    case "DELETE":
      return /^sessions\/[a-f0-9-]{36}$/.test(m.path);
    case "POST":
      return m.path === "auth/logout";
    case "PUT":
      return (
        /^incidents\/[a-f0-9-]{36}\/feedback$/.test(m.path) &&
        ["false_positive", "unrecognized", "unsure"].includes(
          m.body?.label || "",
        )
      );
    default:
      return false;
  }
};
const dashboard = () =>
  chrome.tabs.create({ url: chrome.runtime.getURL("dashboard.html") });
chrome.notifications.onClicked.addListener(() => void dashboard());
async function signal(reply: Reply<Status>) {
  const s = reply.data,
    held = reply.status === 200 && s.state !== "active";
  const warn = s?.latest?.outcome === "warned" && s.score >= 30;
  const text = held ? "!" : warn ? "•" : reply.status === 0 ? "?" : "";
  await chrome.action.setBadgeBackgroundColor({
    color: held ? "#c14b20" : "#354fc4",
  });
  await chrome.action.setBadgeText({ text });
  const id = held ? s.challenge_id : warn ? s.latest?.id : undefined;
  if (!id) return;
  const { muted, last } = await chrome.storage.local.get(["muted", "last"]);
  if (!muted && last !== id) {
    await chrome.storage.local.set({ last: id });
    await chrome.notifications.create(id, {
      type: "basic",
      iconUrl: "icon.png",
      title: "SessionSentry",
      message: held
        ? "Access paused. Check your email to review this session."
        : "Unusual portal activity. Review the evidence in your dashboard.",
    });
  }
}
async function request(m: RequestData) {
  const reply = await fetchAPI(site, m).catch(() => ({ status: 0, data: {} }));
  if (m.path === "session/status" || m.path === "auth/logout")
    void signal(
      m.path === "auth/logout" && reply.status === 200
        ? { status: 401, data: {} as Status }
        : reply,
    ).catch(() => {});
  return reply;
}
chrome.runtime.onMessage.addListener((m, sender, respond) => {
  if (
    sender.id !== chrome.runtime.id ||
    !sender.url?.startsWith(chrome.runtime.getURL("")) ||
    !allowed(m)
  )
    return false;
  void request(m).then(respond);
  return true;
});
const refresh = () => void request({ path: "session/status" });
chrome.alarms.onAlarm.addListener(refresh);
chrome.runtime.onInstalled.addListener(refresh);
chrome.runtime.onStartup.addListener(refresh);
void chrome.alarms.get("sync").then((alarm) => {
  if (!alarm) void chrome.alarms.create("sync", { periodInMinutes: 1 });
});
