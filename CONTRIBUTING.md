# Contributing

Thank you for helping. People use this tool on photos they cannot replace, so changes that touch files need extra care.

1. Set up the project as described in [Development](https://davidamacey.github.io/exif-sorter/docs/development).
2. Create a branch and make your change.
3. Add a test that fails without the change.
4. Run `.venv/bin/pre-commit run --all-files` and `.venv/bin/pytest -n auto --cov`.
5. Add a line to `CHANGELOG.md` and update `docs-site/docs/` if the behavior changes.
6. Open a pull request against `main`.

## Rules for code that touches files

- Move, copy, and delete only through `src/exif_sorter/utils/fileops.py`.
- Never delete a media file by default, and never let `--yes` approve a deletion.
- Never overwrite a file.
- Test with synthetic files only, never with your own library.

Commits follow [Conventional Commits](https://www.conventionalcommits.org/), such as `fix(sort): keep files on a full disk`.
