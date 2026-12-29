---
title: dedup
---

Finds exact copies and moves the extra ones to `00_duplicates/`, in the same folder structure. A copy in an album that you named, such as `2023-07-01 Party/`, stays before one in a date folder. Otherwise the file with the shortest path stays.

```bash
exif-sorter dedup ~/Pictures --dry-run
exif-sorter dedup ~/Pictures
exif-sorter dedup ~/Pictures --across-folders
```

By default each top-level folder is checked on its own, and so are the files directly in the directory. `--across-folders` compares the whole library.

| Option | Effect |
|--------|--------|
| `--dry-run`, `-n` | Print what would be set aside |
| `--across-folders`, `-a` | Compare all files with each other |
| `--quarantine`, `-q DIR` | Set copies aside in another folder, outside the library |
| `--delete` | Permanently delete copies. Always asks |
| `--exclude`, `-x PATTERN` | Skip matching files and folders |
| `--log-file`, `-l` | Log path. Default `DIRECTORY/00_logs/dedup_<time>.log` |
| `--yes`, `-y` | Skip the prompt for setting aside |

Look through `00_duplicates/` and delete it yourself when you are satisfied.

## What counts as a duplicate

Only files with the same content, byte for byte. A resized, edited, or re-saved photo is a different file.

These are never treated as duplicates:

- Empty files. They are damaged, and their names may help you recover them.
- Edit files (`.AAE`, `.XMP`, `.THM`) whose photo is still beside them. Each photo needs its own.
- A photo with an edit file that the other copy does not have.
- Links to the same file.
