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
      const s = document.getElementById("nb-status"), R = window.result;
      return `places search: "${(s && s.textContent) || ""}", nearby loaded: ${typeof nearby !== "undefined" && nearby ? nearby.list.length : "none"}, venues: ${R && R.venues ? R.venues.length : "none"}`;
    }).catch(() => "");
    await browser.close().catch(() => {});
    throw new Error("No place found near the meeting point; not saving a reel without one (" + why + ")");
  }
  // v2 reels start the video when the floods start (the page notes the time), so there are no still frames
  const marks = await page.evaluate(() => ({ go: +document.body.dataset.reelGo || 0, reveal: +document.body.dataset.reelReveal || 0, sfx: document.body.dataset.reelSfx || "" }));
  await page.waitForTimeout(args.style === "classic" ? 2500 : 600);
  const total = (Date.now() - started) / 1000;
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
