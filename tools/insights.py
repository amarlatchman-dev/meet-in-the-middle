#!/usr/bin/env python3
# Copyright (c) 2026 Amar Latchman. All rights reserved. Proprietary; see LICENSE.
"""
Weekly report on how the Instagram reels are doing, by format and by city group.

Reads the last 50 Instagram posts and their insights through the Meta Graph API, matches
them to social/posted.json (format, category), and writes social/insights.md (also shown
as the GitHub Actions job summary).

Environment: META_TOKEN (required), PAGE_ID (optional)
"""
import datetime as dt
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from post_daily import ROOT, LOG, g, find_accounts  # noqa: E402

# tried in order: newer API versions renamed some metrics
METRIC_SETS = [
    "views,reach,saved,shares,likes,comments,total_interactions,ig_reels_avg_watch_time",
    "reach,saved,shares,likes,comments,total_interactions,ig_reels_avg_watch_time",
    "reach,saved,shares,likes,comments,total_interactions",
    "reach,saved,likes,comments",
]


ERRORS = []


def insights(media_id, token):
    for metrics in METRIC_SETS:
        try:
            d = g("GET", f"{media_id}/insights", access_token=token, metric=metrics)["data"]
            return {x["name"]: (x.get("values") or [{}])[0].get("value", x.get("total_value", {}).get("value", 0)) or 0 for x in d}
        except RuntimeError as ex:
            ERRORS.append(str(ex)[:400])
    return {}


GOAT = "https://halfwise.goatcounter.com/api/v0"


def goat(path, **params):
    import urllib.error
    import urllib.parse
    import urllib.request
    url = f"{GOAT}/{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {os.environ['GOATCOUNTER_TOKEN']}",
                                               "Content-Type": "application/json", "User-Agent": "halfwise-report/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as ex:  # GoatCounter explains errors in the body
        raise RuntimeError(f"{path}: HTTP {ex.code} {ex.read()[:300].decode('utf8', 'replace')}") from None


SOURCES = ["Instagram", "Google", "Facebook", "Other search", "Other social", "Halfwise links", "Direct / unknown", "Other"]


def source_of(name):
    """Group a GoatCounter referrer into a source."""
    n = (name or "").lower()
    if not n or "direct" in n or "unknown" in n:
        return "Direct / unknown"
    if "instagram" in n or n in ("ig", "igshid"):
        return "Instagram"
    if "google" in n:
        return "Google"
    if "facebook" in n or n in ("fb", "fbclid") or n.startswith("l.facebook") or n.startswith("m.facebook"):
        return "Facebook"
    if any(k in n for k in ("bing", "duckduckgo", "yahoo", "ecosia", "brave", "yandex", "baidu", "qwant", "startpage")):
        return "Other search"
    if any(k in n for k in ("tiktok", "youtube", "reddit", "t.co", "twitter", "x.com", "whatsapp", "threads", "snapchat", "linkedin", "pinterest", "discord", "telegram")):
        return "Other social"
    if "halfwise" in n:
        return "Halfwise links"
    return "Other"


def source_counts(start, end):
    """Visits per source between two dates (inclusive), from GoatCounter's referrer stats."""
    st = goat("stats/toprefs", limit=100, start=f"{start.isoformat()}T00:00:00Z", end=f"{end.isoformat()}T23:59:59Z").get("stats", [])
    c = defaultdict(int)
    for x in st:
        c[source_of(x.get("name"))] += x.get("count", 0)
    return c


def sources_table(periods):
    """Markdown table: one row per (label, start, end), a column per source that has any visits."""
    data = [(label, source_counts(a, b)) for label, a, b in periods]
    cols = [s for s in SOURCES if any(c.get(s) for _, c in data)]
    out = ["| | " + " | ".join(cols) + " | total | Instagram share |", "|---" * (len(cols) + 3) + "|"]
    for label, c in data:
        tot = sum(c.values())
        share = f"{100 * c.get('Instagram', 0) / tot:.0f}%" if tot else "–"
        out.append(f"| {label} | " + " | ".join(str(c.get(s, 0)) for s in cols) + f" | {tot} | {share} |")
    return out


def sources_section():
    today = dt.date.today()
    fmt = lambda d: d.strftime("%b %-d")
    days = [(f"{d.strftime('%a')} {fmt(d)}", d, d) for d in (today - dt.timedelta(days=i) for i in range(14))]
    monday = today - dt.timedelta(days=today.weekday())
    weeks = []
    for i in range(6):
        a = monday - dt.timedelta(weeks=i)
        b = min(a + dt.timedelta(days=6), today)
        weeks.append((f"{fmt(a)}–{fmt(b)}" + (" (so far)" if b == today else ""), a, b))
    return (["", "**Where visitors came from, by day** (UTC days; \"ig\" and l.instagram.com both count as Instagram)", ""] + sources_table(days) +
            ["", "**Where visitors came from, by week** (Monday to Sunday)", ""] + sources_table(weeks))


def website(rows):
    """halfwise.app visits from GoatCounter: last 30 days by day (with that day's reels), referrers, countries, pages."""
    if not os.environ.get("GOATCOUNTER_TOKEN"):
        return ["Add a GoatCounter API key as the GOATCOUNTER_TOKEN secret to see website visits here."]
    end = dt.date.today() + dt.timedelta(days=1)
    rng = {"start": (end - dt.timedelta(days=30)).isoformat(), "end": end.isoformat()}
    out = []
    try:
        me = goat("me").get("user", {})
        out.append(f"(GoatCounter key works; site {me.get('site', '?')})")
    except Exception as ex:  # noqa: BLE001
        out.append(f"(GoatCounter key check: {str(ex)[:300]})")
    try:
        tot = goat("stats/total", **rng)
        days = {d["day"]: d.get("daily", 0) for d in tot.get("stats", [])}
        week = sum(v for d, v in days.items() if d > (end - dt.timedelta(days=8)).isoformat())
        prev = sum(v for d, v in days.items() if (end - dt.timedelta(days=15)).isoformat() < d <= (end - dt.timedelta(days=8)).isoformat())
        change = f" ({'+' if week >= prev else ''}{(week - prev) / prev * 100:.0f}% on the week before)" if prev else ""
        out += [f"Visits plus in-app events (GoatCounter counts both) in the last 30 days: {tot.get('total', sum(days.values()))}. Last 7 days: {week}{change}.", "",
                "| day | visits | reels posted that day (views) |", "|---|---|---|"]
        reels = defaultdict(list)
        for x in rows:
            reels[x["when"]].append(f"{x['city']} ({x.get('views', x.get('reach', 0)) or 0:.0f})")
        for d in sorted(days, reverse=True)[:21]:
            out.append(f"| {d} | {days[d]} | {', '.join(reels.get(d, [])) or ''} |")
    except Exception as ex:  # noqa: BLE001 (show what went wrong, keep the rest of the report)
        return [f"Couldn't read GoatCounter: {str(ex)[:300]}"]
    try:
        out += sources_section()
    except Exception as ex:  # noqa: BLE001
        out += ["", f"**Sources by day and week:** couldn't read ({str(ex)[:160]})"]
    for title, page in (("Where visitors came from (last 30 days, top 10)", "toprefs"), ("Countries", "locations")):
        try:
            st = goat(f"stats/{page}", limit=10, **rng).get("stats", [])
            out += ["", f"**{title}**", ""] + ([f"- {s.get('name') or '(direct / unknown)'}: {s.get('count', 0)}" for s in st] or ["- none yet"])
        except Exception as ex:  # noqa: BLE001
            out += ["", f"**{title}:** couldn't read ({str(ex)[:160]})"]
    try:
        out += engagement_section()
    except Exception as ex:  # noqa: BLE001
        out += ["", f"**Do visitors use it?** couldn't read ({str(ex)[:160]})"]
    out += booking_clicks(end)
    try:
        hits = goat("stats/hits", limit=10, **rng).get("hits", [])
        out += ["", "**Top pages**", ""] + [f"- {h.get('path')}: {h.get('count', 0)}" for h in hits]
    except Exception as ex:  # noqa: BLE001
        out += ["", f"**Top pages:** couldn't read ({str(ex)[:160]})"]
    return out


def engagement_section():
    """Per traffic source: how many visitors opened the app page, and how many went on to use it
    (events carry the referrer of the visit they happened in)."""
    import time
    groups = [("Stayed 10 s", lambda p: p == "stay-10s"), ("Stayed 30 s", lambda p: p == "stay-30s"),
              ("Ran a search", lambda p: p.startswith("find-spot-")),
              ("Added people / used location", lambda p: p in ("add-person", "use-my-location", "place-use", "group-run", "group-load")),
              ("Looked at a place", lambda p: p in ("venue-open", "venue-reviews", "venue-website", "venue-directions")),
              ("Picked / sent / booked", lambda p: p in ("venue-pick", "copy-spot", "send-group") or p.startswith("book-")),
              ("Group plans", lambda p: p.startswith("plan-") or p == "invite")]
    today = dt.date.today()
    out = ["", "**Do visitors use it?** (separate counts per source, not a funnel: each column is counted on its own, once per visitor per day per event, so a column can exceed Opened the app)", ""]
    for label, a in (("Last 7 days", today - dt.timedelta(days=6)), ("Today (UTC)", today)):
        rng = {"start": f"{a.isoformat()}T00:00:00Z", "end": f"{today.isoformat()}T23:59:59Z"}
        hits, seen = [], []
        for _ in range(10):
            page = goat("stats/hits", limit=100, **rng, **({"exclude_paths": ",".join(seen)} if seen else {}))
            hits += page.get("hits", [])
            seen += [str(h["path_id"]) for h in page.get("hits", []) if "path_id" in h]
            if not page.get("more"):
                break
        rows = defaultdict(lambda: defaultdict(int))
        pages = {h.get("path"): h.get("count", 0) for h in hits if not h.get("event")}
        evs = sum(h.get("count", 0) for h in hits if h.get("event"))
        out += [f"*{label}*: page views {sum(pages.values())} (" + ", ".join(f"{k} {v}" for k, v in sorted(pages.items(), key=lambda kv: -kv[1])[:6]) +
                f"); in-app events {evs}. GoatCounter's \"visits\" totals above count both."]
        for h in hits:
            path = str(h.get("path", ""))
            if path == "/" or path.startswith("/?") or path == "/index.html":
                key = "Opened the app"
            else:
                key = next((g for g, f in groups if f(path)), None)
            if not key or "path_id" not in h:
                continue
            time.sleep(0.3)
            refs = goat(f"stats/hits/{h['path_id']}", limit=100, **rng).get("refs", [])
            for r in refs:
                rows[source_of(r.get("name"))][key] += r.get("count", 0)
        cols = ["Opened the app"] + [g for g, _ in groups]
        out += [f"*{label}*", "", "| source | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
        for src in SOURCES:
            r = rows.get(src)
            if not r:
                continue
            out.append(f"| {src} | " + " | ".join(str(r.get(c, 0)) for c in cols) + " |")
        out.append("")
    return out


def booking_clicks(end):
    """Taps on the booking buttons (events book-<partner>), with searches run as the context."""
    def counts(days, prefix):
        rng = {"start": (end - dt.timedelta(days=days)).isoformat(), "end": end.isoformat()}
        hits, seen = [], []
        for _ in range(10):  # 100 paths per page; later pages leave out the ones already read
            page = goat("stats/hits", limit=100, **rng, **({"exclude_paths": ",".join(seen)} if seen else {}))
            hits += page.get("hits", [])
            seen += [str(h["path_id"]) for h in page.get("hits", []) if "path_id" in h]
            if not page.get("more"):
                break
        return {h.get("path", ""): h.get("count", 0) for h in hits if str(h.get("path", "")).startswith(prefix)}
    try:
        b7, b30 = counts(7, "book-"), counts(30, "book-")
        s7, s30 = sum(counts(7, "find-spot-").values()), sum(counts(30, "find-spot-").values())
    except Exception as ex:  # noqa: BLE001
        return ["", f"**Booking clicks:** couldn't read ({str(ex)[:160]})"]
    names = {"book-viator": "Viator", "book-opentable": "OpenTable", "book-quandoo": "Quandoo"}
    out = ["", "**Booking clicks** (taps on the Book buttons; each partner reports actual bookings and earnings itself)", "",
           "| | last 7 days | last 30 days |", "|---|---|---|"]
    for k in sorted(set(b7) | set(b30)):
        out.append(f"| {names.get(k, k)} | {b7.get(k, 0)} | {b30.get(k, 0)} |")
    if not (b7 or b30):
        out.append("| (no taps yet) | 0 | 0 |")
    out.append(f"| total | {sum(b7.values())} | {sum(b30.values())} |")
    out.append(f"| searches run (for scale) | {s7} | {s30} |")
    return out


def audience(ig, token):
    """Where followers (and people who engaged this month) are: top countries and cities.
    Instagram only gives these once the account has 100+ followers."""
    out = []
    try:
        n = g("GET", ig, access_token=token, fields="followers_count").get("followers_count")
        out.append(f"Followers: {n}")
    except RuntimeError as ex:
        out.append(f"(Couldn't read the follower count: {str(ex)[:200]})")
    for label, metric, extra in (("Followers", "follower_demographics", {}),
                                 ("People who engaged this month", "engaged_audience_demographics", {"timeframe": "this_month"})):
        for breakdown in ("country", "city"):
            try:
                d = g("GET", f"{ig}/insights", access_token=token, metric=metric, period="lifetime",
                      metric_type="total_value", breakdown=breakdown, **extra)["data"]
                res = d[0]["total_value"]["breakdowns"][0]["results"] if d else []
                top = sorted(res, key=lambda r: -r.get("value", 0))[:10]
                total = sum(r.get("value", 0) for r in res) or 1
                out += ["", f"**{label}, by {breakdown}**", ""] + [
                    f"- {', '.join(r.get('dimension_values', []))}: {r.get('value', 0)} ({100 * r.get('value', 0) / total:.0f}%)" for r in top] \
                    if top else ["", f"**{label}, by {breakdown}:** no data yet"]
            except (RuntimeError, KeyError, IndexError) as ex:
                out += ["", f"**{label}, by {breakdown}:** not available ({str(ex)[:160]})"]
    return out


def glance(rows, key, md):
    """A short summary for the top of the report: the newest reels and the headline numbers below."""
    out = ["## At a glance", ""]
    since = (dt.date.today() - dt.timedelta(days=3)).isoformat()
    for x in sorted((x for x in rows if x["when"] >= since), key=lambda x: x["when"], reverse=True):
        out.append(f"- {x['when']} {x['city']} ({x['format']}): {x.get(key, 0) or 0:,.0f} {key}, "
                   f"{(x.get('ig_reels_avg_watch_time', 0) or 0) / 1000:.1f} s watch, {x.get('shares', 0) or 0:.0f} shares")
    pick = lambda start: next((l for l in md if l.startswith(start)), None)
    fol, vis, book = pick("Followers:"), pick("Visits plus in-app events"), pick("| total |")
    if fol:
        out.append(f"- {fol}")
    pv = pick("*Last 7 days*: page views")
    if pv:
        out.append("- Website (people who opened it, last 7 days): " + pv.split("page views ")[1].split(" ")[0] +
                   "; in-app actions: " + pv.split("in-app events ")[1].split(".")[0])
    elif vis:
        out.append(f"- Website: {vis}")
    if book:
        b = [c.strip() for c in book.strip("|").split("|")]
        out.append(f"- Booking button taps: {b[1]} in 7 days, {b[2]} in 30 days")
    return out + [""]


def main():
    token = os.environ["META_TOKEN"]
    _, ig = find_accounts(token)
    if not ig:
        sys.exit("Instagram account isn't linked to the Page")
    media = g("GET", f"{ig}/media", access_token=token, limit=50,
              fields="id,caption,timestamp,permalink,media_product_type,media_type")["data"]
    log = json.loads(LOG.read_text()).get("posted", []) if LOG.exists() else []
    by_id = {r["ig_id"]: r for r in log if r.get("ig_id")}

    def match(m):
        if m["id"] in by_id:
            return by_id[m["id"]]
        t = dt.datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00"))
        near = [r for r in log if r.get("at") and abs((dt.datetime.fromisoformat(r["at"].replace("Z", "+00:00")) - t).total_seconds()) < 3600]
        return near[0] if near else {}

    sched = json.loads((ROOT / "social" / "schedule.json").read_text()).get("posts", [])
    city_of = {e.get("id"): e.get("city", "") for e in sched}
    rows = []
    for m in media:
        if m.get("media_product_type") not in ("REELS", None):
            continue
        r = match(m)
        rows.append({**insights(m["id"], token), "when": m["timestamp"][:10], "link": m.get("permalink", ""),
                     "format": r.get("format", "old"), "category": r.get("category", "?"), "city": city_of.get(r.get("id"), "?"),
                     **({"voice": f"{r.get('format', 'old')}, voice {'on' if r['voice'] else 'off'}",
                         "voice_cat": f"{r.get('category', '?')}, {r.get('format', 'old')}, voice {'on' if r['voice'] else 'off'}"} if "voice" in r else {}),
                     "title": (m.get("caption") or "").split("\n")[0][:60]})
    key = "views" if any("views" in x for x in rows) else "reach"

    def table(group):
        agg = defaultdict(lambda: defaultdict(float))
        for x in rows:
            if group not in x:
                continue
            a = agg[x[group]]
            a["posts"] += 1
            for k in (key, "shares", "saved", "comments", "total_interactions", "ig_reels_avg_watch_time"):
                a[k] += x.get(k, 0) or 0
        out = [f"| {group} | posts | avg {key} | avg watch (s) | shares | saves | comments |", "|---|---|---|---|---|---|---|"]
        for name, a in sorted(agg.items(), key=lambda kv: -kv[1][key] / kv[1]["posts"]):
            n = a["posts"]
            out.append(f"| {name} | {n:.0f} | {a[key] / n:.0f} | {a['ig_reels_avg_watch_time'] / n / 1000:.1f} | "
                       f"{a['shares']:.0f} | {a['saved']:.0f} | {a['comments']:.0f} |")
        return "\n".join(out)

    top = sorted(rows, key=lambda x: -(x.get(key, 0) or 0))[:5]
    md = [f"# Reel report, {dt.date.today().isoformat()}", "",
          f"{len(rows)} reels. Formats: fair = plain fair spot, guess = guess the spot, unfair = usual spot vs fair spot, old = before the new format.", "",
          "## By format", table("format"), "", "## By city group", table("category"), "",
          *(["## Voice test (from Dec 22; alternating within each city group and format from Dec 28, until Jan 12)", "Newest reels are still gathering views; compare once each side has 5+ posts a few days old.",
             table("voice"), "", "By city group (compare on vs off within the same group):", table("voice_cat"), ""] if any("voice" in x for x in rows) else []),
          "## Top 5", *[f"- {x.get(key, 0):.0f} {key}, {x.get('shares', 0):.0f} shares: [{x['title']}]({x['link']}) ({x['format']}, {x['category']}, {x['when']})" for x in top], "",
          "## Every reel", f"| posted | {key} | watch (s) | shares | saves | comments | format | city | title |", "|---|---|---|---|---|---|---|---|---|",
          *[f"| {x['when']} | {x.get(key, 0) or 0:.0f} | {(x.get('ig_reels_avg_watch_time', 0) or 0) / 1000:.1f} | {x.get('shares', 0) or 0:.0f} | "
            f"{x.get('saved', 0) or 0:.0f} | {x.get('comments', 0) or 0:.0f} | {x['format']} | {x['city']} | {x['title'].replace('|', '/')} |" for x in sorted(rows, key=lambda x: x['when'])]]
    others = [m for m in media if m.get("media_product_type") not in ("REELS", None)]
    md += ["", "## Other posts (carousels and photos)", *([f"- {m['timestamp'][:10]} {m.get('media_type', '?').replace('CAROUSEL_ALBUM', 'carousel').lower()}: "
                                                         f"[{(m.get('caption') or '').split(chr(10))[0][:60]}]({m.get('permalink', '')})" for m in others] or ["- none yet"])]
    md += ["", "## Where the audience is", *audience(ig, token)]
    md += ["", "## Website (halfwise.app)", *website(rows)]
    md[2:2] = glance(rows, key, md)
    if ERRORS and not any(x.get(key) for x in rows):
        md += ["", "## Couldn't read the stats", "Meta's answer:", "", "```", ERRORS[-1], "```"]
        try:  # which permissions the token really has (names only, never the token)
            d = g("GET", "debug_token", input_token=token, access_token=token)["data"]
            md += ["", f"Token permissions: {', '.join(sorted(d.get('scopes', []))) or 'none listed'}",
                   f"Token type: {d.get('type', '?')}, app: {d.get('application', '?')}"]
        except RuntimeError as ex:
            md += ["", f"(Couldn't list the token's permissions: {str(ex)[:200]})"]
        print("::warning::Instagram insights failed: " + ERRORS[-1])
    text = "\n".join(md) + "\n"
    (ROOT / "social" / "insights.md").write_text(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(text)
    print(text)


if __name__ == "__main__":
    main()
