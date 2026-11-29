// node render.cjs [dossier_sortie] [--apercu]  → images PNG du plan 3D
const http = require("http"), fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
const DIR = __dirname, OUT = path.resolve(process.argv[2] || path.join(DIR, "frames"));
const apercu = process.argv.includes("--apercu");
fs.mkdirSync(OUT, { recursive: true });
const types = { ".js": "text/javascript", ".html": "text/html", ".jpg": "image/jpeg", ".png": "image/png" };
const srv = http.createServer((q, r) => {
  const f = path.join(DIR, decodeURIComponent(q.url.split("?")[0]));
  if (!f.startsWith(DIR) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { "Content-Type": types[path.extname(f)] || "application/octet-stream" }); fs.createReadStream(f).pipe(r);
}).listen(0, async () => {
  const b = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
  p.on("pageerror", (e) => { console.error(e.message); process.exit(1); });
  p.on("console", (m) => m.type() === "error" && console.error(m.text()));
  await p.goto(`http://127.0.0.1:${srv.address().port}/index.html`);
  await p.waitForFunction(() => window.renderFrame && window.ready);
  await p.evaluate(() => window.ready);
  const total = await p.evaluate(() => window.TOTAL);
  const list = apercu ? [0, 4, 8, 12, 16, 20, 24, 28, 31, 34] : [...Array(total).keys()];
  const t0 = Date.now();
  for (const n of list) {
    const d = await p.evaluate((k) => window.renderFrame(k), n);
    fs.writeFileSync(path.join(OUT, `cg_${String(n).padStart(3, "0")}.png`), Buffer.from(d.split(",")[1], "base64"));
    process.stdout.write(`\r  ${n + 1}/${total} (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
  }
  console.log(`\nOK ${list.length} images → ${OUT}`);
  await b.close(); srv.close();
});
