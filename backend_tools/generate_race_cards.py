#!/usr/bin/env python3
"""
GLCL Archive — Race Results Share Card Generator
Generates high-resolution 1200x630 composite social cards for race fixtures:
cinematic race photo background with macro turnout stats, male & female champions,
and league fixture details overlaid directly on top.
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
FIXTURE_ALBUMS_PATH = BASE_DIR / "assets" / "data" / "fixture_photo_albums.json"
CARDS_DIR = BASE_DIR / "assets" / "cards" / "races"

def slugify(text):
    text = (text or "").lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")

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

def format_runner_display_name(name):
    if not name:
        return "Unknown"
    parts = name.split()
    formatted = []
    for p in parts:
        if p.isupper() and len(p) > 1:
            formatted.append(p.capitalize())
        else:
            formatted.append(p)
    return " ".join(formatted)

def render_race_card(fixture_data, photo_url=None, output_path=None):
    target_w, target_h = 1200, 630

    # 1. Fetch & scale background photo
    src_img = None
    if photo_url:
        try:
            if photo_url.startswith("http"):
                ssl_ctx = ssl.create_default_context(cafile=certifi.where())
                req = urllib.request.Request(photo_url, headers={"User-Agent": "Mozilla/5.0 GLCL/1.0"})
                with urllib.request.urlopen(req, context=ssl_ctx, timeout=12) as resp:
                    src_img = Image.open(io.BytesIO(resp.read())).convert("RGB")
            elif os.path.exists(BASE_DIR / photo_url.lstrip("/")):
                src_img = Image.open(BASE_DIR / photo_url.lstrip("/")).convert("RGB")
        except Exception as e:
            print(f"    [Cover fetch warning for {fixture_data.get('fixtureKey')}]: {e}", file=sys.stderr)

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
    top = int((new_h - target_h) * 0.25)
    card = resized.crop((left, top, left + target_w, top + target_h)).convert("RGBA")

    # 2. Draw cinematic overlays
    overlay = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)

    # Top gradient for branding
    for y in range(160):
        alpha = int(220 * (1 - y / 160))
        draw_ov.line([(0, y), (target_w, y)], fill=(3, 7, 18, alpha))

    # Bottom gradient for stats block
    for y in range(180, target_h):
        factor = (y - 180) / (target_h - 180)
        alpha = int(250 * (factor ** 1.25))
        draw_ov.line([(0, y), (target_w, y)], fill=(3, 7, 18, alpha))

    card = Image.alpha_composite(card, overlay)
    draw = ImageDraw.Draw(card)

    # 3. Typography
    font_venue = get_system_font(name_bold=True, size=56)
    font_sub = get_system_font(name_bold=False, size=18)
    font_brand = get_system_font(name_bold=True, size=24)
    font_brand_sub = get_system_font(name_bold=False, size=15)
    font_pill = get_system_font(name_bold=True, size=13)
    font_meta_pill = get_system_font(name_bold=True, size=14)
    font_stat_val = get_system_font(name_bold=True, size=40)
    font_stat_lbl = get_system_font(name_bold=True, size=12)
    font_winner_title = get_system_font(name_bold=True, size=12)
    font_winner_name = get_system_font(name_bold=True, size=22)
    font_winner_meta = get_system_font(name_bold=False, size=14)

    # Top Accent Line (Green for XC, Sky Blue for Road)
    discipline = fixture_data.get("discipline", "xc").lower()
    accent_color = (16, 185, 129) if discipline == "xc" else (2, 132, 199)
    draw.rectangle([(0, 0), (target_w, 8)], fill=accent_color)

    # Top Left Branding: Logo + Archive text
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

    # Top Right Series & Fixture Pill
    season = fixture_data.get("season", "2026/2027")
    race_num = fixture_data.get("race_number", 1)
    disc_name = "CROSS COUNTRY" if discipline == "xc" else "ROAD SERIES"
    fixture_badge = f"{season} {disc_name} • FIXTURE {race_num}"
    
    badge_w = int(len(fixture_badge) * 9.2) + 36
    pill_rx2 = target_w - 50
    pill_rx1 = pill_rx2 - badge_w
    draw.rounded_rectangle([(pill_rx1, 40), (pill_rx2, 78)], radius=8, fill=(15, 23, 42, 210), outline=(56, 189, 248, 140), width=1)
    draw.text(((pill_rx1 + pill_rx2) / 2, 59), fixture_badge, font=font_pill, fill=(241, 245, 249), anchor="mm")

    # Center-Bottom: Date & Distance Pill
    date_str = fixture_data.get("date", "").strip()
    # Format YYYY-MM-DD to DD MON YYYY if possible
    m_date = re.match(r'^(\d{4})-(\d{2})-(\d{2})$', date_str)
    if m_date:
        months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
        y, m, d = m_date.group(1), int(m_date.group(2)), int(m_date.group(3))
        if 1 <= m <= 12:
            date_str = f"{d} {months[m-1]} {y}"

    dist_str = fixture_data.get("distance", "").upper().strip()
    meta_pill_parts = []
    if date_str and "UNKNOWN" not in date_str and "XX" not in date_str:
        meta_pill_parts.append(date_str)
    if dist_str and "X.X" not in dist_str:
        meta_pill_parts.append(dist_str)

    meta_pill_text = " • ".join(meta_pill_parts) if meta_pill_parts else "OFFICIAL LEAGUE FIXTURE"
    m_pill_w = int(len(meta_pill_text) * 8.5) + 32
    draw.rounded_rectangle([(50, 320), (50 + m_pill_w, 350)], radius=6, fill=accent_color)
    draw.text((50 + m_pill_w / 2, 335), meta_pill_text, font=font_meta_pill, fill=(3, 7, 18), anchor="mm")

    # Venue Name (Large Bold White with shadow)
    venue = fixture_data.get("venue", f"Fixture {race_num}").upper()
    if len(venue) > 24:
        venue = venue[:23] + "…"
    draw.text((52, 362), venue, font=font_venue, fill=(0, 0, 0, 200))
    draw.text((50, 360), venue, font=font_venue, fill=(255, 255, 255))

    # Fixture Subtitle
    sub_title = f"OFFICIAL {disc_name} RACE RESULTS & STANDINGS"
    draw.text((52, 426), sub_title, font=font_sub, fill=(148, 163, 184))

    # 4 Stat Capsules
    total_finishers = fixture_data.get("totalFinishers", 0)
    men_count = fixture_data.get("menCount", 0)
    women_count = fixture_data.get("womenCount", 0)
    winner_m = fixture_data.get("winnerM") or {}
    winner_f = fixture_data.get("winnerF") or {}

    box_y = 475
    box_h = 105

    # Capsule 1: Total Field (Width: 200)
    b1_x, b1_w = 50, 200
    draw.rounded_rectangle([(b1_x, box_y), (b1_x + b1_w, box_y + box_h)], radius=12, fill=(15, 23, 42, 220), outline=(71, 85, 105, 170), width=1)
    draw.text((b1_x + b1_w / 2, box_y + 40), str(total_finishers), font=font_stat_val, fill=(255, 255, 255), anchor="mm")
    draw.text((b1_x + b1_w / 2, box_y + 80), "TOTAL FINISHERS", font=font_stat_lbl, fill=(56, 189, 248), anchor="mm")

    # Capsule 2: Gender Split (Width: 210)
    b2_x, b2_w = b1_x + b1_w + 15, 210
    split_str = f"{men_count} / {women_count}"
    draw.rounded_rectangle([(b2_x, box_y), (b2_x + b2_w, box_y + box_h)], radius=12, fill=(15, 23, 42, 220), outline=(71, 85, 105, 170), width=1)
    draw.text((b2_x + b2_w / 2, box_y + 40), split_str, font=font_stat_val, fill=(255, 255, 255), anchor="mm")
    draw.text((b2_x + b2_w / 2, box_y + 80), "MEN  /  WOMEN", font=font_stat_lbl, fill=(56, 189, 248), anchor="mm")

    # Capsule 3: Male Winner (Width: 330)
    b3_x, b3_w = b2_x + b2_w + 15, 330
    draw.rounded_rectangle([(b3_x, box_y), (b3_x + b3_w, box_y + box_h)], radius=12, fill=(15, 23, 42, 220), outline=(71, 85, 105, 170), width=1)
    draw.text((b3_x + 16, box_y + 14), "1ST MALE FINISHER", font=font_winner_title, fill=(56, 189, 248))
    m_name = format_runner_display_name(winner_m.get("name", "TBD"))
    if len(m_name) > 20: m_name = m_name[:19] + "…"
    draw.text((b3_x + 16, box_y + 36), m_name, font=font_winner_name, fill=(255, 255, 255))
    m_time = winner_m.get("time", "")
    m_club = winner_m.get("club", "")
    if len(m_club) > 22: m_club = m_club[:21] + "…"
    m_meta = f"{m_time} • {m_club}" if m_time and m_club else (m_time or m_club or "Confirmed Results")
    draw.text((b3_x + 16, box_y + 68), m_meta, font=font_winner_meta, fill=(148, 163, 184))

    # Capsule 4: Female Winner (Width: 330)
    b4_x, b4_w = b3_x + b3_w + 15, 330
    draw.rounded_rectangle([(b4_x, box_y), (b4_x + b4_w, box_y + box_h)], radius=12, fill=(15, 23, 42, 220), outline=(71, 85, 105, 170), width=1)
    draw.text((b4_x + 16, box_y + 14), "1ST FEMALE FINISHER", font=font_winner_title, fill=(244, 114, 182))
    f_name = format_runner_display_name(winner_f.get("name", "TBD"))
    if len(f_name) > 20: f_name = f_name[:19] + "…"
    draw.text((b4_x + 16, box_y + 36), f_name, font=font_winner_name, fill=(255, 255, 255))
    f_time = winner_f.get("time", "")
    f_club = winner_f.get("club", "")
    if len(f_club) > 22: f_club = f_club[:21] + "…"
    f_meta = f"{f_time} • {f_club}" if f_time and f_club else (f_time or f_club or "Confirmed Results")
    draw.text((b4_x + 16, box_y + 68), f_meta, font=font_winner_meta, fill=(148, 163, 184))

    final_rgb = card.convert("RGB")
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        final_rgb.save(output_path, "JPEG", quality=92)
    return final_rgb

def extract_fixtures_from_data():
    if not DATA_JS_PATH.exists():
        print(f"Error: {DATA_JS_PATH} not found.")
        return []

    with open(DATA_JS_PATH, "r", encoding="utf-8") as f:
        text = f.read()

    m = re.search(r'window\.glclResults\s*=\s*(\[.*?\]);', text, re.DOTALL)
    if not m:
        print("Error: Could not extract window.glclResults from data.js")
        return []

    results = json.loads(m.group(1))

    # Load photo albums map
    albums_map = {}
    if FIXTURE_ALBUMS_PATH.exists():
        try:
            with open(FIXTURE_ALBUMS_PATH, "r", encoding="utf-8") as af:
                albums_map = json.load(af)
        except Exception:
            pass

    # Group by fixture: (season, discipline, race_number)
    grouped = {}
    for r in results:
        season = r.get("season")
        disc = r.get("discipline")
        race_num = r.get("race_number")
        if not season or not disc or not race_num:
            continue

        key = (str(season), str(disc).lower(), int(race_num))
        if key not in grouped:
            grouped[key] = {
                "season": season,
                "discipline": disc.lower(),
                "race_number": int(race_num),
                "venue": r.get("venue", f"Fixture {race_num}"),
                "date": r.get("date", ""),
                "distance": r.get("distance", ""),
                "runners": []
            }
        grouped[key]["runners"].append(r)

    fixtures = []
    for (s, d, rn), data in grouped.items():
        runners = data["runners"]
        # Skip canceled or empty fixtures
        if not runners:
            continue

        def get_gender(x):
            return str(x.get("sex") or x.get("gender") or "").upper()

        def get_pos(x):
            return int(x.get("pos") or x.get("position") or 999999)

        sorted_runners = sorted(runners, key=get_pos)
        males = [x for x in sorted_runners if get_gender(x) == "M"]
        females = [x for x in sorted_runners if get_gender(x) == "F"]

        winner_m = males[0] if males else {}
        winner_f = females[0] if females else {}

        # Slugify keys
        season_slug = slugify(s)
        disc_slug = slugify(d)
        fixture_slug = f"{disc_slug}-{season_slug}-{rn}"

        # Resolve cover image priority:
        # 1. Local file assets/images/races/<fixtureKey>.jpg
        # 2. Explicit entry in assets/data/race_covers.json
        # 3. Flickr album cover_url_large / cover_url
        # 4. Sharpest photo from assets/data/albums/<album_id>.json
        photo_url = None
        local_cover = BASE_DIR / "assets" / "images" / "races" / f"{fixture_slug}.jpg"
        if local_cover.exists():
            photo_url = str(local_cover.relative_to(BASE_DIR))

        race_covers_path = BASE_DIR / "assets" / "data" / "race_covers.json"
        if not photo_url and race_covers_path.exists():
            try:
                with open(race_covers_path, "r", encoding="utf-8") as rcf:
                    rc_map = json.load(rcf)
                if fixture_slug in rc_map and rc_map[fixture_slug]:
                    photo_url = rc_map[fixture_slug]
            except Exception:
                pass

        lookup_keys = [
            f"{s.replace('/', '_')}_{d}_{rn}",
            f"{season_slug.replace('-', '_')}_{d}_{rn}",
            fixture_slug
        ]
        matched_album_id = None
        for lk in lookup_keys:
            if lk in albums_map:
                album_info = albums_map[lk]
                matched_album_id = album_info.get("album_id")
                if not photo_url:
                    photo_url = album_info.get("cover_url_large") or album_info.get("cover_url")
                if photo_url:
                    break

        if not photo_url and matched_album_id:
            alb_json_path = BASE_DIR / "assets" / "data" / "albums" / f"{matched_album_id}.json"
            if alb_json_path.exists():
                try:
                    with open(alb_json_path, "r", encoding="utf-8") as ajf:
                        alb_photos = list(json.load(ajf).values())
                    if alb_photos:
                        alb_photos.sort(key=lambda p: p.get("sharpness", 0), reverse=True)
                        best_p = alb_photos[0]
                        if best_p.get("server") and best_p.get("id") and best_p.get("secret"):
                            photo_url = f"https://live.staticflickr.com/{best_p['server']}/{best_p['id']}_{best_p['secret']}_b.jpg"
                except Exception:
                    pass

        clean_time_m = winner_m.get("time", "").replace("00:", "", 1) if winner_m.get("time", "").startswith("00:") else winner_m.get("time", "")
        clean_time_f = winner_f.get("time", "").replace("00:", "", 1) if winner_f.get("time", "").startswith("00:") else winner_f.get("time", "")

        fixtures.append({
            "fixtureKey": fixture_slug,
            "season": s,
            "discipline": d,
            "race_number": rn,
            "venue": data["venue"],
            "date": data["date"],
            "distance": data["distance"],
            "totalFinishers": len(runners),
            "menCount": len(males),
            "womenCount": len(females),
            "winnerM": {
                "name": winner_m.get("name", ""),
                "club": winner_m.get("club", ""),
                "time": clean_time_m
            },
            "winnerF": {
                "name": winner_f.get("name", ""),
                "club": winner_f.get("club", ""),
                "time": clean_time_f
            },
            "photoUrl": photo_url
        })

    return fixtures

def generate_all_race_cards(season_filter=None):
    fixtures = extract_fixtures_from_data()
    print(f"Loaded {len(fixtures)} total fixtures from data.js")

    if season_filter:
        fixtures = [f for f in fixtures if season_filter.lower() in f["season"].lower()]
        print(f"Filtered to {len(fixtures)} fixtures matching season '{season_filter}'")

    CARDS_DIR.mkdir(parents=True, exist_ok=True)

    generated = 0
    for fix in fixtures:
        out_path = CARDS_DIR / f"{fix['fixtureKey']}.jpg"
        print(f"Rendering race card for {fix['season']} {fix['discipline'].upper()} Race #{fix['race_number']} ({fix['venue']})...")
        render_race_card(fix, photo_url=fix.get("photoUrl"), output_path=out_path)
        generated += 1

    print(f"\n✨ Generated {generated} race cards in {CARDS_DIR}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Generate 1200x630 share cards for GLCL race fixtures")
    parser.add_argument("--season", help="Filter by season (e.g. 2026/2027 or 2025/2026)")
    parser.add_argument("--fixture", help="Generate single fixture key (e.g. xc-2026-2027-1)")
    parser.add_argument("--cover", help="Override cover photo URL or local path for --fixture (persists to race_covers.json)")
    args = parser.parse_args()

    if args.fixture:
        fixtures = extract_fixtures_from_data()
        target = next((f for f in fixtures if f["fixtureKey"] == args.fixture), None)
        if not target:
            print(f"Error: Fixture {args.fixture} not found in database.")
            sys.exit(1)
        cover_url = target.get("photoUrl")
        if args.cover:
            cover_url = args.cover
            race_covers_path = BASE_DIR / "assets" / "data" / "race_covers.json"
            rc_map = {}
            if race_covers_path.exists():
                try:
                    with open(race_covers_path, "r", encoding="utf-8") as rcf:
                        rc_map = json.load(rcf)
                except Exception:
                    pass
            rc_map[args.fixture] = cover_url
            race_covers_path.parent.mkdir(parents=True, exist_ok=True)
            with open(race_covers_path, "w", encoding="utf-8") as rcf:
                json.dump(rc_map, rcf, indent=2)
            print(f"Saved custom cover for {args.fixture} into assets/data/race_covers.json")

        out_path = CARDS_DIR / f"{target['fixtureKey']}.jpg"
        render_race_card(target, photo_url=cover_url, output_path=out_path)
        print(f"Rendered: {out_path}")
    else:
        generate_all_race_cards(season_filter=args.season)
