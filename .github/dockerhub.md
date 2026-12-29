# EXIF Sorter

Safely organize photos, videos, and audio recordings into date folders, using the date they were taken.

[Documentation](https://davidamacey.github.io/exif-sorter/) · [Source](https://github.com/davidamacey/exif-sorter) · [Changelog](https://github.com/davidamacey/exif-sorter/blob/main/CHANGELOG.md) · [PyPI](https://pypi.org/project/exif-sorter/) · [Issues](https://github.com/davidamacey/exif-sorter/issues)

> **Version 1.x can delete files by mistake.** If you use it, [upgrade](https://davidamacey.github.io/exif-sorter/docs/upgrading) before you run it again.

## Quick start

See what would happen. Nothing is changed:

```bash
docker run --rm --user "$(id -u):$(id -g)" \
  -v /path/to/import:/input:ro -v /path/to/library:/output:ro \
  davidamacey/exif-sorter sort /input /output --dry-run
```

Then sort the files into folders such as `2023-12-25/`:

```bash
docker run --rm -it --user "$(id -u):$(id -g)" \
  -v /path/to/import:/input -v /path/to/library:/output \
  davidamacey/exif-sorter sort /input /output
```

- `-v` mounts your folders. A destination that is not mounted is refused, because its files would be lost with the container.
- `-it` lets you answer the prompt. In a script, use `--yes` instead.
- `--user` makes you the owner of the new files. Without it, the container runs as user 1000.

## Commands

| Command | What it does |
|---------|--------------|
| `sort`  | Moves or copies media into date folders |
| `audit` | Finds files in the wrong date folder, and moves them with `--fix` |
| `dedup` | Sets exact copies aside in `00_duplicates/` |
| `undo`  | Reverses an earlier run from its log |
| `clean` | Removes macOS `.DS_Store` files |

```bash
# Check a library
docker run --rm --user "$(id -u):$(id -g)" -v /path/to/library:/data \
  davidamacey/exif-sorter audit /data --timezone America/New_York

# Set duplicates aside
docker run --rm -it --user "$(id -u):$(id -g)" -v /path/to/library:/data \
  davidamacey/exif-sorter dedup /data --across-folders
```

## Your files are safe

- **Nothing is deleted unless you type the word `delete`.** `--yes` never approves a deletion.
- **Nothing is overwritten.** Two different photos with the same name are both kept.
- **Duplicates are compared byte for byte.**
- **Every change is logged** in `00_logs/`, and `undo` puts the files back.

No tool replaces a backup. [How this works](https://davidamacey.github.io/exif-sorter/docs/safety)

## Tags

| Tag | Use |
|-----|-----|
| `latest` | The newest release |
| `2.0.0` and other versions | One release. Best for scripts |

Images are for `linux/amd64` and `linux/arm64`. They are based on Alpine, include ExifTool, run without root, and are scanned for vulnerabilities before each release.

## License

[MIT](https://github.com/davidamacey/exif-sorter/blob/main/LICENSE)
