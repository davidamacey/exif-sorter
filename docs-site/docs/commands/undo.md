---
title: undo
---

Puts files back where they were before a `sort`, `audit --fix`, or `dedup`.

```bash
exif-sorter undo ~/Pictures/00_logs/sort_2026-12-28_201500.log --dry-run
exif-sorter undo ~/Pictures/00_logs/sort_2026-12-28_201500.log
```

- Moved files are moved back.
- Deleted duplicates are restored as a copy of the identical file that was kept.
- Copies made by `sort --copy` stay. The originals never moved.
- `.DS_Store` files are not restored.

Nothing is overwritten, and a file that was edited or replaced since the run is left alone. If another file is now in the old place, or the moved file is gone, that file is reported and the rest are restored.

To reverse several runs, start with the latest. With Docker, mount the same folders at the same paths as in the first run.
