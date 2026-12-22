# USB Forensics

A made-up case to practice digital forensics on: a USB stick found on a desk, a deleted client list, and a photo that isn't a photo.

![The project page, showing the files on the USB and where they sit on the disk](docs/cover.jpg)

[See the case page](https://v-bajpai.github.io/usb-forensics/)

## What the evidence shows

1. **A client list was deleted, but its contents are still there.** `CLIENTS.CSV` was saved on September 14 at 18:41.
2. **A photo is really a ZIP file.** `HOLIDAY.JPG` was saved six minutes later and holds a file called `client_list.csv`.
3. **They're the same file.** Both have the same SHA-256 hash.
4. **A deleted note explains it.** It says the list was copied and a copy was hidden with the photos.
5. **One deleted file can't be recovered.** Another file has since been written over `DRAFT.TXT`.

FAT16 doesn't record when a file was deleted, or who did it. The case can show what happened to the files, but not who was at the keyboard.

## Run it

It only needs Python 3.11 or newer.

```bash
python3 make_image.py
```

```bash
python3 analyze.py usb.img --recover recovered
```

The first command builds the USB image. It's identical every time, so its hash should be:

```text
b4365ce564f0168bf093b3aa328dd044e99e6c99361a228d28196e6f6023cd4e
```

## Work the case in Autopsy

[Autopsy](https://www.autopsy.com/) is a free forensics program.

1. Create a new case and add `usb.img` as a disk image.
2. Turn on these ingest modules: Hash Lookup, File Type Identification, Extension Mismatch Detector, Embedded File Extractor, and Keyword Search.
3. Compare the image's SHA-256 hash with the one above.
4. Open the deleted files view and look for `_LIENTS.CSV` and `_OTES.TXT`. FAT16 replaces the first letter of a deleted file's name, so it shows as `_`.
5. Look for `HOLIDAY.JPG` in the extension mismatch results, then open what's inside it.
6. Compare the hashes of the deleted list and the hidden one.

`docs/results.json` has the answers from `analyze.py`.

## How it's checked

`check_sleuthkit.py` compares every result with [The Sleuth Kit](https://www.sleuthkit.org/), the engine inside Autopsy. All 7 files match.

```bash
python3 -m unittest discover -s tests
```

## Limits

`analyze.py` reads FAT16 only, with short file names. It assumes a deleted file was stored in one piece, so a scattered one would come back damaged. Use Autopsy for real evidence.
