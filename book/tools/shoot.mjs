// Screenshot many local HTML files in ONE headless Edge/Chrome session via the DevTools protocol.
// Usage: node tools/shoot.mjs <jobs.json>
// jobs.json: { "browser": "C:\\...\\msedge.exe", "profile": "C:\\...\\_tmp\\edge-07", "jobs": [ { "html": "C:\\...\\x.html", "png": "C:\\...\\x.png", "width": 1040, "selector": ".wrap" } ] }
// Also supports PDF: { "pdf": "C:\\...\\out.pdf", "html": "...", "outline": true } jobs.
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, mkdirSync, rmSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { join } from "node:path";

const spec = JSON.parse(readFileSync(process.argv[2], "utf8"));
mkdirSync(spec.profile, { recursive: true });
const portFile = join(spec.profile, "DevToolsActivePort");
if (existsSync(portFile)) rmSync(portFile);

const child = spawn(spec.browser, [
  "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
  "--disable-extensions", "--disable-component-update", "--disable-background-networking", "--disable-sync",
  "--remote-debugging-port=0", `--user-data-dir=${spec.profile}`, "about:blank",
], { stdio: "ignore", windowsHide: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let port = null;
for (let i = 0; i < 200 && !port; i++) {
  await sleep(100);
  if (existsSync(portFile)) {
    const lines = readFileSync(portFile, "utf8").split(/\r?\n/);
    if (lines[0]) port = lines[0].trim();
  }
}
if (!port) { console.error("browser did not start"); child.kill(); process.exit(1); }

const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = targets.find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let nextId = 1;
const pending = new Map();
const waiters = [];
ws.onmessage = (ev) => {
  const msg = JSON.parse(typeof ev.data === "string" ? ev.data : ev.data.toString());
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result);
  } else if (msg.method) {
    for (let i = waiters.length - 1; i >= 0; i--) if (waiters[i].method === msg.method) { waiters[i].resolve(msg.params); waiters.splice(i, 1); }
  }
};
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = nextId++;
  pending.set(id, { resolve, reject });
  ws.send(JSON.stringify({ id, method, params }));
});
const waitFor = (method, timeout = 30000) => new Promise((resolve, reject) => {
  const w = { method, resolve };
  waiters.push(w);
  setTimeout(() => { const i = waiters.indexOf(w); if (i >= 0) { waiters.splice(i, 1); reject(new Error("timeout " + method)); } }, timeout);
});

await send("Page.enable");
await send("Runtime.enable");
let failures = 0;
for (const job of spec.jobs) {
  try {
    const width = job.width || 1040;
    await send("Emulation.setDeviceMetricsOverride", { width, height: job.height || 800, deviceScaleFactor: job.scale || 1, mobile: false });
    const loaded = waitFor("Page.loadEventFired", 60000);
    await send("Page.navigate", { url: pathToFileURL(job.html).href });
    await loaded;
    await send("Runtime.evaluate", { expression: "document.fonts.ready.then(() => new Promise(r => setTimeout(r, 120)))", awaitPromise: true });
    if (job.pdf) {
      const res = await send("Page.printToPDF", {
        printBackground: true, preferCSSPageSize: true, generateDocumentOutline: !!job.outline, generateTaggedPDF: !!job.outline,
        displayHeaderFooter: false, transferMode: "ReturnAsBase64",
      });
      writeFileSync(job.pdf, Buffer.from(res.data, "base64"));
      console.log(job.pdf);
      continue;
    }
    const sel = job.selector || "body";
    const r = await send("Runtime.evaluate", {
      expression: `(() => { const el = document.querySelector(${JSON.stringify(sel)}); const b = el.getBoundingClientRect(); return JSON.stringify({x: b.left, y: b.top, w: b.width, h: Math.ceil(b.height)}); })()`,
      returnByValue: true,
    });
    const box = JSON.parse(r.result.value);
    await send("Emulation.setDeviceMetricsOverride", { width, height: Math.max(100, box.h + Math.ceil(box.y) + 4), deviceScaleFactor: job.scale || 1, mobile: false });
    await sleep(60);
    const shot = await send("Page.captureScreenshot", { format: "png", clip: { x: box.x, y: box.y, width: box.w, height: box.h, scale: 1 } });
    writeFileSync(job.png, Buffer.from(shot.data, "base64"));
    console.log(job.png);
  } catch (e) {
    failures++;
    console.error(`FAILED ${job.png || job.pdf}: ${e.message}`);
  }
}
ws.close();
child.kill();
process.exit(failures ? 1 : 0);
