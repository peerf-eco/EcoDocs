#!/usr/bin/env python3
"""Normalize and validate image file extensions in converted documentation.

LibreOffice may export an embedded drawing using the format of the original
graphic (for example SVG) while the converter names the file after the graphic
object (for example ``Рисунок1.png``).  VitePress trusts the extension and
serves the file with the wrong MIME type, so the browser refuses to render it.

This script inspects the file content (magic bytes, not the extension) and:

* renames files whose extension does not describe their content,
* updates Markdown references to the renamed files,
* fails when a mismatch cannot be repaired safely.

Usage::

    python3 normalize_image_extensions.py <root>           # repair mismatches
    python3 normalize_image_extensions.py <root> --check   # validate only

The ``--check`` mode is intended for CI: it never modifies files and exits with
a non-zero status when any image extension still disagrees with its content.
"""

from __future__ import annotations

import argparse
import codecs
import os
import re
import sys
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import quote

# Declared extensions and the canonical extension for the same image family.
# Aliases (".jpeg", ".tiff") are accepted as-is so harmless renames are avoided.
IMAGE_EXTENSION_FAMILIES = {
    ".png": {".png"},
    ".jpg": {".jpg", ".jpeg"},
    ".jpeg": {".jpg", ".jpeg"},
    ".gif": {".gif"},
    ".bmp": {".bmp"},
    ".svg": {".svg"},
    ".tif": {".tif", ".tiff"},
    ".tiff": {".tif", ".tiff"},
    ".webp": {".webp"},
}

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
GIF_MAGICS = (b"GIF87a", b"GIF89a")
TIFF_MAGICS = (b"II*\x00", b"MM\x00*")
SVG_SCAN_BYTES = 64 * 1024


def detect_image_extension(data: bytes) -> Optional[str]:
    """Return the canonical extension for *data*, or ``None`` if unknown."""
    if data.startswith(PNG_MAGIC):
        return ".png"
    if data.startswith(JPEG_MAGIC):
        return ".jpg"
    if data.startswith(GIF_MAGICS):
        return ".gif"
    if data.startswith(b"BM"):
        return ".bmp"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith(TIFF_MAGICS):
        return ".tif"
    if _looks_like_svg(data):
        return ".svg"
    return None


def _looks_like_svg(data: bytes) -> bool:
    """Detect SVG even when it starts with an XML declaration or a BOM."""
    head = data[:SVG_SCAN_BYTES]

    if head.startswith(codecs.BOM_UTF8):
        head = head[len(codecs.BOM_UTF8):]
    elif head.startswith(codecs.BOM_UTF16_LE) or head.startswith(codecs.BOM_UTF16_BE):
        # SVG is normally UTF-8, but tolerate UTF-16 encoded documents.
        try:
            encoding = "utf-16-le" if head.startswith(codecs.BOM_UTF16_LE) else "utf-16-be"
            head = head[len(codecs.BOM_UTF16_LE):].decode(encoding, "replace").encode("utf-8")
        except (LookupError, UnicodeError):
            return False

    head = head.lstrip()
    if not head.startswith(b"<"):
        return False

    return re.search(rb"<svg(?:\s|>)", head, re.IGNORECASE) is not None


def _image_files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSION_FAMILIES:
            yield path


def _scan_mismatches(root: Path) -> list[tuple[Path, str, Optional[str]]]:
    """Return ``(path, declared_extension, detected_extension)`` tuples."""
    mismatches = []
    for path in _image_files(root):
        declared = path.suffix.lower()
        detected = detect_image_extension(path.read_bytes())
        if detected is None or declared not in IMAGE_EXTENSION_FAMILIES[detected]:
            mismatches.append((path, declared, detected))
    return mismatches


def _reference_pairs(old_relative: str, new_relative: str) -> list[tuple[str, str]]:
    """Build the Markdown reference variants that may need rewriting."""
    pairs = [(old_relative, new_relative)]

    quoted_old = quote(old_relative, safe="/")
    quoted_new = quote(new_relative, safe="/")
    if quoted_old != old_relative:
        pairs.append((quoted_old, quoted_new))

    if not old_relative.startswith("../"):
        pairs.append(("./" + old_relative, "./" + new_relative))
    if not quoted_old.startswith("../"):
        pairs.append(("./" + quoted_old, "./" + quoted_new))

    # Replace longer strings first so "./path" is handled before "path".
    return sorted(set(pairs), key=lambda pair: len(pair[0]), reverse=True)


def _update_markdown_references(root: Path, renames: list[tuple[Path, Path]]) -> int:
    """Rewrite local image references in Markdown files.  Returns file count."""
    if not renames:
        return 0

    markdown_files = sorted(root.rglob("*.md"))
    updated_files = 0

    for markdown in markdown_files:
        with markdown.open("r", encoding="utf-8", newline="") as handle:
            original = handle.read()

        updated = original
        for old_path, new_path in renames:
            old_relative = os.path.relpath(old_path, markdown.parent).replace(os.sep, "/")
            new_relative = os.path.relpath(new_path, markdown.parent).replace(os.sep, "/")
            for old_reference, new_reference in _reference_pairs(old_relative, new_relative):
                updated = updated.replace(old_reference, new_reference)

        if updated != original:
            with markdown.open("w", encoding="utf-8", newline="") as handle:
                handle.write(updated)
            updated_files += 1

    return updated_files


def normalize(root: Path, check_only: bool = False) -> int:
    """Repair (or check) image extensions below *root*.  Returns an exit code."""
    if not root.is_dir():
        print(f"ERROR: not a directory: {root}", file=sys.stderr)
        return 2

    mismatches = _scan_mismatches(root)
    if not mismatches:
        print(f"✓ All image extensions match their content under {root}")
        return 0

    for path, declared, detected in mismatches:
        relative = path.relative_to(root)
        actual = detected or "unknown binary content"
        print(f"MISMATCH: {relative} declares {declared} but contains {actual}")

    if check_only:
        print(
            f"❌ {len(mismatches)} image extension/content mismatch(es) detected",
            file=sys.stderr,
        )
        return 1

    renames: list[tuple[Path, Path]] = []
    unresolved: list[Path] = []

    for path, declared, detected in mismatches:
        if detected is None:
            unresolved.append(path)
            continue

        target = path.with_suffix(detected)
        if target.exists() and target != path:
            print(
                f"ERROR: cannot rename {path} to {target}: destination already exists",
                file=sys.stderr,
            )
            unresolved.append(path)
            continue

        path.rename(target)
        renames.append((path, target))
        print(f"✓ Renamed {path.relative_to(root)} → {target.relative_to(root)}")

    updated_markdown = _update_markdown_references(root, renames)
    if renames:
        print(f"✓ Updated {updated_markdown} Markdown file(s)")

    remaining = _scan_mismatches(root)
    for path, declared, detected in remaining:
        print(
            f"❌ Unresolved image extension/content mismatch: "
            f"{path.relative_to(root)} declares {declared} but contains "
            f"{detected or 'unknown binary content'}",
            file=sys.stderr,
        )

    if unresolved or remaining:
        return 1

    print(f"✓ Normalized {len(renames)} image(s) under {root}")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory with converted documentation")
    parser.add_argument(
        "--check",
        action="store_true",
        help="only validate extensions; do not rename files or edit Markdown",
    )
    args = parser.parse_args(argv)
    return normalize(args.root, check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
