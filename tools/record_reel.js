#!/usr/bin/env node
// Copyright (c) 2026 Amar Latchman. All rights reserved. Proprietary; see LICENSE.
/*
  Record a vertical (1080x1920) Halfwise reel as an MP4, ready for Instagram Reels,
  Facebook Reels and YouTube Shorts.

  Needs Node, Playwright (npm i playwright && npx playwright install chromium) and ffmpeg.

  Example:
    node tools/record_reel.js \
      --people "Maya@43.5933,-79.6441|Jordan@43.7757,-79.2578|Leah@43.8255,-79.5385|Omar@43.6383,-79.4201" \
      --city "Greater Toronto Area" --mode drive --goal fair --out toronto.mp4

  Options:
    --people  "Name@lat,lon|Name@lat,lon|..."  (2 to 10 people)
    --city    subtitle shown under "Where should N friends meet?"
    --place   name to show for the meeting spot (otherwise looked up automatically)
    --mode    drive | transit | bike | walk     (default drive)
    --goal    fair | balanced | total            (default fair)
    --want    any | food | drinks | coffee | activity | free   (what the group is looking for)
    --feature venue | top5 | plan | vote | leave | compare | open | parking | free | mode   (what the ending shows)
    --when    meeting time, "HH:MM" (next occurrence) or "YYYY-MM-DDTHH:MM"
    --format  fair | guess | unfair              (v2 reels: plain, guess-the-spot, or usual spot vs fair spot)
    --hook    big opening line (v2 reels), e.g. "The friend who lives furthest always picks 😤"
    --hook2   line shown at the reveal (optional)
    --style   v2 (default) | v3 | classic        (v3 = group chat hook + route draw; classic = the original longer reel)
    --noun    v3 payoff word, e.g. brunch -> "brunch, halfway." (default from --want)
    --chat    v3 chat lines, "Name: text|Name: text" (default: generated from the names)
    --avoid   places to leave out, "Name|Name" (e.g. ones reported closed)
    --credit  v3 end card credit, e.g. @name -> "made for @name's crew"
    --url     site to record                     (default https://halfwise.app/)
    --out     output file                        (default reel.mp4)
    --cover-title  headline for an automatic cover (also saves <out>.cover.jpg, 1080x1920)
    --cover-city   city tag on the cover (default --city)
*/
const { chromium } = require("playwright");
const { execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const args = {};
for (let i = 2; i < process.argv.length; i += 2) args[process.argv[i].replace(/^--/, "")] = process.argv[i + 1];
const people = (args.people || "").split("|").filter(Boolean).map((s) => {
  const [name, ll] = s.split("@");
  const [lat, lon] = ll.split(",").map(Number);
  return [name.trim(), lat, lon, ""];
});
if (people.length < 2) { console.error("Give at least two people with --people"); process.exit(1); }

const b64 = (str) => Buffer.from(str, "utf8").toString("base64").replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
let when = args.when || "";
if (/^\d{1,2}:\d{2}$/.test(when)) { // next occurrence of that clock time
  const [h, m] = when.split(":").map(Number), d = new Date(); d.setHours(h, m, 0, 0);
  if (d < new Date()) d.setDate(d.getDate() + 1);
  const p2 = (n) => String(n).padStart(2, "0");
  when = `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(h)}:${p2(m)}`;
}
const group = { v: 1, p: people, m: args.mode || "drive", g: args.goal || "fair", w: args.want || "any", ...(when ? { t: when } : {}) };
const base = args.url || "https://halfwise.app/";
const qs = new URLSearchParams({ reel: "1" });
if (args.city) qs.set("city", args.city);
if (args.place) qs.set("place", args.place);
if (args.feature) qs.set("feature", args.feature);
for (const k of ["format", "hook", "hook2", "style", "noun", "chat", "credit", "avoid"]) if (args[k]) qs.set(k, args[k]);
const url = `${base}?${qs}#g=${b64(JSON.stringify(group))}`;
const out = path.resolve(args.out || "reel.mp4");

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "reel-"));
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1080, height: 1920 }, recordVideo: { dir, size: { width: 1080, height: 1920 } } });
  if (args.leaflet) { // offline testing only: serve Leaflet from a local copy
    const js = fs.readFileSync(path.join(args.leaflet, "leaflet.js")), css = fs.readFileSync(path.join(args.leaflet, "leaflet.css"));
    await ctx.route(/leaflet\.min\.css$/, (r) => r.fulfill({ body: css, contentType: "text/css" }));
    await ctx.route(/leaflet\.js$/, (r) => r.fulfill({ body: js, contentType: "application/javascript" }));
  }
  if (!/^https:\/\/(www\.)?halfwise\.app\//.test(url)) {
    // A local copy of the site (test runs) isn't allowed to read the pre-built places on
    // tiles.halfwise.app (CORS), so it fell back to the busy public servers. Fetch them here instead.
    await ctx.route(/^https:\/\/tiles\.halfwise\.app\//, async (r) => {
      try {
        const resp = await r.fetch();
        await r.fulfill({ response: resp, headers: { ...resp.headers(), "access-control-allow-origin": "*" } });
      } catch (e) { await r.abort().catch(() => {}); }
    });
  }
  const page = await ctx.newPage();
  const started = Date.now(); // recording starts with the page
  page.on("pageerror", (e) => console.error("page error:", e.message));
  await page.goto(url);
  try {
    await page.waitForFunction(() => document.body.dataset.reelDone === "1", null, { timeout: 120000 });
  } catch (e) { // say where it got stuck
    const st = await Promise.race([
      page.evaluate(() => ({ status: (document.getElementById("status") || {}).textContent, venues: typeof result !== "undefined" && result && result.venues ? result.venues.length : null, go: document.body.dataset.reelGo || "" })).catch(() => ({})),
      new Promise((r) => setTimeout(() => r({ note: "page not responding" }), 5000)),
    ]);
    console.error("Reel didn't finish:", JSON.stringify(st));
    await browser.close().catch(() => {});
    throw e;
  }
  // a reel ending on an empty pin ("meet near the 407") gets roasted: fail, so the poster retries or moves on
  if (await page.evaluate(() => document.body.dataset.reelNoVenue === "1")) {
    const why = await page.evaluate(() => {
      const s = document.getElementById("nb-status"), R = typeof result !== "undefined" ? result : null;
      return `places search: "${(s && s.textContent) || ""}", nearby loaded: ${typeof nearby !== "undefined" && nearby ? nearby.list.length : "none"}, venues: ${R && R.venues ? R.venues.length : "none"}`;
    }).catch(() => "");
    await browser.close().catch(() => {});
    throw new Error("No place found near the meeting point; not saving a reel without one (" + why + ")");
  }
  // v2 reels start the video when the floods start (the page notes the time), so there are no still frames
  const marks = await page.evaluate(() => ({ go: +document.body.dataset.reelGo || 0, reveal: +document.body.dataset.reelReveal || 0, sfx: document.body.dataset.reelSfx || "" }));
  await page.waitForTimeout(args.style === "classic" ? 2500 : 600);
  const total = (Date.now() - started) / 1000;
  // the cover is made after the reel's end time, so none of this shows in the video
  if (args["cover-title"]) await makeCover(page, ctx, out + ".cover.jpg").catch((e) => console.error("Cover not made:", e.message));
  const video = page.video();
  await ctx.close(); await browser.close();
  const webm = await video.path();
  const startAt = marks.go ? Math.max(0.8, (marks.go - started) / 1000 - 0.1) : 0.8;
  // when the reveal happens in the finished video, for lining up a sound effect
  // when the reveal and each sound-effect cue happen in the finished video
  const at = (ms) => Math.round(((ms - started) / 1000 - startAt) * 1000) / 1000;
  const sfx = marks.sfx.split(",").filter(Boolean).map((x) => { const [kind, ms] = x.split("@"); return { kind, t: at(+ms) }; }).filter((x) => x.t >= 0);
  fs.writeFileSync(out + ".json", JSON.stringify({ ...(marks.reveal ? { reveal: Math.max(0, at(marks.reveal)) } : {}), sfx }));
  // skip the loading part, then encode H.264 at 30 fps for the social apps
  execFileSync("ffmpeg", ["-v", "error", "-y", "-ss", String(startAt), "-i", webm, "-t", String(Math.max(5, total - startAt)),
    "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium", "-movflags", "+faststart", out]);
  fs.rmSync(dir, { recursive: true, force: true });
  console.log(`Saved ${out} (${total.toFixed(1)} s)`);
})().catch((e) => { console.error(e); process.exit(1); });

/* ---------------- automatic cover ----------------
   The reel's own map (routes meeting at the pin, overlays hidden), framed in the lower half,
   with the city tag, the hook as a big headline (its last phrase in gold italic) and the footer,
   in the same layout as the covers Dot designed (design/delivered/23-reel-covers-2). */
function splitHook(h) {
  h = h.replace(/(^|\s)'([^']+)'(?=[\s.,!?:]|$)/g, "$1\u201c$2\u201d").replace(/'/g, "\u2019").replace(/"([^"]*)"/g, "\u201c$1\u201d").trim();
  const c = h.indexOf(": ");
  if (c > 0) return [h.slice(0, c + 1), h.slice(c + 2)];
  const sent = h.match(/[^.!?]+[.!?]+/g);
  if (sent && sent.length > 1) return [sent.slice(0, -1).join("").trim(), sent[sent.length - 1].trim()];
  const w = h.split(" "), n = w.length > 6 ? 3 : 2;
  return [w.slice(0, -n).join(" "), w.slice(-n).join(" ")];
}
async function makeCover(page, ctx, file) {
  await page.evaluate(() => {
    const st = document.createElement("style");
    st.textContent = "#hud,.reel-card,.endcard,.reel-brand,.leaflet-tooltip,.leaflet-flood-pane,.vpin,[id^='v3-'],[id^='v2-']{display:none!important}" +
      ".leaflet-routes-pane path{stroke-width:6px!important;stroke-opacity:1!important}" +
      ".leaflet-tile-pane{opacity:1!important;filter:sepia(.8) hue-rotate(170deg) saturate(1.5) brightness(.8) contrast(1.7)}"; // the navy tint of the designed covers
    document.head.appendChild(st);
    try { if (result && result.meetLL && typeof showMeetMarker === "function") showMeetMarker(); } catch (e) {}
    try { if (!routeLayers.length && typeof startRoutes === "function") startRoutes(); } catch (e) {}
    const pts = people.map((q) => [q.lat, q.lon]);
    if (result && result.meetLL) pts.push(result.meetLL);
    map.options.zoomSnap = 0.05; // fill the space exactly, not the next whole zoom level down
    map.fitBounds(L.latLngBounds(pts), { paddingTopLeft: [110, 840], paddingBottomRight: [110, 580], animate: false });
  });
  await page.waitForTimeout(4000); // routes finish drawing, tiles load
  await page.evaluate(() => document.querySelectorAll(".leaflet-routes-pane path").forEach((el) => {
    const c = el.getAttribute("stroke"); if (c) el.style.filter = `drop-shadow(0 0 6px ${c})`; // glow in each route's colour
  }));
  await page.waitForTimeout(300);
  const bg = (await page.screenshot({ type: "jpeg", quality: 92 })).toString("base64");
  const icon = fs.readFileSync(path.join(__dirname, "..", "icon.svg")).toString("base64");
  const [lead, gold] = splitHook(args["cover-title"]);
  const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const cp = await ctx.newPage();
  await cp.setViewportSize({ width: 1080, height: 1920 });
  await cp.setContent(`<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@700&family=JetBrains+Mono:wght@500&family=Instrument+Serif:ital@1&display=block">
<style>
body{margin:0;width:1080px;height:1920px;position:relative;overflow:hidden;background:#05080b}
.map{position:absolute;inset:0;background:url(data:image/jpeg;base64,${bg}) center/cover}
.shade{position:absolute;inset:0;background:linear-gradient(180deg,#05080b 0%,rgba(5,8,11,.94) 24%,rgba(5,8,11,.55) 38%,rgba(5,8,11,0) 50%,rgba(5,8,11,0) 68%,rgba(5,8,11,.8) 76%,#05080b 84%)}
.wrap{position:absolute;left:84px;right:76px;top:268px}
.tag{display:inline-flex;align-items:center;gap:12px;font:500 26px 'JetBrains Mono',monospace;letter-spacing:.1em;color:#ffd34d;padding:10px 20px;border:2px solid rgba(255,255,255,.14);border-radius:999px;background:rgba(14,20,26,.85)}
.tag i{width:9px;height:9px;border-radius:50%;background:#ffd34d}
h1{margin:30px 0 0;font:700 var(--fs)/1.08 'Space Grotesk',sans-serif;color:#f2f5f7;letter-spacing:-.015em;text-wrap:balance}
h1 em{display:block;font:italic 400 calc(var(--fs)*1.14)/1.02 'Instrument Serif',serif;color:#ffd34d;letter-spacing:0;margin-top:.04em;text-wrap:balance}
.credit{position:absolute;right:84px;top:1408px;font:500 15px 'JetBrains Mono',monospace;color:rgba(207,216,221,.55)}
.foot{position:absolute;left:84px;right:84px;top:1440px;display:flex;justify-content:space-between;align-items:center;border-top:2px solid rgba(255,255,255,.1);padding-top:26px;font:500 30px 'JetBrains Mono',monospace;color:#cfd8dd}
.brand{display:flex;gap:14px;align-items:center;font:700 36px 'Space Grotesk',sans-serif;color:#fff}.brand img{width:46px;height:46px}.brand b{color:#ffd34d}
</style></head><body><div class="map"></div><div class="shade"></div>
<div class="wrap"><span class="tag"><i></i>${esc((args["cover-city"] || args.city || "").toUpperCase())}</span><h1 id="h">${esc(lead)}<em>${esc(gold)}</em></h1></div>
<div class="credit">Basemap © Esri · Roads © OpenStreetMap contributors</div>
<div class="foot"><span class="brand"><img src="data:image/svg+xml;base64,${icon}"><span>Half<b>wise</b></span></span><span>halfwise.app</span></div>
</body></html>`, { waitUntil: "networkidle" });
  await cp.evaluate(async () => {
    await document.fonts.ready;
    const h = document.getElementById("h");
    for (let fs = 112; fs >= 64; fs -= 4) { // as big as fits: above the map, no word wider than the page
      h.style.setProperty("--fs", fs + "px");
      if (h.offsetHeight <= 470 && h.scrollWidth <= h.clientWidth + 1) break;
    }
  });
  await cp.screenshot({ path: file, type: "jpeg", quality: 90 });
  await cp.close();
  console.log("Cover saved: " + file);
}

