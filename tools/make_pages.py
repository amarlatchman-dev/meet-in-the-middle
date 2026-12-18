#!/usr/bin/env python3
# Copyright (c) 2026 Amar Latchman. All rights reserved. Proprietary; see LICENSE.
"""Generate Halfwise's content pages (about, faq, privacy, contact) from one template."""
import datetime

UPDATED = "November 30, 2026"
NAV = [("about.html", "How it works"), ("faq.html", "FAQ"), ("privacy.html", "Privacy"), ("contact.html", "Contact")]


def page(fname, title, desc, body):
    nav = "".join(f'<a href="{h}"{" aria-current=\"page\"" if h == fname else ""}>{t}</a>' for h, t in NAV)
    return f"""<!doctype html>
<!--
  Halfwise (https://halfwise.app)
  Copyright (c) 2026 Amar Latchman. All rights reserved.
  Proprietary and confidential. Copying, modifying or redistributing this code,
  in whole or in part, without written permission is prohibited. See LICENSE.
-->
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline' https://gc.zgo.at https://static.cloudflareinsights.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob: https://server.arcgisonline.com https://halfwise.goatcounter.com; connect-src 'self' https://photon.komoot.io https://nominatim.openstreetmap.org https://overpass-api.de https://overpass.private.coffee https://maps.mail.ru https://overpass.kumi.systems https://routing.openstreetmap.de https://router.project-osrm.org https://tiles.halfwise.app https://halfwise.goatcounter.com https://cloudflareinsights.com; object-src 'none'; base-uri 'self'; form-action 'none'">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{title} · Halfwise</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="https://halfwise.app/{fname}">
<meta name="theme-color" content="#05080b">
<link rel="icon" href="icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="icon-192.png">
<meta property="og:title" content="{title} · Halfwise">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="https://halfwise.app/og.jpg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@700&family=Inter:wght@400;600&display=swap">
<link rel="stylesheet" href="pages.css">
</head>
<body>
<header class="top">
  <a class="brand" href="./"><img src="icon.svg" alt=""><span>Half<b>wise</b></span></a>
  <nav aria-label="Site">{nav}</nav>
  <a class="cta" href="./">Open Halfwise</a>
</header>
<main>
{body}
</main>
<footer class="site">
  <span>© {datetime.date.today().year} Halfwise. All rights reserved.</span>
  {"".join(f'<a href="{h}">{t}</a>' for h, t in NAV)}
  <span>Map data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors</span>
</footer>
<script>/* GoatCounter: cookie-free visit counts. Skipped for reel recordings and automated browsers. */
(function(){{var q=location.search;if(/[?&]reel=1/.test(q)||navigator.webdriver)return;var s=document.createElement("script");s.async=true;s.src="//gc.zgo.at/count.js";s.dataset.goatcounter="https://halfwise.goatcounter.com/count";document.head.appendChild(s);}})();</script>
<!-- Cloudflare Web Analytics --><script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{{"token": "d30d9be2bf774681a7b2f68b4e6656c0"}}'></script><!-- End Cloudflare Web Analytics -->
</body>
</html>
"""


ABOUT = """<h1>Group plans, solved</h1>
<p class="lead">Halfwise gets your group from "we should hang out" to "we're going to X at 7". It finds the spot that's fair for everyone using real travel times, ranks the best places to go, and lets the group vote and lock one in.</p>

<h2>How it works</h2>
<ol class="steps">
  <li><strong>Add everyone.</strong> Up to 10 people. Search an address, drop a pin, or use your current location. Or send the group an invite link so each person adds themselves.</li>
  <li><strong>Say what you're up for.</strong> Food, drinks, coffee, activities or free spots, how everyone's travelling (car, transit, bike or walking), and when you're meeting.</li>
  <li><strong>Watch the floods.</strong> Each person's location floods outward along the real streets, first one by one and then all at once. Where they meet is where it's fair to meet.</li>
  <li><strong>Get the best places.</strong> The top 5 places that are fair for everyone, with each person's travel time, whether it's open when you meet, and directions.</li>
  <li><strong>Decide together.</strong> Start a group plan: friends join from a link, vote, and the host locks it in. Everyone gets a calendar invite and a leave-at time.</li>
  <li><strong>Plan again in one tap.</strong> Save your groups ("Friday crew", "Family") and see your recent picks so you don't repeat the same place.</li>
</ol>

<h2>Three ways to be fair</h2>
<div class="table-wrap"><table>
  <thead><tr><th>Choice</th><th>What it does</th><th>Good for</th></tr></thead>
  <tbody>
    <tr><td><strong>Fairest</strong></td><td>Makes the longest trip as short as possible.</td><td>Nobody wants to be the one driving an hour.</td></tr>
    <tr><td><strong>Balanced</strong></td><td>A weighted average of everyone's travel time, where long trips count extra.</td><td>Most groups. Leans toward where most people are without stranding anyone.</td></tr>
    <tr><td><strong>Least total</strong></td><td>Keeps everyone's combined travel as low as possible.</td><td>Saving the most time overall, even if one person travels more.</td></tr>
  </tbody>
</table></div>

<h2>Where the data comes from</h2>
<p>Roads, transit lines and places come from <a href="https://www.openstreetmap.org/">OpenStreetMap</a>, the free map built by volunteers. Halfwise pre-builds the road network for major North American regions so results appear in a second or two. Outside those regions it asks the free OpenStreetMap routing service (OSRM) for travel times.</p>
<p>Travel times are estimates. Driving times don't include live traffic. Transit estimates use subway, LRT, streetcar and commuter rail lines, plus buses on main roads, with average waits; exact timetables aren't included.</p>

<p><a class="cta" href="./">Find your spot</a></p>
"""

FAQ_ITEMS = [
    ("Is Halfwise free?", "Yes. There's no account and no paywall. The site may show a small number of ads to cover its costs."),
    ("How many people can I add?", "Up to 10 starting points."),
    ("How is this different from picking the halfway point on a map?",
     "A straight-line midpoint ignores roads, highways, rivers and transit. Halfwise uses real travel times along the street network, so the spot is fair in minutes, not just in distance."),
    ("What do Fairest, Balanced and Least total mean?",
     "Fairest makes the longest trip as short as possible. Balanced is a weighted average of everyone's travel time where long trips count extra. Least total keeps everyone's combined travel lowest. Halfwise shows all three so you can compare."),
    ("How does the invite link work?",
     "Tap Invite friends to share a link that contains the group: names, approximate locations, travel mode and meeting time. A friend opens it, adds their own location, and shares the updated link back to the group. Anyone with the link can see those locations, so only share it with people you trust."),
    ("How accurate are the travel times?",
     "They're estimates. Driving uses speed limits and road types without live traffic. Transit uses rapid transit lines and buses on main roads with average waits; exact timetables aren't included. Use the Route links to check a trip in Google Maps before you leave."),
    ("Which areas are covered?",
     "Major North American metros have a pre-built street map for instant results, including Toronto, Ottawa, Montreal, Vancouver, Calgary, New York, Chicago, Los Angeles, Houston, Dallas and many more. Elsewhere, Halfwise uses the free OpenStreetMap routing service. Transit mode only works inside the pre-built areas."),
    ("Why is a restaurant missing, or its hours wrong?",
     "Places and opening hours come from OpenStreetMap, which volunteers keep up to date. You can add or fix a place yourself at openstreetmap.org, and it will appear in Halfwise after the next monthly update."),
    ("What are saved groups?",
     "Tap Save this group to keep a group's names and locations in your browser. Next time, tap Load or Plan again to start a new plan with the same people in one tap. Saved groups and recent picks stay on your device only."),
    ("How do group plans work?",
     "Tap Start a group plan and share the link in your group chat. Friends open it, type their name and add where they're coming from. No account needed. Everyone sees the same fair meeting spot and top places, votes on where to go, and the host locks one in. Then everyone can add it to their calendar."),
    ("Do I need an account?",
     "No. Everything works without one. Signing in with Google is optional: it keeps your saved places (like Home and Work), saved groups and recent picks on all your devices. You can download your data or delete your account at any time."),
    ("Do you store my location?", "Not for regular searches: those are calculated in your browser, and Halfwise has no accounts. If you join a group plan, your name and location (rounded to about 10 metres) are stored with that plan so the group can see them, and the plan is deleted automatically after 7 days. See the privacy policy."),
    ("Can I install it on my phone?", "Yes. Open halfwise.app in your phone's browser and choose Add to Home Screen (Safari) or Install app (Chrome)."),
]
FAQ = "<h1>Frequently asked questions</h1>\n<p class=\"lead\">Quick answers about how Halfwise works.</p>\n" + "\n".join(
    f"<details><summary>{q}</summary><p>{a}</p></details>" for q, a in FAQ_ITEMS)

PRIVACY = f"""<h1>Privacy policy</h1>
<p class="muted">Last updated {UPDATED}</p>
<p class="lead">Halfwise is built to work without knowing who you are. There are no accounts, and the locations you enter are processed in your browser.</p>

<h2>What stays on your device</h2>
<p>The people, locations, travel settings and meeting time you enter are saved in your browser's local storage so they're still there next time. Unless you use a group plan (below), they aren't sent to a Halfwise server. Clearing your browser's site data removes them.</p>

<h2>Services your browser talks to</h2>
<p>To work, the site loads data from these services. Each receives the request your browser makes (including your IP address) under its own privacy policy:</p>
<ul>
  <li><strong>Map tiles and pre-built road data:</strong> GitHub Pages and Cloudflare host the site and its map files. Esri provides the background map images.</li>
  <li><strong>Address search and place names:</strong> Photon by Komoot (and OpenStreetMap Nominatim as a backup) receives what you type in the search box, and the coordinates of pins and meeting spots so they can be named.</li>
  <li><strong>Travel times outside the pre-built areas:</strong> the OpenStreetMap routing service (OSRM) at routing.openstreetmap.de and router.project-osrm.org receives the coordinates of your group and candidate meeting spots.</li>
  <li><strong>Nearby places outside the pre-built areas:</strong> Overpass API servers receive the coordinates of the meeting spot.</li>
  <li><strong>Fonts:</strong> Google Fonts.</li>
</ul>

<h2>Your location</h2>
<p>If you tap Use my location, your browser asks for permission first. The position is used to add you to the group and isn't stored anywhere except your own browser.</p>

<h2>Group plans</h2>
<p>If you start or join a group plan, Halfwise stores that plan on Cloudflare (our hosting provider) so everyone in the group can see it: each person's name, their location rounded to about 10 metres, the plan's travel settings and meeting time, votes, and the chosen place. Anyone with the plan link can see this, so only share it with your group. Plans are deleted automatically 7 days after they're created. You can leave a plan at any time, which removes your name, location and vote from it.</p>
<p>To stop abuse, the service counts requests per IP address for a few minutes. IP addresses aren't stored with plans.</p>

<h2>Accounts (optional)</h2>
<p>You can use Halfwise without an account. If you choose <strong>Sign in with Google</strong>, Google tells us your name, email address and a Google account ID. We use them only to identify your account. We don't get your Google password or access to anything else in your Google account.</p>
<p>When you're signed in, these are stored with your account on Cloudflare so they're on all your devices: your saved places (for example "Home", with its location), saved groups (names and locations), recent picks, and access to group plans you've joined. You can download all of it, or delete your account and everything in it immediately, from the account box in the app. Signing out leaves a copy on that device until you clear your browser data. We don't sell or share this data, and we don't use it for advertising.</p>

<h2>Invite links</h2>
<p>An invite link contains the group's names, locations (rounded to about 10 metres), travel mode and meeting time, encoded in the link itself. Anyone who has the link can read them. Only share it with people you'd tell where you're coming from.</p>

<h2>Ads and analytics</h2>
<p>Halfwise may show ads from Google AdSense. Google and its partners may use cookies or similar technology to show ads based on your visits to this and other sites. You can manage personalised ads at <a href="https://adssettings.google.com">Google Ad Settings</a> and learn more at <a href="https://policies.google.com/technologies/ads">How Google uses information from sites that use its services</a>. Visitors in regions that require it are asked for consent first.</p>
<p>Halfwise uses two cookie-free analytics tools: Cloudflare Web Analytics, for visit counts and page speed, and GoatCounter, for visit counts and which features get used (for example, how often someone taps Find the spot or Invite friends, the travel mode chosen and the number of people in a group). Neither one uses cookies, tracks you across sites, or receives your names, addresses or locations. Like any website, they receive your browser's request, including your IP address, which GoatCounter doesn't store.</p>

<h2>Children</h2>
<p>Halfwise isn't directed at children under 13 and doesn't knowingly collect their information.</p>

<h2>Changes and contact</h2>
<p>If this policy changes, the date at the top will change too. Questions? <a href="contact.html">Contact us</a>.</p>
"""

CONTACT = """<h1>Contact</h1>
<p class="lead">Questions, feedback, a city you'd like covered, or a bug to report? Send an email.</p>
<p class="email">hello@halfwise.app</p>
<p class="muted">We read everything, and usually reply within a few days.</p>
<h2>Fixing map data</h2>
<p>Roads, transit lines, places and opening hours come from OpenStreetMap. If something's missing or wrong, the fastest fix is to edit it at <a href="https://www.openstreetmap.org/">openstreetmap.org</a>. Changes show up in Halfwise after the next update.</p>
<h2>Business enquiries</h2>
<p>Interested in featuring your venue near popular meeting spots, or using Halfwise for events or a team? Email us at the address above.</p>
"""

PAGES = [
    ("about.html", "How it works", "How Halfwise finds a fair meeting spot for up to 10 people using real travel times, and finds things to do nearby.", ABOUT),
    ("faq.html", "FAQ", "Answers to common questions about Halfwise: coverage, accuracy, invite links, privacy and more.", FAQ),
    ("privacy.html", "Privacy policy", "How Halfwise handles your data: no accounts, locations processed in your browser.", PRIVACY),
    ("contact.html", "Contact", "Get in touch with Halfwise.", CONTACT),
]

if __name__ == "__main__":
    for fname, title, desc, body in PAGES:
        with open(fname, "w", encoding="utf-8") as f:
            f.write(page(fname, title, desc, body))
        print("wrote", fname)
