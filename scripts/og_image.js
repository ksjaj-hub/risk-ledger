// Draws the share preview docs/og.png (1200x630) from aids/world_map.json.
// Run from the repository root: node scripts/og_image.js
// Needs Playwright with Chromium. The map carries no counts or colours per
// region on purpose: counts change every day and the preview is cached.
const fs = require("fs"), path = require("path"), { chromium } = require("playwright");
const ROOT = path.join(__dirname, ".."), m = JSON.parse(fs.readFileSync(path.join(ROOT, "aids/world_map.json"), "utf8"));
const shade = { EU: "#30363f", AP: "#30363f", CN: "#1f232a", AM: "#1f232a" };
const paths = Object.entries(m.paths).map(([k, d]) => `<path d="${d}" fill="${shade[k] || "#262b33"}" stroke="#07080a" stroke-width=".6"/>`).join("");
const html = `<!doctype html><meta charset="utf-8"><style>
*{margin:0;box-sizing:border-box}body{width:1200px;height:630px;background:#07080a;color:#e9ebee;font-family:"Inter Display","Inter",sans-serif;position:relative;overflow:hidden}
.bar{position:absolute;top:0;left:0;right:0;height:6px;background:#e2a43a}
.k{position:absolute;left:72px;top:72px;font-size:28px;font-weight:700;letter-spacing:.14em;display:flex;align-items:center;gap:16px}.k i{width:14px;height:14px;background:#e2a43a}
h1{position:absolute;left:72px;top:150px;font-size:84px;line-height:1.02;font-weight:700;letter-spacing:-.02em}
p{position:absolute;left:72px;top:352px;width:560px;font-size:27px;line-height:1.42;color:#9da5ae}
svg{position:absolute;right:48px;top:150px;width:560px;height:auto}
.f{position:absolute;left:72px;right:72px;bottom:56px;border-top:1px solid #2b3139;padding-top:22px;display:flex;justify-content:space-between;font-size:21px;color:#9da5ae}.f b{color:#e9ebee;font-weight:600}
</style><div class="bar"></div><div class="k"><i></i>AFMX</div>
<svg viewBox="0 0 ${m.w} ${m.h}">${paths}</svg>
<h1>What is left<br>after the news.</h1>
<p>A public, dated record of event risks around the world: still open, or resolved.</p>
<div class="f"><b>Open · Resolved · Worsened</b><span>Written in advance · Tamper-evident · Free</span></div>`;
(async () => {
  const b = await chromium.launch(), pg = await b.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  await pg.setContent(html); await pg.screenshot({ path: path.join(ROOT, "docs/og.png") }); await b.close();
})();
