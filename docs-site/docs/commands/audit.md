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
| In an album that you named | The date differs, but you chose the folder | Stays |
| No certain date | Only a modification date, or a video time that may be UTC | Stays |

A folder with more than a date in its name is one that you named, and `audit` never takes it apart. A trip can last several days, so a photo from 3 July is right in `2023-07-01-05 Beach Week/`, in `Wedding/`, and in `2023-07-01/From Anna/`. Files are moved only out of plain date folders, such as `2023-07-01/` or `2023/07/`, and out of `00_no_date_found/` and `00_media_error/`. To move files out of folders that you named too, add `--split-albums`.

If an exact copy is already in the right folder, the misplaced file stays. Run [`dedup --across-folders`](dedup.md) to set it aside.

| Option | Effect |
|--------|--------|
| `--fix` | Move misplaced files, after a prompt |
| `--split-albums` | Also move files out of folders that you named |
| `--report`, `-r FILE` | Write the result for every file to a new CSV file |
| `--format`, `--day-begins`, `--timezone`, `--exclude` | As in [`sort`](sort.md) |
| `--log-file`, `-l` | Log path. Default with `--fix`: `DIRECTORY/00_logs/audit_<time>.log` |
| `--yes`, `-y` | Skip the prompt for `--fix` |
