---
title: audit
---

Checks that each file in a sorted library is in the folder for its date. It never deletes, and it changes nothing without `--fix`.

```bash
exif-sorter audit ~/Pictures --timezone America/New_York
exif-sorter audit ~/Pictures --timezone America/New_York --fix
```

Give the same `--format` and `--day-begins` that you sorted with. A slash at the end of the format makes no difference.

| Result | Meaning | With `--fix` |
|--------|---------|--------------|
| In the right folder | The folder matches the date | Stays |
| In the wrong folder | A trustworthy date says otherwise | Moved |
| No certain date | Only a modification date, or a video time that may be UTC | Stays |

Folders you named yourself count as right: `2023-12-25 Christmas/` and `2023-12-25/raw/` both hold 25 December. An album with no date in its name, such as `Wedding/`, does not: its files are moved to their dates. An album of several days, such as `2023-07-01-05 Beach Week/`, counts only for its first day: photos of the other days are moved. To keep an album, add `--exclude Wedding` or `--exclude "2023-07-01-05*"`. Run without `--fix` first to see what would move.

If an exact copy is already in the right folder, the misplaced file stays. Run [`dedup --across-folders`](dedup.md) to set it aside.

| Option | Effect |
|--------|--------|
| `--fix` | Move misplaced files, after a prompt |
| `--report`, `-r FILE` | Write the result for every file to a new CSV file |
| `--format`, `--day-begins`, `--timezone`, `--exclude` | As in [`sort`](sort.md) |
| `--log-file`, `-l` | Log path. Default with `--fix`: `DIRECTORY/00_logs/audit_<time>.log` |
| `--yes`, `-y` | Skip the prompt for `--fix` |
