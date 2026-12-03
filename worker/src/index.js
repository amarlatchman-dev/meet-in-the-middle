/*
  Halfwise group plans API.

  One Durable Object per plan holds its members, votes and final choice. Plans delete
  themselves 7 days after creation. Only names and rounded locations are stored:
  no accounts, emails or IP addresses.

  Routes (JSON):
    POST   /plans                         create  -> { id, hostKey, memberId, memberKey }
    GET    /plans/:id[?v=N]               state (304-like {unchanged:true} when version N is current)
    POST   /plans/:id/members             join or add someone  -> { memberId, memberKey }
    PUT    /plans/:id/members/:mid        update name/location (that member's key, or host)
    DELETE /plans/:id/members/:mid        leave / remove (that member's key, or host)
    PUT    /plans/:id/settings            mode, goal, want, when (host)
    POST   /plans/:id/vote                { venue: {key,name,lat,lon,kind} | null }  (member)
    POST   /plans/:id/lock                { venue, when } or { venue: null } to unlock (host)
    PUT    /plans/:id/members/:mid        also { status: "in"|"out"|"omw"|"here"|null } (I'm in, can't, on my way, here)
  Locked plans stay until the day after the meetup (up to 90 days), not just 7 days.
  Link previews (HTML for chat apps, then on to the app):
    GET    /p/:id                         "📍 Venue · Fri 7:00 PM · 3 going", redirects to halfwise.app/#plan=:id
  Auth: header "Authorization: Bearer <memberKey or hostKey>".

  Accounts (optional "Sign in with Google"):
    POST   /auth/google      { credential }  Google ID token -> { token, user }
    POST   /auth/logout                      ends this session
    GET    /auth/config                      -> { google: clientId | null }
    GET    /me                               -> { user, data, version }
    PUT    /me/data          { data, version } save synced data (409 + current copy if out of date)
    GET    /me/export                        everything stored for the account
    DELETE /me                               delete the account and all its data
  Each account lives in its own Durable Object named by a hash of the Google user id.
  Session tokens are "<account>.<secret>"; only a SHA-256 hash of the secret is stored.
*/

const ALLOWED_ORIGINS = new Set([
  "https://halfwise.app", "https://www.halfwise.app", "https://amarlatchman-dev.github.io",
  "http://localhost:8123", "http://localhost:8124",
]);
const MAX_MEMBERS = 10;
const TTL_MS = 7 * 24 * 3600 * 1000;
const MAX_BODY = 8 * 1024;
const MAX_TTL_MS = 90 * 24 * 3600 * 1000;
const STATUSES = ["in", "out", "omw", "here"];
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
// "2026-12-05T19:00" (the group's local time) -> "Sat, Dec 5 · 7:00 PM"
function fmtWhen(w) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(w || "");
  if (!m) return "";
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  const day = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][d.getUTCDay()];
  const mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][+m[2] - 1];
  const h = +m[4], ap = h < 12 ? "AM" : "PM";
  return `${day}, ${mon} ${+m[3]} · ${h % 12 || 12}:${m[5]} ${ap}`;
}
// Link preview for chat apps: the plan's place and time, then on to the app
function previewPage(id, p) {
  const app = `https://halfwise.app/#plan=${id}`;
  let title = "Join our group plan on Halfwise", desc = "Add where you're coming from and vote on where we go. Free, no sign-up.";
  if (p && p.locked) {
    const going = p.members.filter((m) => m.status && m.status !== "out").length;
    title = `📍 ${p.locked.venue.name}${p.locked.when ? " · " + fmtWhen(p.locked.when) : ""}`;
    desc = `${going ? going + " going" : "Confirmed spot"}${p.members.length ? ": " + p.members.map((m) => m.name + (m.status && m.status !== "out" ? " ✓" : "")).join(", ") : ""}. Tap for directions, your leave-at time and to say you're in.`;
  } else if (p && p.members.length) {
    desc = `${p.members.map((m) => m.name).join(", ")} ${p.members.length > 1 ? "have" : "has"} joined. Add where you're coming from and vote on where we go.`;
  } else if (!p) {
    title = "Halfwise: find the fair place to meet"; desc = "This group plan has ended. Start a new one at halfwise.app.";
  }
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title>
<meta name="description" content="${esc(desc)}">
<meta property="og:site_name" content="Halfwise"><meta property="og:type" content="website">
<meta property="og:title" content="${esc(title)}"><meta property="og:description" content="${esc(desc)}">
<meta property="og:url" content="https://api.halfwise.app/p/${id}">
<meta property="og:image" content="https://halfwise.app/og.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="${esc(title)}"><meta name="twitter:description" content="${esc(desc)}">
<meta http-equiv="refresh" content="0;url=${app}"><link rel="canonical" href="${app}">
</head><body style="font-family:system-ui,sans-serif;background:#0f1412;color:#eee;padding:24px">
<p>${esc(title)}</p><p><a style="color:#b8f24a" href="${app}">Open the plan in Halfwise</a></p>
<script>location.replace(${JSON.stringify(app)})</script></body></html>`;
  return new Response(html, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=60" } });
}

const json = (data, status, origin) => new Response(JSON.stringify(data), {
  status: status || 200,
  headers: {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    ...(origin ? { "access-control-allow-origin": origin, "vary": "Origin" } : {}),
  },
});
const randId = (bytes) => {
  const b = crypto.getRandomValues(new Uint8Array(bytes));
  return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
};
const str = (v, max) => (typeof v === "string" ? v.replace(/[\u0000-\u001f\u007f]/g, "").trim().slice(0, max) : "");
const coord = (v, lim) => (typeof v === "number" && isFinite(v) && Math.abs(v) <= lim ? Math.round(v * 1e4) / 1e4 : null);
const cleanVenue = (v) => {
  if (!v || typeof v !== "object") return null;
  const lat = coord(v.lat, 85), lon = coord(v.lon, 180), key = str(v.key, 120), name = str(v.name, 80);
  return lat == null || lon == null || !key || !name ? null : { key, name, lat, lon, kind: str(v.kind, 80) };
};
const SETTINGS = {
  mode: (v) => (["drive", "transit", "bike", "walk"].includes(v) ? v : undefined),
  goal: (v) => (["fair", "balanced", "total"].includes(v) ? v : undefined),
  want: (v) => (["any", "food", "drinks", "coffee", "activity", "free"].includes(v) ? v : undefined),
  when: (v) => (typeof v === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(v) ? v : undefined),
};

// Hourly backup for the social posting workflow: GitHub's own schedule often
// starts runs hours late or skips them. Off unless the GH_DISPATCH_TOKEN secret
// (a GitHub token allowed to run this repo's Actions) is set.
async function dispatchSocial(env) {
  if (!env.GH_DISPATCH_TOKEN) return;
  const r = await fetch("https://api.github.com/repos/amarlatchman-dev/meet-in-the-middle/actions/workflows/daily-social.yml/dispatches", {
    method: "POST",
    headers: {
      authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`, accept: "application/vnd.github+json",
      "content-type": "application/json", "user-agent": "halfwise-api-cron",
    },
    body: JSON.stringify({ ref: "main", inputs: { scheduled: "true" } }),
  });
  if (!r.ok) console.log(`social dispatch failed: ${r.status} ${(await r.text()).slice(0, 200)}`);
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(dispatchSocial(env));
  },

  async fetch(req, env) {
    const origin = req.headers.get("origin");
    const okOrigin = origin && ALLOWED_ORIGINS.has(origin) ? origin : null;
    if (req.method === "OPTIONS") {
      return new Response(null, { status: okOrigin ? 204 : 403, headers: okOrigin ? {
        "access-control-allow-origin": okOrigin, "access-control-allow-methods": "GET, POST, PUT, DELETE",
        "access-control-allow-headers": "content-type, authorization", "access-control-max-age": "86400", "vary": "Origin",
      } : {} });
    }
    if (origin && !okOrigin) return json({ error: "origin not allowed" }, 403);
    const url = new URL(req.url);
    if (url.pathname === "/" || url.pathname === "/health") return json({ ok: true, service: "halfwise-api" }, 200, okOrigin);
    const pv = req.method === "GET" && url.pathname.match(/^\/p\/([A-Za-z0-9_-]{22})$/);
    if (pv) {
      const r = await env.PLAN.get(env.PLAN.idFromName(pv[1])).fetch(new Request(`https://plan/${pv[1]}`));
      return previewPage(pv[1], r.ok ? await r.json() : null);
    }

    // rate limits per client IP (kept only in memory-backed counters, never stored with plans)
    const ip = req.headers.get("cf-connecting-ip") || "local";
    const isWrite = req.method !== "GET";
    const isCreate = req.method === "POST" && url.pathname === "/plans";
    const lim = env.LIMITER.get(env.LIMITER.idFromName(ip));
    const verdict = await (await lim.fetch("https://limiter/", { method: "POST", body: JSON.stringify({ write: isWrite, create: isCreate }) })).json();
    if (!verdict.ok) return json({ error: "Too many requests. Wait a minute and try again." }, 429, okOrigin);

    if (isWrite) {
      const len = +(req.headers.get("content-length") || 0);
      if (len > MAX_BODY) return json({ error: "request too large" }, 413, okOrigin);
    }
    if (url.pathname.startsWith("/auth/") || url.pathname === "/me" || url.pathname.startsWith("/me/")) {
      return withCors(await accounts(req, env, url), okOrigin);
    }
    const m = url.pathname.match(/^\/plans(?:\/([A-Za-z0-9_-]{22}))?(\/.*)?$/);
    if (!m) return json({ error: "not found" }, 404, okOrigin);
    let id = m[1];
    if (!id) {
      if (!isCreate) return json({ error: "not found" }, 404, okOrigin);
      id = randId(16);
    }
    const stub = env.PLAN.get(env.PLAN.idFromName(id));
    const fwd = new Request(`https://plan/${id}${m[2] || ""}${url.search}`, {
      method: req.method, headers: { authorization: req.headers.get("authorization") || "", "x-create": isCreate ? "1" : "" },
      body: isWrite ? (await req.text()).slice(0, MAX_BODY) : undefined,
    });
    const res = await stub.fetch(fwd);
    const out = new Response(res.body, res);
    if (okOrigin) { out.headers.set("access-control-allow-origin", okOrigin); out.headers.set("vary", "Origin"); }
    return out;
  },
};

function withCors(res, origin) {
  const out = new Response(res.body, res);
  if (origin) { out.headers.set("access-control-allow-origin", origin); out.headers.set("vary", "Origin"); }
  out.headers.set("cache-control", "no-store");
  return out;
}
const b64url = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const fromB64url = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), (c) => c.charCodeAt(0));
const sha256 = async (text) => b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));

// Google's signing keys, cached in memory for an hour
let jwksCache = { at: 0, keys: [] };
async function googleKeys(env) {
  // local testing only: wrangler dev --var ALLOW_TEST_KEYS:1 --var TEST_JWKS:'{...}'
  if (env && env.ALLOW_TEST_KEYS === "1" && env.TEST_JWKS) return JSON.parse(env.TEST_JWKS).keys;
  if (Date.now() - jwksCache.at < 3600e3 && jwksCache.keys.length) return jwksCache.keys;
  const r = await fetch("https://www.googleapis.com/oauth2/v3/certs");
  if (!r.ok) throw new Error("could not load Google keys");
  jwksCache = { at: Date.now(), keys: (await r.json()).keys || [] };
  return jwksCache.keys;
}
// Verify a Google ID token (RS256) and return its claims, or throw
async function verifyGoogle(token, clientId, env) {
  const parts = String(token || "").split(".");
  if (parts.length !== 3) throw new Error("bad token");
  const header = JSON.parse(new TextDecoder().decode(fromB64url(parts[0])));
  const claims = JSON.parse(new TextDecoder().decode(fromB64url(parts[1])));
  if (header.alg !== "RS256") throw new Error("bad algorithm");
  const jwk = (await googleKeys(env)).find((k) => k.kid === header.kid);
  if (!jwk) throw new Error("unknown key");
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const ok = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, fromB64url(parts[2]), new TextEncoder().encode(parts[0] + "." + parts[1]));
  if (!ok) throw new Error("bad signature");
  if (!["accounts.google.com", "https://accounts.google.com"].includes(claims.iss)) throw new Error("bad issuer");
  if (claims.aud !== clientId) throw new Error("wrong app");
  if (!claims.exp || claims.exp * 1000 < Date.now()) throw new Error("expired");
  if (!claims.sub) throw new Error("no user");
  return claims;
}
async function accounts(req, env, url) {
  const j = (d, st) => Response.json(d, { status: st || 200 });
  if (url.pathname === "/auth/config") return j({ google: env.GOOGLE_CLIENT_ID || null });
  if (!env.GOOGLE_CLIENT_ID) return j({ error: "Sign-in isn't set up yet." }, 503);
  if (url.pathname === "/auth/google" && req.method === "POST") {
    const body = await req.json().catch(() => ({}));
    let c;
    try { c = await verifyGoogle(body.credential, env.GOOGLE_CLIENT_ID, env); }
    catch (e) { return j({ error: "Google sign-in couldn't be verified. Try again." }, 401); }
    const acct = await sha256("google:" + c.sub);
    const stub = env.USER.get(env.USER.idFromName(acct));
    return stub.fetch("https://user/login", { method: "POST", body: JSON.stringify({ acct, name: str(c.name || c.given_name, 60), email: str(c.email, 120) }) });
  }
  const tok = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
  const dot = tok.indexOf(".");
  if (dot < 20) return j({ error: "Please sign in again." }, 401);
  const acct = tok.slice(0, dot);
  if (!/^[A-Za-z0-9_-]{43}$/.test(acct)) return j({ error: "Please sign in again." }, 401);
  const stub = env.USER.get(env.USER.idFromName(acct));
  return stub.fetch(new Request("https://user" + url.pathname, { method: req.method, headers: { authorization: tok }, body: req.method === "GET" || req.method === "DELETE" ? undefined : (await req.text()).slice(0, 70 * 1024) }));
}

// One account: profile, synced data (opaque JSON up to 64 KB) and hashed session secrets
const SESSION_DAYS = 180, MAX_DATA = 64 * 1024, MAX_SESSIONS = 20;
export class User {
  constructor(state) { this.state = state; }
  async fetch(req) {
    const url = new URL(req.url), j = (d, st) => Response.json(d, { status: st || 200 });
    let u = await this.state.storage.get("user");
    if (url.pathname === "/login" && req.method === "POST") {
      const b = await req.json();
      const now = Date.now();
      if (!u) u = { acct: b.acct, created: now, data: null, version: 0, sessions: [] };
      u.name = b.name; u.email = b.email; u.lastLogin = now;
      const secret = b64url(crypto.getRandomValues(new Uint8Array(32)));
      u.sessions = u.sessions.filter((x) => x.exp > now).slice(-(MAX_SESSIONS - 1));
      u.sessions.push({ h: await sha256(secret), exp: now + SESSION_DAYS * 864e5, created: now });
      await this.state.storage.put("user", u);
      return j({ token: `${u.acct}.${secret}`, user: { name: u.name, email: u.email }, data: u.data ? JSON.parse(u.data) : null, version: u.version });
    }
    if (!u) return j({ error: "Please sign in again." }, 401);
    const tok = req.headers.get("authorization") || "", secret = tok.slice(tok.indexOf(".") + 1);
    const h = await sha256(secret), sess = u.sessions.find((x) => x.h === h && x.exp > Date.now());
    if (!sess) return j({ error: "Please sign in again." }, 401);
    if (url.pathname === "/auth/logout" && req.method === "POST") {
      u.sessions = u.sessions.filter((x) => x !== sess); await this.state.storage.put("user", u); return j({ ok: true });
    }
    if (url.pathname === "/me" && req.method === "GET") {
      return j({ user: { name: u.name, email: u.email }, data: u.data ? JSON.parse(u.data) : null, version: u.version });
    }
    if (url.pathname === "/me/data" && req.method === "PUT") {
      const b = await req.json().catch(() => null);
      if (!b || typeof b.data !== "object" || b.data === null) return j({ error: "invalid data" }, 400);
      if (b.version !== u.version) return j({ error: "out of date", data: u.data ? JSON.parse(u.data) : null, version: u.version }, 409);
      const text = JSON.stringify(b.data);
      if (text.length > MAX_DATA) return j({ error: "Too much saved data. Remove some saved groups or places." }, 413);
      u.data = text; u.version++; u.updated = Date.now();
      await this.state.storage.put("user", u);
      return j({ version: u.version });
    }
    if (url.pathname === "/me/export" && req.method === "GET") {
      return j({ exported: new Date().toISOString(), profile: { name: u.name, email: u.email, created: new Date(u.created).toISOString() },
        data: u.data ? JSON.parse(u.data) : null, activeSessions: u.sessions.filter((x) => x.exp > Date.now()).length });
    }
    if (url.pathname === "/me" && req.method === "DELETE") {
      await this.state.storage.deleteAll(); return j({ deleted: true });
    }
    return j({ error: "not found" }, 404);
  }
}

// Simple fixed-window counters per IP: 240 requests/min, 60 writes/min, 20 new plans/hour.
export class Limiter {
  constructor(state) { this.state = state; this.win = {}; }
  async fetch(req) {
    const { write, create } = await req.json();
    const now = Date.now(), min = Math.floor(now / 60000), hour = Math.floor(now / 3600000);
    const bump = (k, w, max) => { const key = `${k}:${w}`; this.win[key] = (this.win[key] || 0) + 1; return this.win[key] <= max; };
    for (const k of Object.keys(this.win)) { const w = +k.split(":")[1]; if (w < min - 1 && w < hour - 1) delete this.win[k]; }
    const ok = bump("all", min, 240) && (!write || bump("w", min, 60)) && (!create || bump("c", hour, 20));
    return Response.json({ ok });
  }
}

export class Plan {
  constructor(state) { this.state = state; this.plan = null; }
  async load() { if (!this.plan) this.plan = (await this.state.storage.get("plan")) || null; return this.plan; }
  async save() { this.plan.version++; this.plan.updated = Date.now(); await this.state.storage.put("plan", this.plan); }
  async alarm() { await this.state.storage.deleteAll(); this.plan = null; }
  // public view: never includes keys
  view() {
    const p = this.plan;
    return { id: p.id, version: p.version, created: p.created, expires: p.expires || p.created + TTL_MS, settings: p.settings,
      members: p.members.map(({ key, ...m }) => m), votes: p.votes, venues: p.venues, locked: p.locked };
  }
  who(req) {
    const tok = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    if (!tok) return {};
    if (tok === this.plan.hostKey) return { host: true };
    const m = this.plan.members.find((x) => x.key === tok);
    return m ? { member: m } : {};
  }
  async fetch(req) {
    const url = new URL(req.url);
    const parts = url.pathname.split("/").filter(Boolean); // [id, ...rest]
    const id = parts[0], rest = parts.slice(1);
    const body = req.method === "GET" || req.method === "DELETE" ? {} : await req.json().catch(() => null);
    if (body === null) return Response.json({ error: "invalid JSON" }, { status: 400 });

    if (req.headers.get("x-create") === "1") {
      if (await this.load()) return Response.json({ error: "try again" }, { status: 409 });
      const now = Date.now();
      this.plan = { id, version: 0, created: now, hostKey: randId(24), settings: {}, members: [], votes: {}, venues: [], locked: null };
      for (const [k, f] of Object.entries(SETTINGS)) { const v = f(body.settings && body.settings[k]); if (v !== undefined) this.plan.settings[k] = v; }
      await this.state.storage.setAlarm(now + TTL_MS);
      await this.save();
      return Response.json({ id, hostKey: this.plan.hostKey, plan: this.view() }, { status: 201 });
    }
    if (!(await this.load())) return Response.json({ error: "This plan has expired or doesn't exist." }, { status: 404 });
    const p = this.plan, who = this.who(req);

    if (req.method === "GET" && rest.length === 0) {
      const v = +url.searchParams.get("v");
      if (v && v === p.version) return Response.json({ unchanged: true, version: p.version });
      return Response.json(this.view());
    }
    if (rest[0] === "members" && req.method === "POST" && rest.length === 1) {
      if (p.members.length >= MAX_MEMBERS) return Response.json({ error: "This plan already has 10 people." }, { status: 409 });
      const m = { id: randId(9), key: randId(24), name: str(body.name, 40) || "Friend", lat: coord(body.lat, 85), lon: coord(body.lon, 180), label: str(body.label, 80) };
      p.members.push(m); await this.save();
      return Response.json({ memberId: m.id, memberKey: m.key, plan: this.view() }, { status: 201 });
    }
    if (rest[0] === "members" && rest[1]) {
      const m = p.members.find((x) => x.id === rest[1]);
      if (!m) return Response.json({ error: "not found" }, { status: 404 });
      if (!who.host && who.member !== m) return Response.json({ error: "not allowed" }, { status: 403 });
      if (req.method === "DELETE") {
        p.members = p.members.filter((x) => x !== m); delete p.votes[m.id];
      } else if (req.method === "PUT") {
        if ("name" in body) m.name = str(body.name, 40) || m.name;
        if ("label" in body) m.label = str(body.label, 80);
        if ("lat" in body || "lon" in body) { const la = coord(body.lat, 85), lo = coord(body.lon, 180); if (la != null && lo != null) { m.lat = la; m.lon = lo; } }
        if ("status" in body) {
          if (body.status === null) { delete m.status; delete m.statusAt; }
          else if (STATUSES.includes(body.status)) { m.status = body.status; m.statusAt = Date.now(); }
        }
      } else return Response.json({ error: "not found" }, { status: 404 });
      await this.save(); return Response.json(this.view());
    }
    if (rest[0] === "settings" && req.method === "PUT") {
      if (!who.host) return Response.json({ error: "Only the host can change this." }, { status: 403 });
      for (const [k, f] of Object.entries(SETTINGS)) { const v = f(body[k]); if (v !== undefined) p.settings[k] = v; }
      await this.save(); return Response.json(this.view());
    }
    if (rest[0] === "vote" && req.method === "POST") {
      if (!who.member) return Response.json({ error: "Join the plan to vote." }, { status: 403 });
      const v = cleanVenue(body.venue);
      if (!v) delete p.votes[who.member.id];
      else {
        p.votes[who.member.id] = v.key;
        if (!p.venues.some((x) => x.key === v.key)) { p.venues.push(v); if (p.venues.length > 20) p.venues.shift(); }
      }
      await this.save(); return Response.json(this.view());
    }
    if (rest[0] === "lock" && req.method === "POST") {
      if (!who.host) return Response.json({ error: "Only the host can lock the plan." }, { status: 403 });
      const v = body.venue === null ? null : cleanVenue(body.venue);
      if (body.venue !== null && !v) return Response.json({ error: "invalid venue" }, { status: 400 });
      const before = p.locked;
      p.locked = v ? { venue: v, when: SETTINGS.when(body.when) || p.settings.when || null, at: Date.now() } : null;
      // a new place or time needs everyone to confirm again
      if (!p.locked || !before || before.venue.key !== p.locked.venue.key || before.when !== p.locked.when) {
        for (const m of p.members) { delete m.status; delete m.statusAt; }
      }
      // keep a locked plan until the day after the meetup ("when" is local time, so allow for any timezone)
      if (p.locked && p.locked.when) {
        const end = Date.parse(p.locked.when + ":00Z") + 38 * 3600 * 1000;
        const exp = Math.min(p.created + MAX_TTL_MS, Math.max(p.created + TTL_MS, end));
        if (exp > (p.expires || p.created + TTL_MS)) { p.expires = exp; await this.state.storage.setAlarm(exp); }
      }
      await this.save(); return Response.json(this.view());
    }
    return Response.json({ error: "not found" }, { status: 404 });
  }
}
