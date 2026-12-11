#!/usr/bin/env node
// Export a saved ComfyUI workflow in API ("prompt") format, the way the editor's
// "Export (API)" does: headless Chrome opens the ComfyUI frontend, loads the workflow
// and asks the frontend's own app.graphToPrompt() for the prompt. The frontend owns the
// UI -> API conversion (subgraphs, promoted widgets, dynamic inputs, bypassed nodes), so
// we don't reimplement it.
//
//   node tools/comfy/export_api.mjs [--server http://127.0.0.1:8188]
//        [--workflow "pixel art to 3d"] [--chrome google-chrome] OUT.json
//
// Needs Node 22+ (global WebSocket) and Chrome/Chromium.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const args = process.argv.slice(2);
const opt = (name, def) => {
  const i = args.indexOf(name);
  if (i < 0) return def;
  const v = args[i + 1];
  args.splice(i, 2);
  return v;
};
const server = opt("--server", "http://127.0.0.1:8188").replace(/\/$/, "");
const workflow = opt("--workflow", "pixel art to 3d");
const chromeBin = opt("--chrome", process.env.CHROME || "google-chrome");
const out = args[0];
if (!out) {
  console.error("usage: export_api.mjs [--server URL] [--workflow NAME] [--chrome BIN] OUT.json");
  process.exit(2);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const profile = mkdtempSync(join(tmpdir(), "comfy-export-"));
const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(chromeBin, [
  "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "about:blank",
], { stdio: "ignore" });

async function main() {
  let target;
  for (let i = 0; i < 100 && !target; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      target = list.find((t) => t.type === "page");
    } catch { /* not up yet */ }
    if (!target) await sleep(100);
  }
  if (!target) throw new Error("Chrome did not start (is --chrome right?)");

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let nextId = 0;
  const pending = new Map();
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  };
  const send = (method, params = {}) => new Promise((res) => {
    const id = ++nextId;
    pending.set(id, res);
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.error) throw new Error(r.error.message);
    if (r.result.exceptionDetails) {
      const e = r.result.exceptionDetails;
      throw new Error(e.exception?.description || e.text);
    }
    return r.result.result.value;
  };

  await send("Page.navigate", { url: server + "/" });
  // Wait for the frontend to finish booting (node definitions loaded, graph ready).
  let ready = false;
  for (let i = 0; i < 600 && !ready; i++) {
    ready = await evaluate("!!(window.app && window.app.graph && window.LiteGraph && Object.keys(LiteGraph.registered_node_types).length > 50)").catch(() => false);
    if (!ready) await sleep(100);
  }
  if (!ready) throw new Error(`ComfyUI frontend at ${server} did not load`);

  const file = encodeURIComponent(`workflows/${workflow}.json`);
  const prompt = await evaluate(`(async () => {
    const r = await fetch("/api/userdata/${file}");
    if (!r.ok) throw new Error("workflow not found: " + r.status);
    const wf = await r.json();
    await app.loadGraphData(wf, true, false, ${JSON.stringify(workflow)});
    const p = await app.graphToPrompt();
    return p.output;
  })()`);
  ws.close();
  return prompt;
}

try {
  const prompt = await main();
  writeFileSync(out, JSON.stringify(prompt, null, 2) + "\n");
  console.log(`exported "${workflow}": ${Object.keys(prompt).length} nodes -> ${out}`);
} catch (e) {
  console.error(`export failed: ${e.message}`);
  process.exitCode = 1;
} finally {
  chrome.kill();
  await sleep(200);
  rmSync(profile, { recursive: true, force: true });
}
