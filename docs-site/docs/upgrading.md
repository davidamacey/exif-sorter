---
title: Upgrade from 1.x
---

```bash
pip install --upgrade exif-sorter
docker pull davidamacey/exif-sorter
```

## Why you should upgrade

Versions 1.0.0 to 1.1.1 can delete files by mistake:

| Situation | What could be lost |
|-----------|--------------------|
| `sort --dry-run` when an exact copy was already in the destination | The source file. The copy in the destination remained |
| `sort` with a library as both source and destination, written in two ways, such as `photos` and `./photos` | Files already in the right folder, with no other copy |
| `dedup` on large files that have the same size and differ only in parts that the fast hash does not read | A different file. Very unlikely for photos and videos from a camera |
| `dedup` on a folder with symbolic links | The real file, if the link had the shorter name |
| `dedup` with identical `.AAE` or `.XMP` files | The edit of one photo |

To check an earlier `dedup`, look for `Removed duplicate` in the old `dedup.log`. The 1.x `sort` log does not list files.

## What works differently

| 1.x | 2.0 |
|-----|-----|
| `dedup` deletes copies | Moves them to `00_duplicates/`. Add `--delete` to delete |
| `sort` deletes a source file that is already sorted | Leaves it. Add `--delete-duplicates` to delete |
| `--yes` approves everything | Never approves a deletion |
| `clean` does not ask | Asks, unless you give `--yes` |
| `dedup` ignores files directly in the directory | Checks them |
| The modification date wins over the file name | The file name wins |
| `.AAE` files use their modification date | Go with their photo |
| Logs go to the current folder | Go to `00_logs/` in the library |
| Answering no gives exit code 0 | Gives 1, as do files that failed |
| The Docker image runs as root | Runs as user 1000. Use `--user` |

In Python, `remove_duplicates_in_directory` now returns the count and a list of failed files, and `DuplicateFileRemover.remove_file` needs the file to keep.
