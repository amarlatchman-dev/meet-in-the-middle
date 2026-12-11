# Halfwise design brief

Read this before every task. Each task is a GitHub issue labelled `dot-task`; it links back here.

## What Halfwise is

[Halfwise](https://halfwise.app) is a free web app that finds the fairest place for a group of friends to meet. Everyone adds where they're coming from, and Halfwise finds a spot where nobody travels much longer than anyone else, using real travel times, then suggests real places nearby (cafés, restaurants, bars, activities).

We post Instagram Reels showing a dark glowing road map: each friend's route "floods" out along the real streets and they meet at the fair spot. Our audience is 18–35-year-olds in the Greater Toronto Area and Australia who hang out in friend groups spread across a city.

## Brand

- **Name:** Halfwise, written "Half" in white and "wise" in gold. Website: halfwise.app
- **Mood:** night-time city, glowing roads, warm and playful, a little cheeky ("the friend who lives furthest always picks 😤"). Clean, modern, uncluttered. Never corporate.
- **Colours**

  | Use | Hex |
  |---|---|
  | Background (near black) | `#05080b` |
  | Panels | `#0c1217`, `#151e25` |
  | Hairlines | `#22303a` |
  | Text | `#e6eef2` |
  | Secondary text | `#8a9ba6` |
  | Primary accent (lamplight gold) | `#ffd34d` |
  | Secondary accent (lime, for gold→lime gradients at low opacity) | `#b8f24a` |
  | Friend colours (one per person, for dots and routes) | gold `#ffcf3f`, violet `#9a86ff`, sky blue `#55b8ff`, pink `#ff5c84` |

- **Fonts:** headlines in Space Grotesk Bold; body in Inter; small labels and numbers in JetBrains Mono; an occasional italic accent word in Instrument Serif Italic (e.g. "fair", "halfway"). All free on Google Fonts.
- **Logo/icon:** [`icon.svg`](../icon.svg): a rounded dark square with four coloured dots (gold top-left, violet top-right, blue bottom-left, pink bottom-right). Each connects with a thick line of its own colour to a white ring in the centre: "four friends, one fair meeting point". Reuse this motif (dots + lines converging on a white ring) as a visual signature. Use the real file; don't redraw it.
- **Visual signature:** a dark map with thin glowing street lines in the friend colours, converging on a white glowing pin. See the reels in [`brand/`](../brand) for reference.

## Hard rules

1. **No photos of real or realistic-looking restaurants, cafés or bars, and no invented venue names.** Our credibility comes from real places. Where a venue is needed, leave a clearly marked placeholder box labelled `VENUE NAME`.
2. No other brands' logos, no map provider logos (Google Maps etc.), no real people's faces. Illustrated, stylised or silhouetted friends are fine.
3. Keep on-image text short, and spell it **exactly** as the task says. If you can't render text crisply, deliver the design with empty text areas marked, plus a `TEXT.md` listing the text, and we'll add it.
4. Keep important content inside each format's safe zone (listed in the task).
5. Audio must be original and safe for commercial use. No samples of existing songs.

## Sizes and file names

The checker (see [README](README.md)) checks these automatically.

| File name pattern | Size / format |
|---|---|
| `cover-*.png` | 1080×1920 PNG |
| `carousel-*.png` | 1080×1350 PNG |
| `highlight-*.png` | 1080×1920 PNG |
| `profile-*.png` | 1080×1350 PNG |
| `ad-*-square.png` | 1080×1080 PNG |
| `ad-*-story.png` | 1080×1920 PNG |
| `music-*.mp3` / `.wav` | 25–35 s, 44.1 or 48 kHz |
| `sfx-*.wav` | at most 2 s |
| `vo-*.wav` | at most 4 s |
