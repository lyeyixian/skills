// Draws a card for check-card.py with the app's own code. The job comes as JSON on stdin.
// Exit code 3 means that the app's files are not as this program knows them.
import { spawn } from "node:child_process";
import fs from "node:fs";
import { createRequire, registerHooks } from "node:module";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const job = JSON.parse(fs.readFileSync(0, "utf8"));
const source = `${job.app}/self-source/src/`;
const ts = createRequire(`${job.modules}/from.js`)("typescript");

const asFile = (base) =>
  [base, `${base}.ts`, `${base}.tsx`, `${base}/index.ts`].find((f) => fs.existsSync(f) && fs.statSync(f).isFile());

// The app's build resolves these for its source: path aliases, raw CSS imports
// and a generated module of the English messages.
function messages() {
  const dir = `${source}shared/i18n/messages/en/`;
  const all = {};
  for (const file of fs.readdirSync(dir))
    if (file.endsWith(".json")) Object.assign(all, JSON.parse(fs.readFileSync(dir + file, "utf8")));
  const fill =
    'const fill=(t,a)=>{const s=typeof t==="string"?t:a?.[t.plural]===1?(t.one??t.other):t.other;' +
    'return String(s).replace(/\\{(\\w+)\\}/g,(_,k)=>a?.[k]??"")};';
  const named = Object.entries(all)
    .filter(([key]) => /^\w+$/.test(key))
    .map(([key, value]) => `export const ${key}=(a)=>fill(${JSON.stringify(value)},a);`);
  return [
    fill,
    ...named,
    `export const MESSAGES=Object.fromEntries(Object.entries(${JSON.stringify(all)}).map(([k,v])=>[k,(a)=>fill(v,a)]));`,
    "export const MESSAGE_FILLS=new Proxy({},{get:()=>[]});",
  ].join("\n");
}

// The app's source has parameter properties, which Node 26 refuses: it can strip types but not
// rewrite code. The app's own TypeScript rewrites them, so each Node version runs the same code.
function javascript(file) {
  const compilerOptions = { target: ts.ScriptTarget.ESNext, module: ts.ModuleKind.ESNext };
  return ts.transpileModule(fs.readFileSync(file, "utf8"), { fileName: file, compilerOptions }).outputText;
}

registerHooks({
  resolve(specifier, context, next) {
    if (/messages\.generated(\.ts)?$/.test(specifier)) return { url: "app:messages", shortCircuit: true };
    const parent = context.parentURL ?? "";
    let base;
    if (specifier.startsWith("@shared/")) base = `${source}shared/${specifier.slice(8)}`;
    else if (specifier.startsWith(".") && parent.startsWith(pathToFileURL(source).href))
      base = path.resolve(path.dirname(fileURLToPath(parent)), specifier);
    const found = base && asFile(base.replace(/\?.*$/, ""));
    if (found) {
      const query = specifier.includes("?") ? specifier.slice(specifier.indexOf("?")) : "";
      return { url: pathToFileURL(found).href + query, shortCircuit: true };
    }
    // A package that the source asks for comes from the unpacked modules.
    if (/^[a-z@]/.test(specifier) && !specifier.startsWith("node:") && parent.startsWith(pathToFileURL(source).href))
      return next(specifier, { ...context, parentURL: pathToFileURL(`${job.modules}/from.js`).href });
    return next(specifier, context);
  },
  load(url, context, next) {
    if (url === "app:messages") return { format: "module", source: messages(), shortCircuit: true };
    if (/\?(raw|url|inline)/.test(url)) {
      const text = fs.readFileSync(fileURLToPath(url.split("?")[0]), "utf8");
      return { format: "module", source: `export default ${JSON.stringify(text)}`, shortCircuit: true };
    }
    if (url.startsWith(pathToFileURL(source).href) && url.endsWith(".ts"))
      return { format: "module", source: javascript(fileURLToPath(url)), shortCircuit: true };
    return next(url, context);
  },
});

function moved(error) {
  // A missing package is not a moved file: check-card.py unpacks it and runs this again.
  const missing = /Cannot find package/.test(error.message);
  process.stderr.write(`${error.message}\n`);
  process.exit(missing ? 1 : 3);
}

function pages() {
  return Promise.all([
    import(`${source}core/orchestrator/runCards.ts`),
    import(`${source}renderer/src/cards/prototypeSrcdoc.ts`),
  ]).then(([{ runCard, takesRow }, { buildPrototypeSrcdoc }]) => {
    const card = {
      id: "card-check",
      offerId: "offer",
      author: "crewmate",
      taskId: "task",
      title: job.title,
      body: job.body,
      priority: 0,
      status: "ready",
      createdAt: Date.now(),
      actions: job.actions,
    };
    const task = { id: "task", key: "TASK-1", status: "open", shape: { internal_step: true } };
    let row;
    if (takesRow(card, task)) {
      const rows = [{ card, task, run: { ruleId: "rule", name: "Automation" }, at: Date.now() }];
      row = runCard("rule", rows, [])?.card.body;
    }

    const fonts = `${source}renderer/src/design/assets/fonts/`;
    const page = (body, theme) => {
      const html = buildPrototypeSrcdoc(body, theme);
      if (!html.includes("app-frame://fonts/") || !html.includes("--bg-1"))
        throw new Error("the card page no longer holds the app's fonts and colors");
      // The app's policy names its own addresses. This one reads local pictures and fonts, and runs no
      // script: the page is a local file, so a card's script could read other local files.
      const policy = "default-src 'none'; style-src 'unsafe-inline'; img-src file: data:; font-src file:; base-uri file:";
      const meta = /(<meta http-equiv="Content-Security-Policy" content=")[^"]*(")/i;
      if (!meta.test(html)) throw new Error("the card page no longer holds its content policy");
      // Pictures that the body names by a relative path are read from the folder the command ran in.
      return html
        .replace(meta, `$1${policy}$2`)
        .replace("<head>", `<head><base href="${pathToFileURL(job.base).href}/">`)
        .replace(/app-frame:\/\/fonts\/([\w.-]+)/g, (_, file) => {
          if (!fs.existsSync(fonts + file)) throw new Error(`no font ${fonts + file}`);
          return pathToFileURL(fonts + file).href;
        });
    };
    const made = [
      { name: "dark", html: page(job.body, "dark"), width: 750 },
      { name: "light", html: page(job.body, "light"), width: 750 },
      { name: "phone", html: page(job.body, "dark"), width: 340 },
    ];
    if (row)
      made.push(
        { name: "row-dark", html: page(row, "dark"), width: 750 },
        { name: "row-light", html: page(row, "light"), width: 750 },
        { name: "row-phone", html: page(row, "dark"), width: 340 },
      );
    return { made, row: row ? "" : "The app gives this card a place of its own, not a row." };
  });
}

/** A headless Chrome that is driven over its DevTools socket. */
async function chrome() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "check-card-chrome-"));
  const child = spawn(job.chrome, [
    "--headless",
    "--no-sandbox",
    "--disable-gpu",
    "--hide-scrollbars",
    "--allow-file-access-from-files",
    // A card has no network in the app.
    "--host-resolver-rules=MAP * ~NOTFOUND",
    "--remote-debugging-port=0",
    `--user-data-dir=${profile}`,
    "about:blank",
  ]);
  const stop = async () => {
    if (child.exitCode === null) {
      const gone = new Promise((done) => child.once("exit", done));
      child.kill();
      await gone;
    }
    fs.rmSync(profile, { recursive: true, force: true });
  };
  try {
    const port = await new Promise((resolve, reject) => {
      let said = "";
      const late = setTimeout(() => reject(new Error(`Chrome did not start: ${said}`)), 30_000);
      child.on("error", reject);
      child.stderr.on("data", (data) => {
        said += data;
        const found = /DevTools listening on ws:\/\/[^:]+:(\d+)\//.exec(said);
        if (found) {
          clearTimeout(late);
          resolve(found[1]);
        }
      });
    });
    const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const socket = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
    await new Promise((resolve, reject) => {
      socket.onopen = resolve;
      socket.onerror = () => reject(new Error("no DevTools socket"));
    });
    const waiting = new Map();
    const events = new Map();
    let id = 0;
    socket.onmessage = ({ data }) => {
      const message = JSON.parse(data);
      if (message.method) events.get(message.method)?.();
      const call = waiting.get(message.id);
      if (!call) return;
      waiting.delete(message.id);
      if (message.error) call.reject(new Error(message.error.message));
      else call.resolve(message.result);
    };
    const send = (method, params = {}) =>
      new Promise((resolve, reject) => {
        waiting.set(++id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
      });
    const once = (method) => new Promise((resolve) => events.set(method, resolve));
    return { send, once, stop };
  } catch (error) {
    await stop();
    throw error;
  }
}

/** Runs in the page: the height of the card, and each label under 11 px with every fold open. */
function measure() {
  const folds = [...document.querySelectorAll("details:not([open])")];
  for (const fold of folds) fold.open = true;
  const small = [];
  for (const element of document.body.querySelectorAll("*")) {
    const words = [...element.childNodes]
      .filter((node) => node.nodeType === 3)
      .map((node) => node.textContent)
      .join(" ")
      .replace(/\s+/g, " ")
      .trim();
    // The app draws a tradeoff chart and its table at sizes of its own, which a card cannot change.
    const appDrawn = "[data-inf-tradeoff-chart], [data-inf-tradeoff-table]";
    if (!words || element.closest(`style, script, [hidden], ${appDrawn}`)) continue;
    const box = element.getClientRects()[0];
    if (!box || box.width < 2) continue;
    let size = Number.parseFloat(getComputedStyle(element).fontSize);
    // A drawing scales its labels with its own width, HTML inside it included.
    const scaled = element instanceof SVGElement ? element : element.closest("foreignObject");
    const matrix = scaled?.getScreenCTM?.();
    if (matrix) size *= Math.hypot(matrix.a, matrix.b);
    if (size < 10.95) small.push({ size: Math.round(size * 10) / 10, words: words.slice(0, 80) });
  }
  for (const fold of folds) fold.open = false;
  return { height: Math.ceil(document.body.getBoundingClientRect().height), small };
}

/** The model's picture reader shrinks a side over 2,576 px, so lay a tall picture out in columns. */
const COLUMN = 1400;
const WIDEST = 2500;
async function sheets(browser, view, data, width, tall) {
  if (tall <= COLUMN * 1.5) {
    fs.writeFileSync(path.join(job.out, `${view}.png`), Buffer.from(data, "base64"));
    files.push(`${view}.png`);
    return;
  }
  const across = Math.floor(WIDEST / (width + 12));
  const columns = Math.ceil(tall / COLUMN);
  for (let from = 0, n = 1; from < columns; from += across, n++) {
    const some = Math.min(across, columns - from);
    const page = path.join(job.out, "sheet.html");
    const cells = Array.from({ length: some }, (_, i) =>
      `<i style="width:${width}px;height:${COLUMN}px;background:url(data:image/png;base64,${data}) 0 -${(from + i) * COLUMN}px no-repeat"></i>`);
    fs.writeFileSync(page, `<body style="margin:0;display:flex;gap:12px;background:#888">${cells.join("")}`);
    await browser.send("Emulation.setDeviceMetricsOverride", { width: some * (width + 12) - 12, height: COLUMN, deviceScaleFactor: 1, mobile: false });
    const loaded = browser.once("Page.loadEventFired");
    await browser.send("Page.navigate", { url: pathToFileURL(page).href });
    await loaded;
    const shot = await browser.send("Page.captureScreenshot", { format: "png" });
    const file = columns <= across ? `${view}.png` : `${view}-${n}.png`;
    fs.writeFileSync(path.join(job.out, file), Buffer.from(shot.data, "base64"));
    files.push(file);
    fs.rmSync(page);
  }
}

async function shoot(browser, { name, html, width }) {
  const file = path.join(job.out, `${name}.html`);
  fs.writeFileSync(file, html);
  const outer = width + 32;
  const size = (height) =>
    browser.send("Emulation.setDeviceMetricsOverride", { width: outer, height, deviceScaleFactor: 1, mobile: false });
  await size(800);
  const loaded = browser.once("Page.loadEventFired");
  await browser.send("Page.navigate", { url: pathToFileURL(file).href });
  await loaded;
  const run = async (expression) => {
    const { result, exceptionDetails } = await browser.send("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (exceptionDetails) throw new Error(exceptionDetails.text);
    return result.value;
  };
  // The frame leaves its background to the card around it.
  await run(`(() => {
    const style = document.createElement("style");
    style.textContent = "html{background:var(--bg-1);padding:16px}";
    document.head.append(style);
  })()`);
  const bad = await run("document.fonts.ready.then(() => [...document.fonts].filter((f) => f.status === 'error').length)");
  if (bad) throw Object.assign(new Error("the app's fonts did not load"), { moved: true });
  const { height, small } = await run(`(${measure})()`);
  const full = Math.min(height + 32, 16_000);
  await size(full);
  const shots = [[name, (await browser.send("Page.captureScreenshot", { format: "png" })).data, full]];
  // One more look, dark at full width, with every fold open.
  if (name === "dark" && (await run("document.querySelectorAll('details:not([open])').length"))) {
    const tall = await run("(() => { for (const f of document.querySelectorAll('details')) f.open = true; return Math.ceil(document.body.getBoundingClientRect().height); })()");
    const open = Math.min(tall + 32, 16_000);
    await size(open);
    shots.push(["open", (await browser.send("Page.captureScreenshot", { format: "png" })).data, open]);
  }
  for (const [view, data, tall] of shots) await sheets(browser, view, data, outer, tall);
  return small;
}

const { made, row } = await pages().catch(moved);
const browser = await chrome();
const labels = [];
const files = [];
// Ends Chrome before check-card.py gives up on this program, which would leave Chrome running.
const watchdog = setTimeout(async () => {
  await browser.stop();
  process.stderr.write("Chrome did not finish drawing in time\n");
  process.exit(1);
}, 150_000);
let failed;
try {
  await browser.send("Page.enable");
  for (const each of made) {
    const small = await shoot(browser, each);
    // Light has the same sizes as dark, so each width of each drawing is listed once.
    if (!small.length || each.name.endsWith("light")) continue;
    const view = `${each.name.startsWith("row") ? "in the row " : ""}at ${each.width < 400 ? "phone" : "full"} width`;
    const words = [...new Set(small.map((label) => label.words))];
    const examples = words.slice(0, 4).map((w) => `"${w}"`);
    const least = Math.min(...small.map((label) => label.size));
    const count = words.length === 1 ? "1 label" : `${words.length} labels`;
    labels.push(`${view}: ${count}, down to ${least} px, such as ${examples.join(", ")}`);
  }
} catch (error) {
  failed = error;
} finally {
  clearTimeout(watchdog);
  await browser.stop();
}
if (failed?.moved) moved(failed);
if (failed) throw failed;
process.stdout.write(JSON.stringify({ row, labels, pictures: files }));
