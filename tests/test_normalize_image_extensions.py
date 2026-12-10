#!/usr/bin/env python3
"""Tests for .github/workflows/normalize_image_extensions.py."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"
sys.path.insert(0, str(WORKFLOW_DIR))

import normalize_image_extensions as normalize  # noqa: E402


class ImageDetectionTests(unittest.TestCase):
    def test_detects_png(self):
        self.assertEqual(normalize.detect_image_extension(b"\x89PNG\r\n\x1a\nrest"), ".png")

    def test_detects_jpeg(self):
        self.assertEqual(normalize.detect_image_extension(b"\xff\xd8\xff\xe0rest"), ".jpg")

    def test_detects_svg_with_xml_declaration(self):
        data = b'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg"/>'
        self.assertEqual(normalize.detect_image_extension(data), ".svg")

    def test_detects_svg_with_utf8_bom(self):
        data = b"\xef\xbb\xbf <svg xmlns=\"http://www.w3.org/2000/svg\"/>"
        self.assertEqual(normalize.detect_image_extension(data), ".svg")

    def test_unknown_content(self):
        self.assertIsNone(normalize.detect_image_extension(b"not an image"))


class NormalizeTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.image_dir = self.root / "en" / "components" / "img_doc"
        self.image_dir.mkdir(parents=True)
        self.svg = self.image_dir / "Рисунок1.png"
        self.svg.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>')
        self.markdown = self.root / "en" / "components" / "doc.md"
        self.markdown.write_text(
            '<img inline="true" src="./img_doc/Рисунок1.png" />\n',
            encoding="utf-8",
        )

    def tearDown(self):
        self.tempdir.cleanup()

    def test_fixes_svg_named_png_and_updates_markdown(self):
        with redirect_stdout(io.StringIO()):
            exit_code = normalize.main([str(self.root)])

        self.assertEqual(exit_code, 0)
        self.assertFalse(self.svg.exists())
        renamed = self.image_dir / "Рисунок1.svg"
        self.assertTrue(renamed.is_file())
        self.assertIn("./img_doc/Рисунок1.svg", self.markdown.read_text(encoding="utf-8"))
        self.assertNotIn("Рисунок1.png", self.markdown.read_text(encoding="utf-8"))

    def test_check_mode_fails_without_modifying_files(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            exit_code = normalize.main([str(self.root), "--check"])

        self.assertEqual(exit_code, 1)
        self.assertTrue(self.svg.exists())
        self.assertIn("Рисунок1.png", self.markdown.read_text(encoding="utf-8"))

    def test_jpeg_alias_is_not_renamed(self):
        self.svg.unlink()
        jpeg = self.image_dir / "Figure1.jpeg"
        jpeg.write_bytes(b"\xff\xd8\xff\xe0rest")

        with redirect_stdout(io.StringIO()):
            exit_code = normalize.main([str(self.root)])

        self.assertEqual(exit_code, 0)
        self.assertTrue(jpeg.exists())

    def test_url_encoded_markdown_reference_is_updated(self):
        self.markdown.write_text(
            '<img inline="true" src="./img_doc/%D0%A0%D0%B8%D1%81%D1%83%D0%BD%D0%BE%D0%BA1.png" />\n',
            encoding="utf-8",
        )

        with redirect_stdout(io.StringIO()):
            exit_code = normalize.main([str(self.root)])

        self.assertEqual(exit_code, 0)
        self.assertIn(
            "./img_doc/%D0%A0%D0%B8%D1%81%D1%83%D0%BD%D0%BE%D0%BA1.svg",
            self.markdown.read_text(encoding="utf-8"),
        )

    def test_unknown_content_is_not_renamed_and_fails(self):
        self.svg.write_bytes(b"definitely not an image")

        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            exit_code = normalize.main([str(self.root)])

        self.assertEqual(exit_code, 1)
        self.assertTrue(self.svg.exists())


if __name__ == "__main__":
    unittest.main()
