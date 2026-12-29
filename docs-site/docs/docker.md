---
title: Docker
---

```bash
docker run --rm -it --user "$(id -u):$(id -g)" \
  -v ~/import:/input -v ~/Pictures:/output \
  davidamacey/exif-sorter sort /input /output
```

- `-v` mounts your folders. The tool refuses a destination that is not mounted, because files moved there would be lost with the container.
- `-it` lets you answer the prompt. For a script, use `--yes` instead.
- `--user` makes you the owner of the new files. Without it the container runs as user 1000.

More examples:

```bash
# Check a library
docker run --rm --user "$(id -u):$(id -g)" -v ~/Pictures:/data \
  davidamacey/exif-sorter audit /data --timezone America/New_York

# Set duplicates aside
docker run --rm -it --user "$(id -u):$(id -g)" -v ~/Pictures:/data \
  davidamacey/exif-sorter dedup /data --across-folders
```

Logs are kept in `00_logs/` in the mounted library.

To be sure that a run cannot change anything, mount the folder read-only: `-v ~/Pictures:/data:ro`.

Use a version tag such as `davidamacey/exif-sorter:2.0.0` in scripts.
