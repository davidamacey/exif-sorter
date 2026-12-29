---
slug: /
title: Get started
---

EXIF Sorter puts photos, videos, and audio recordings into date folders, using the date they were taken. It also checks an existing library for files in the wrong folder and sets exact copies aside.

```text
import/                         Pictures/
├── IMG_0412.HEIC               ├── 2023-12-24/
├── GX010087.MP4        →       │   └── GX010087.MP4
└── VN_20231225.m4a             └── 2023-12-25/
                                    ├── IMG_0412.HEIC
                                    └── VN_20231225.m4a
```

| Command | What it does |
|---------|--------------|
| [`sort`](commands/sort.md) | Moves or copies media into date folders |
| [`audit`](commands/audit.md) | Finds files in the wrong date folder, and moves them with `--fix` |
| [`dedup`](commands/dedup.md) | Sets exact copies aside |
| [`undo`](commands/undo.md) | Reverses an earlier run |
| [`clean`](commands/clean.md) | Removes `.DS_Store` files |

No command deletes a photo unless you type the word `delete`. See [How your files are protected](safety.md).

## First run

```bash
exif-sorter sort ~/import ~/Pictures --dry-run   # Look first
exif-sorter sort ~/import ~/Pictures             # Then move
```
