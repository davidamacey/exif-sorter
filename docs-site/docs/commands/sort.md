---
title: sort
---

Moves or copies media from a source folder into date folders.

```bash
exif-sorter sort SOURCE DEST [options]
```

| Option | Effect |
|--------|--------|
| `--dry-run`, `-n` | Print what would happen. Changes nothing |
| `--copy`, `-c` | Copy, and leave the source as it is |
| `--format`, `-f` | Folder name as a [strftime pattern](https://docs.python.org/3/library/datetime.html#format-codes). Default `%Y-%m-%d` |
| `--day-begins HOUR` | Hours before this belong to the previous day. A date without a time stays on its day |
| `--timezone`, `-z NAME` | Where the media was taken. Corrects [videos stored in UTC](../dates.md#videos-and-utc) |
| `--from-date`, `--to-date` | Only process these days, `YYYY-MM-DD` |
| `--exclude`, `-x PATTERN` | Skip matching files and folders, by name or by path below the source, such as `Albums` or `Trips/Albums`. Can be repeated |
| `--delete-duplicates` | Delete a source file whose exact copy is already sorted. Always asks |
| `--log-file`, `-l` | Log path. Default `DEST/00_logs/sort_<time>.log` |
| `--yes`, `-y` | Skip the prompt for moving |

## Folder formats

| Format | Folder |
|--------|--------|
| `%Y-%m-%d` | `2023-12-25/` |
| `%Y/%m` | `2023/12/` |
| `%Y/%m/%d` | `2023/12/25/` |
| `%Y/%B` | `2023/December/` |

## Special folders

| Folder | Contents |
|--------|----------|
| `00_no_date_found/` | Files with no date anywhere |
| `00_media_error/` | Files whose date could not be processed |
| `00_logs/` | One log for each run |

Photo libraries of other programs, such as `Photos Library.photoslibrary`, are skipped and listed. Documents and other files that are not media are sorted too. Leave them out with `--exclude`.

A source file with an exact copy already in its folder stays in the source, with its edit file, and is counted in the summary. `--delete-duplicates` also keeps a photo whose edit is not in the library yet.

You can sort a library into itself to change its folder format:

```bash
exif-sorter sort ~/Pictures ~/Pictures --format "%Y/%m" --dry-run
```
