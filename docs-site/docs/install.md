---
title: Install
---

## pip

You need Python 3.11 or later and [ExifTool](https://exiftool.org/).

```bash
sudo apt install libimage-exiftool-perl   # Debian, Ubuntu
brew install exiftool                     # macOS
winget install OliverBetz.ExifTool        # Windows
pip install exif-sorter
exif-sorter --version
```

Tests run on Linux, macOS, and Windows.

## Docker

The image contains ExifTool and runs on amd64 and arm64.

```bash
docker pull davidamacey/exif-sorter
docker run --rm davidamacey/exif-sorter --version
```

See [Docker](docker.md) for mounting your folders.
