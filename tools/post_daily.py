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
    awake = [c for c in cats if daytime(sched, c)]
    cats = awake or cats
    last = {}
    for rec in log.get("posted", []):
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
    pool = [i for i in range(len(posts)) if category is None or post_category(sched, posts[i]) == category] or list(range(len(posts)))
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


def caption_for(sched, e):
    body = e.get("caption") or "Everyone floods out along the real streets, and the fair spot is where they meet."
    return (
        f"{e['hook']} 📍 {body}\n\n"
        f"Try it with your group: halfwise.app (link in bio)\n\n"
        f"{e.get('tags', '')} {category_tags(sched, e)}".strip()
    )


def record(e, out):
    cmd = ["node", str(ROOT / "tools" / "record_reel.js"), "--people", e["people"],
           "--city", e["city"], "--out", str(out)]
    for k in ("mode", "goal", "place", "want", "feature", "when"):
        if e.get(k):
            cmd += [f"--{k}", e[k]]
    subprocess.run(cmd, check=True)


AUDIO = ROOT / "social" / "audio"


def add_music(video, n):
    """Mix a background track from social/audio/ under the reel (tracks take turns).
    Returns the track name, or None when there are no tracks or ffmpeg fails."""
    tracks = sorted(p for p in AUDIO.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".aac"))
    if not tracks:
        return None
    track = tracks[n % len(tracks)]
    try:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                   check=True, capture_output=True, text=True).stdout.strip())
        out = video.with_name(video.stem + "-music.mp4")
        fade = max(0.0, dur - 1.5)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-stream_loop", "-1", "-i", str(track),
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                        "-af", f"volume=0.85,afade=t=in:d=0.3,afade=t=out:st={fade:.2f}:d=1.5",
                        "-t", f"{dur:.2f}", "-movflags", "+faststart", str(out)], check=True)
        out.replace(video)
        print(f"Music: {track.name}")
        return track.name
    except (subprocess.CalledProcessError, ValueError) as ex:
        print(f"::warning::Couldn't add music ({ex}); posting without it")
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


def post_instagram(ig, token, video, caption, video_url=None):
    """Upload the file directly, or (video_url) let Instagram fetch it from a public URL."""
    if video_url:
        c = g("POST", f"{ig}/media", access_token=token, media_type="REELS",
              video_url=video_url, caption=caption, share_to_feed="true")
    else:
        c = g("POST", f"{ig}/media", access_token=token, media_type="REELS",
              upload_type="resumable", caption=caption, share_to_feed="true")
        upload_binary(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{c['id']}", token, video)
    wait_ig(token, c["id"])
    m = g("POST", f"{ig}/media_publish", access_token=token, creation_id=c["id"])
    print(f"Instagram reel published: {m['id']}")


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
    sched = json.loads((ROOT / "social" / "schedule.json").read_text())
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
    category = None if picked else next_category(sched, log)
    print(f"Category: {category or 'forced entry'}")
    order = candidates(sched, log, category)
    video = e = None
    for i in order[:4]:  # if a reel fails to record, try the next unposted one
        e = sched["posts"][i]
        print(f"Entry #{i} [{e['id']}]: {e['city']} ({len(e['people'].split('|'))} people, {e.get('mode', 'drive')})")
        video = ROOT / f"reel-{i}.mp4"
        try:
            record(e, video)
            break
        except subprocess.CalledProcessError:
            print(f"::warning::Recording {e['id']} failed; trying the next one")
            video = None
    if not video:
        sys.exit("Recording failed for 4 entries in a row")
    music = add_music(video, len(log.get("posted", [])))
    caption = caption_for(sched, e)
    if os.environ.get("DRY_RUN") == "1":
        print("Dry run: recorded, not posting.\n" + caption)
        return
    token = os.environ["META_TOKEN"]
    page, ig = find_accounts(token)
    want = os.environ.get("PLATFORMS", "instagram,facebook")
    failures, done, ig_error, fb_video = [], [], None, None
    if "instagram" in want:
        for attempt in (1, 2):  # Instagram's upload sometimes fails once and works on a fresh try
            try:
                if not ig:
                    raise RuntimeError("Instagram account isn't linked to the Page")
                post_instagram(ig, token, video, caption)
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
            post_instagram(ig, token, video, caption, video_url=url)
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
        log.setdefault("posted", []).append({"id": e["id"], "category": post_category(sched, e), "date": today, "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "platforms": done, **({"music": music} if music else {})})
        LOG.write_text(json.dumps(log, indent=2) + "\n")
        print(f"Logged {e['id']} as posted on {today}")
    for f in failures:
        print("::error::" + f)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
