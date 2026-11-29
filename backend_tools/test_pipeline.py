#!/usr/bin/env python3
"""
GLCL Archive — Pre-Race & Pipeline Smoke/Unit Tests
Validates album inference, registry integrity, race card extraction/rendering,
and tagger binary readiness with zero external dependencies.

Run:
    python3 -m unittest backend_tools/test_pipeline.py -v
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "backend_tools"))

from index_album import infer_album_details
from generate_race_cards import extract_fixtures_from_data, render_race_card


class TestAlbumInference(unittest.TestCase):
    def test_rogerstone_xc_26_27(self):
        res = infer_album_details("GLCL XC 26/27 — Rogerstone")
        self.assertEqual(res["season"], "2026/2027")
        self.assertEqual(res["discipline"], "xc")
        self.assertEqual(res["venue"], "Rogerstone")
        self.assertEqual(res["race_number"], 2)

    def test_glebelands_xc_full_year(self):
        res = infer_album_details("GLCL XC 2026/2027 — Glebelands")
        self.assertEqual(res["season"], "2026/2027")
        self.assertEqual(res["discipline"], "xc")
        self.assertEqual(res["venue"], "Glebelands")
        self.assertEqual(res["race_number"], 1)

    def test_road_series_cwmbran(self):
        res = infer_album_details("GLCL Road Series 2026 — Cwmbran")
        self.assertEqual(res["season"], "2025/2026")
        self.assertEqual(res["discipline"], "road")
        self.assertEqual(res["venue"], "Cwmbran")
        self.assertEqual(res["race_number"], 4)

    def test_explicit_race_number_overrides_venue(self):
        res = infer_album_details("GLCL XC 26/27 Race 5 — Newport")
        self.assertEqual(res["race_number"], 5)
        self.assertEqual(res["venue"], "Newport")


class TestRegistryAndDataIntegrity(unittest.TestCase):
    def test_runner_registry_valid_and_populated(self):
        reg_path = BASE_DIR / "backend_tools" / "glcl_runner_registry.json"
        self.assertTrue(reg_path.exists(), "glcl_runner_registry.json is missing")
        with open(reg_path, "r", encoding="utf-8") as f:
            reg = json.load(f)
        runners = reg.get("runners", [])
        self.assertGreater(len(runners), 1000, "Registry should have >1000 registered runners")

        # Ensure 2026/2027 Race 1 finishers exist in active registry
        reg_bibs = {str(r.get("bib", "")).strip() for r in runners if r.get("bib")}
        data_js = (BASE_DIR / "data.js").read_text(encoding="utf-8")
        m = re.search(r"window\.glclResults\s*=\s*(\[.*?\]);", data_js, re.DOTALL)
        self.assertIsNotNone(m, "Could not parse window.glclResults from data.js")
        results = json.loads(m.group(1))
        r1 = [r for r in results if r.get("season") == "2026/2027" and r.get("race_number") == 1 and r.get("discipline") == "xc"]
        self.assertGreater(len(r1), 200)
        for row in r1:
            self.assertIn(str(row.get("bib", "")).strip(), reg_bibs)


class TestRaceCardsAndStubs(unittest.TestCase):
    def test_extract_fixtures_parses_winners_and_splits(self):
        fixtures = extract_fixtures_from_data()
        self.assertGreater(len(fixtures), 100)
        r1 = next((f for f in fixtures if f["fixtureKey"] == "xc-2026-2027-1"), None)
        self.assertIsNotNone(r1, "xc-2026-2027-1 missing from extracted fixtures")
        self.assertGreater(r1["menCount"], 0, "menCount must be > 0 (check 'sex' field mapping)")
        self.assertGreater(r1["womenCount"], 0, "womenCount must be > 0 (check 'sex' field mapping)")
        self.assertEqual(r1["menCount"] + r1["womenCount"], r1["totalFinishers"])
        self.assertTrue(r1["winnerM"].get("name"), "Male winner name missing")
        self.assertTrue(r1["winnerF"].get("name"), "Female winner name missing")

    def test_render_race_card_dimensions(self):
        fixtures = extract_fixtures_from_data()
        r1 = next(f for f in fixtures if f["fixtureKey"] == "xc-2026-2027-1")
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "test_card.jpg"
            render_race_card(r1, photo_url=None, output_path=out_path)
            self.assertTrue(out_path.exists())
            with Image.open(out_path) as im:
                self.assertEqual(im.size, (1200, 630))


class TestResultsParsingIntegrity(unittest.TestCase):
    def test_2026_2027_fixtures_have_no_anomalies(self):
        results_dir = BASE_DIR / "backend_tools" / "results_source"
        fixture_files = sorted(results_dir.glob("*_2026_2027_*.txt"))
        self.assertGreater(len(fixture_files), 0)

        valid_cats = {"Senior", "V35", "V40", "V45", "V50", "V55", "V60", "V65", "V70", "V75", "V80"}
        for fpath in fixture_files:
            lines = [
                l.strip() for l in fpath.read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.strip().startswith("#")
            ]
            if not lines:
                continue  # Upcoming / unrun fixture

            prev_pos = 0
            prev_sec = 0
            seen_bibs = {}
            for line in lines:
                parts = line.split()
                pos = int(parts[0])
                bib = parts[1]
                time_str = parts[-3]
                h, m, s = map(int, time_str.split(":"))
                sec = h * 3600 + m * 60 + s

                self.assertEqual(pos, prev_pos + 1, f"{fpath.name}: position gap {prev_pos} -> {pos}")
                self.assertGreaterEqual(sec, prev_sec, f"{fpath.name}: non-monotonic time at pos {pos}")
                self.assertNotEqual(bib, "0", f"{fpath.name}: unresolved bib=0 at pos {pos}")
                self.assertNotIn(bib, seen_bibs, f"{fpath.name}: duplicate bib {bib} at pos {pos}")
                self.assertRegex(line, r"\s[MF]\s+(?:Senior|V\d+)\s", f"{fpath.name}: invalid sex/cat at pos {pos}")
                self.assertNotIn(" Independent ", line, f"{fpath.name}: unmapped club 'Independent' at pos {pos}")

                seen_bibs[bib] = pos
                prev_pos = pos
                prev_sec = sec


class TestLocalToolingReadiness(unittest.TestCase):
    def test_tagger_binary_executable(self):
        if sys.platform != "darwin":
            self.skipTest("glcl-tagger is a macOS Apple Vision binary")
        tagger = BASE_DIR / "backend_tools" / "glcl-tagger"
        if not tagger.exists():
            self.skipTest("glcl-tagger binary not present in this environment")
        proc = subprocess.run([str(tagger), "--help"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("GLCL Race Photo Tagger", proc.stdout)

    def test_flickr_oauth_configured_locally(self):
        cfg_path = BASE_DIR / "backend_tools" / "config.json"
        if not cfg_path.exists():
            self.skipTest("config.json not present (expected in CI)")
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        for key in ("FLICKR_API_KEY", "FLICKR_API_SECRET", "FLICKR_OAUTH_TOKEN", "FLICKR_OAUTH_TOKEN_SECRET"):
            self.assertTrue(cfg.get(key), f"Missing {key} in backend_tools/config.json")


class TestCardFontsAndCacheBusting(unittest.TestCase):
    def test_card_generators_use_scalable_truetype_fonts(self):
        from PIL import ImageFont
        from backend_tools import generate_race_cards, generate_strava_cards
        for mod in (generate_race_cards, generate_strava_cards):
            for bold in (True, False):
                font = mod.get_system_font(name_bold=bold, size=48)
                self.assertIsInstance(
                    font,
                    ImageFont.FreeTypeFont,
                    f"{mod.__name__}.get_system_font(bold={bold}) fell back to bitmap default font!"
                )
                self.assertGreaterEqual(getattr(font, "size", 0), 48)

    def test_race_stub_has_cache_buster(self):
        stub = BASE_DIR / "share" / "results" / "xc-2026-2027-2.html"
        if not stub.exists():
            self.skipTest("xc-2026-2027-2.html stub not generated yet")
        html = stub.read_text(encoding="utf-8")
        self.assertRegex(html, r'og:image"\s+content="https://glcl\.uk/assets/cards/races/xc-2026-2027-2\.jpg\?v=[0-9a-f]{8}"')


if __name__ == "__main__":
    unittest.main()
