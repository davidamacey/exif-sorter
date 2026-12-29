---
title: Development
---

```bash
git clone https://github.com/davidamacey/exif-sorter.git
cd exif-sorter
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pre-commit install --hook-type pre-commit --hook-type commit-msg --hook-type pre-push
.venv/bin/pytest -n auto --cov
```

You need ExifTool. The hooks also need Docker, to check the Dockerfile.

## Layout

| File in `src/exif_sorter/` | Role |
|------|------|
| `cli.py` | Commands, options, and prompts |
| `sorter.py`, `audit.py`, `undo.py` | One command each |
| `utils/fileops.py` | Every move, copy, and delete |
| `utils/duplicates.py` | Finds and sets aside exact copies |
| `utils/exif.py` | Reads dates |
| `utils/folders.py` | Turns a date into a folder name |
| `utils/dsstore.py` | Removes `.DS_Store` files |

New code must move, copy, and delete through `utils/fileops.py`. A test enforces this.

## Tests

`tests/test_end_to_end.py` runs the real commands on small JPEG and MOV files with real ExifTool. `tests/test_never_lose_files.py` runs random commands and checks that no file is lost. Add to these when you change what happens to files.

## Docs and image

```bash
cd docs-site && npm ci && npm start

docker build -t exif-sorter:dev .
scripts/release/smoke_test_image.sh exif-sorter:dev
```

Commits follow [Conventional Commits](https://www.conventionalcommits.org/).
