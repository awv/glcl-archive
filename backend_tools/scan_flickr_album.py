#!/usr/bin/env python3
"""
GLCL Flickr Album Auto-Indexer (Fast Batching)
Streams photos directly from a Flickr album, detects bib numbers using Apple Vision Neural Engine,
and stores the tag mappings in assets/data/photo_tags.json for instant search on photos.html.
Requires zero local storage and no re-uploading!
"""

import sys
import os
import json
import ssl
import urllib.request
import subprocess
import argparse
from pathlib import Path
import shutil
from PIL import Image, ImageFilter, ImageStat

FLICKR_API_KEY = os.environ.get("FLICKR_API_KEY", "")
FLICKR_API_SECRET = os.environ.get("FLICKR_API_SECRET", "")
FLICKR_OAUTH_TOKEN = os.environ.get("FLICKR_OAUTH_TOKEN", "")
FLICKR_OAUTH_TOKEN_SECRET = os.environ.get("FLICKR_OAUTH_TOKEN_SECRET", "")

cfg = Path(__file__).parent / "config.json"
if cfg.exists():
    try:
        with open(cfg) as f:
            cdata = json.load(f)
            FLICKR_API_KEY = FLICKR_API_KEY or cdata.get("FLICKR_API_KEY", "")
            FLICKR_API_SECRET = FLICKR_API_SECRET or cdata.get("FLICKR_API_SECRET", "")
            FLICKR_OAUTH_TOKEN = FLICKR_OAUTH_TOKEN or cdata.get("FLICKR_OAUTH_TOKEN", "")
            FLICKR_OAUTH_TOKEN_SECRET = FLICKR_OAUTH_TOKEN_SECRET or cdata.get("FLICKR_OAUTH_TOKEN_SECRET", "")
    except Exception:
        pass

# API key is validated when Flickr API calls are made (so offline imports/tests in CI succeed)

INDEX_FILE = Path("assets/data/photo_tags.json")
TAGGER_BIN = Path("backend_tools/glcl-tagger").resolve() if Path("backend_tools/glcl-tagger").exists() else Path("./glcl-tagger").resolve()

ssl_ctx = ssl._create_unverified_context()
ssl._create_default_https_context = ssl._create_unverified_context
opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl_ctx))
opener.addheaders = [("User-Agent", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")]
urllib.request.install_opener(opener)

def call_flickr_api(method, extra_params=None, timeout=15):
    """
    Unified Flickr REST caller supporting both public unauthenticated requests
    and signed OAuth 1.0a requests (for private/unlisted albums).
    """
    if not FLICKR_API_KEY:
        raise RuntimeError("FLICKR_API_KEY not set. Please set FLICKR_API_KEY environment variable or populate backend_tools/config.json.")
    endpoint = "https://api.flickr.com/services/rest/"
    params = {
        "method": method,
        "api_key": FLICKR_API_KEY,
        "format": "json",
        "nojsoncallback": "1"
    }
    if extra_params:
        params.update(extra_params)

    if FLICKR_OAUTH_TOKEN and FLICKR_API_SECRET and FLICKR_OAUTH_TOKEN_SECRET:
        import time, uuid, hmac, hashlib, base64, urllib.parse
        oauth_params = dict(params)
        oauth_params["oauth_nonce"] = uuid.uuid4().hex
        oauth_params["oauth_timestamp"] = str(int(time.time()))
        oauth_params["oauth_consumer_key"] = FLICKR_API_KEY
        oauth_params["oauth_signature_method"] = "HMAC-SHA1"
        oauth_params["oauth_version"] = "1.0"
        oauth_params["oauth_token"] = FLICKR_OAUTH_TOKEN

        def pe(s): return urllib.parse.quote(str(s), safe='~-._')
        sorted_p = sorted(oauth_params.items(), key=lambda x: (pe(x[0]), pe(x[1])))
        p_str = "&".join(f"{pe(k)}={pe(v)}" for k, v in sorted_p)
        base_s = f"GET&{pe(endpoint)}&{pe(p_str)}"
        sign_key = f"{pe(FLICKR_API_SECRET)}&{pe(FLICKR_OAUTH_TOKEN_SECRET)}"
        sig = hmac.new(sign_key.encode('utf-8'), base_s.encode('utf-8'), hashlib.sha1).digest()
        oauth_params["oauth_signature"] = base64.b64encode(sig).decode('utf-8')

        q_str = "&".join(f"{pe(k)}={pe(v)}" for k, v in oauth_params.items())
        url = f"{endpoint}?{q_str}"
    else:
        import urllib.parse
        url = f"{endpoint}?{urllib.parse.urlencode(params)}"

    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (GLCL Flickr Client)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))

def calculate_subject_sharpness(img_path):
    """
    Computes localized subject sharpness using Laplacian edge variance.
    Divides the frame into a 4x4 grid (16 tiles) and returns the maximum tile sharpness.
    This protects intentional artistic bokeh (e.g. blurry foreground rocks/crowds or creamy backgrounds)
    while catching genuine motion blur or missed focus on the subject.
    """
    try:
        im = Image.open(img_path).convert("L")
        kernel = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)
        edges = im.filter(kernel)
        w, h = im.size
        grid_w, grid_h = w // 4, h // 4
        max_var = 0.0
        for r in range(4):
            for c in range(4):
                box = (c * grid_w, r * grid_h, (c + 1) * grid_w, (r + 1) * grid_h)
                tile = edges.crop(box)
                var = ImageStat.Stat(tile).var[0]
                if var > max_var:
                    max_var = var
        return round(max_var, 1)
    except Exception:
        return 0.0

def fetch_album_photos(photoset_id, max_photos=50):
    photos = []
    page = 1
    per_page = min(max_photos, 500) if (max_photos and max_photos > 0) else 500

    while True:
        if max_photos and max_photos > 0 and len(photos) >= max_photos:
            break
        try:
            data = call_flickr_api(
                "flickr.photosets.getPhotos",
                {
                    "photoset_id": photoset_id,
                    "extras": "url_m,url_l,url_h,url_k,url_3k,url_4k,tags",
                    "per_page": per_page,
                    "page": page
                }
            )
        except Exception as e:
            print(f"Error fetching album metadata: {e}")
            break

        photoset = data.get("photoset", {})
        batch = photoset.get("photo", [])
        if not batch:
            if data.get("stat") != "ok":
                print(f"Flickr API warning: {data.get('message', 'Failed to fetch photoset')}")
            break

        photos.extend(batch)
        total_pages = int(photoset.get("pages", 1))
        if page >= total_pages:
            break
        page += 1

    return photos if (not max_photos or max_photos <= 0) else photos[:max_photos]

def extract_album_id(val):
    if not val:
        return ""
    val = str(val).strip().rstrip("/")
    if "/" in val:
        val = val.split("/")[-1]
    return val

def scan_album(album_id, season="2026/2027", limit=30, index_file=INDEX_FILE, min_sharpness=250, force=False):
    album_id = extract_album_id(album_id)
    if not TAGGER_BIN.exists():
        print("Error: backend_tools/glcl-tagger binary not found. Please compile it first.")
        return 0, 0

    index_file = Path(index_file)
    index_file.parent.mkdir(parents=True, exist_ok=True)
    existing_index = {}
    if index_file.exists():
        try:
            with open(index_file, "r") as f:
                existing_index = json.load(f)
        except Exception:
            existing_index = {}

    # Automatically resolve fixture metadata if mapped
    album_map_file = Path("assets/data/fixture_photo_albums.json")
    race_number = None
    venue_name = ""
    if album_map_file.exists():
        try:
            with open(album_map_file) as f:
                amap = json.load(f)
            info = amap.get(album_id) or next((v for v in amap.values() if v.get("album_id") == album_id), None)
            if info:
                season = info.get("season") or season
                race_number = info.get("race_number")
                venue_name = info.get("venue") or ""
        except Exception:
            pass

    print(f"=================================================================")
    print(f"📸 Streaming Flickr Album: {album_id} (Limit: {limit} photos)")
    fix_str = f"Season: {season}" + (f" | Race #{race_number}" if race_number else "") + (f" ({venue_name})" if venue_name else "")
    print(f"{fix_str} | Min Subject Sharpness: {min_sharpness}")
    print(f"=================================================================")

    photos = fetch_album_photos(album_id, max_photos=limit)
    print(f"Fetched {len(photos)} photos from Flickr album metadata.")

    temp_dir = Path("/tmp/glcl_flickr_batch")
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    scanned_ids_file = Path("backend_tools/scanned_unassigned_ids.json")
    scanned_unassigned = set()
    if scanned_ids_file.exists():
        try:
            with open(scanned_ids_file, "r") as suf:
                scanned_unassigned = set(json.load(suf))
        except Exception:
            pass

    to_download = []
    for p in photos:
        pid = str(p["id"])
        if force or (pid not in existing_index and pid not in scanned_unassigned):
            to_download.append(p)

    print(f"Photos to analyze: {len(to_download)} (Already indexed: {len(photos) - len(to_download)})\n")

    if not to_download:
        print("All requested photos already indexed!")
        return 0, len(existing_index)

    CHUNK_SIZE = 350
    chunks = [to_download[i:i + CHUNK_SIZE] for i in range(0, len(to_download), CHUNK_SIZE)]
    print(f"Processing in {len(chunks)} batch(es) of up to {CHUNK_SIZE} photos each...\n")

    tagged_count = 0
    skipped_blur_count = 0
    import re
    ansi_escape = re.compile(r'\x1b\[[0-9;]*[a-zA-Z]')
    photo_lookup = {str(p["id"]): p for p in photos}

    from concurrent.futures import ThreadPoolExecutor, as_completed

    for chunk_idx, chunk in enumerate(chunks, 1):
        print(f"\n=================================================================")
        print(f"📦 Batch {chunk_idx}/{len(chunks)}: Analyzing {len(chunk)} photos...")
        print(f"=================================================================")

        if temp_dir.exists():
            shutil.rmtree(temp_dir)
        temp_dir.mkdir(parents=True, exist_ok=True)

        def dl_task(p):
            import time
            pid = str(p["id"])
            urls = [u for u in [p.get("url_h"), p.get("url_l"), p.get("url_m")] if u]
            if not urls:
                return False
            temp_img = temp_dir / f"photo_{pid}.jpg"
            for img_url in urls:
                try:
                    urllib.request.urlretrieve(img_url, temp_img)
                    return True
                except Exception as e:
                    if "429" in str(e):
                        time.sleep(0.35)
                    continue
            return False

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(dl_task, p) for p in chunk]
            done_count = 0
            for f in as_completed(futures):
                if f.result():
                    done_count += 1
                print(f"  [{done_count}/{len(chunk)}] Downloaded previews", end="\r")

        print(f"\nDownloaded {done_count} previews. Running Apple Vision Neural OCR...\n")

        cmd = [str(TAGGER_BIN), str(temp_dir), "--season", season, "--json"]
        if race_number:
            cmd.extend(["--race", str(race_number)])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        output = proc.stdout

        batch_tagged = 0
        for raw_line in output.splitlines():
            raw_line = raw_line.strip()
            if not (raw_line.startswith("{") and raw_line.endswith("}")):
                continue
            try:
                res = json.loads(raw_line)
            except Exception:
                continue

            photo_fn = res.get("photo", "")
            if "photo_" not in photo_fn:
                continue
            pid_part = photo_fn.replace("photo_", "").split(".")[0]
            matches = res.get("matches", [])

            photo_obj = photo_lookup.get(pid_part, {})
            server = photo_obj.get("server", "")
            secret = photo_obj.get("secret", "")
            url_m = photo_obj.get("url_m") or (f"https://live.staticflickr.com/{server}/{pid_part}_{secret}_m.jpg" if server and secret else "")
            url_l = photo_obj.get("url_l") or (f"https://live.staticflickr.com/{server}/{pid_part}_{secret}_b.jpg" if server and secret else "")

            temp_img = temp_dir / f"photo_{pid_part}.jpg"
            sharpness = calculate_subject_sharpness(temp_img) if temp_img.exists() else 0.0

            if not matches:
                entry = {
                    "bib": "",
                    "name": "",
                    "club": "",
                    "runners": [],
                    "album_id": album_id,
                    "server": server,
                    "secret": secret,
                    "url_m": url_m,
                    "url_l": url_l,
                    "sharpness": 0.0
                }
            elif min_sharpness > 0 and sharpness > 0 and sharpness < min_sharpness:
                skipped_blur_count += 1
                print(f"  🟡 Photo {pid_part} skipped: blurry/low sharpness ({sharpness} < {min_sharpness})")
                entry = {
                    "bib": "",
                    "name": "",
                    "club": "",
                    "runners": [],
                    "album_id": album_id,
                    "server": server,
                    "secret": secret,
                    "url_m": url_m,
                    "url_l": url_l,
                    "sharpness": sharpness
                }
            else:
                primary = matches[0]
                runner_list = [{"bib": m["bib"], "name": m.get("name", ""), "club": m.get("club", "")} for m in matches]
                entry = {
                    "bib": primary["bib"],
                    "name": primary.get("name", ""),
                    "club": primary.get("club", ""),
                    "runners": runner_list,
                    "album_id": album_id,
                    "server": server,
                    "secret": secret,
                    "url_m": url_m,
                    "url_l": url_l,
                    "sharpness": sharpness
                }
                tagged_count += 1
                batch_tagged += 1
                if len(runner_list) > 1:
                    desc_str = ", ".join([f"Bib #{r['bib']} ({r['name'] or 'Unregistered'})" for r in runner_list])
                    print(f"  🟢 Photo {pid_part} → {len(runner_list)} RUNNERS: {desc_str} [Sharpness: {sharpness}]")
                else:
                    print(f"  🟢 Photo {pid_part} → Bib #{primary['bib']} ({primary.get('name', '')} • {primary.get('club', '')}) [Sharpness: {sharpness}]")

            for sz_key in ["url_h", "url_k", "url_3k", "url_4k"]:
                if photo_obj.get(sz_key):
                    entry[sz_key] = photo_obj[sz_key]

            existing_index[pid_part] = entry

        # Clean up batch temp folder
        shutil.rmtree(temp_dir, ignore_errors=True)

        # Save index file incrementally after every batch
        with open(index_file, "w") as f:
            json.dump(existing_index, f, indent=2)
        print(f"💾 Batch {chunk_idx} complete: {batch_tagged} photos tagged. Total in index: {len(existing_index)}")

    # Automatically ground against official fixture finishers
    try:
        from reconcile_photo_tags import load_data, build_fixture_indices, reconcile
        pt, am, gr, ov = load_data(source_path=index_file)
        i2f, fr = build_fixture_indices(am, gr)
        reconcile(pt, i2f, fr, overrides=ov, apply_changes=True)
    except Exception as re_err:
        print(f"Note: Post-scan reconciliation skipped: {re_err}")

    print(f"\n=================================================================")
    print(f"SCAN COMPLETE: Tagged {tagged_count} photos. (Filtered out {skipped_blur_count} blurry photos)")
    print(f"Updated index saved to: {index_file} (Total indexed: {len(existing_index)})")
    print(f"Zero local storage retained (Temporary previews deleted).")
    print(f"=================================================================\n")
    return tagged_count, len(existing_index)

def main():
    parser = argparse.ArgumentParser(description="Scan Flickr album and auto-index bibs for glcl.uk/photos.html")
    parser.add_argument("album_id", help="Flickr Album/Photoset ID (e.g. 72177720324324441)")
    parser.add_argument("--season", default="2024/2025", help="Season name for bib lookup (e.g. 2024/2025 or 2026/2027)")
    parser.add_argument("--limit", type=int, default=30, help="Maximum number of photos to scan (default 30, set 0 for all photos in album)")
    parser.add_argument("--min-sharpness", type=float, default=250.0, help="Minimum subject sharpness score to index (default 250, set 0 to disable)")
    parser.add_argument("--force", action="store_true", help="Re-scan and overwrite photos even if already in index")
    args = parser.parse_args()

    scan_album(args.album_id, season=args.season, limit=args.limit, min_sharpness=args.min_sharpness, force=args.force)

if __name__ == "__main__":
    main()
