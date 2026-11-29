#!/usr/bin/env python3
"""
GLCL Archive — Race Results Social Share Stubs Generator
Generates lightweight static HTML redirect pages under /share/results/ for each race fixture.
This enables Facebook, Twitter, WhatsApp, Slack, and iMessage crawlers to display
rich Open Graph preview cards showing the 1200x630 race card graphic with
macro turnout stats, male/female champions, and direct instant redirect to results.html.
"""

import os
import sys
import json
import re
import hashlib
import urllib.parse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SHARE_DIR = BASE_DIR / "share" / "results"
CARDS_DIR = BASE_DIR / "assets" / "cards" / "races"

sys.path.insert(0, str(Path(__file__).parent))
from generate_race_cards import extract_fixtures_from_data, format_runner_display_name

BASE_URL = "https://glcl.uk"

def generate_all_race_stubs():
    SHARE_DIR.mkdir(parents=True, exist_ok=True)
    fixtures = extract_fixtures_from_data()
    print(f"Loaded {len(fixtures)} fixtures for share stubs generation...")

    generated = 0
    for fix in fixtures:
        slug = fix["fixtureKey"]
        season = fix["season"]
        disc = fix["discipline"]
        race_num = fix["race_number"]
        venue = fix["venue"]
        disc_name = "Cross Country" if disc == "xc" else "Road Series"
        total = fix["totalFinishers"]
        men = fix["menCount"]
        women = fix["womenCount"]

        m_name = format_runner_display_name(fix["winnerM"].get("name", ""))
        m_time = fix["winnerM"].get("time", "")
        f_name = format_runner_display_name(fix["winnerF"].get("name", ""))
        f_time = fix["winnerF"].get("time", "")

        winners_summary = []
        if m_name and m_name != "Tbd":
            winners_summary.append(f"Male Winner: {m_name}" + (f" ({m_time})" if m_time else ""))
        if f_name and f_name != "Tbd":
            winners_summary.append(f"Female Winner: {f_name}" + (f" ({f_time})" if f_time else ""))

        winners_str = ". ".join(winners_summary)
        if winners_str:
            winners_str = " " + winners_str + "."

        title = f"{venue} Results — {season} {disc_name} Fixture {race_num} | GLCL Archive"
        desc = f"{total} Finishers ({men} Men, {women} Women).{winners_str} View full official results, age category podiums, and race photography."

        card_path = CARDS_DIR / f"{slug}.jpg"
        if card_path.exists():
            card_hash = hashlib.md5(card_path.read_bytes()).hexdigest()[:8]
            image_url = f"{BASE_URL}/assets/cards/races/{slug}.jpg?v={card_hash}"
        else:
            image_url = f"{BASE_URL}/assets/images/hero_placeholder.jpg"

        target_url = f"{BASE_URL}/results.html?season={urllib.parse.quote(season)}&discipline={disc}&race={race_num}"
        stub_url = f"{BASE_URL}/share/results/{slug}.html"

        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    
    <!-- Open Graph / Facebook -->
    <meta property="og:type" content="website">
    <meta property="og:url" content="{stub_url}">
    <meta property="og:title" content="{title}">
    <meta property="og:description" content="{desc}">
    <meta property="og:image" content="{image_url}">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:image:alt" content="{title}">

    <!-- Twitter -->
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:url" content="{stub_url}">
    <meta name="twitter:title" content="{title}">
    <meta name="twitter:description" content="{desc}">
    <meta name="twitter:image" content="{image_url}">

    <!-- Direct Instant Redirect for Normal Users -->
    <script>
        window.location.replace("{target_url}");
    </script>
</head>
<body style="background:#030712; color:#f8fafc; font-family:system-ui, -apple-system, sans-serif; display:flex; align-items:center; justify-content:center; height:100vh; margin:0; text-align:center;">
    <div>
        <p style="font-size:18px; font-weight:600; margin-bottom:12px;">Redirecting to {title}...</p>
        <p style="color:#94a3b8; font-size:14px;"><a href="{target_url}" style="color:#38bdf8; text-decoration:none;">Click here if not redirected automatically</a></p>
    </div>
</body>
</html>
"""
        stub_path = SHARE_DIR / f"{slug}.html"
        with open(stub_path, "w", encoding="utf-8") as sf:
            sf.write(html_content)
        generated += 1

    print(f"✨ Successfully generated {generated} race share stubs in {SHARE_DIR}")

if __name__ == "__main__":
    generate_all_race_stubs()
