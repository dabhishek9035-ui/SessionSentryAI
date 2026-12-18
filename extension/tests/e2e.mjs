import { chromium } from "playwright";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { existsSync, mkdirSync } from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
const server = spawn("python", ["-u", "tests/server.py"], {
  stdio: ["pipe", "pipe", "inherit"],
  windowsHide: true,
});
const lines = createInterface({ input: server.stdout })[Symbol.asyncIterator]();
async function next(cmd) {
  if (cmd) server.stdin.write(cmd + "\n");
  const line = await lines.next();
  if (line.done) throw Error("Test backend stopped");
  return JSON.parse(line.value);
}
const origin = "http://127.0.0.1:5000";
const dist = path.resolve("dist"),
  out = "test-results/";
mkdirSync(out, { recursive: true });
const browserPath =
  process.env.CHROMIUM_PATH ||
  [
    chromium.executablePath(),
    path.join(
      process.env.USERPROFILE || "",
      "AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe",
    ),
  ].find(existsSync);
const errors = [],
  contexts = [];
const ext = "chrome-extension://jhhnoemoahmljkocejhnonobefkodnac/";
async function profile() {
  const ctx = await chromium.launchPersistentContext("", {
    headless: true,
    channel: "chromium",
    executablePath: browserPath,
    args: ["--disable-extensions-except=" + dist, "--load-extension=" + dist],
  });
  ctx.setDefaultTimeout(12000);
  contexts.push(ctx);
  ctx.on("page", (p) =>
    p.on("pageerror", (e) => {
      console.error(e.message);
      errors.push(e.message);
    }),
  );
  const worker =
    ctx.serviceWorkers()[0] || (await ctx.waitForEvent("serviceworker"));
  assert.equal(worker.url(), ext + "worker.js");
  return ctx;
}
const button = (p, name) => p.getByRole("button", { name, exact: true });
const text = (p, name) => p.getByText(name, { exact: true }).first().waitFor();
const link = (p, name) => p.getByRole("link", { name, exact: true }).first();
const shot = async (p, n) => {
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: out + n + ".png", fullPage: true });
};
async function goto(c, url, w = 1280, h = 900) {
  const p = await c.newPage();
  await p.setViewportSize({ width: w, height: h });
  await p.goto(url);
  return p;
}
async function login(p, password) {
  await p.getByLabel("Email", { exact: true }).fill("student@example.test");
  await p.getByLabel("Password").fill(password);
  await button(p, "Sign in").click();
  await text(p, "Student records");
}
async function hold(portal) {
  await portal.bringToFront();
  await button(portal, "Run challenge scenario").click();
  await text(portal, "Access paused");
  const { mail } = await next("send");
  const url = mail.split("\n").find((l) => l.startsWith(origin + "/review#"));
  assert.ok(url, "Challenge was not delivered");
  return url;
}
let last;
try {
  const { password } = await next();
  const a = await profile();
  const popup = (last = await goto(a, ext + "popup.html", 380, 560));
  await link(popup, "Sign in").waitFor();
  await shot(popup, "welcome");
  const [portal] = await Promise.all([
    a.waitForEvent("page"),
    link(popup, "Sign in").click(),
  ]);
  last = portal;
  await login(portal, password);
  await popup.bringToFront();
  last = popup;
  await button(popup, "Open dashboard").waitFor();
  await shot(popup, "popup");
  const [dash] = await Promise.all([
    a.waitForEvent("page"),
    button(popup, "Open dashboard").click(),
  ]);
  last = dash;
  await text(dash, "This browser");
  await button(dash, "7 days").click();
  await text(dash, "7d ago");
  console.log("PASS portal login, shared cookie, popup and dashboard");
  const b = await profile();
  const second = (last = await goto(b, origin));
  await login(second, password);
  const email = await hold(second);
  const restricted = (last = await goto(b, ext + "popup.html", 380, 540));
  await text(restricted, "Access paused");
  await restricted.locator(".timer").waitFor();
  assert.equal(
    await restricted
      .locator("body")
      .innerText()
      .then((x) => x.includes("student@example.test")),
    false,
  );
  await shot(restricted, "hold");
  await restricted.waitForFunction(
    async () => (await chrome.action.getBadgeText({})) === "!",
  );
  const review = (last = await goto(a, email, 375, 740));
  await button(review, "This was me").waitFor();
  assert.ok(!review.url().includes("#"));
  await shot(review, "review");
  await button(review, "This was me").click();
  await text(
    review,
    "Activity confirmed. Return to the portal and retry your action.",
  );
  await review.goto("about:blank");
  await review.goto(email);
  await text(review, "This link has expired or was already used.");
  await second.bringToFront();
  last = second;
  await button(second, "Export transcript").click();
  await second.getByText(/Synthetic transcript/).waitFor();
  console.log("PASS held session, mobile review, approval and manual retry");
  await button(second, "Sign out").click();
  await login(second, password);
  const denial = await hold(second);

  await review.goto("about:blank");
  await review.goto(denial);
  await button(review, "Block this session").click();
  await text(review, "Session blocked. A new sign-in is required.");
  await second.bringToFront();
  await button(second, "Sign in").waitFor();
  await dash.bringToFront();
  last = dash;
  await text(dash, "Blocked by email");
  await shot(dash, "dashboard");
  await dash.getByText("Blocked by email", { exact: true }).first().click();
  await dash.getByLabel(/false positive/).check();
  await button(dash, "Save feedback").click();
  await dash.getByText(/Feedback saved/).waitFor();
  await shot(dash, "details");
  await link(dash, "Overview").click();
  await dash.getByText(/100% of 1 reviewed/).waitFor();
  console.log(
    "PASS denial, forced logout, incident evidence, feedback and stats",
  );
  await second.bringToFront();
  last = second;
  await login(second, password);
  await hold(second);
  await next("expire");
  await button(second, "Sign in").waitFor();
  await login(second, password);
  await dash.bringToFront();
  last = dash;
  await link(dash, "Sessions").click();
  await button(dash, "End session").last().waitFor();
  const other = dash
    .locator(".session")
    .filter({ hasNotText: "This browser" })
    .filter({ hasText: "End session" })
    .first();
  await button(other, "End session").click();
  await button(dash, "Confirm sign out").click();
  await text(dash, "Ended manually");
  await second.bringToFront();
  await button(second, "Sign in").waitFor();
  await dash.bringToFront();
  await link(dash, "Activity").click();
  await text(dash, "Portal actions");
  await link(dash, "Settings").click();
  const toggle = dash.getByRole("checkbox");
  await dash.waitForFunction(() => document.querySelector("input")?.checked);
  await toggle.uncheck();
  await dash.waitForFunction(
    async () => !!(await chrome.storage.local.get("muted")).muted,
  );
  await dash.reload();
  await text(dash, "Privacy and alerts");
  await dash.waitForFunction(() => !document.querySelector("input")?.disabled);
  assert.equal(await toggle.isChecked(), false);
  await dash.setViewportSize({ width: 360, height: 780 });
  await link(dash, "Overview").click();
  await text(dash, "This browser");
  await shot(dash, "narrow");
  assert.ok(
    await dash.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  console.log("PASS timeout, manual revocation, preferences and narrow layout");
  await second.bringToFront();
  last = second;
  await button(second, "Create test account").click();
  await second.getByLabel("Email", { exact: true }).fill("new@example.test");
  await second.getByLabel("Password").fill(password);
  await button(second, "Create test account").click();
  await text(second, "Verify email");
  const confirmation = (await next("send")).mail
    .split("Code: ")[1]
    .split("\n")[0];
  await second.getByLabel("Code from your email").fill(confirmation);
  await button(second, "Verify email").click();
  await text(second, "Email verified. Sign in to continue.");
  await second.getByLabel("Email", { exact: true }).fill("new@example.test");
  await second.getByLabel("Password").fill(password);
  await button(second, "Sign in").click();
  await text(second, "Student records");
  await restricted.bringToFront();
  await text(restricted, "new@example.test");
  await restricted.keyboard.press("Tab");
  assert.ok(
    await restricted.evaluate(() => document.activeElement !== document.body),
  );
  await button(restricted, "Sign out").click();
  await link(restricted, "Sign in").waitFor();
  console.log("PASS registration, email verification and popup logout");
  await dash.bringToFront();
  last = dash;
  await next("offline");
  await text(dash, "Connection lost");
  assert.equal(await dash.getByText("This browser").count(), 0);
  assert.deepEqual(errors, []);
  console.log("PASS offline state hides private data");
} catch (e) {
  if (last) {
    await shot(last, "failure").catch(() => {});
    console.error(
      (
        await last
          .locator("body")
          .innerText()
          .catch(() => "no page")
      ).slice(0, 400),
    );
  }
  throw e;
} finally {
  for (const c of contexts) await c.close();
  server.stdin.end("quit\n");
}
