---
title: Dates and timezones
---

The first date found in this order is used:

| Order | Source | Typical files |
|-------|--------|---------------|
| 1 | `QuickTime:CreationDate` | iPhone videos. Local time with its zone |
| 2 | `EXIF:DateTimeOriginal`, `EXIF:CreateDate` | Photos |
| 3 | `QuickTime:DateTimeOriginal`, `H264:DateTimeOriginal` | Some camcorders |
| 4 | `QuickTime:CreateDate` | Other MP4, MOV, and M4A files. UTC |
| 5 | `XMP:DateTimeOriginal`, `XMP:CreateDate`, `PNG:CreationTime` | Edited files, screenshots |
| 6 | `ID3:RecordingTime`, `RIFF:DateTimeOriginal`, `RIFF:DateCreated` | MP3, WAV, AVI |
| 7 | File name | `IMG_20231225_143022.jpg`, `IMG-20231225-WA0001.jpg`, `2023-12-25 photo.jpg` |
| 8 | File modification date | Anything else |

The modification date often changes when files are copied or synced. `sort` uses it as a last resort, and `audit` does not trust it.

Edit files (`.AAE`, `.XMP`, `.THM`) take the date of the photo with the same name in the same folder. If the photo has to be renamed because its name is taken, the edit file is renamed with it. An iPhone's `IMG_O1234.AAE` goes with `IMG_1234` or `IMG_E1234`.

## Videos and UTC

Many videos store their time in UTC. A video from 10:30 pm in New York then carries the next day's date. Give the zone where it was taken:

```bash
exif-sorter sort ~/import ~/Pictures --timezone America/New_York
```

Names come from the [timezone list](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones). Daylight saving time is handled.

The option changes only `QuickTime:CreateDate` and file modification dates. Photos already use local time. iPhone videos carry their own zone.

Some cameras store local time in the UTC field. GoPro is recognized and left as it is. For another camera like this, sort its videos without `--timezone`. Compare one evening video with `--dry-run` to find out.

For a trip through several zones, sort each part with its own zone.
