---
title: How your files are protected
---

## What the tool guarantees

**Deleting takes a typed word.** By default no command deletes media. `sort --delete-duplicates` and `dedup --delete` do, and both ask you to type `delete` once at the start. `--yes` does not skip this, and the word must come from a terminal, so a plain script or scheduled job does not delete photos.

**Nothing is overwritten.** The tool claims a file name before it writes, so a file that appears at the last moment is safe too. A different file with the same name gets a `_1`, `_2` suffix.

**Duplicates are exact.** Two files are duplicates only if every byte is the same. Before a deletion the file is renamed, and the copy that stays is compared once more. If that copy is gone or different, the file gets its name back. This also covers two runs at the same time.

**A move between drives is a checked copy.** The tool copies the file, compares it with the original, and only then removes the original. If the disk is full, the copy is damaged, or the file changed in the meantime, the original stays.

**A failure leaves the file where it is.** The run continues, lists the problem in the log, and ends with exit code 1.

**Links and system folders are left alone.** This covers symbolic links, hidden folders, and NAS folders such as `@eaDir` and `#recycle`.

**Albums stay whole.** A folder with more than a date in its name, such as `2023-07-01-05 Beach/` or `Wedding/`, was named by a person. `audit --fix` moves nothing out of it, `dedup` keeps its copy before one in a date folder, and `sort` empties it only if you give it as the source. `--split-albums` turns this off for `audit` and `sort`.

**App libraries stay whole.** Apple Photos, Aperture, and Lightroom libraries are skipped, because taking photos out of them breaks them. To get photos out of one, name it as the source of `sort --copy`.

**Undo checks what it moves.** The log holds a fingerprint of each file. Undo leaves a file alone if it was edited or replaced since.

**Containers cannot swallow photos.** The Docker image refuses to move files to a folder that is not mounted.

## What is removed

`.DS_Store` files, by `clean` and by `sort` when it moves files, and source folders that are empty after a sort.

## How this is tested

The test suite runs random sequences of commands on libraries full of clashing names and copies, and fails if one file is missing afterwards. Another test fails if any code outside the file safety module deletes or renames a file.

## What it cannot protect you from

A run that is killed or loses power can leave a file named `….exif-sorter-removing` or `.exif-sorter-….part`, and its last change may be missing from the log. The first is the full original: remove the ending to get it back. The second is an unfinished copy whose original is still in place.

A failing disk, another program, or a mistake outside this tool. Keep a backup. The checked copy compares what the operating system returns, which may come from memory and not from the disk.
