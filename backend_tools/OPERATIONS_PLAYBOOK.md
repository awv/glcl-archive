# GLCL Archive — Master Operations Playbook & SOP

This playbook defines standard operating procedures (SOP) for maintaining the **Gwent League Cross Country & Road Racing Archive**. It ensures consistent identity resolution, zero false data, and repeatable workflows across all seasons.

---

## 🏛️ Core Architectural Principles

1. **The Identity Triad**:
   - **GLCL Bib Number**: The official race number worn on kits and displayed on the website.
   - **UKA URN**: The permanent UK Athletics registration number (never changes across a runner's career).
   - **Parkrun Barcode**: The personal athlete token (`A######`) used at finish line scanners.
2. **Explicit-Only Hero Photos**:
   - Header hero photos on `athlete.html` must **never** be auto-assigned from unverified action shots. They are strictly rendered if explicitly configured in `assets/data/athlete_headers.json` or present as a dedicated portrait in `assets/images/athletes/`.
3. **Strict Club Identity**:
   - **Spirit of Monmouth RC**: Never refer to them as "Monmouth Harriers".
   - **Caldicot Running Club**: Full member club with bib series `1201+` (earlier legacy bibs `3501+`).
   - Club names and colors are governed by `assets/data/club_colours.json`.

---

## 🏃 Playbook A: Race Results Ingestion & Reconciliation

### Scenario A1: Ingesting a PDF with Bib Numbers
When the host club publishes a results PDF that includes race bibs (e.g. `BIB` column or Draft 1.1 format):

1. **Save the PDF**:
   Place the official PDF into `backend_tools/2026_Results/pdf_source/`.
   - File naming convention: `GLCL_2026~27_XC_RACE_1.pdf` or `GLCL_2026_ROAD_RACE_5.pdf`.
2. **Extract Text**:
   ```bash
   python3 backend_tools/2026_Results/parse_results.py
   ```
   *Automatically detects discipline (XC vs Road), season, and race number. Extracts `BIB` tokens after race time and populates `backend_tools/results_source/<discipline>_<season>_<race>.txt`.*
3. **Verify Metadata Headers**:
   Open the generated `.txt` file and confirm:
   ```text
   # VENUE: Glebelands
   # DATE: 2026-10-18
   # DISTANCE: 4.5 Miles
   # STATUS: Confirmed
   ```
4. **Compile Root `data.js` & Verify**:
   ```bash
   node backend_tools/parse_fixtures.js
   python3 -m unittest backend_tools/test_pipeline.py -v
   ```
   *The homepage fixture board (`index.html`) automatically marks fixtures live once `data.js` contains their finishers. Bump `?v=` cache-buster query strings on `data.js` in `index.html` / `results.html` if returning visitors have stale browser caches.*
5. **Verify & Push**:
   Inspect `git diff --stat data.js` and push to `main`.

---

### Scenario A2: Ingesting Barcode / URN-Only Results (No Bib Numbers in PDF)
When a host club records only finish tokens (e.g. `A8076042` Parkrun barcodes):

1. **Ensure Registry is Current**:
   ```bash
   python3 backend_tools/update_registry.py
   ```
2. **Run Parser**:
   ```bash
   python3 backend_tools/2026_Results/parse_results.py
   ```
   *The parser will detect `bib = "0"` and cross-reference `backend_tools/glcl_runner_registry.json` by Barcode first, then URN, then normalized full name + club. All 275+ runners are resolved to their official bib numbers automatically.*
3. **Compile Database**:
   ```bash
   node backend_tools/parse_fixtures.js
   ```

---

### Scenario A3: Reconciling Predictions Against Organiser Updates
If comparing predicted numbers against a newly updated organiser sheet:

1. Run the reconciliation script to verify 100% parity:
   ```bash
   python3 -c "
   import json, re
   # cross-reference results_source against glcl_runner_registry.json
   "
   ```
2. Check for **Bib Changes**:
   Verify whether runners with reissued numbers (e.g. Joby Eynon `8149`, *was 8033*) ran with their new bib or old bib.
3. Check for **Typo Quirks**:
   - Check registration sheet variations (e.g. "Suzanne Willams" vs "Suzanne Williams").
   - Check middle/compound surnames (e.g. "Thomas Brisco Williams" registered as "Thomas Williams").

---

## 📋 Playbook B: League Registration & Roster Synchronization

The registration portal (`https://sites.google.com/view/glclrunning-results-and-reg/home/entry-registration`) publishes live sheets for all 10 clubs.

### Sync Workflow
Run the one-click fetcher whenever new runners join or bib changes occur:
```bash
python3 backend_tools/update_registry.py
```
This automatically:
1. Connects to all 10 published Google Sheets tabs (`gid` mapping).
2. Cleans blank rows and standardizes names and clubs.
3. Preserves notes from the "Bib Change" column (e.g. `was 8033`).
4. Overwrites `backend_tools/glcl_runner_registry.json`.

---

## 📸 Playbook C: Race Photography Indexing & Tagging

To tag race photos by bib numbers, face embeddings, or runner identity:

### 1. High-Performance OCR Tagging (macOS Apple Vision)
Use the compiled Swift binary for local albums:
```bash
# Tag an album folder
./backend_tools/glcl-tagger /path/to/race_photos/ --output assets/data/photos/xc_2026_race_1.json
```
Features:
- Native Apple Vision `VNRecognizeTextRequest` (fast, high accuracy on kits).
- Automatically matches bib numbers against registered GLCL runners.
- Stores confidence scores and bounding boxes.

### 2. Flickr Album Ingestion
```bash
python3 backend_tools/index_album.py --album-id <FLICKR_ALBUM_ID> --race-id xc_2026_2027_1
```

### 3. Manual Tag Verification & Review
```bash
python3 backend_tools/manage_tags.py --review assets/data/photos/xc_2026_race_1.json
```

### 4. Historical & Unbibbed Race Photos
For historical fixtures where bibs weren't worn (or obscured):
- **Never guess based on early pack order / finish position.** In cross country, positions shuffle continuously across laps.
- Tagging requires:
  1. Direct, high-confidence facial match against known athlete galleries.
  2. Distinctive physical markers (tattoos, personalized kit like *"OLLIE"* or *"JON"*).
  3. Exact burst continuity (within 1–3s of a verified runner).
- Any ambiguity must remain **unassigned** (`runners: []`).
- Always run `python3 backend_tools/reconcile_photo_tags.py --apply` after updating tags to regenerate `assets/data/albums/<album_id>.json` and athlete photo indices.

---

## 🎨 Playbook D: Athlete Hero Header Photos & Framing

### Explicit Header Assignment & Admin Edit Mode Security
To protect public users from seeing or tampering with editor controls, all editing features (the `📸 Choose Header` floating pill, `★ Header` card buttons, and `★ Set as Header` lightbox action) are **strictly hidden from the general public by default**.

1. **How to Activate Admin Edit Mode**:
   - **URL Parameter**: Open any athlete profile with `?admin=1` (or `?edit=1`), e.g.:
     `athlete.html?name=Joby+EYNON&admin=1`
   - **Keyboard Shortcut**: Alternatively, press **`Ctrl + Shift + E`** (or **`Cmd + Shift + E`** on Mac) on any athlete page.
   - Once activated, Admin Mode persists in your browser's `localStorage` across all athlete profiles until you exit.

2. **How to Exit Admin Edit Mode**:
   - Click the **`✕ Exit Admin`** button next to the header picker pill, or:
   - Press **`Ctrl + Shift + E`** / **`Cmd + Shift + E`** again, or:
   - Add `?admin=0` to the URL.

3. **Using the Header Picker (Admin Only)**:
   - Click **`📸 Choose Header`** (or click **`★ Header`** on any photo card).
   - In the modal:
     - Select from their tagged race photos, or enter an external image URL.
     - Adjust the **Vertical Framing** slider (`0%` top to `100%` bottom, default `25%` optimal for running portraits).
     - Click **Save as Header**.

4. **Exporting and Committing**:
   - Local edits persist immediately in your browser's `localStorage`.
   - Click **`⬇ Export athlete_headers.json`** inside the modal.
   - Replace `assets/data/athlete_headers.json` and push to git to deploy site-wide for all visitors.

5. **Custom Local Portraits**:
   - Save custom square or portrait photos directly to:
     `assets/images/athletes/<Runner_Name>.jpg`
   - The athlete page automatically picks up custom local portraits if no hero banner is explicitly chosen.

6. **AI Photo Curation (Fixing Blurry / Soft Heuristic Banners)**:
   - Offline sharpness heuristics (Laplacian edge variance) can occasionally be fooled by high-contrast background grass or foliage.
   - To evaluate facial clarity, smile, and framing with Gemini Vision and upgrade a runner's featured photo in `assets/data/athlete_featured_photos.json`:
     ```bash
     # Upgrade a specific runner
     python3 backend_tools/curate_happy_photos.py --runner "Runner Name" --gemini

     # Or batch-curate the archive
     python3 backend_tools/curate_happy_photos.py --gemini
     ```
   - Commit and push `assets/data/athlete_featured_photos.json` to update both their athlete banner and Strava share card.

---

## 🎽 Playbook E: Club Kits, Colors & Branding

### 1. Club Nomenclature Standard
| Official Name | Prohibited Alias | Primary Bib Range |
| :--- | :--- | :--- |
| **Caerleon RC** | Caerleon Running Club | `1001` – `1105` |
| **Caldicot Running Club** | Caldicot RC | `1201` – `1225` (`3501+`) |
| **Chepstow Harriers** | — | `2001` – `2156` |
| **Fairwater Runners** | Fairwater Runners Cwmbran | `3001` – `3081` |
| **Griffithstown Harriers** | — | `4001` – `4133` |
| **Islwyn RC** | Islwyn Running Club | `5001` – `5211` |
| **Lliswerry Runners** | — | `6001` – `6203` |
| **Spirit of Monmouth RC** | Monmouth Harriers (Prohibited) | `7001` – `7060` |
| **Parc Bryn Bach RC** | PBB | `8001` – `8149` |
| **Pont-Y-Pwl & District Runners** | Pontypool | `9001` – `9108` |

### 2. Kit Palettes & Variations
- Reference sample vests and t-shirts located at:  
  `assets/images/Vests/`
- Color hex codes and badge accents are defined in:  
  `assets/data/club_colours.json`

---

## 📲 Playbook F: Social Share Cards, Race Bulletins & Career Stories

The GLCL Archive generates Strava-style **1200×630** share cards for both **individual athletes** and **official race fixtures** (`results.html`).

### Automated GitHub Action Workflow
An automated workflow (`.github/workflows/update_cards.yml`) runs automatically on push to `main` whenever any of the following change:
- `data.js` (race results)
- `assets/js/corrections.js` (name merges, disambiguation)
- `assets/data/athlete_photos.json` (photo tags)
- `assets/data/athlete_headers.json` / `athlete_featured_photos.json`
- `assets/data/fixture_photo_albums.json` (race cover photos & albums)
- `assets/images/athletes/**` (custom portraits)

It executes:
1. `node backend_tools/export_disambiguated_runners.js`
2. `python3 backend_tools/generate_strava_cards.py`
3. `python3 backend_tools/generate_share_stubs.py`
4. `python3 backend_tools/generate_race_cards.py`
5. `python3 backend_tools/generate_race_stubs.py`
6. Automatically commits updated `.jpg` cards and `/share/` stubs back to GitHub with `[skip ci]`.

### Race Results Card Cover Selection Priority
When generating a race card (`assets/cards/races/<discipline>-<season>-<race>.jpg`), the cover photo is chosen in this order:
1. **Manual Override**: CLI `--cover` flag (saved to `assets/data/race_covers.json`) or a local file at `assets/images/races/<fixture-key>.jpg`.
2. **Flickr Album Cover (Automatic)**: The album's **Primary** photo on Flickr, automatically captured into `assets/data/fixture_photo_albums.json` by `index_album.py`.
3. **Sharpest Action Shot**: Highest-sharpness tagged photo from `assets/data/albums/<album_id>.json`.
4. **Fallback**: `assets/images/hero_placeholder.jpg`.

### Manual CLI Generation
```bash
# Regenerate athlete cards for all runners with photos (~40s)
python3 backend_tools/generate_strava_cards.py

# Regenerate a single runner's card
python3 backend_tools/generate_strava_cards.py --runner "Martin Thomas"

# Regenerate athlete social share redirect stubs
python3 backend_tools/generate_share_stubs.py

# Generate race results cards (for a season or single fixture)
python3 backend_tools/generate_race_cards.py --season 2026/2027
python3 backend_tools/generate_race_cards.py --fixture xc-2026-2027-2

# Override a race card cover photo with a specific image URL or local file
python3 backend_tools/generate_race_cards.py --fixture xc-2026-2027-2 --cover <IMAGE_URL_OR_PATH>

# Regenerate race Open Graph share stubs (share/results/*.html)
python3 backend_tools/generate_race_stubs.py
```

---

## 🏁 Playbook G: Race Weekend Launch Runbook (Private Flickr → Results Release)

Because runners keep the same bib number for the full season and `glcl-tagger` loads `glcl_runner_registry.json`, you can index private photos on race day before results are published.

### 1. Sunday (Race Day & Pre-Indexing)
1. Upload photos to Flickr as **Private (Only you)** so they remain hidden from public photostreams until launch.
2. Set your favourite action shot as the album's **Primary Cover** on Flickr (this becomes the Race Results Share Card background).
3. Run the OAuth-authenticated album indexer on Sunday night:
   ```bash
   python3 backend_tools/index_album.py <FLICKR_ALBUM_URL_OR_ID> --race <RACE_NUM>
   ```
   *(If OAuth tokens ever need refreshing, run `python3 backend_tools/authenticate_flickr.py`.)*

### 2. Monday (Results Release & Full Site Launch)
1. In Flickr Organise, batch-flip album permissions from Private to **Public** and ensure your chosen team/action shot is set as the **Primary Cover**.
2. Drop the official results PDF into `backend_tools/2026_Results/pdf_source/`.
3. Run the complete release pipeline so every runner can view their results, photos, and updated share cards:
   ```bash
   # Parse PDF & link album (# ALBUM: <URL> in results_source/<race>.txt)
   python3 backend_tools/2026_Results/parse_results.py
   node backend_tools/parse_fixtures.js

   # Reconcile photo tags against confirmed finishers
   python3 backend_tools/reconcile_photo_tags.py --apply

   # Regenerate all athlete & race share cards + Open Graph stubs
   node backend_tools/export_disambiguated_runners.js
   python3 backend_tools/generate_strava_cards.py
   python3 backend_tools/generate_share_stubs.py
   python3 backend_tools/generate_race_cards.py --season 2026/2027
   python3 backend_tools/generate_race_stubs.py

   # Bump ?v= cache busters on index.html, results.html, athlete.html, story.html
   # Run unit & anomaly tests, then push live
   python3 -m unittest backend_tools/test_pipeline.py -v
   git add -A && git commit -m "Publish Race <N> results, photos, and share cards" && git push origin main
   ```
   *Do **not** run `reconcile_photo_tags.py --apply` before `data.js` contains the race's finishers.*

---

## ⚡ Quick Reference CLI Cheat Sheet

```bash
# 1. Sync Runner Registration from Google Sheets
python3 backend_tools/update_registry.py

# 2. Index a Flickr album (supports private albums via OAuth)
python3 backend_tools/index_album.py <ALBUM_URL_OR_ID> --race 2

# 3. Parse a newly added PDF into text
python3 backend_tools/2026_Results/parse_results.py

# 4. Compile all fixture text files into data.js
node backend_tools/parse_fixtures.js

# 5. Reconcile photo tags against confirmed finishers
python3 backend_tools/reconcile_photo_tags.py --apply

# 6. Check git diff before pushing
git diff --stat data.js

# 7. Manually update athlete & race share cards + stubs
node backend_tools/export_disambiguated_runners.js
python3 backend_tools/generate_strava_cards.py
python3 backend_tools/generate_share_stubs.py
python3 backend_tools/generate_race_cards.py --season 2026/2027
python3 backend_tools/generate_race_stubs.py

# 8. AI-curate a runner's featured photo (fixes soft/blurry heuristic picks)
python3 backend_tools/curate_happy_photos.py --runner "Runner Name" --gemini
```
