# EXIF Sorter

[![CI](https://github.com/davidamacey/exif-sorter/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/davidamacey/exif-sorter/actions/workflows/ci.yml)
[![Docs](https://github.com/davidamacey/exif-sorter/actions/workflows/docs.yml/badge.svg?branch=main)](https://davidamacey.github.io/exif-sorter/)
[![PyPI version](https://img.shields.io/pypi/v/exif-sorter)](https://pypi.org/project/exif-sorter/)
[![PyPI downloads](https://img.shields.io/pypi/dm/exif-sorter)](https://pypi.org/project/exif-sorter/)
[![Python versions](https://img.shields.io/pypi/pyversions/exif-sorter)](https://pypi.org/project/exif-sorter/)
[![Docker version](https://img.shields.io/docker/v/davidamacey/exif-sorter?label=docker&sort=semver)](https://hub.docker.com/r/davidamacey/exif-sorter)
[![Docker pulls](https://img.shields.io/docker/pulls/davidamacey/exif-sorter)](https://hub.docker.com/r/davidamacey/exif-sorter)
[![Docker image size](https://img.shields.io/docker/image-size/davidamacey/exif-sorter/latest)](https://hub.docker.com/r/davidamacey/exif-sorter)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/davidamacey/exif-sorter/blob/main/LICENSE)

Safely organize photos, videos, and audio recordings into date folders, using the date they were taken.

**[Documentation](https://davidamacey.github.io/exif-sorter/)** · [Changelog](https://github.com/davidamacey/exif-sorter/blob/main/CHANGELOG.md) · [Issues](https://github.com/davidamacey/exif-sorter/issues)

| Command | What it does |
|---------|--------------|
| `sort`  | Moves or copies media into folders such as `2023-12-25/` |
| `audit` | Finds files in the wrong date folder, and moves them with `--fix` |
| `dedup` | Sets exact copies aside in `00_duplicates/` |
| `undo`  | Reverses an earlier run from its log |
| `clean` | Removes macOS `.DS_Store` files |

## Your files are safe

- **Nothing is deleted unless you type the word `delete`.** Duplicates are set aside, not removed. `--yes` never approves a deletion.
- **Nothing is overwritten.** Two different photos named `IMG_1.jpg` become `IMG_1.jpg` and `IMG_1_1.jpg`.
- **Duplicates are compared byte for byte**, never only by name, size, or a hash.
- **Albums stay whole.** A folder that you named, such as `2023-07-01-05 Beach/` or `Wedding/`, is never taken apart.
- **Copies to another drive are checked** before the original is removed.
- **Every change is logged**, and `undo` puts the files back.

No tool replaces a backup. Keep one, and try `--dry-run` first. [How this works](https://davidamacey.github.io/exif-sorter/docs/safety)

## Install

With pip, on Python 3.11 or later. This also needs [ExifTool](https://exiftool.org/):

```bash
sudo apt install libimage-exiftool-perl   # Debian, Ubuntu
brew install exiftool                     # macOS
winget install OliverBetz.ExifTool        # Windows

pip install exif-sorter
```

With Docker, nothing else is needed:

```bash
docker run --rm -it --user "$(id -u):$(id -g)" \
  -v /path/to/import:/input -v /path/to/library:/output \
  davidamacey/exif-sorter sort /input /output --dry-run
```

> **Version 1.x can delete files by mistake.** If you use it, [upgrade](https://davidamacey.github.io/exif-sorter/docs/upgrading) before you run it again.

## Quick start

```bash
# 1. See what would happen
exif-sorter sort ~/import ~/Pictures --dry-run

# 2. Move the files into date folders
exif-sorter sort ~/import ~/Pictures

# 3. Check that the whole library is in the right folders
exif-sorter audit ~/Pictures --timezone America/New_York

# 4. Set exact copies aside
exif-sorter dedup ~/Pictures --across-folders
```

## Common options

```bash
exif-sorter sort SRC DEST --copy                       # Keep the originals
exif-sorter sort SRC DEST --format "%Y/%m"             # 2023/12/
exif-sorter sort SRC DEST --day-begins 4               # 2am belongs to the day before
exif-sorter sort SRC DEST --timezone Europe/Berlin     # Correct the day of UTC videos
exif-sorter sort SRC DEST --from-date 2023-01-01 --to-date 2023-12-31
exif-sorter sort SRC DEST --exclude "*.txt" --exclude Albums
exif-sorter sort SRC DEST --into-albums                # Use albums such as "2023-07-01-05 Beach"
exif-sorter sort SRC DEST --yes                        # No prompt, for scripts
```

Run `exif-sorter COMMAND --help` for all options.

## Albums

`sort` makes folders with only a date, such as `2023-07-03/`. A folder with more in its name is an album that you named, and every command leaves it whole. With `--into-albums`, a photo from 3 July goes to `2023-07-01-05 Beach/` instead of a new date folder. [More about albums](https://davidamacey.github.io/exif-sorter/docs/commands/sort#albums)

## Which date is used

1. The capture date in the metadata: QuickTime, EXIF, XMP, PNG, ID3, or RIFF.
2. A date in the file name, such as `IMG_20231225_143022.jpg` or `IMG-20231225-WA0001.jpg`.
3. The file's modification date. `audit` does not trust it and never moves a file because of it.

Files with no date at all go to `00_no_date_found/`. Edit files (`.AAE`, `.XMP`, `.THM`) go with their photo. [More about dates and timezones](https://davidamacey.github.io/exif-sorter/docs/dates)

## Contributing

Bug reports and pull requests are welcome. See [CONTRIBUTING.md](https://github.com/davidamacey/exif-sorter/blob/main/CONTRIBUTING.md) and [Development](https://davidamacey.github.io/exif-sorter/docs/development).

## Acknowledgments

Built on [ExifTool](https://exiftool.org/) by Phil Harvey and [PyExifTool](https://github.com/sylikc/pyexiftool).

## License

[MIT](https://github.com/davidamacey/exif-sorter/blob/main/LICENSE)
