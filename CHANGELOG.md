# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.1.0] - 2026-12-29

Folders that you named, such as `2023-07-01-05 Beach/` or `Wedding/`, now stay whole in every command.

### Added

- `sort --into-albums`: puts a photo in the album for its day, if exactly one album has that day in its name. Understands ranges such as `2023-07-01-05 Beach/`
- `--split-albums` for `audit` and `sort`: judges folders that you named like date folders, as 2.0 did
- Windows is tested

### Changed

- `audit --fix` moves files only out of plain date folders. Files with another date in a folder that you named are counted, and have the status `album` in the report
- `sort` of a library into itself leaves folders that you named alone
- `sort` finds an identical photo that is already in an album, and leaves the new copy in the source
- `dedup --across-folders` keeps the copy in an album, not the one in the date folder

### Fixed

- iPhone edit files named `IMG_O1234.AAE` were sorted by their own date instead of with `IMG_1234` or `IMG_E1234`
- `audit` on Windows showed folders of nested formats as `2023\12`

## [2.0.1] - 2026-12-29

### Fixed

- `audit --fix` moved photos out of labeled albums such as `2023/05 Beach/` when `--format` ended in a slash or had an extra `/` or `./` ([#12](https://github.com/davidamacey/exif-sorter/issues/12))
- `--exclude ./Albums` and `--exclude Trips//Albums` matched nothing, so the album was not skipped
- `sort` ended with an error after sorting a file whose extension is not valid text, and left empty source folders behind
- `clean` gave exit code 0 when a file could not be removed

## [2.0.0] - 2026-12-28

**Upgrade before you run 1.x again: it can delete files by mistake.** See
[Upgrade from 1.x](https://davidamacey.github.io/exif-sorter/docs/upgrading).

### Security

- `sort --dry-run` deleted the source file when an identical copy was already sorted
- `sort` deleted files already in place when source and destination were the same folder written in two ways
- `dedup` deleted files after comparing only samples of them. Every byte is now compared
- `dedup` could delete a photo and keep a symbolic link to it
- `dedup` could delete the `.AAE` or `.XMP` edit file of a different photo
- `sort` in Docker moved files into the container, where they were lost, if the destination was not mounted
- `sort` took photos out of Apple Photos and Lightroom libraries. They are now skipped
- A line break in a file name could pass options to exiftool

### Added

- `audit` command: finds files in the wrong date folder, moves them with `--fix`, and writes a CSV with `--report`
- `undo` command: reverses a `sort`, `audit --fix`, or `dedup` from its log
- `--timezone`: corrects the day of videos that store UTC
- `--exclude`: skips files and folders by pattern
- `dedup --across-folders` and `dedup --quarantine`
- `clean --dry-run`
- Dates from XMP, PNG, and AVCHD metadata, and from more file name styles
- Python 3.14 and 3.15, and tests on macOS
- [Documentation site](https://davidamacey.github.io/exif-sorter/)

### Changed

- **Breaking:** `dedup` moves copies to `00_duplicates/`. `--delete` deletes them
- **Breaking:** `sort` leaves already sorted copies in the source. `--delete-duplicates` deletes them
- **Breaking:** deletion needs the typed word `delete`. `--yes` does not approve it, and `clean` now asks
- **Breaking:** a date in the file name wins over the modification date
- **Breaking:** logs go to `00_logs/` in the library and list every change
- **Breaking:** exit code 1 when a prompt is declined or a file failed
- **Breaking:** the Docker image runs as user 1000. Use `--user "$(id -u):$(id -g)"`
- **Breaking:** `remove_duplicates_in_directory` returns the count and the failed files
- `dedup` also checks files directly in the directory
- Edit files (`.AAE`, `.XMP`, `.THM`) go with their photo
- NAS and system folders such as `@eaDir` and `#recycle` are skipped, and so are hidden folders
- exiftool reads files in batches and not one process for each file
- The Docker image is built from the source of its release, without pip

### Fixed

- The summary overwrote the log, so errors were lost
- `sort --copy` removed `.DS_Store` files from the source
- A full disk or missing permission moved files to `00_media_error/`. They now stay in place
- A file that was still being written during a move to another drive lost its last part
- `--day-begins` moved files whose date has no time to the previous day
- `--from-date` and `--to-date` ignored `--day-begins`
- A year-only ID3 tag stopped the search for a date
- A `--format` such as `/%Y` could write outside the destination
- Wrong paths printed a traceback
- The Docker examples in the README could not answer the prompt

## [1.1.1] - 2026-05-22

### Fixed

- **Docker**: Switch base image from Alpine to Debian Trixie slim (`python:slim-trixie`) — Alpine's `perl-image-exiftool` package does not install the `exiftool` CLI binary, causing `sort` to fail with "exiftool not found"

## [1.1.0] - 2025-12-15

### Added

- **Docker support**: Official Docker image for portable, zero-install usage
  - Available at `davidamacey/exif-sorter` on Docker Hub
  - Multi-architecture support (amd64, arm64)
  - Based on Python 3.13 Alpine for minimal image size (~116MB)
- **CI/CD pipeline**: Automated Docker image builds and publishing
  - Builds on every push to main after tests pass
  - Automatic version tagging from pyproject.toml

### Changed

- README restructured with Docker as primary quick-start option
- Added Acknowledgments section crediting ExifTool

### Fixed

- CLI now correctly shows `exif-sorter` instead of legacy `media-sorter` in help/version

## [1.0.1] - 2025-12-14

### Fixed

- **Dry-run mode**: No longer creates `00_no_date_found` and `00_media_error` folders when using `--dry-run`
- **Log file naming**: Changed default log filename from `sort_YYYY-MM-DD.log` to `sort_YYYY-MM-DD_HHMMSS.log` to prevent overwrites on multiple runs

## [1.0.0] - 2025-12-14

### Added

- **CLI with subcommands**: `sort`, `clean`, and `dedup`
- **Multi-format support**: Photos (JPEG, PNG, HEIC, RAW), videos (MP4, MOV, M4V), and audio (MP3, WAV, M4A)
- **EXIF-based sorting**: Organize media into date-based folders using metadata
- **Audio metadata support**: ID3 tags for MP3, RIFF tags for WAV, QuickTime for M4A
- **Filename date fallback**: Extract dates from filenames like `IMG_20231225_143022.jpg`, `VN_20231225.m4a`
- **Custom folder formats**: Configure date folder structure with `--format` (strftime)
- **Day boundary option**: `--day-begins` to handle late-night photos (e.g., 2am → previous day)
- **Date range filtering**: `--from-date` and `--to-date` to process specific periods
- **Duplicate detection**: Fast file comparison using [imohash](https://pypi.org/project/imohash/)
- **Dry run mode**: Preview changes with `--dry-run` before executing
- **Copy mode**: Use `--copy` to keep source files instead of moving
- **Confirmation prompts**: Destructive operations require confirmation (skip with `--yes`)
- **Thread-safe processing**: Concurrent file operations with proper locking
- **DS_Store cleanup**: Automatic removal during sort, or standalone `clean` command
- **Empty folder cleanup**: Remove empty source directories after sorting
- **Comprehensive logging**: Track processed files and errors

### Technical

- Python 3.11+ required
- Full type annotations throughout codebase
- Ruff linting and formatting (PEP 8 compliant)
- Input validation for source/destination directories
- exiftool dependency check on startup

### Dependencies

- PyExifTool (EXIF/QuickTime metadata extraction)
- imohash (fast file hashing via sampling)
- tqdm (progress bars and concurrent processing)

[2.1.0]: https://github.com/davidamacey/exif-sorter/releases/tag/v2.1.0
[2.0.1]: https://github.com/davidamacey/exif-sorter/releases/tag/v2.0.1
[2.0.0]: https://github.com/davidamacey/exif-sorter/releases/tag/v2.0.0
[1.1.1]: https://github.com/davidamacey/exif-sorter/releases/tag/v1.1.1
[1.1.0]: https://github.com/davidamacey/exif-sorter/releases/tag/v1.1.0
[1.0.1]: https://github.com/davidamacey/exif-sorter/releases/tag/v1.0.1
[1.0.0]: https://github.com/davidamacey/exif-sorter/releases/tag/v1.0.0
