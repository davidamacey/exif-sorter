---
title: Troubleshooting
---

### "exiftool is required but not found"

Install ExifTool, as shown in [Install](install.md), or use Docker.

### "No terminal to answer from"

Nobody can answer the prompt. Add `-it` to `docker run`, or `--yes` in a script. Deletion cannot be approved in a script.

### "is inside the container and would be lost when it stops"

The destination is not mounted. Add `-v /your/photos:/output`, with the same path you give to the command.

### "Permission denied" in Docker

Add `--user "$(id -u):$(id -g)"`. Files made by version 1.x in Docker belong to root. Change their owner once with `sudo chown -R "$(id -u):$(id -g)" FOLDER`.

### Videos are one day off

Their time is stored in UTC. See [Videos and UTC](dates.md#videos-and-utc).

### Some files "had errors and were left in place"

Search the log for `ERROR`. Fix the cause, such as a full disk, and run the command again. Files already moved are not affected.

### A run did the wrong thing

Reverse it with [`undo`](commands/undo.md).
