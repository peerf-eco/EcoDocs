# EcoDocs Workflow Documentation

## Overview

Automated workflow that converts FODT (Flat XML ODT) documentation files to Markdown using LibreOffice DocExport extension and syncs them to a VitePress documentation site.

**Key Features:**
- Containerized LibreOffice environment with pre-installed DocExport extension
- State-based change detection (processes only modified files)
- Individual file processing with proper LibreOffice process management
- UTF-8 encoding normalization and VitePress-compatible metadata
- Automatic image extraction and folder handling
- Retry logic for failed conversions
- Multi-language support with automatic routing: `getting_started/` and `guides/` use the language directory (`en`, `ru`, `fr`, `de`, `cn`), while `components/` and `libraries/` use filename prefixes (RU, US/EN, FR, DE)

## Workflow Architecture

### File Responsibilities
- **`.github/workflows/convert-docs.yml`**: Main workflow orchestration
- **`.github/workflows/convert_docs_extension.sh`**: Core conversion script (FODT→ODT→Markdown)
- **`.github/workflows/create_metadata.py`**: Adds VitePress-compatible frontmatter
- **`.github/workflows/update_state.py`**: Manages conversion state tracking
- **`.github/workflows/generate_registry.py`**: Generates USPD document registry
- **`.github/workflows/normalize_image_extensions.py`**: Repairs and validates image extensions against file content
- **`.github/workflows/DocExport.oxt`**: LibreOffice extension for ODT→Markdown conversion

### Workflow Sequence
1. **Load State**: Retrieves `.conversion-state.json` from target repository
2. **Change Detection**: Identifies modified FODT files since last successful run
3. **Language Detection**: Uses the path language segment for `getting_started/` and `guides/`, and filename prefixes for `components/` and `libraries/`
4. **Conversion**: Processes files through direct FODT/ODT→Markdown pipeline
5. **Image Extension Normalization**: Renames images whose extension does not match their content and updates Markdown references
6. **State Update**: Creates new state file with success/failure tracking
7. **Deployment**: Copies markdown files to language-specific directories and updates state
8. **Registry Generation**: Creates USPD_REGISTRY.md from all deployed markdown files

The conversion job always installs `.github/workflows/DocExport.oxt` from the
checkout before converting, so the exporter used in CI matches the source tree
even if the pre-built container image lags behind extension changes.

### Conversion Pipeline
1. **Direct Processing**: LibreOffice DocExport extension handles both .fodt and .odt files directly
2. **Language Detection**: Path-based for `getting_started/` and `guides/`; filename-prefix-based for `components/` and `libraries/`
3. **ODT→Markdown**: DocExport extension using `ExportDir` macro
4. **UTF-8 Encoding**: Python-based encoding normalization
5. **Metadata Addition**: VitePress frontmatter injection with CID-based renaming
6. **Image Handling**: Automatic extraction to `img_filename/` folders
7. **Image Extension Normalization**: Verifies magic bytes/SVG content and repairs extensions before deployment

### Image Extension Handling

LibreOffice reports embedded drawings with their original MIME type (for
example `image/svg+xml`). A file named after the graphic object
(`Рисунок1.png`) can therefore contain SVG bytes. VitePress trusts the
extension, serves the file as `image/png`, and the browser fails to render it
(issue #6).

Two layers keep the exported files consistent:

1. **Exporter** (`DocExport.oxt`, `DocView.xba`): chooses the output extension
   from `Graphic.MimeType`, falls back to the original file name, and replaces
   incorrect existing extensions. SVG content is written as `.svg`.
2. **Workflow guard** (`normalize_image_extensions.py`): scans
   `converted_docs/` after conversion, renames any remaining mismatched image,
   updates the generated Markdown references, and then validates the result. CI
   fails before deployment if a mismatch cannot be repaired.

The regression test in `tests/regression_image_export.sh` converts
`components/87DCE41D006D4F4685F6401FB5E63D50` (the Eco.JSON1 source documents)
and asserts that every extracted figure has a content-matching extension and
that every Markdown reference resolves. It runs in the
`.github/workflows/test-image-export.yml` workflow.

To inspect or validate a converted tree locally:

```bash
# Repair mismatches in place
python3 .github/workflows/normalize_image_extensions.py converted_docs/

# Validate only (non-zero exit code on mismatch)
python3 .github/workflows/normalize_image_extensions.py converted_docs/ --check
```

### Language Detection Mechanism

**Automatic Language Routing**: The workflow detects the document language differently depending on the source root:
- `getting_started/*` and `guides/*` derive the language from the path segment after the root folder (for example `getting_started/ru/Introduction.fodt` → Russian, `getting_started/cn/Introduction.fodt` → Chinese).
- `components/*` and `libraries/*` detect the language from filename prefixes.

**Supported Language Prefixes**:
- `RU` - Russian (Cyrillic) → `docs/ru/`
- `US` or `EN` - English → `docs/en/`
- `FR` - French → `docs/fr/`
- `DE` - German → `docs/de/`

**Detection Pattern**: For components/library files, the script uses regex matching on the base filename:
```bash
# Examples of detected patterns:
RU.ECO.Component.fodt  # Matches ^RU[._-] → ru
RU_ECO_Component.fodt  # Matches ^RU[._-] → ru
US.ECO.Component.fodt  # Matches ^(US|EN)[._-] → en
EN-ECO-Component.fodt  # Matches ^(US|EN)[._-] → en
FR.ECO.Component.fodt  # Matches ^FR[._-] → fr
DE.ECO.Component.fodt  # Matches ^DE[._-] → de
ECO.Component.fodt     # No prefix match → en (default)
```

**Directory Routing Rules**:
1. **Components** (flat structure):
   - Source: `components/{CID}/*.fodt`
   - Target: `docs/{language}/components/{CID}.md`
   - Example: `components/1CE95396008F46EAB4374010C8B58383\RU.ECO.00005-01_90.fodt` → `docs/ru/components/1CE95396008F46EAB4374010C8B58383.md`
   and images are extracted into: `docs/ru/components/IMG_RU.ECO.00005-01_90/*` folder

2. **Libraries** (preserves structure):
   - Source: `libraries/**/*.fodt`
   - Target: `docs/{language}/libraries/{subfolder}/filename.md`
   - Example: `libraries/auth/US.Library.fodt` → `docs/en/libraries/auth/US.Library.md`

3. **Guides** (preserves structure):
    - Source: `guides/{lang}/**/*.fodt` (language from path segment)
    - Target: `docs/{language}/guides/{subfolder}/filename.md`
    - Example: `guides/fr/Introduction.fodt` → `docs/fr/guides/Introduction.md`

 4. **Getting Started** (preserves structure):
    - Source: `getting_started/{lang}/**/*.fodt` (language from path segment)
    - Target: `docs/{language}/getting_started/{subfolder}/filename.md`
    - Example: `getting_started/en/Installation.fodt` → `docs/en/getting_started/Installation.md`
    - Example: `getting_started/cn/Installation.fodt` → `docs/cn/getting_started/Installation.md`

**Image Folder Routing**: Image folders (`img_filename/`) are placed in the same directory as their corresponding markdown file, following the same language routing.

**Default Behavior**: Files without a recognized language prefix (or without a language path segment for `getting_started/`/`guides/`) default to English (`en`).

### State Tracking
- **State File**: `.conversion-state.json` in target repository root
- **Tracks**: Last processed commit, successful files, failed files with retry counts
- **Retry Logic**: Failed files automatically retried (max 3 attempts)
- **Change Detection**: Compares against `lastProcessedCommit` instead of HEAD~1

## Container Environment

**Pre-built Container**: `ghcr.io/{repository}/ecodocs-libreoffice:latest`
- Ubuntu 22.04 with the latest stable LibreOffice Writer from The Document Foundation
  (currently 26.8.3, installed under `/opt/libreoffice26.8`)
- DocExport.oxt extension installed in the shared UNO context (provides the
  `ExportDir` macro used by `convert_docs_extension.sh`)
- Python 3 with required packages, plus fonts for Word-compatible layout
- Fast startup (~30 seconds vs ~5 minutes installation)

**Container Build**: Manual trigger via `build-container.yml` workflow
```bash
gh workflow run build-container.yml
```
- Rebuilds when Dockerfile or DocExport.oxt changes
- Uses GitHub Container Registry with layer caching
- Pushes a single-platform, single-manifest image (`provenance: false`).
  Older builds used Buildx provenance, which adds untagged child manifests to
  the OCI index. If those children are deleted while the tagged index remains,
  the tag points at a missing image (Docker error:
  `content at .../manifests/sha256:... not found`). Do **not** delete untagged
  versions of this GHCR package.
- To upgrade LibreOffice, bump `LIBREOFFICE_VERSION` and `LIBREOFFICE_SERIES`
  in `.github/workflows/Dockerfile`, then run the build workflow.
- **Visibility**: the GHCR package is currently **private**, so pulls require
  authentication (the workflow supplies `GITHUB_TOKEN`). GitHub no longer
  exposes package-visibility changes through its REST API; to allow anonymous
  pulls, change it in the package settings:
  `https://github.com/orgs/peerf-eco/packages/container/ecodocs-libreoffice/settings`
  → **Danger Zone** → **Change visibility** → **Public**.

### Container Image Recovery (2026-12-10)

- **Symptom**: `convert-and-sync` failed during *Initialize containers* with
  `content at .../manifests/sha256:d542a34e... not found`.
- **Cause**: `:latest` still pointed to an old OCI index
  (`sha256:18895437...`), but the platform image and attestation child
  manifests referenced by that index had been deleted. The index was dangling.
- **Fix**: rebuilt the image with LibreOffice **26.8.3.1** (latest stable from
  The Document Foundation) and the existing `DocExport.oxt`; pushed it as a
  single image manifest with `provenance: false`; re-ran the failed workflow
  successfully.
- **Cleanup**: removed the broken version/tag
  `ghcr.io/peerf-eco/ecodocs-libreoffice:bbd3e02b3c5bf509844a52dff01723c971c1d9ee`
  (digest `sha256:18895437...`). The current tags are `latest` and
  `lo-26.8.3`, both pointing to the same image manifest.

## Key Technical Insights

### LibreOffice Macro Compatibility
**Critical Finding**: Not all DocExport macros work in headless mode
- **MakeDocHfmView**: Requires GUI interaction, hangs in `--headless` mode
- **ExportDir**: Works correctly in headless mode for batch processing
- **Solution**: Use `ExportDir` macro with individual file processing in temp directories

### Process Management Requirements
**LibreOffice Process Isolation**: Essential for reliable conversions
```bash
# Critical pattern for each file:
pkill -9 -f soffice 2>/dev/null || true
sleep 2
soffice --headless --invisible --nologo --norestore "macro:///DocExport.DocModel.ExportDir(\"$single_dir\",1)"
sleep 5
```

### Shell Compatibility Requirements
**GitHub Actions Environment**: Uses POSIX shell (`/bin/sh`), not bash
- **Pattern Matching**: Use `case` statements instead of `[[ ]]` bash extensions
- **Comparisons**: Use `[ "$var" = "value" ]` instead of `[ "$var" == "value" ]`
- **Variable Quoting**: Always quote variables in shell comparisons
- **Arithmetic**: Use `[ "$count" -eq 0 ]` instead of `[[ $count -eq 0 ]]`

```bash
# ❌ Bash-specific (fails in GitHub Actions)
if [[ "$file" == components/*/*.fodt ]]; then

# ✅ POSIX-compatible
case "$file" in
  components/*/*.fodt) echo "Match" ;;
esac
```

### State File Management
- **Temporary**: `new-state.json` (created during workflow)
- **Persistent**: `.conversion-state.json` (committed to target repository)
- **Location**: Target repository root (peerf-eco/docs-vitepress)

### Encoding and Locale Handling
**UTF-8 Normalization**: Essential for multi-platform compatibility
- **Locale Settings**: LibreOffice requires UTF-8 locale for proper Cyrillic text handling
- **Python Encoding**: Dedicated script handles multiple source encodings (Windows-1251, CP1251, ISO-8859-1)
- **Line Endings**: Automatic CRLF→LF conversion for Unix compatibility

```bash
# Set UTF-8 locale for LibreOffice (prevents Cyrillic → question marks)
export LC_ALL=C.UTF-8
export LANG=C.UTF-8
export LANGUAGE=C.UTF-8
```

```python
# Python encoding conversion script
python3 convert_encoding.py input.md output.md
# Handles: utf-8, windows-1251, cp1251, iso-8859-1, latin1 → UTF-8 + LF
```

## Local Container Testing

### Prerequisites
- Docker installed and running
- DocExport.oxt extension file available

### Test Scripts Available
- **`test_production_workflow.sh`**: **Production Logic Testing** - Simulates exact GitHub Actions workflow steps including fast-fail test, process cleanup, loop continuation, and error handling. Tests 8 files with production-identical logging and state tracking.
- **`test_complete_workflow.sh`**: **Metadata Integration Testing** - Focuses on ODT→Markdown conversion pipeline with VitePress metadata generation. Tests 3 files with emphasis on frontmatter validation and encoding normalization.

users should:

* Use test_production_workflow.sh when debugging workflow logic or process management issues
* Use test_complete_workflow.sh when validating conversion output quality or metadata generation

### Running Local Tests

#### 1. Build Test Container
```bash
# Build container from Dockerfile
docker build -t libreoffice_test .github/workflows/

# Or run existing container
docker run -it --name libreoffice_test libreoffice_test bash
```

#### 2. Copy Test Files
```bash
# Copy test script to container
docker cp test_production_workflow.sh libreoffice_test:/tmp/

# Copy updated extension if needed
docker cp .github/workflows/DocExport.oxt libreoffice_test:/tmp/
```

#### 3. Execute Tests
```bash
# Run production workflow test
docker exec libreoffice_test bash /tmp/test_production_workflow.sh

# Update extension in container
docker exec libreoffice_test bash -c "unopkg remove --shared org.openoffice.legacy.DocExport.oxt 2>/dev/null || true && unopkg add --shared /tmp/DocExport.oxt"
```

#### 4. Key Test Commands
```bash
# Check extension status
docker exec libreoffice_test unopkg list --shared | grep -i docexport

# Monitor LibreOffice processes
docker exec libreoffice_test pgrep -af soffice

# Test macro directly
docker exec libreoffice_test soffice --headless --invisible --nologo --norestore "macro:///DocExport.DocModel.ExportDir(\"/tmp\",1)"
```

### Test Results Validation
- **Success Indicators**: All ODT files converted to markdown with proper file sizes
- **Process Management**: No hanging LibreOffice processes after completion
- **Image Handling**: Proper `img_filename/` folder creation and content
- **Metadata**: VitePress-compatible frontmatter in generated markdown files

## Current Session Findings

### State File Deployment Issue (Fixed)
**Problem**: `.conversion-state.json` not being committed to target repository
**Root Cause**: Workflow step order - state update ran after deployment
**Solution**: Moved `Update Conversion State` step before deployment step
**Result**: State file now properly maintained in target repository

### Macro Parameter Quoting (Fixed)
**Problem**: Directory paths with spaces caused macro failures
**Solution**: Proper shell escaping in macro calls
```bash
# Before: "macro:///DocExport.DocModel.ExportDir($single_dir,1)"
# After:  "macro:///DocExport.DocModel.ExportDir(\"$single_dir\",1)"
```

### Change Detection Logic (Fixed)
**Problem**: Git diff not detecting .fodt file changes between commits
**Root Causes**: 
1. Quoted glob patterns preventing shell expansion (`'components/**/*.fodt'`)
2. Bash-specific `[[ ]]` pattern matching failing in POSIX shell
3. Insufficient git history depth for state-based comparisons

**Solutions**:
- Removed quotes from git diff path patterns
- Replaced `[[ ]]` with POSIX `case` statements
- Progressive fetch depth increase (50→100→500→1000→unshallow)
- Added detailed debug output for commit range verification

### UTF-8 Encoding Implementation (Fixed)
**Problem**: Cyrillic text converted to question marks in markdown output
**Root Cause**: LibreOffice locale not set to UTF-8 during conversion
**Solution**: 
- Set `LC_ALL=C.UTF-8` environment variables before LibreOffice execution
- Created dedicated Python script for encoding detection and conversion
- Replaced complex bash encoding logic with reliable Python implementation

**Result**: Proper Cyrillic text preservation in UTF-8 markdown with LF line endings

### Process Management Enhancement
**Finding**: Aggressive process cleanup essential for workflow reliability
**Implementation**: `pkill -9 -f soffice` with proper timing intervals
**Result**: Eliminated hanging LibreOffice processes and conversion failures

### Container Locale Configuration
**Recommendation**: Set UTF-8 locale at container build time for additional robustness
```dockerfile
# Add to Dockerfile for permanent UTF-8 locale
ENV LC_ALL=C.UTF-8
ENV LANG=C.UTF-8
ENV LANGUAGE=C.UTF-8
RUN locale-gen C.UTF-8
```
**Note**: Most modern Linux containers default to UTF-8, but explicit setting ensures consistency across different base images and environments.

### dev→main Merge Behavior

**Scenario**: You run `workflow_dispatch` on `dev` (which processes and deploys all `.fodt` files), then merge `dev` into `main`.

**What happens on the merge push to `main`**:

1. The merge commit triggers the automatic workflow (path filter matches because `.fodt` files are present in the tree)
2. **Load State** reads `lastProcessedCommit` from `.conversion-state.json` in the target repo — this is the commit SHA written by the last successful `dev` dispatch run
3. **Change Detection** runs `git diff <dev-dispatch-commit>..HEAD` on `main`. The merge commit itself introduces no new `.fodt` changes (all files were already present in the merge base), so the diff returns **empty**
4. **Result**: `any_changed=false` — no conversion runs, no `.md` files are rewritten, no registry update

**Conclusion**: The target repository keeps exactly what the `dev` dispatch already deployed. The merge is a no-op from the workflow's perspective — efficient and correct.

**When the merge WILL trigger conversion**: Only if `main` had `.fodt` commits made directly on `main` after the last `dev` dispatch run. In that case only those specific files are converted and deployed, not the full set.

**Summary table**:

| Scenario | Trigger | Change detection | Files converted |
|---|---|---|---|
| Push `.fodt` to `main` | Automatic (push) | `lastProcessedCommit..HEAD` diff | Only modified files |
| Manual dispatch on `dev` | Manual (UI) | All `.fodt` files via `find` | All files in repo |
| Merge `dev`→`main` after dispatch | Automatic (push) | `lastProcessedCommit..HEAD` diff → empty | None (already up to date) |
| First ever run (no state) | Either | All `.fodt` files via `find` | All files in repo |

### Multi-Directory Support (Current Session)
**Enhancement**: Extended workflow to process .fodt files from multiple source directories

**Source Directory Patterns**:
- `components/**/*.fodt` - Any nesting level, flattened to `docs/{language}/components/`
- `libraries/**/*.fodt` - Any nesting level, preserves structure in `docs/{language}/libraries/`
- `guides/**/*.fodt` - Any nesting level, preserves structure in `docs/{language}/guides/`
- `getting_started/**/*.fodt` - Any nesting level, preserves structure in `docs/{language}/getting_started/`

**Directory Structure Handling**:
```bash
# Components: Flat structure (all files in root)
components/subfolder/file.fodt → docs/{language}/components/file.md
components/deep/nested/file.fodt → docs/{language}/components/file.md

# Libraries, Guides & Getting Started: Preserve nested structure
libraries/subfolder/file.fodt → docs/{language}/libraries/subfolder/file.md
guides/en/deep/nested/file.fodt → docs/en/guides/deep/nested/file.md
getting_started/en/Installation.fodt → docs/en/getting_started/Installation.md
```

**Implementation Changes**:
- **Workflow Triggers**: Added `libraries/**/*.fodt`, `guides/**/*.fodt`, and `getting_started/**/*.fodt` patterns
- **File Detection**: Updated git diff patterns to include new directories
- **Conversion Script**: Modified output path logic based on source directory
- **Deployment**: Simplified to copy entire directory trees while maintaining structure

**Pattern Matching Fix**: Changed from `components/*/*.fodt` (exactly one level) to `components/**/*.fodt` (zero or multiple levels) to allow files directly in root directories.

### Multi-Language Support (Current Session)
**Enhancement**: Added automatic language detection and routing based on filename prefixes (`components/`, `libraries/`) and directory paths (`guides/`, `getting_started/`)

**Language Detection Logic**:
- **Components and Libraries**: Language is detected from the filename prefix:
  - **RU prefix** (e.g., `RU.ECO.Component.fodt`) → `docs/ru/{section}/`
  - **US or EN prefix** (e.g., `US.ECO.Component.fodt`, `EN.ECO.Component.fodt`) → `docs/en/{section}/`
  - **FR prefix** (e.g., `FR.ECO.Component.fodt`) → `docs/fr/{section}/`
  - **DE prefix** (e.g., `DE.ECO.Component.fodt`) → `docs/de/{section}/`
  - **No prefix or unknown prefix** → defaults to `docs/en/{section}/`
- **Guides and Getting Started**: Language is taken from the first path segment after the root directory:
  - `guides/{lang}/...` → `docs/{lang}/guides/...`
  - `getting_started/{lang}/...` → `docs/{lang}/getting_started/...`
  - Supported language directories: `en`, `ru`, `fr`, `de`, `cn`

**Target Directory Structure**:
```bash
# Components (flattened, filename prefix detection)
RU.ECO.Component.fodt → docs/ru/components/RU.ECO.Component.md
US.ECO.Component.fodt → docs/en/components/US.ECO.Component.md
FR.ECO.Component.fodt → docs/fr/components/FR.ECO.Component.md

# Libraries (preserves structure, filename prefix detection)
libraries/subfolder/RU.Library.fodt → docs/ru/libraries/subfolder/RU.Library.md
libraries/subfolder/US.Library.fodt → docs/en/libraries/subfolder/US.Library.md

# Guides (preserves structure, path-based language detection)
guides/en/Introduction.fodt → docs/en/guides/Introduction.md
guides/ru/Introduction.fodt → docs/ru/guides/Introduction.md

# Getting Started (preserves structure, path-based language detection)
getting_started/en/Installation.fodt → docs/en/getting_started/Installation.md
getting_started/cn/Installation.fodt → docs/cn/getting_started/Installation.md
```

**Implementation Details**:
- **Prefix Detection**: Uses regex pattern matching on filename (e.g., `^RU[._-]`, `^(US|EN)[._-]`) for `components/` and `libraries/`
- **Path Detection**: Uses the first directory segment under `guides/` and `getting_started/` as the language code
- **Automatic Directory Creation**: Creates language-specific directories (`docs/{lang}/components/`, etc.) for `en`, `ru`, `fr`, `de`, and `cn`
- **Image Folder Handling**: Image folders follow the same language routing as their parent markdown files
- **Deployment**: Copies all language directories while preserving structure (`docs/*/components/`, `docs/*/libraries/`, `docs/*/guides/`, `docs/*/getting_started/`)

### VitePress Frontmatter Integration (Current Session)
**Enhancement**: Inlined metadata processing with CID-based file renaming

**Key Changes**:
- **Separation of Concerns**: Maintained clean separation between conversion (`convert_docs_extension.sh`) and metadata processing (`create_metadata.py`)
- **CID-Based Renaming**: Files automatically renamed using CID metadata field value
- **Source URL Accuracy**: Fixed source URL generation to use actual original file paths instead of reconstructed paths
- **Enhanced Logging**: Added detailed output showing metadata processing results and file renaming

**VitePress Frontmatter Fields**:
```yaml
---
title: "Name"
layout: doc
documentType: "Specification"
documentUspd: "USPD Value"
version: "1.0"
componentName: "Software Component Name"
CID: "0000000000000000000000004D656D31"
description: "Short description"
useCategory: "CATEGORY"
type: "TYPE"
marketplaceId: "e71f846d-89dc-425f-b3f8-e1884a84b77a"
registryUrl: "https://marketplace.url"
source: "https://github.com/repo/blob/commit/actual/path/file.fodt"
lastUpdated: true
editLink: true
sidebar: true
---
```

**File Renaming Logic**:
- **With CID**: `US.ECO.00016-01_90.md` → `0000000000000000000000004D656D31.md`
- **Without CID**: File keeps original name
- **Source URL**: Uses actual original file path for accurate GitHub links

### Shell Script Fixes (Current Session)
**Problem**: Multiple shell syntax errors causing workflow failures

**Fixed Issues**:
1. **OLDPWD Unbound Variable**: Replaced `$OLDPWD` with `$PWD` (GitHub Actions doesn't set OLDPWD)
2. **Workflow Condition Logic**: Fixed "No Changes Detected" condition from `!= 'true'` to `== 'false'`
3. **File Copy Syntax**: Removed problematic `2>/dev/null` redirections causing syntax errors
4. **Glob Pattern Handling**: Added existence checks before loops to prevent errors when no matching files exist
5. **CRLF Count Check**: Fixed malformed condition causing integer expression errors

**Shell Compatibility Improvements**:
```bash
# Before (problematic)
for file in converted_docs/*.md 2>/dev/null; do

# After (fixed)
if ls converted_docs/*.md >/dev/null 2>&1; then
  for file in converted_docs/*.md; do
```

### Workflow Simplification (Current Session)
**Removed**: npm-based manifest generation step

**Rationale**: 
- The VitePress frontmatter in each .md file serves as the metadata/manifest
- No need for separate `components.json` file generation
- Eliminates Node.js dependency and related failures
- Simplifies workflow and reduces potential failure points

**Result**: Cleaner workflow focused on core functionality without confusing "skipping manifest generation" messages

### USPD Registry Generation (Current Session)
**Enhancement**: Automated registry of all documentation with metadata extraction

**Registry File**: `USPD_REGISTRY.md` in source repository root

**Data Source**: Reads from target repository (`docs-vitepress/docs`) where all markdown files have VitePress frontmatter

**Extracted Metadata**:
- **USPD Number**: From `documentUspd` frontmatter field (e.g., `US.ECO.00007-01`)
- **Product Name**: From `componentName` frontmatter field
- **Component CID**: From `CID` frontmatter field (32-character hex)
- **Description**: From `description` frontmatter field

**Registry Format**:
```markdown
# ECOOS DOCUMENTS REGISTRY

## Format USPD number : Product's Name : Component's CID : Short description

RU.ECO.00005-01 : Eco.Memory1 : 1CE95396008F46EAB4374010C8B58383 : implements memory allocation
US.ECO.00007-01 : Eco.Stack1 : 18129B1DCF9248D9A7787F9206E2D6DC : implements in memory stack data structure FILO
```

**Processing Logic**:
1. Reads all `.md` files from `docs-vitepress/docs` (includes all languages and sections)
2. Parses YAML frontmatter to extract metadata
3. Sorts entries by USPD number (language code, then numeric sequence)
4. Generates complete registry with all documents
5. Commits to source repository with `[skip ci]` to prevent workflow loops

**Why Target Repository**: 
- Source `.fodt` files don't have frontmatter
- Target repository has all files with complete metadata
- Includes both newly converted and existing documents
- Efficient - no need to parse complex XML from `.fodt` files

**Workflow Integration**:
- Runs after deployment step when target repository is cloned
- Only executes when files were converted (`any_changed == 'true'`)
- Automatically commits changes back to source repository
- Uses `[skip ci]` flag to prevent triggering another workflow run



## Troubleshooting

### Common Issues
- **Hanging Conversions**: Check LibreOffice process cleanup and macro compatibility
- **Missing State File**: Verify workflow step order and file permissions
- **Encoding Problems**: Verify UTF-8 locale settings and Python encoding script
- **Image Folder Issues**: Check DocExport macro output and folder naming
- **Shell Syntax Errors**: Use POSIX-compatible syntax, avoid bash-specific features
- **Git Change Detection**: Ensure sufficient fetch depth and proper glob pattern handling
- **Directory Structure Issues**: Verify source directory patterns match expected nesting levels
- **File Path Conflicts**: Check for filename collisions when flattening components structure
- **Language Detection Issues**: For `components/` and `libraries/`, verify filename follows the prefix pattern (e.g., `RU.`, `US.`, `EN.`, `FR.`, `DE.`); for `guides/` and `getting_started/`, verify the first path segment is a supported language directory (`en`, `ru`, `fr`, `de`, `cn`)
- **Wrong Language Directory**: Check that filename prefixes use supported language codes and proper separators (`.`, `_`, or `-`) for `components/`/`libraries/`, or that the language directory exists under `guides/`/`getting_started/`
- **Registry Shows N/A Values**: Verify frontmatter exists in target repository markdown files and fields match expected names
- **Registry Not Updated**: Check that target repository was cloned before registry generation step

### Debug Commands
```bash
# Check workflow logs for specific patterns
grep -E "(✅|❌|⚠️)" workflow.log

# Verify container extension
docker exec container unopkg list --shared | grep -i docexport

# Test macro in isolation
docker exec container timeout 10 soffice --headless "macro:///DocExport.DocModel.ExportDir(\"/test\",1)"

# Check language detection in logs
grep "🌐 Detected language" workflow.log

# Verify target directory structure
ls -la docs-vitepress/docs/*/components/
ls -la docs-vitepress/docs/*/libraries/
ls -la docs-vitepress/docs/*/guides/
```

## PS

The execution of Libreoffice Writer macros from command line is not an obvious task. There are several sources on Internet discussing this:

### References

https://forum.openoffice.org/en/forum/viewtopic.php?f=20&t=8232#p38910

https://superuser.com/questions/1135850/how-do-i-run-a-libreoffice-macro-from-the-command-line-without-the-gui

https://ask.libreoffice.org/t/execute-macro-in-calc-from-terminal/32101/6

https://stackoverflow.com/questions/52623426/how-to-run-a-single-macro-for-all-xls-xlsx-files-for-libreoffice

https://stackoverflow.com/questions/71244677/how-do-i-run-a-libreoffice-macro-from-the-command-line-without-gui

youtube: https://www.youtube.com/watch?v=my1QIFNgNhY


and even using Python: https://christopher5106.github.io/office/2015/12/06/openoffice-libreoffice-automate-your-office-tasks-with-python-macros.html

At the moment the problem of bulk libreoffice documents processing under linux cli is not fully understood / investigated and working. It looks there is an inherent libreoffice macro limitation as application proccess is tied to the context of one file only (may be its is for Basic language only?). That's why the current approach is to organize a loop with filenames given as a parameter to the macro.
