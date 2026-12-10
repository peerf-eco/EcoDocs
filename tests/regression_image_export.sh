#!/usr/bin/env bash
#
# Regression test for EcoDocs issue #6.
#
# Converts the affected Eco.JSON1 source documents with the DocExport macro and
# verifies that every extracted image has an extension matching its content and
# that every Markdown image reference points at an existing file.
#
# This script is intended to run in the ecodocs-libreoffice container (see
# .github/workflows/test-image-export.yml) or in any environment where the
# DocExport extension is installed.

set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fixture_dir="$repo_root/components/87DCE41D006D4F4685F6401FB5E63D50"
normalizer="$repo_root/.github/workflows/normalize_image_extensions.py"

for tool in soffice python3; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "ERROR: required tool not found: $tool" >&2
        exit 1
    fi
done

if [ ! -d "$fixture_dir" ]; then
    echo "ERROR: regression fixture directory not found: $fixture_dir" >&2
    exit 1
fi

workdir="$(mktemp -d "${TMPDIR:-/tmp}/ecodocs-image-regression.XXXXXX")"
cleanup() {
    rm -rf "$workdir"
}
trap cleanup EXIT

cp "$fixture_dir"/*.fodt "$workdir/"
echo "Converting regression fixtures from $fixture_dir"
echo "  Work directory: $workdir"

# A private user profile avoids interfering with a running LibreOffice instance.
soffice_profile="file://$workdir/libreoffice-profile"
timeout 180 soffice \
    "-env:UserInstallation=$soffice_profile" \
    --headless --invisible --nologo --norestore \
    "macro:///DocExport.DocModel.ExportDir(\"$workdir\",1)"

sleep 3

md_count="$(find "$workdir" -name '*.md' -type f | wc -l)"
image_count="$(find "$workdir" -path '*/img_*/*' -type f | wc -l)"
echo "Generated Markdown files: $md_count"
echo "Extracted images: $image_count"

if [ "$md_count" -lt 2 ]; then
    echo "ERROR: expected Markdown output for both fixtures, found $md_count" >&2
    find "$workdir" -maxdepth 3 -type f | sort >&2
    exit 1
fi

for fixture in US.ECO.01319-01_90 RU.ECO.01319-01_90; do
    if [ ! -d "$workdir/img_$fixture" ]; then
        echo "ERROR: missing image folder for $fixture" >&2
        exit 1
    fi
done

if [ "$image_count" -lt 8 ]; then
    echo "ERROR: expected at least 8 extracted figures, found $image_count" >&2
    find "$workdir" -maxdepth 3 -type f | sort >&2
    exit 1
fi

if find "$workdir" -path '*/img_*/*' -type f -iname '*.png' | grep -q .; then
    echo "ERROR: SVG figures were still exported with a .png extension:" >&2
    find "$workdir" -path '*/img_*/*' -type f -iname '*.png' | sort >&2
    exit 1
fi

# Fails if any image extension does not match its magic bytes / SVG content.
python3 "$normalizer" "$workdir" --check

# Verify that Markdown references resolve to the renamed files.
python3 - "$workdir" <<'PY'
from pathlib import Path
from urllib.parse import unquote
import re
import sys

root = Path(sys.argv[1])
missing = []
checked = 0

for markdown in sorted(root.rglob("*.md")):
    text = markdown.read_text(encoding="utf-8")
    references = re.findall(r'<img[^>]+src="([^"]+)"', text)
    references += re.findall(r'!\[[^\]]*\]\(([^)]+)\)', text)
    for reference in references:
        if reference.startswith(("http://", "https://", "data:")):
            continue
        target = Path(unquote(reference))
        if not target.is_absolute():
            target = markdown.parent / target
        checked += 1
        if not target.is_file():
            missing.append(f"{markdown.relative_to(root)} -> {reference}")

if missing:
    print("ERROR: broken Markdown image references:", file=sys.stderr)
    for item in missing:
        print(f"  {item}", file=sys.stderr)
    raise SystemExit(1)

print(f"Validated {checked} Markdown image reference(s)")
PY

echo "✅ Image export regression test passed"
