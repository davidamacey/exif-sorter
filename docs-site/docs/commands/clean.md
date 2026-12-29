---
title: clean
---

Removes the `.DS_Store` files that macOS leaves in folders. Nothing else is touched.

```bash
exif-sorter clean ~/Pictures --dry-run
exif-sorter clean ~/Pictures
```

`--yes` skips the prompt. `sort` does this for the source folder when it moves files.
