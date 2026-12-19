#!/usr/bin/env python3
"""Generate 1200x630 Open Graph share card and stub for 2026 Year in Review."""

import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
from generate_race_cards import get_system_font

OUT_CARD = BASE_DIR / "assets" / "cards" / "races" / "review-2026.jpg"
OUT_STUB = BASE_DIR / "share" / "review-2026.html"
MOSAIC_PATH = BASE_DIR / "assets" / "data" / "review_2026_mosaic.json"


def main():
    OUT_CARD.parent.mkdir(parents=True, exist_ok=True)
    OUT_STUB.parent.mkdir(parents=True, exist_ok=True)

    w, h = 1200, 630
    canvas = Image.new("RGB", (w, h), (3, 7, 18))

    # Build a 4x2 background collage from curated 2026 smiling photos
    if MOSAIC_PATH.exists():
        import urllib.request, ssl, io
        ssl._create_default_https_context = ssl._create_unverified_context
        items = json.loads(MOSAIC_PATH.read_text(encoding="utf-8"))[:8]
        cw, ch = w // 4, h // 2
        for idx, item in enumerate(items):
            try:
                with urllib.request.urlopen(item["url"], timeout=8) as resp:
                    tile = Image.open(io.BytesIO(resp.read())).convert("RGB")
                # Center-top crop to cw x ch
                tw, th = tile.size
                scale = max(cw / tw, ch / th)
                nw, nh = int(tw * scale), int(th * scale)
                tile = tile.resize((nw, nh), Image.Resampling.LANCZOS)
                left = (nw - cw) // 2
                top = max(0, (nh - ch) // 4)
                tile = tile.crop((left, top, left + cw, top + ch))
                canvas.paste(tile, ((idx % 4) * cw, (idx // 4) * ch))
            except Exception:
                pass

    # Dark overlay gradient for crisp legibility
    overlay = Image.new("RGBA", (w, h), (3, 7, 18, 175))
    canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(canvas)

    # Top accent bar
    draw.rectangle([(0, 0), (w, 6)], fill=(14, 165, 233))

    f_brand = get_system_font(True, 22)
    f_pill = get_system_font(True, 14)
    f_title = get_system_font(True, 62)
    f_sub = get_system_font(False, 22)
    f_val = get_system_font(True, 38)
    f_lbl = get_system_font(True, 13)

    draw.text((54, 44), "GLCL ARCHIVE • GWENT LEISURE CENTRE LEAGUE", font=f_brand, fill=(56, 189, 248))
    draw.rounded_rectangle([(54, 170), (295, 206)], radius=18, fill=(16, 185, 129))
    draw.text((174, 188), "JAN – NOV 2026 EDITION", font=f_pill, fill=(3, 7, 18), anchor="mm")

    draw.text((54, 226), "2026 YEAR IN REVIEW", font=f_title, fill=(255, 255, 255))
    draw.text((54, 305), "Beyond the Podiums: Iron Runners, Climbers, Rivalries & Smiles", font=f_sub, fill=(203, 213, 225))

    stats = [
        ("9 RACES", "MUD & TARMAC"),
        ("857", "UNIQUE ATHLETES"),
        ("13,314 MI", "TOTAL DISTANCE"),
        ("12 RUNNERS", "9-FROM-9 IRON CLUB"),
    ]
    bx = 54
    bw, bh, gap = 258, 114, 20
    by = 455
    for val, lbl in stats:
        draw.rounded_rectangle([(bx, by), (bx + bw, by + bh)], radius=14, fill=(15, 23, 42), outline=(56, 189, 248))
        draw.text((bx + bw / 2, by + 44), val, font=f_val, fill=(255, 255, 255), anchor="mm")
        draw.text((bx + bw / 2, by + 84), lbl, font=f_lbl, fill=(56, 189, 248), anchor="mm")
        bx += bw + gap

    canvas.save(OUT_CARD, "JPEG", quality=92)
    card_hash = hashlib.md5(OUT_CARD.read_bytes()).hexdigest()[:8]
    img_url = f"https://glcl.uk/assets/cards/races/review-2026.jpg?v={card_hash}"
    title = "2026 Year in Review — GLCL Archive"
    desc = "9 races, 857 athletes, 13,313.7 miles, 12 Ever-Present Iron Runners, biggest climbers, closest finishes, and a smiling 2026 photo mosaic."

    OUT_STUB.write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <meta property="og:type" content="website">
    <meta property="og:url" content="https://glcl.uk/share/review-2026.html">
    <meta property="og:title" content="{title}">
    <meta property="og:description" content="{desc}">
    <meta property="og:image" content="{img_url}">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{title}">
    <meta name="twitter:description" content="{desc}">
    <meta name="twitter:image" content="{img_url}">
    <script>window.location.replace("https://glcl.uk/review.html");</script>
</head>
<body style="background:#030712;color:#f8fafc;font-family:system-ui,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;">
    <p>Redirecting to <a href="https://glcl.uk/review.html" style="color:#38bdf8;">{title}</a>...</p>
</body>
</html>
""", encoding="utf-8")
    print(f"Rendered {OUT_CARD} and {OUT_STUB} (v={card_hash})")


if __name__ == "__main__":
    main()
