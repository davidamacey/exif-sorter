# Release a new version of exif-sorter

Help me release a new version of exif-sorter. This is a fully automated release pipeline.

## 1. Check

```bash
.venv/bin/pre-commit run --all-files
.venv/bin/pre-commit run --all-files --hook-stage pre-push
.venv/bin/pytest -n auto --cov
docker build -t exif-sorter:rc .
scripts/release/smoke_test_image.sh exif-sorter:rc
scripts/release/trivy_gate.sh --allowlist scripts/release/trivy-allowlist.txt exif-sorter:rc
```

Also run the tests on a Mac and on Windows, from a clone of the commit to release. Those workflows on GitHub do not block publishing, so this is the check that counts. Do not release if one fails. On Windows the programs are in `.venv\Scripts`:

```bash
python3.14 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -n auto --cov
```

## 2. Prepare

- Set `version` in `pyproject.toml`. It is the only place.
- Add a `CHANGELOG.md` section and its link at the bottom.
- Commit as `chore(release): vX.Y.Z`, push to main, and wait until CI passes. The macOS workflow may be cancelled for lack of a machine, but a failure there must be fixed.

## 3. Release

```bash
git tag -a vX.Y.Z -m "vX.Y.Z"
git push origin vX.Y.Z
gh run watch
gh release create vX.Y.Z --title "vX.Y.Z" --notes-file NOTES
```

The tag runs all checks again, compares the tag with the version, then publishes to PyPI and Docker Hub (amd64, arm64).

## 4. Verify

```bash
python3 -m venv /tmp/verify && /tmp/verify/bin/pip install exif-sorter==X.Y.Z
/tmp/verify/bin/exif-sorter --version
scripts/release/smoke_test_image.sh davidamacey/exif-sorter:X.Y.Z
```

## Rollback (if needed)

If something goes wrong:

```bash
# Delete the tag locally and remotely
git tag -d vX.Y.Z
git push origin :refs/tags/vX.Y.Z

# Delete GitHub release
gh release delete vX.Y.Z --yes
```

Note: PyPI releases cannot be deleted, only yanked. Docker images can be deleted from Docker Hub UI.
