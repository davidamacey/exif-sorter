# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

EXIF Sorter - A command line tool that sorts photos, videos, and audio into date folders, audits a library, and sets duplicates aside. Designed for managing large media collections (tested with 18,000+ files, ~175GB).

## Prerequisites

- Python 3.11+
- `exiftool` system package (`sudo apt install libimage-exiftool-perl`)

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pre-commit install --hook-type pre-commit --hook-type commit-msg --hook-type pre-push
```

## Checks

```bash
.venv/bin/pytest -n auto --cov                 # Fails below 95% coverage
.venv/bin/pre-commit run --all-files
docker build -t exif-sorter:dev . && scripts/release/smoke_test_image.sh exif-sorter:dev
scripts/release/trivy_gate.sh --allowlist scripts/release/trivy-allowlist.txt exif-sorter:dev
cd docs-site && npm ci && npm run build
```

## Rules that must hold

People run this on photos they cannot replace.

- Every move, copy, and delete goes through `utils/fileops.py`. `tests/test_never_lose_files.py` enforces it.
- No media file is deleted by default. `--delete` and `--delete-duplicates` need the typed word `delete`; `--yes` must never approve it.
- Never overwrite, and never treat files as identical without comparing every byte.
- A folder that a person named (`is_album`) is never emptied, unless `--split-albums` or the user gives it as the source.
- `--dry-run` changes nothing.
- Every change is logged with `journal()`, so that `undo` can reverse it.
- An `OSError` leaves the file in place and gives exit code 1.
- Test only with synthetic files. Never run against a real library.

## Architecture (`src/exif_sorter/`)

- `cli.py`: subcommands `sort`, `audit`, `dedup`, `undo`, `clean`, and all prompts
- `sorter.py`: `MediaFileSorter`
- `audit.py`: `LibraryAuditor`, reports and moves misplaced files
- `undo.py`: reads a log and reverses it
- `utils/fileops.py`: the file safety layer
- `utils/exif.py`: dates from metadata, file name, then modification date
- `utils/duplicates.py`: imohash finds candidates, a byte comparison decides
- `utils/folders.py`: date to folder name, and what counts as an album

Dates are local time. `QuickTime:CreateDate` is UTC and is converted only with `--timezone`. The full order is in `docs-site/docs/dates.md`.

## Docs

User docs are in `docs-site/docs/` and publish to GitHub Pages from `main`. Update them, the README, and `CHANGELOG.md` with the behavior.

## Release

See `.claude/commands/release.md`. A `v*` tag runs every check, then publishes to PyPI and Docker Hub. Secrets: `PYPI_API_TOKEN`, `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`.
