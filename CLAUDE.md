# Halfwise: how this project runs

Halfwise (https://halfwise.app) finds a fair meeting spot for a group. Owner: Amar. Instagram: @halfwise.app.
Start a new chat for each topic; this file carries the context so a long chat isn't needed.

## Where things are
| What | Where |
|---|---|
| The app (one file: map, routing, venues, reel mode) | `index.html` (static, GitHub Pages) |
| Content pages (about, faq, privacy, contact) | edit the `.html` files directly. `tools/make_pages.py` is out of date: re-running it would undo hand edits (booking-links section, Instagram footer link) |
| API (group plans, requests) | Cloudflare Worker in `worker/`, live at api.halfwise.app (`deploy-api.yml`) |
| Pre-built roads/places/transit | Cloudflare R2 at tiles.halfwise.app (`build-maps.yml`, regions in `tools/regions.json`, ~70 regions). `data/` is only the fallback copy |
| Reel schedule | `social/schedule.json` (`posts`, `categories`, `formats`, `voiceover`) |
| Posting log | `social/posted.json` (written by the posting workflow; don't hand-edit while a run is going) |
| Analytics | `social/insights.md`, rebuilt daily at 11:23 UTC by `reel-report.yml`. Read "At a glance" first |
| Reel covers | `social/covers/*.jpg` (Dot's), else automatic (`record_reel.js --cover-title`, pushed to the `covers` branch) |
| Voiceover clips | `social/voice/hook-1..5.wav` |
| Design tasks (Muse; Dot before Dec 29) | `design/` (BRIEF.md, README.md, delivered/, review/) |
| Setup docs | `docs/` (R2, social accounts, website, group plans) |

## Reels: how posting works
- Cloudflare cron dispatches `daily-social.yml` hourly at :07; GitHub's own backup cron runs at :37. The run exits in ~20 s unless a post is due (2 a day, 9 am to 10 pm in the category's timezone).
- Format rotation: `formats` = classic, classic, guess. Voiceover test: `"voiceover": "alternate"` puts the voice on every other post within each category and format until `voice_test_until` (2027-01-12); each post logs `"voice"` and the report has a "Voice test" table. Classic reels get about twice the views and watch time of guess and chat.
- Order: never-posted entries first, in list order, per category; `min_gap_posts` spaces categories (9999 = dropped: India, world). `"paused": true` skips an entry.
- New entry fields: `id` (category-slug), `category`, `city`, `hook`, `people` (`Name@lat,lon|...`), `caption`, `want` (food/coffee/drinks/any/...), `feature` (venue/top5/compare/leave/plan/...), `when`, `tags`, optional `mode`, `cover`. Keep every person inside a pre-built region (`tools/regions.json` clip) so places load offline.
- A reel that ends with no venue fails on purpose; the run retries and then moves on to the next entry.
- Duplicate-post guard: the checkout uses the branch ref, and `another_run_posted()` re-reads `posted.json` before posting.

## Testing a reel (dry run)
- `gh workflow run` doesn't work here (GraphQL is blocked). Use REST:
  `gh api -X POST repos/amarlatchman-dev/meet-in-the-middle/actions/workflows/daily-social.yml/dispatches -f ref=main -f 'inputs[dry_run]=true' -f 'inputs[index]=N' -f 'inputs[site]=local' -f 'inputs[format]=classic'`
- Don't dispatch within ~5 min before :07 or :37: a newer pending run in the `daily-social` group cancels an older pending one.
- Samples land on the `reel-samples` branch (newest 10 only) as `sample-<format>-<runid>-reel-N.mp4` plus `.cover.jpg`.
- This sandbox can't reach halfwise.app, api.halfwise.app, tiles.halfwise.app or Overpass; test through the workflow, not locally.

## Transit mode
Rail lines come from OpenStreetMap (`addTransit`); buses are modelled on trunk/primary/secondary roads at 18 km/h with a 7-minute average wait (`addBuses`). No timetables. Test changes locally: serve the repo with `python3 -m http.server`, open `index.html#g=<group>` with Playwright, click `#go`; it falls back to the Ontario/London data in `data/`.

## Checking analytics
Read `social/insights.md` (updated daily). To refresh now: dispatch `reel-report.yml` the same way (no inputs) and `git pull` about a minute later.
It covers reels by format and city group, every reel, followers, website visits and sources (GoatCounter), and booking-button taps.

## Designer: Muse (Meta's AI), from Dec 29, 2026 (Dot, ChatGPT, did this until then)
- Briefs follow the Dot format in `design/` (BRIEF.md for brand rules; each task has exact file names, sizes, text and a "Done when" list). Write each brief as a GitHub issue labelled `dot-task` so there's one record, and give Amar a copy to paste into Muse.
- If Muse can't open pull requests, Amar sends the images back (in chat or a Google Drive folder); Claude reviews them the same way and commits them to `design/delivered/<issue>-<name>/`.
- Review: look at every image against the "Done when" list; ask for numbered fixes.
- Ask Amar before putting anything live (covers on reels, audio, Instagram). Reel covers are automatic unless a task says otherwise.

## Money
Booking buttons in `index.html` (`PARTNERS`): Viator is on (PID P00337834, attractions only). OpenTable is waiting on Partnerize approval; fill in `PARTNERS.opentable` when it's approved. The Partnerize profile lists the United States only (Dec 26), so set `countries: ["US"]` unless the approval covers more. Taps are counted as `book-<partner>` events.
Declined Dec 26, 2026 (site too small): Impact publisher account (so Quandoo too) and the Ticketmaster affiliate program. Reapply when traffic is well above ~10k visits a month. Ticketmaster developer key (for an events tab, no commission) was pending review; setup prompt in `docs/ticketmaster-setup.md`.

## Rules
- Don't put Amar's email or personal details into requests to outside services.
- Secrets go through repository secrets or the environment's secure form, never chat.
- Write for Amar in plain language: results are often read on a phone.
