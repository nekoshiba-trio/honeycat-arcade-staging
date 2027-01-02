#!/usr/bin/env python3
"""Regression tests for repeatable Production and Staging SEO generation."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
REPOSITORY_ROOT = SCRIPT_DIRECTORY.parents[1]
PRODUCTION_BASE = "https://nekoshiba-trio.github.io/honeycat-arcade"


class SeoGenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory(
            prefix="honeycat-seo-generation-"
        )
        self.root = Path(self.temporary_directory.name)
        (self.root / ".github" / "scripts").mkdir(parents=True)
        (self.root / "js").mkdir()
        shutil.copy2(
            SCRIPT_DIRECTORY / "generate_seo_pages.py",
            self.root / ".github" / "scripts" / "generate_seo_pages.py",
        )
        shutil.copy2(
            REPOSITORY_ROOT / "js" / "games-manifest.js",
            self.root / "js" / "games-manifest.js",
        )
        shutil.copy2(REPOSITORY_ROOT / "index.html", self.root / "index.html")
        shutil.copy2(
            REPOSITORY_ROOT / "suggestion.html",
            self.root / "suggestion.html",
        )
        self.generator = self.root / ".github" / "scripts" / "generate_seo_pages.py"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_generator(self, staging: bool) -> None:
        command = ["python3", str(self.generator)]
        if staging:
            command.append("--staging")
        subprocess.run(command, cwd=self.root, check=True, capture_output=True, text=True)

    def assert_suggestion_metadata(self, expected_robots: str) -> None:
        suggestion = (self.root / "suggestion.html").read_text(encoding="utf-8")
        robots = re.findall(
            r'<meta\s+name="robots"\s+content="([^"]*)">',
            suggestion,
            flags=re.IGNORECASE,
        )
        canonicals = re.findall(
            r'<link\s+rel="canonical"\s+href="([^"]*)">',
            suggestion,
            flags=re.IGNORECASE,
        )
        open_graph_urls = re.findall(
            r'<meta\s+property="og:url"\s+content="([^"]*)">',
            suggestion,
            flags=re.IGNORECASE,
        )
        self.assertEqual(robots, [expected_robots])
        self.assertEqual(
            canonicals,
            [f"{PRODUCTION_BASE}/suggestion.html"],
        )
        self.assertEqual(
            open_graph_urls,
            [f"{PRODUCTION_BASE}/suggestion.html"],
        )

    def assert_staging_output(self) -> None:
        self.assert_suggestion_metadata("noindex, nofollow")
        homepage = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertIn(
            '<meta name="robots" content="noindex, nofollow">',
            homepage,
        )
        self.assertIn(
            f'<link rel="canonical" href="{PRODUCTION_BASE}/">',
            homepage,
        )
        self.assertIn(
            f'<meta property="og:url" content="{PRODUCTION_BASE}/">',
            homepage,
        )
        sitemap = (self.root / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"<loc>([^<]+)</loc>", sitemap), [])
        self.assertNotIn("<loc>", sitemap)

        for page_path in sorted((self.root / "games").glob("*/index.html")):
            page = page_path.read_text(encoding="utf-8")
            self.assertIn(
                '<meta name="robots" content="noindex, nofollow">',
                page,
            )
            self.assertIn(
                f'<link rel="canonical" href="{PRODUCTION_BASE}/games/{page_path.parent.name}/">',
                page,
            )
            self.assertIn(
                f'<meta property="og:url" content="{PRODUCTION_BASE}/games/{page_path.parent.name}/">',
                page,
            )

    def assert_production_output(self) -> None:
        self.assert_suggestion_metadata("index, follow")
        homepage = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertIn('<meta name="robots" content="index, follow">', homepage)
        self.assertIn(
            f'<link rel="canonical" href="{PRODUCTION_BASE}/">',
            homepage,
        )
        self.assertIn(
            f'<meta property="og:url" content="{PRODUCTION_BASE}/">',
            homepage,
        )
        sitemap = (self.root / "sitemap.xml").read_text(encoding="utf-8")
        urls = re.findall(r"<loc>([^<]+)</loc>", sitemap)
        self.assertEqual(len(urls), 8)
        self.assertTrue(all(url.startswith(PRODUCTION_BASE) for url in urls))
        self.assertNotIn("honeycat-arcade-staging", sitemap)

    def seo_output_snapshot(self) -> dict[Path, bytes]:
        paths = [
            self.root / "index.html",
            self.root / "suggestion.html",
            self.root / "sitemap.xml",
            *sorted((self.root / "games").rglob("*.html")),
        ]
        return {
            path.relative_to(self.root): path.read_bytes()
            for path in paths
        }

    def test_production_then_staging(self) -> None:
        self.run_generator(staging=False)
        self.assert_production_output()
        self.run_generator(staging=True)
        self.assert_staging_output()

    def test_staging_then_production_restores_production_robots(self) -> None:
        self.run_generator(staging=True)
        self.assert_staging_output()
        self.run_generator(staging=False)
        self.assert_production_output()

    def test_repeated_staging_is_idempotent(self) -> None:
        self.run_generator(staging=True)
        first_output = self.seo_output_snapshot()
        self.run_generator(staging=True)
        self.assertEqual(first_output, self.seo_output_snapshot())
        self.assert_staging_output()

    def test_repeated_production_is_idempotent(self) -> None:
        self.run_generator(staging=False)
        first_output = self.seo_output_snapshot()
        self.run_generator(staging=False)
        self.assertEqual(first_output, self.seo_output_snapshot())
        self.assert_production_output()


if __name__ == "__main__":
    unittest.main()
