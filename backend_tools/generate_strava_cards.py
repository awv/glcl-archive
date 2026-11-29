#!/usr/bin/env python3
"""
GLCL Archive — Strava-Style Share Card Generator
Generates high-resolution 1200x630 composite social cards for athletes:
full-bleed action photo with crisp Strava-style athletic stats overlaid directly on top.
"""

import os
import sys
import json
import re
import io
import urllib.request
import ssl
import certifi
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_JS_PATH = BASE_DIR / "data.js"
FEATURED_PHOTOS_PATH = BASE_DIR / "assets" / "data" / "athlete_featured_photos.json"
ATHLETE_HEADERS_PATH = BASE_DIR / "assets" / "data" / "athlete_headers.json"
ATHLETE_PHOTOS_PATH = BASE_DIR / "assets" / "data" / "athlete_photos.json"
CLUB_COLOURS_PATH = BASE_DIR / "assets" / "data" / "club_colours.json"
CARDS_DIR = BASE_DIR / "assets" / "cards"

def get_ordinal(n):
    if not n or n >= 999:
        return ""
    n = int(n)
    s = ["th", "st", "nd", "rd"]
    v = n % 100
    if 11 <= v <= 13:
        return "th"
    return s[v % 10] if (v % 10) < len(s) else "th"

def slugify(text):
    text = (text or "").lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")

def get_name_key(text):
    if not text:
        return ""
    words = re.sub(r"[,\.]", "", text.lower()).split()
    return " ".join(sorted(words))

def hex_to_rgb(hex_str, default=(2, 132, 199)):
    if not hex_str:
        return default
    hex_str = hex_str.lstrip("#")
    try:
        return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))
    except Exception:
        return default

def get_system_font(name_bold=True, size=24):
    paths = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if name_bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if name_bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if name_bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if name_bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf" if name_bold else "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
    ]
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()

def render_strava_card(runner_data, photo_url, club_color_rgb=(2, 132, 199), output_path=None):
    target_w, target_h = 1200, 630

    # 1. Fetch & scale background photo
    src_img = None
    try:
        if photo_url.startswith("http"):
            ssl_ctx = ssl.create_default_context(cafile=certifi.where())
            req = urllib.request.Request(photo_url, headers={"User-Agent": "Mozilla/5.0 GLCL/1.0"})
            with urllib.request.urlopen(req, context=ssl_ctx, timeout=12) as resp:
                src_img = Image.open(io.BytesIO(resp.read())).convert("RGB")
        elif os.path.exists(BASE_DIR / photo_url.lstrip("/")):
            src_img = Image.open(BASE_DIR / photo_url.lstrip("/")).convert("RGB")
    except Exception as e:
        print(f"    [Image fetch warning for {runner_data['displayName']}]: {e}", file=sys.stderr)

    if not src_img:
        placeholder = BASE_DIR / "assets" / "images" / "hero_placeholder.jpg"
        if placeholder.exists():
            src_img = Image.open(placeholder).convert("RGB")
        else:
            src_img = Image.new("RGB", (target_w, target_h), (15, 23, 42))

    # Scale & cover crop
    src_w, src_h = src_img.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    resized = src_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    left = (new_w - target_w) // 2
    top = int((new_h - target_h) * 0.05) # bias toward top so heads/faces are never cut off
    card = resized.crop((left, top, left + target_w, top + target_h)).convert("RGBA")

    # 2. Draw Strava-style gradients
    overlay = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)

    # Top gradient for header branding
    for y in range(150):
        alpha = int(200 * (1 - y / 150))
        draw_ov.line([(0, y), (target_w, y)], fill=(3, 7, 18, alpha))

    # Bottom gradient for stats block
    for y in range(210, target_h):
        factor = (y - 210) / (target_h - 210)
        alpha = int(245 * (factor ** 1.35))
        draw_ov.line([(0, y), (target_w, y)], fill=(3, 7, 18, alpha))

    card = Image.alpha_composite(card, overlay)
    draw = ImageDraw.Draw(card)

    # 3. Fonts
    font_name = get_system_font(name_bold=True, size=50)
    font_brand = get_system_font(name_bold=True, size=24)
    font_brand_sub = get_system_font(name_bold=False, size=15)
    font_pill = get_system_font(name_bold=True, size=13)
    font_stat_val = get_system_font(name_bold=True, size=42)
    font_stat_lbl = get_system_font(name_bold=True, size=13)
    font_sub = get_system_font(name_bold=False, size=17)

    # Top accent line in club color
    draw.rectangle([(0, 0), (target_w, 8)], fill=club_color_rgb)

    # Top Branding: GLCL Logo + Archive Text
    logo_path = BASE_DIR / "assets" / "images" / "logo.jpg"
    text_x = 50
    if logo_path.exists():
        try:
            logo_img = Image.open(logo_path).convert("RGBA")
            logo_w, logo_h = 42, 42
            logo_img = logo_img.resize((logo_w, logo_h), Image.Resampling.LANCZOS)
            mask = Image.new("L", (logo_w, logo_h), 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.rounded_rectangle([(0, 0), (logo_w, logo_h)], radius=6, fill=255)
            card.paste(logo_img, (50, 36), mask)
            text_x = 104
        except Exception:
            text_x = 50

    draw.text((text_x, 38), "GLCL ARCHIVE", font=font_brand, fill=(255, 255, 255))
    draw.text((text_x, 66), "GWENT LEISURE CENTRE LEAGUE", font=font_brand_sub, fill=(56, 189, 248))

    # Top Right Season Pill (Exact centering with anchor="mm")
    total_seasons = runner_data.get("totalSeasons", 1)
    season_text = f"{total_seasons} SEASONS STRONG"
    pill_rx1, pill_ry1, pill_rx2, pill_ry2 = target_w - 270, 42, target_w - 50, 80
    draw.rounded_rectangle([(pill_rx1, pill_ry1), (pill_rx2, pill_ry2)], radius=8, fill=(15, 23, 42, 210), outline=(56, 189, 248, 140), width=1)
    draw.text(((pill_rx1 + pill_rx2) / 2, (pill_ry1 + pill_ry2) / 2), season_text, font=font_pill, fill=(241, 245, 249), anchor="mm")

    # Bottom Overlay: Club Pill (Exact centering with anchor="mm")
    primary_club = runner_data.get("primaryClub", "GLCL COMPETITOR").upper()
    pill_w = min(420, int(len(primary_club) * 9.5) + 32)
    c_x1, c_y1, c_x2, c_y2 = 50, 335, 50 + pill_w, 367
    draw.rounded_rectangle([(c_x1, c_y1), (c_x2, c_y2)], radius=6, fill=club_color_rgb)
    draw.text(((c_x1 + c_x2) / 2, (c_y1 + c_y2) / 2), primary_club, font=font_pill, fill=(255, 255, 255), anchor="mm")

    # Runner Name (Bold White with shadow)
    display_name = runner_data.get("displayName", "ATHLETE").upper()
    if len(display_name) > 22:
        display_name = display_name[:21] + "…"
    # Subtle drop shadow for name
    draw.text((52, 382), display_name, font=font_name, fill=(0, 0, 0, 180))
    draw.text((50, 380), display_name, font=font_name, fill=(255, 255, 255))

    # Subtitle line: Category + Years competing + Miles
    primary_cat = runner_data.get("primaryCat", "COMPETITOR").upper()
    years_text = runner_data.get("yearsSpanText", "")
    miles = runner_data.get("miles", 0)
    sub_parts = [f"{primary_cat} DIVISION"]
    if years_text:
        sub_parts.append(years_text)
    sub_parts.append(f"~{miles} LEAGUE MILES")
    sub_line = " • ".join(sub_parts)
    draw.text((52, 442), sub_line, font=font_sub, fill=(148, 163, 184))

    # 5 Strava Stat Capsules
    total_races = runner_data.get("totalRaces", 0)
    cat_wins = runner_data.get("catWins", 0)
    podiums = runner_data.get("podiums", 0)
    best_xc = runner_data.get("bestXc")
    best_road = runner_data.get("bestRoad")
    venues_count = runner_data.get("uniqueVenues", 0)

    # Pick most impressive stats
    stat_3_val = str(cat_wins) if cat_wins > 0 else str(podiums)
    stat_3_lbl = "CAT WINS" if cat_wins > 0 else "PODIUMS"

    if best_xc and best_xc < 999:
        stat_4_val = f"{best_xc}{get_ordinal(best_xc)}"
        stat_4_lbl = "BEST XC"
    elif best_road and best_road < 999:
        stat_4_val = f"{best_road}{get_ordinal(best_road)}"
        stat_4_lbl = "BEST ROAD"
    else:
        stat_4_val = f"~{miles}"
        stat_4_lbl = "MILES"

    stats = [
        (str(total_races), "RACES"),
        (str(total_seasons), "SEASONS"),
        (stat_3_val, stat_3_lbl),
        (stat_4_val, stat_4_lbl),
        (str(venues_count), "VENUES")
    ]

    stat_box_w = 208
    stat_box_h = 92
    gap = 15
    start_x = 50
    start_y = 485

    for i, (val, lbl) in enumerate(stats):
        bx = start_x + i * (stat_box_w + gap)
        by = start_y
        draw.rounded_rectangle([(bx, by), (bx + stat_box_w, by + stat_box_h)], radius=12, fill=(15, 23, 42, 220), outline=(71, 85, 105, 170), width=1)
        draw.text((bx + stat_box_w / 2, by + 32), val, font=font_stat_val, fill=(255, 255, 255), anchor="mm")
        draw.text((bx + stat_box_w / 2, by + 68), lbl, font=font_stat_lbl, fill=(56, 189, 248), anchor="mm")

    final_rgb = card.convert("RGB")
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        final_rgb.save(output_path, "JPEG", quality=92)
    return final_rgb

DISAMBIGUATED_PATH = BASE_DIR / "assets" / "data" / "disambiguated_runners.json"

from concurrent.futures import ThreadPoolExecutor

def generate_all_cards(limit=None, runner_filter=None):
    CARDS_DIR.mkdir(parents=True, exist_ok=True)

    if not DISAMBIGUATED_PATH.exists():
        print("Disambiguated runners JSON not found. Running export_disambiguated_runners.js...")
        os.system(f"node {BASE_DIR}/backend_tools/export_disambiguated_runners.js")

    print("Loading datasets...")
    with open(DISAMBIGUATED_PATH, "r", encoding="utf-8") as f:
        runners = json.load(f)

    club_colours = {}
    if CLUB_COLOURS_PATH.exists():
        with open(CLUB_COLOURS_PATH, "r", encoding="utf-8") as f:
            club_colours = json.load(f).get("clubs", {})

    headers = {}
    if ATHLETE_HEADERS_PATH.exists():
        with open(ATHLETE_HEADERS_PATH, "r", encoding="utf-8") as f:
            headers = json.load(f)

    featured_photos = {}
    if FEATURED_PHOTOS_PATH.exists():
        with open(FEATURED_PHOTOS_PATH, "r", encoding="utf-8") as f:
            featured_photos = json.load(f)

    photos_db = {}
    if ATHLETE_PHOTOS_PATH.exists():
        with open(ATHLETE_PHOTOS_PATH, "r", encoding="utf-8") as f:
            photos_db = json.load(f)

    from collections import Counter
    name_slug_counts = Counter(r["nameSlug"] for r in runners)

    if runner_filter:
        runners = [r for r in runners if runner_filter.lower() in r["displayName"].lower()]

    tasks = []
    for runner_data in runners:
        display_name = runner_data["displayName"]
        primary_club = runner_data["primaryClub"]
        name_slug = runner_data["nameSlug"]
        club_slug = runner_data["clubSlug"]

        # Find photo across cascade
        n_low = display_name.lower().strip()
        c_low = primary_club.lower().strip()
        n_sorted = " ".join(sorted(re.sub(r"[,\.]", "", n_low).split()))

        candidates = [
            f"{n_sorted}|{c_low}",
            f"{n_low}|{c_low}",
            n_sorted,
            n_low
        ]

        photo_url = None
        for c in candidates:
            if c in headers and headers[c].get("url"):
                photo_url = headers[c]["url"]
                break
            if c in featured_photos and featured_photos[c].get("url"):
                photo_url = featured_photos[c]["url"]
                break

        # Check local athlete image archive
        if not photo_url:
            local_club_img = BASE_DIR / "assets" / "images" / "athletes" / f"{name_slug}-{club_slug}.jpg"
            local_img = BASE_DIR / "assets" / "images" / "athletes" / f"{name_slug}.jpg"
            if local_club_img.exists():
                photo_url = f"assets/images/athletes/{name_slug}-{club_slug}.jpg"
            elif local_img.exists():
                photo_url = f"assets/images/athletes/{name_slug}.jpg"

        # Check Flickr photo database
        if not photo_url:
            for c in candidates:
                if c in photos_db and len(photos_db[c]) > 0:
                    p = photos_db[c][0]
                    if p.get("server") and p.get("id") and p.get("secret"):
                        photo_url = f"https://live.staticflickr.com/{p['server']}/{p['id']}_{p['secret']}_b.jpg"
                        break

        # Only generate custom cards for runners who have a photo or if specific runner filtered
        if not photo_url and not runner_filter:
            continue

        if not photo_url:
            photo_url = "assets/images/hero_placeholder.jpg"

        # Club color
        club_rgb = (2, 132, 199)
        for cName, cObj in club_colours.items():
            if cName.lower() == primary_club.lower() or any(a.lower() == primary_club.lower() for a in cObj.get("aliases", [])):
                hex_c = cObj.get("primary_color", {}).get("hex")
                if hex_c:
                    club_rgb = hex_to_rgb(hex_c)
                break

        tasks.append((runner_data, photo_url, club_rgb, name_slug, club_slug))
        if limit and len(tasks) >= limit:
            break

    print(f"Generating Strava cards for {len(tasks)} runners (using ThreadPoolExecutor)...")

    def process_task(task):
        r_data, p_url, c_rgb, n_slug, cl_slug = task
        is_namesake = name_slug_counts.get(n_slug, 1) > 1
        if is_namesake and cl_slug:
            cl_out_p = CARDS_DIR / f"{n_slug}-{cl_slug}.jpg"
            render_strava_card(r_data, p_url, club_color_rgb=c_rgb, output_path=cl_out_p)
        else:
            out_p = CARDS_DIR / f"{n_slug}.jpg"
            render_strava_card(r_data, p_url, club_color_rgb=c_rgb, output_path=out_p)
            # Remove redundant duplicate -club.jpg if it exists for a unique runner
            if cl_slug:
                dup_p = CARDS_DIR / f"{n_slug}-{cl_slug}.jpg"
                if dup_p != out_p and dup_p.exists():
                    dup_p.unlink()

    workers = 12 if len(tasks) > 5 else 1
    with ThreadPoolExecutor(max_workers=workers) as executor:
        list(executor.map(process_task, tasks))

    print(f"Done! Generated {len(tasks)} custom Strava share cards in {CARDS_DIR}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--runner", type=str, default=None)
    args = parser.parse_args()
    generate_all_cards(limit=args.limit, runner_filter=args.runner)
