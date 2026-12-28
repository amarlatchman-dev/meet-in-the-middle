#!/usr/bin/env python3
# Copyright (c) 2026 Amar Latchman. All rights reserved. Proprietary; see LICENSE.
"""
Post the next Halfwise reel to Instagram and the Facebook Page.

Rotates through the categories in social/schedule.json and picks that
category's next not-yet-posted entry (see social/posted.json),
records it with tools/record_reel.js, then uploads it as a Reel to both
accounts through the Meta Graph API.

Environment:
  META_TOKEN   system-user access token (required; GitHub secret)
  PAGE_ID      Facebook Page ID (optional; found from the token if blank)
  POST_INDEX   force a schedule entry by number (optional; still logged)
  IGNORE_LIMIT "1" posts even if posts_per_day is already used up (manual runs)
  CHECK_ONLY   "1" only prints due=1/0 (whether a scheduled run should post)
  PLATFORMS    "instagram,facebook" (default both)
  DRY_RUN      "1" records the reel but posts nothing
  STORIES      "0" skips sharing the video to Instagram and Facebook stories
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import requests

API = "https://graph.facebook.com/v21.0"
ROOT = Path(__file__).resolve().parent.parent
SITE = "https://halfwise.app"  # GitHub Pages serves the repo here (reel covers are fetched from it)


LOG = ROOT / "social" / "posted.json"


def today_toronto():
    # scheduled runs often start hours late, so "today" means today in Toronto, not UTC
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/Toronto")).date().isoformat()
    except Exception:
        return dt.date.today().isoformat()


def read_log():
    try:
        return json.loads(LOG.read_text())
    except (OSError, ValueError):
        return {"posted": []}


def another_run_posted(log):
    """Whether the posting log on the remote branch has a post this run's copy doesn't
    (two runs overlapping, e.g. GitHub's backup schedule and the Cloudflare trigger)."""
    branch = os.environ.get("GITHUB_REF_NAME", "main")
    try:
        subprocess.run(["git", "fetch", "-q", "origin", branch], cwd=ROOT, check=True, timeout=60)
        remote = json.loads(subprocess.run(["git", "show", f"origin/{branch}:social/posted.json"], cwd=ROOT, check=True,
                                           capture_output=True, text=True, timeout=30).stdout)
    except (subprocess.SubprocessError, OSError, ValueError) as ex:
        print(f"::warning::Couldn't re-check the posting log ({ex})")
        return False
    mine = {(r.get("id"), r.get("at")) for r in log.get("posted", [])}
    return any((r.get("id"), r.get("at")) not in mine for r in remote.get("posted", []))


def post_category(sched, rec_or_entry):
    """Category of a post (or of a log record, via its post id)."""
    if rec_or_entry.get("category"):
        return rec_or_entry["category"]
    by_id = {p["id"]: p.get("category", "ontario") for p in sched["posts"]}
    return by_id.get(rec_or_entry.get("id"), "ontario")


def daytime(sched, cat):
    """Whether it's 9 am to 10 pm in the category's timezone (posts land when people are awake)."""
    c = next((c for c in sched.get("categories", []) if c["id"] == cat), {})
    try:
        from zoneinfo import ZoneInfo
        return 9 <= dt.datetime.now(ZoneInfo(c["timezone"])).hour <= 22
    except Exception:
        return True


def next_category(sched, log):
    """Rotate through categories: of those where it's daytime, the one posted least recently goes next."""
    cats = [c["id"] for c in sched.get("categories", [])] or ["ontario"]
    have = {post_category(sched, p) for p in sched["posts"]}
    cats = [c for c in cats if c in have] or cats
    # a category's "min_gap_posts" makes it wait that many other posts before its next one (posts it less often)
    gap = {c["id"]: c.get("min_gap_posts", 0) for c in sched.get("categories", [])}
    recs = log.get("posted", [])
    since = {c: next((n for n, rec in enumerate(reversed(recs)) if post_category(sched, rec) == c), len(recs)) for c in cats}
    cats = [c for c in cats if since[c] >= gap.get(c, 0)] or cats
    awake = [c for c in cats if daytime(sched, c)]
    cats = awake or cats
    last = {}
    for rec in recs:
        c = post_category(sched, rec)
        last[c] = max(last.get(c, ""), rec.get("at") or rec.get("date", ""))
    return sorted(cats, key=lambda c: (c in last, last.get(c, ""), cats.index(c)))[0]


def candidates(sched, log, category=None):
    """Schedule entries in posting order: never-posted first (in list order),
    then the least recently posted. A forced POST_INDEX goes first.
    With a category, only that category's entries (falls back to all)."""
    posts = sched["posts"]
    last = {}
    for rec in log.get("posted", []):
        last[rec["id"]] = max(last.get(rec["id"], ""), rec["date"])
    live = [i for i in range(len(posts)) if not posts[i].get("paused")]  # "paused": true skips an entry (e.g. one that keeps failing)
    pool = [i for i in live if category is None or post_category(sched, posts[i]) == category] or live
    order = sorted(pool, key=lambda i: (posts[i]["id"] in last, last.get(posts[i]["id"], ""), i))
    if os.environ.get("POST_INDEX", "").strip():
        forced = int(os.environ["POST_INDEX"]) % len(posts)
        order = [forced] + [i for i in order if i != forced]
    return order


def category_tags(sched, e):
    c = next((c for c in sched.get("categories", []) if c["id"] == post_category(sched, e)), None)
    return (c or {}).get("hashtags") or sched.get("hashtags_default", "")


def due(sched, log):
    """Whether this run should post: at most posts_per_day in 24 hours, spaced out."""
    per_day = max(1, int(sched.get("posts_per_day", 1)))
    gap = max(2.5, 24 / per_day * 0.5)
    now = dt.datetime.now(dt.timezone.utc)
    times = [dt.datetime.fromisoformat(r["at"].replace("Z", "+00:00")) for r in log.get("posted", []) if r.get("at")]
    if any(now - t < dt.timedelta(hours=gap) for t in times):
        return False, f"last post was less than {gap:g} hours ago"
    if sum(1 for t in times if now - t < dt.timedelta(hours=24)) >= per_day:
        return False, f"already posted {per_day} in the last 24 hours"
    return True, ""


FORMATS = ["fair", "guess", "unfair", "chat", "classic"]  # plain fair spot, guess-the-spot, usual spot vs fair spot, group-chat (v3) reel, original how-to reel
ROTATION = ["fair", "guess", "unfair"]  # what "new_format" rotates through; "reel_style": "v3" makes every reel a chat reel
REEL_STYLE = ""  # set from schedule.json "reel_style" in main()
AVOID = []  # schedule.json "avoid_venues": place names reels must not pick
ROTATION_OVERRIDE = []  # schedule.json "formats", e.g. ["chat", "guess"]: the formats to take turns with
HOOKS = [  # big opening lines for "fair" reels (an entry's own "overlay" wins)
    "The friend who lives furthest always picks 😤",
    "Stop making the same friend travel the furthest",
    "When nobody wants to travel the furthest 😅",
    "Settling the \"where do we meet\" debate",
    "POV: you're always the one who drives",
    "Your group chat needs this",
    "\"You pick.\" \"No, YOU pick.\" 🙄",
]


NEW_FORMAT = True  # set from schedule.json "new_format" in main(); false keeps the original reels and captions


def classic(e):
    return not NEW_FORMAT  # every reel uses the current format (the old how-to reels kept the classic style until Dec 2026)


ROT_SLOT = None  # where this post sits in a fixed "formats" pattern (saved in posted.json as "slot")


def pick_format(e, log):
    global ROT_SLOT
    ROT_SLOT = None
    if os.environ.get("FORMAT") in FORMATS:  # manual runs can pick one
        return os.environ["FORMAT"]
    if e.get("requested_by"):
        return "chat"  # a follower's request: their message opens the reel
    if e.get("format") in FORMATS:
        return e["format"]
    rot = ROTATION_OVERRIDE or (["chat"] if REEL_STYLE == "v3" else ROTATION)
    posted = [f.get("format") for f in log.get("posted", [])]
    if len(set(rot)) < len(rot):
        # a fixed pattern (a format listed twice gets two turns, spaced as listed): continue from the
        # last rotation post's slot; requests and manual picks have no slot, so they don't shift it
        slots = [f["slot"] for f in log.get("posted", []) if isinstance(f.get("slot"), int)]
        if slots:
            ROT_SLOT = (slots[-1] + 1) % len(rot)
        else:  # first time: start where the format isn't a repeat of the last post
            ROT_SLOT = next((k for k, f in enumerate(rot) if f != (posted[-1] if posted else None)), 0)
        return rot[ROT_SLOT]
    # the format used least recently (never used counts as oldest), so they take turns
    last = {f: i for i, f in enumerate(posted)}
    return min(rot, key=lambda f: last.get(f, -1))


def overlay_for(e, fmt):
    if e.get("overlay"):
        return e["overlay"]
    if fmt != "fair":
        return None  # the page's own line for guess / unfair
    return HOOKS[sum(map(ord, e["id"])) % len(HOOKS)]


def hashtags(sched, e, limit=5):
    seen, out = set(), []
    for t in f"{e.get('tags', '')} {category_tags(sched, e)}".split():
        if t.startswith("#") and t.lower() not in seen and t.lower() != "#halfwise":
            seen.add(t.lower()); out.append(t)
    return " ".join(out[:limit - 1] + ["#halfwise"])


def caption_for(sched, e, fmt="fair"):
    n, city, tags = len(e["people"].split("|")), e["city"], hashtags(sched, e)
    if fmt == "classic":
        body = e.get("caption") or "Everyone floods out along the real streets, and the fair spot is where they meet."
        return f"{e['hook']} 📍 {body}\n\nTry it with your group: halfwise.app (link in bio)\n\n{tags}"
    follow = ("Follow for your city next 📍\n"
              "Want a reel for YOUR group? Comment your neighbourhoods 👇 and we'll make it.\n\n"
              "Free at halfwise.app (link in bio)")
    if e.get("requested_by"):
        who = e["requested_by"]
        return (f"Made for {who}'s crew 🙌\n\n{e.get('caption') or f'{n} spots across {city}'}: here's the spot that's fair for everyone.\n\n"
                f"{follow}\n\n{tags}")
    if fmt == "guess":
        return (f"Guess before the reveal 👀 Where should these {n} friends in {city} meet?\n\n"
                f"Comment your guess 👇\n\n{follow}\n\n{tags}")
    if fmt == "chat":
        return (f"Every group chat, every weekend 😅\n\n{n} friends across {city}, one spot that's fair for all of them.\n\n"
                f"Tag the friend who always says \"somewhere in the middle\" 👇\n\n{follow}\n\n{tags}")
    if fmt == "unfair":
        return (f"Tag the friend who always makes everyone travel 😅\n\n"
                f"The usual spot vs the fair spot for {n} friends in {city}.\n\n"
                f"Find your group's fair spot, free: halfwise.app (link in bio)\n\n{tags}")
    return (f"{e['hook']} 📍\n\nWhere would YOUR group meet? Drop your neighbourhoods in the comments 👇 "
            f"and we'll find your fair spot.\n\nFree at halfwise.app (link in bio)\n\n{tags}")


def record(e, out, fmt="fair"):
    cmd = ["node", str(ROOT / "tools" / "record_reel.js"), "--people", e["people"],
           "--city", e["city"], "--out", str(out)]
    for k in ("mode", "goal", "place", "want", "feature", "when"):
        if e.get(k) and (k != "feature" or fmt == "classic"):  # "feature" only shapes the classic reel (plan/vote would force it)
            cmd += [f"--{k}", e[k]]
    avoid = AVOID + [x for x in e.get("avoid", "").split("|") if x]
    if avoid:
        cmd += ["--avoid", "|".join(avoid)]  # places reported closed (schedule.json "avoid_venues")
    if os.environ.get("REEL_URL"):
        cmd += ["--url", os.environ["REEL_URL"]]  # e.g. a local copy of this branch, for trying page changes
    cmd += ["--cover-title", e.get("cover_title") or e.get("hook") or f"Where should {len(e['people'].split('|'))} friends meet?"]  # automatic cover
    if fmt == "classic":
        cmd += ["--style", "classic"]
    elif fmt == "chat":
        cmd += ["--style", "v3"]
        noun = e.get("noun") or ("brunch" if "brunch" in (e.get("hook", "") + e.get("caption", "")).lower() else "")
        if noun:
            cmd += ["--noun", noun]
        if e.get("chat"):
            cmd += ["--chat", e["chat"]]
        if e.get("requested_by"):
            cmd += ["--credit", e["requested_by"]]
    else:
        cmd += ["--format", fmt]
        hook = overlay_for(e, fmt)
        if hook:
            cmd += ["--hook", hook]
    subprocess.run(cmd, check=True)


AUDIO = ROOT / "social" / "audio"


SFX = ROOT / "social" / "sfx"
# cue name from the reel page -> (file in social/sfx/, gain in dB, seconds to start before the cue)
# tracks with a beat drop: start them so the drop (seconds into the track) lands on the reveal
TRACK_DROPS = {"music-2-pop-build.mp3": 10.0}
VOICE = ROOT / "social" / "voice"
# Spoken hook at the start of the reel (Dot's Canadian reads), picked by format. Off unless
# schedule.json "voiceover" is true, false or "alternate" (A/B test, see voice_wanted), or a manual run sets VOICEOVER=1.
VOICE_HOOKS = {"fair": "hook-1.wav", "unfair": "hook-2.wav", "chat": "hook-3.wav", "guess": "hook-4.wav", "classic": "hook-5.wav"}
VOICE_AT = 0.3  # seconds into the reel
SFX_FILES = {"reveal": ("reveal.wav", -6, 0.4), "lock": ("locked-in.wav", -6, 0.0), "pop": ("pop.wav", -9, 0.0)}


VOICE_TEST = False


def voice_wanted(sched, log, category=None, fmt=None):
    """schedule.json "voiceover": true/false, or "alternate" for an A/B test until "voice_test_until".
    Alternates within each category and format (so e.g. Australian classic reels are half on, half off);
    each post's choice is logged as "voice" so the report can compare."""
    global VOICE_TEST
    v = sched.get("voiceover")
    if v != "alternate":
        return bool(v)
    if dt.date.today().isoformat() > sched.get("voice_test_until", "9999"):
        return True  # test over: back to voice on until schedule.json says otherwise
    VOICE_TEST = True
    tested = [r for r in log.get("posted", []) if "voice" in r
              and (category is None or r.get("category") == category) and (fmt is None or r.get("format") == fmt)]
    return not tested or not tested[-1]["voice"]


def add_music(video, n, voice=None):
    """Mix the reel's sound: a background track from social/audio/ (tracks take turns) plus the
    sound effects in social/sfx/ at the cues the page marked (reveal whoosh, locked-in chime,
    chat pops). Returns the track name (None without music); the video is left silent if
    there is nothing to add or ffmpeg fails."""
    tracks = sorted(p for p in AUDIO.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".aac"))
    track = tracks[n % len(tracks)] if tracks else None
    try:
        cues = json.loads(Path(str(video) + ".json").read_text())
    except (OSError, ValueError):
        cues = {}
    try:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                   check=True, capture_output=True, text=True).stdout.strip())
        events, last = [], {}
        for c in cues.get("sfx", []):
            kind, t = c.get("kind"), float(c.get("t", -1))
            if kind not in SFX_FILES or not 0 <= t < dur - 0.2 or not (SFX / SFX_FILES[kind][0]).exists():
                continue
            if t - last.get(kind, -9) < 0.3:  # two cues of the same kind close together: play it once
                continue
            last[kind] = t
            events.append((kind, t))
        vo_end = 0.0
        if voice:
            vlen = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(voice)],
                                        check=True, capture_output=True, text=True).stdout.strip())
            vo_end = VOICE_AT + vlen
            events.insert(0, ("voice", VOICE_AT))
        if not track and not events:
            return None
        inputs = ["-i", str(video)]
        if track:
            seek = 0.0
            drop = TRACK_DROPS.get(track.name)
            cue = cues.get("reveal") or next((e[1] for e in events if e[0] in ("reveal", "lock")), None)
            if drop is not None and cue:
                tlen = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(track)],
                                            check=True, capture_output=True, text=True).stdout.strip())
                seek = (drop - cue) % tlen
            inputs += ["-stream_loop", "-1", *(["-ss", f"{seek:.3f}"] if seek else []), "-i", str(track)]
            base = f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume='if(lt(t,{vo_end + 0.2:.2f}),0.3,0.85)':eval=frame,afade=t=in:d=0.3,afade=t=out:st={max(0.0, dur - 1.5):.2f}:d=1.5,atrim=0:{dur:.2f}[m]"
        else:
            base = f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.2f}[m]"
        parts, labels = [base], ["[m]"]
        for k, (kind, t) in enumerate(events):
            fname, gain, lead = SFX_FILES[kind] if kind != "voice" else (None, 2, 0.0)
            inputs += ["-i", str(voice if kind == "voice" else SFX / fname)]
            ms = int(max(0.0, t - lead) * 1000)
            idx = (2 if track else 1) + k
            parts.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={gain}dB,adelay={ms}|{ms},apad[e{k}]")
            labels.append(f"[e{k}]")
        fx = ";".join(parts) + (f";{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0[a]" if events else "")
        if not events:
            fx = fx.replace("[m]", "[a]")
        out = video.with_name(video.stem + "-music.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fx, "-map", "0:v", "-map", "[a]",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{dur:.2f}", "-movflags", "+faststart", str(out)], check=True)
        out.replace(video)
        counts = {k: sum(1 for e in events if e[0] == k) for k in SFX_FILES}
        print(f"Sound: {track.name if track else 'no music'}{'; voice ' + voice.name if voice else ''}; effects {', '.join(f'{k}×{v}' for k, v in counts.items() if v) or 'none'}")
        return track.name if track else None
    except (subprocess.CalledProcessError, ValueError) as ex:
        print(f"::warning::Couldn't add sound ({ex}); posting without it")
        return None


def g(method, path, **params):
    r = requests.request(method, f"{API}/{path}", params=params, timeout=120)
    if not r.ok:
        raise RuntimeError(f"{method} {path}: {r.status_code} {r.text}")
    return r.json()


def find_accounts(token):
    pages = g("GET", "me/accounts", access_token=token,
              fields="id,name,access_token,instagram_business_account")["data"]
    want = os.environ.get("PAGE_ID", "").strip()
    page = next((p for p in pages if not want or p["id"] == want), None)
    if not page:
        raise RuntimeError(f"No Facebook Page found for this token (pages: {[p['name'] for p in pages]})")
    ig = (page.get("instagram_business_account") or {}).get("id")
    print(f"Page: {page['name']} ({page['id']}), Instagram: {ig}")
    return page, ig


def upload_binary(url, token, video):
    data = video.read_bytes()
    r = requests.post(url, data=data, timeout=600, headers={
        "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data))})
    if not r.ok:
        raise RuntimeError(f"upload: {r.status_code} {r.text}")


def cover_url_for(e):
    """Public URL of the entry's custom cover (schedule.json "cover", a file in the repo served by halfwise.app)."""
    c = e.get("cover")
    return f"{SITE}/{c}" if c and (ROOT / c).exists() else None


def publish_auto_cover(path, e):
    """Put the cover made with the reel on the repo's "covers" branch and return its public URL
    (raw.githubusercontent.com serves it straight away; no site deploy needed)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo or not path.exists():
        return None
    name = f"{e['id']}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d%H%M')}.jpg"
    env = {**os.environ, "GIT_AUTHOR_NAME": "github-actions[bot]", "GIT_COMMITTER_NAME": "github-actions[bot]",
           "GIT_AUTHOR_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com",
           "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}
    git = lambda *a, **k: subprocess.run(["git", *a], cwd=ROOT, env=env, check=True, capture_output=True, text=True, timeout=60, **k).stdout.strip()
    try:
        has = subprocess.run(["git", "fetch", "-q", "origin", "covers"], cwd=ROOT, capture_output=True, timeout=60).returncode == 0
        blob = git("hash-object", "-w", str(path))
        tree = git("mktree", input=f"100644 blob {blob}\t{name}\n")
        commit = git("commit-tree", tree, *(["-p", "FETCH_HEAD"] if has else []), "-m", f"Cover for {e['id']}")
        git("push", "-q", "origin", f"{commit}:refs/heads/covers")
        return f"https://raw.githubusercontent.com/{repo}/{commit}/{name}"
    except (subprocess.SubprocessError, OSError) as ex:
        print(f"::warning::Couldn't publish the automatic cover ({ex})")
        return None


def post_instagram(ig, token, video, caption, video_url=None, cover_url=None):
    """Upload the file directly, or (video_url) let Instagram fetch it from a public URL.
    cover_url sets the reel's cover (the thumbnail on the profile grid)."""
    extra = {"cover_url": cover_url} if cover_url else {}
    if video_url:
        c = g("POST", f"{ig}/media", access_token=token, media_type="REELS",
              video_url=video_url, caption=caption, share_to_feed="true", **extra)
    else:
        c = g("POST", f"{ig}/media", access_token=token, media_type="REELS",
              upload_type="resumable", caption=caption, share_to_feed="true", **extra)
        upload_binary(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{c['id']}", token, video)
    wait_ig(token, c["id"])
    m = g("POST", f"{ig}/media_publish", access_token=token, creation_id=c["id"])
    print(f"Instagram reel published: {m['id']}")
    return m["id"]


def post_facebook(page, video, caption):
    pt = page["access_token"]
    s = g("POST", f"{page['id']}/video_reels", access_token=pt, upload_phase="start")
    upload_binary(s.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{s['video_id']}", pt, video)
    g("POST", f"{page['id']}/video_reels", access_token=pt, upload_phase="finish",
      video_id=s["video_id"], video_state="PUBLISHED", description=caption)
    print(f"Facebook reel published: {s['video_id']}")
    return s["video_id"]


def wait_ig(token, cid):
    for _ in range(60):
        st = g("GET", cid, access_token=token, fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram processing failed: {st}")
        time.sleep(10)
    raise RuntimeError("Instagram processing timed out")


def post_instagram_story(ig, token, video, video_url=None):
    """Share the reel's video as an Instagram story (stories take no caption)."""
    if video_url:
        c = g("POST", f"{ig}/media", access_token=token, media_type="STORIES", video_url=video_url)
    else:
        c = g("POST", f"{ig}/media", access_token=token, media_type="STORIES", upload_type="resumable")
        upload_binary(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{c['id']}", token, video)
    wait_ig(token, c["id"])
    m = g("POST", f"{ig}/media_publish", access_token=token, creation_id=c["id"])
    print(f"Instagram story published: {m['id']}")


def post_facebook_story(page, video):
    pt = page["access_token"]
    s = g("POST", f"{page['id']}/video_stories", access_token=pt, upload_phase="start")
    upload_binary(s.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{s['video_id']}", pt, video)
    r = g("POST", f"{page['id']}/video_stories", access_token=pt, upload_phase="finish", video_id=s["video_id"])
    print(f"Facebook story published: {r.get('post_id') or s['video_id']}")


def facebook_video_url(page, video_id):
    """Public URL of a Facebook video once it's processed (Instagram can fetch from it)."""
    for _ in range(30):
        try:
            src = g("GET", video_id, access_token=page["access_token"], fields="source").get("source")
            if src:
                return src
        except RuntimeError:
            pass
        time.sleep(10)
    return None


def main():
    global NEW_FORMAT
    sched = json.loads((ROOT / "social" / "schedule.json").read_text())
    NEW_FORMAT = bool(sched.get("new_format")) or os.environ.get("FORMAT") in FORMATS
    global REEL_STYLE
    REEL_STYLE = os.environ.get("REEL_STYLE") or sched.get("reel_style", "")
    global AVOID
    AVOID = [x for x in sched.get("avoid_venues", []) if x]
    global ROTATION_OVERRIDE
    ROTATION_OVERRIDE = [f for f in sched.get("formats", []) if f in FORMATS]
    log = read_log()
    today = today_toronto()
    picked = bool(os.environ.get("POST_INDEX", "").strip())
    forced = picked or os.environ.get("IGNORE_LIMIT") == "1"  # manual runs post now
    ok, why = due(sched, log)
    if os.environ.get("CHECK_ONLY") == "1":  # cheap pre-check before installing the recorder
        print(f"due={'1' if (ok or forced) else '0'}")
        return
    if not forced and not ok:
        print(f"Not posting now: {why}.")
        return
    # followers' requests (entries with "requested_by") go before the rotation, oldest first
    done = {r["id"] for r in log.get("posted", [])}
    requests = [i for i, p in enumerate(sched["posts"]) if p.get("requested_by") and p["id"] not in done]
    category = None if picked or requests else next_category(sched, log)
    print(f"Category: {category or ('request' if requests and not picked else 'forced entry')}")
    order = requests + [i for i in candidates(sched, log, None) if i not in requests] if requests and not picked else candidates(sched, log, category)
    video = e = None
    fmt = "fair"
    for i in order[:4]:  # if a reel fails to record, try the next unposted one
        e = sched["posts"][i]
        fmt = "classic" if classic(e) else pick_format(e, log)
        print(f"Entry #{i} [{e['id']}]: {e['city']} ({len(e['people'].split('|'))} people, {e.get('mode', 'drive')}, format {fmt})")
        video = ROOT / f"reel-{i}.mp4"
        for attempt in (1, 2):  # the public routing servers are sometimes slow: retry once before moving on
            try:
                record(e, video, fmt)
                break
            except subprocess.CalledProcessError:
                print(f"::warning::Recording {e['id']} failed (attempt {attempt})")
                if attempt == 1:
                    time.sleep(20)
        else:
            print(f"::warning::Skipping {e['id']}; trying the next one")
            video = None
            continue
        break
    if not video:
        sys.exit("Recording failed for 4 entries in a row")
    voice, voice_on = None, voice_wanted(sched, log, post_category(sched, e), fmt)
    if voice_on or os.environ.get("VOICEOVER") == "1":
        voice = VOICE / VOICE_HOOKS.get(fmt, "hook-1.wav")
        voice = voice if voice.exists() else None
    music = add_music(video, len(log.get("posted", [])), voice)
    caption = caption_for(sched, e, fmt)
    if os.environ.get("DRY_RUN") == "1":
        print("Dry run: recorded, not posting.\n" + caption)
        return
    if not forced and another_run_posted(log):
        print("Another run posted while this one was recording; not posting a duplicate.")
        return
    token = os.environ["META_TOKEN"]
    page, ig = find_accounts(token)
    want = os.environ.get("PLATFORMS", "instagram,facebook")
    failures, done, ig_error, fb_video, ig_id = [], [], None, None, None
    cover_auto = None
    if "instagram" in want:
        for attempt in (1, 2):  # Instagram's upload sometimes fails once and works on a fresh try
            try:
                if not ig:
                    raise RuntimeError("Instagram account isn't linked to the Page")
                if attempt == 1 and cover_auto is None:
                    cover_auto = cover_url_for(e) or publish_auto_cover(Path(str(video) + ".cover.jpg"), e) or ""
                cover = (cover_auto or None) if attempt == 1 else None  # if the cover is the problem, the retry posts without it
                if cover:
                    print(f"Cover: {cover}")
                ig_id = post_instagram(ig, token, video, caption, cover_url=cover)
                done.append("instagram")
                ig_error = None
                break
            except Exception as ex:
                ig_error = ex
                print(f"::warning::Instagram attempt {attempt} failed: {ex}")
                if not ig:
                    break
                time.sleep(20)
    if "facebook" in want:
        try:
            fb_video = post_facebook(page, video, caption)
            done.append("facebook")
        except Exception as ex:
            failures.append(f"Facebook: {ex}")
    if ig_error and ig and fb_video:
        # last resort: let Instagram fetch the video Facebook already hosts
        try:
            url = facebook_video_url(page, fb_video)
            if not url:
                raise RuntimeError("Facebook video URL not ready")
            ig_id = post_instagram(ig, token, video, caption, video_url=url)
            done.append("instagram")
            ig_error = None
        except Exception as ex:
            print(f"::warning::Instagram from the Facebook copy failed: {ex}")
    if ig_error:
        failures.append(f"Instagram: {ig_error}")
    if os.environ.get("STORIES", "1") != "0":  # stories are extra: a failure here never fails the run
        if "instagram" in want and ig:
            try:
                try:
                    post_instagram_story(ig, token, video)
                except Exception as ex:
                    url = facebook_video_url(page, fb_video) if fb_video else None
                    if not url:
                        raise
                    print(f"::warning::Instagram story upload failed ({ex}); trying the Facebook copy")
                    post_instagram_story(ig, token, video, video_url=url)
                done.append("instagram_story")
            except Exception as ex:
                print(f"::warning::Instagram story: {ex}")
        if "facebook" in want:
            try:
                post_facebook_story(page, video)
                done.append("facebook_story")
            except Exception as ex:
                print(f"::warning::Facebook story: {ex}")
    if any(p in done for p in ("instagram", "facebook")):  # log it even if one platform failed, so it isn't posted again tomorrow
        log.setdefault("posted", []).append({"id": e["id"], "category": post_category(sched, e), "date": today, "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "platforms": done, "format": fmt, **({"slot": ROT_SLOT} if ROT_SLOT is not None else {}), **({"ig_id": ig_id} if ig_id else {}), **({"music": music} if music else {}), **({"voice": bool(voice)} if VOICE_TEST else {})})
        LOG.write_text(json.dumps(log, indent=2) + "\n")
        print(f"Logged {e['id']} as posted on {today}")
    for f in failures:
        print("::error::" + f)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
