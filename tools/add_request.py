#!/usr/bin/env python3
# Copyright (c) 2026 Amar Latchman. All rights reserved. Proprietary; see LICENSE.
"""
Turn a follower's comment ("me + friends in Etobicoke, Scarborough and Markham") into a
reel request in social/schedule.json. Requests post before the normal rotation, as a
v3 chat reel that opens with their message and credits them ("made for @name's crew").

  python3 tools/add_request.py --handle @name --city Toronto \
      --places "Etobicoke; Scarborough; Markham" [--want food] [--mode drive]

Each place is looked up with Photon (OpenStreetMap). Prints the new entry's index.
"""
import argparse
import datetime as dt
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHED = ROOT / "social" / "schedule.json"
UA = {"User-Agent": "halfwise-social/1.0"}


def geocode(q):
    """First Photon match for q: (lat, lon, countrycode, state)."""
    url = "https://photon.komoot.io/api/?" + urllib.parse.urlencode({"q": q, "limit": 1, "lang": "en"})
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        feats = json.load(r).get("features", [])
    if not feats:
        return None
    lon, lat = feats[0]["geometry"]["coordinates"]
    pr = feats[0].get("properties", {})
    return lat, lon, (pr.get("countrycode") or "").upper(), pr.get("state") or ""


def category_for(cc, state, cats):
    """The schedule category for where the group is ("world" when none fits)."""
    pick = ("ontario" if cc == "CA" and state == "Ontario" else
            "newyork" if cc == "US" and state == "New York" else
            "india" if cc == "IN" else "uk" if cc == "GB" else "australia" if cc == "AU" else
            "northamerica" if cc in ("US", "CA", "MX") else "world")
    return pick if pick in cats else "world"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--handle", required=True, help="who asked, e.g. @name")
    ap.add_argument("--city", required=True, help="city or area, used to find the places and in the caption")
    ap.add_argument("--places", required=True, help="2 to 6 neighbourhoods, separated by ; or ,")
    ap.add_argument("--want", default="any", choices=["any", "food", "drinks", "coffee", "activity", "free"])
    ap.add_argument("--mode", default="drive", choices=["drive", "transit", "bike", "walk"])
    a = ap.parse_args()

    handle = "@" + a.handle.strip().lstrip("@")
    if not re.fullmatch(r"@[A-Za-z0-9_.]{1,30}", handle):
        sys.exit(f"That doesn't look like an Instagram handle: {a.handle!r}")
    places = [p.strip() for p in re.split(r"[;,]", a.places) if p.strip()]
    if not 2 <= len(places) <= 6:
        sys.exit("Give 2 to 6 places")

    sched = json.loads(SCHED.read_text())
    cats = {c["id"] for c in sched.get("categories", [])}
    if "world" not in cats:  # requests from elsewhere; never picked by the rotation itself
        sched["categories"].append({"id": "world", "name": "Requests from elsewhere", "hashtags": "#friends #hangout #meetup #halfwise",
                                    "timezone": "UTC", "min_gap_posts": 9999})
        cats.add("world")

    people, where = [], None
    for p in places:
        hit = geocode(f"{p}, {a.city}") or geocode(p)
        if not hit:
            sys.exit(f"Couldn't find {p!r} near {a.city!r}. Try a more specific name.")
        lat, lon, cc, state = hit
        where = where or (cc, state)
        name = re.sub(r"[|@:]", " ", p).strip()[:16]
        people.append(f"{name}@{lat:.4f},{lon:.4f}")
        print(f"  {p}: {lat:.4f}, {lon:.4f} ({state}, {cc})")

    listed = ", ".join(places[:-1]) + f" and {places[-1]}"
    slug = re.sub(r"[^a-z0-9]+", "-", f"{handle[1:]} {a.city}".lower()).strip("-")
    entry = {
        "id": f"request-{slug}-{dt.date.today().isoformat()}",
        "category": category_for(*where, cats),
        "requested_by": handle,
        "city": a.city,
        "hook": f"{handle}'s crew: where's fair?",
        "caption": listed,
        "chat": f"{handle}: me + friends in {listed}. where do we meet??",
        "people": "|".join(people),
        "mode": a.mode,
        "want": a.want,
        "feature": "venue",
    }
    if any(p["id"] == entry["id"] for p in sched["posts"]):
        sys.exit(f"{entry['id']} is already in the schedule")
    sched["posts"].append(entry)
    SCHED.write_text(json.dumps(sched, indent=2, ensure_ascii=False) + "\n")
    print(f"Added entry #{len(sched['posts']) - 1}: {entry['id']} ({entry['category']})")
    print(f"index={len(sched['posts']) - 1}")


if __name__ == "__main__":
    main()
