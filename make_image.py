"""Build usb.img: a small FAT16 USB image with a made-up case on it.

Everything is written by hand, so the image is identical every time and its
hash can be checked. Names, companies and people are invented.
"""

import hashlib
import io
import struct
import sys
import zipfile
import zlib
from datetime import datetime
from pathlib import Path

SECTOR = 512
SECTORS_PER_CLUSTER = 4
CLUSTER = SECTOR * SECTORS_PER_CLUSTER
TOTAL_SECTORS = 32768  # 16 MB
ROOT_ENTRIES = 512
FAT_SECTORS = 32
FATS = 2
RESERVED = 1
ROOT_START = (RESERVED + FATS * FAT_SECTORS) * SECTOR
DATA_START = ROOT_START + ROOT_ENTRIES * 32
END = 0xFFFF
USED = DATA_START + 14 * CLUSTER  # everything after this is empty

CLIENTS = (
    "client,contact,contract_value\r\n"
    "Alder & Finch,j.moss@alderfinch.example,48000\r\n"
    "Brightwater Clinic,ops@brightwater.example,31500\r\n"
    "Copperline Foods,sales@copperline.example,72250\r\n"
    "Dunmore Freight,hello@dunmore.example,19900\r\n"
).encode()


def png():
    """A small picture of a gradient, stored without compression."""
    size = 64
    rows = b"".join(
        b"\0" + b"".join(bytes((40, 90 + y * 2, 120 + x * 2)) for x in range(size))
        for y in range(size)
    )

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows, 0))
        + chunk(b"IEND", b"")
    )


def hidden_zip():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        info = zipfile.ZipInfo("client_list.csv", (2026, 9, 14, 18, 44, 0))
        info.create_system = 0
        z.writestr(info, CLIENTS)
    return out.getvalue()


def fat_time(text):
    t = datetime.strptime(text, "%Y-%m-%d %H:%M")
    return t.hour << 11 | t.minute << 5, (t.year - 1980) << 9 | t.month << 5 | t.day


def short_name(name):
    base, _, ext = name.partition(".")
    return base.ljust(8).encode() + ext.ljust(3).encode()


class Image:
    def __init__(self):
        self.disk = bytearray(TOTAL_SECTORS * SECTOR)
        self.fat = [0xFFF8, END]
        self.root = []
        self.fat += [0] * (FAT_SECTORS * SECTOR // 2 - 2)

    def allocate(self, data, at=None):
        count = max(1, -(-len(data) // CLUSTER))
        first = at or next(i for i in range(2, len(self.fat)) if not any(self.fat[i:]))
        for i in range(count):
            self.fat[first + i] = first + i + 1 if i < count - 1 else END
        start = DATA_START + (first - 2) * CLUSTER
        self.disk[start : start + len(data)] = data
        return first, count

    def free(self, first, count):
        self.fat[first : first + count] = [0] * count

    @staticmethod
    def entry(name, attributes, created, modified, cluster, size, deleted=False):
        raw = name if isinstance(name, bytes) else short_name(name)
        if deleted:
            raw = b"\xe5" + raw[1:]  # deleting only replaces the first letter
        ctime, cdate = fat_time(created)
        mtime, mdate = fat_time(modified)
        return raw + struct.pack(
            "<BBBHHHHHHHI", attributes, 0, 0, ctime, cdate, mdate, 0, mtime, mdate, cluster, size
        )

    def finish(self):
        boot = struct.pack(
            "<3s8sHBHBHHBHHHIIBBBI11s8s",
            b"\xeb\x3c\x90", b"MSDOS5.0", SECTOR, SECTORS_PER_CLUSTER, RESERVED, FATS,
            ROOT_ENTRIES, TOTAL_SECTORS, 0xF8, FAT_SECTORS, 32, 64, 0, 0,
            0x80, 0, 0x29, 0x20260914, b"BLUE USB   ", b"FAT16   ",
        )
        self.disk[: len(boot)] = boot
        self.disk[510:512] = b"\x55\xaa"
        fat = struct.pack(f"<{len(self.fat)}H", *self.fat)
        for i in range(FATS):
            start = (RESERVED + i * FAT_SECTORS) * SECTOR
            self.disk[start : start + len(fat)] = fat
        root = b"".join(self.root)
        self.disk[ROOT_START : ROOT_START + len(root)] = root
        return bytes(self.disk)


def build():
    im = Image()
    label_time = "2026-09-01 08:55"
    im.root.append(im.entry(b"BLUE USB   ", 0x08, label_time, label_time, 0, 0))

    def add(folder, name, data, created, modified=None, at=None):
        first, count = im.allocate(data, at)
        folder.append(im.entry(name, 0x20, created, modified or created, first, len(data)))
        return first, count

    def deleted(name, data, created, at=None):
        first, count = im.allocate(data, at)
        im.root.append(im.entry(name, 0x20, created, created, first, len(data), deleted=True))
        return first, count

    add(im.root, "README.TXT", b"Personal USB. If found, please return to R. Vance, desk 14.\r\n", "2026-09-01 09:02")

    # A photo folder. One of the "photos" is really a ZIP file.
    folder_at, _ = im.allocate(bytes(CLUSTER))
    folder_made = "2026-09-02 12:10"
    inside = [
        im.entry(b".          ", 0x10, folder_made, folder_made, folder_at, 0),
        im.entry(b"..         ", 0x10, folder_made, folder_made, 0, 0),
    ]
    add(inside, "SUNSET.PNG", png(), "2026-09-02 12:11")

    clients = deleted("CLIENTS.CSV", CLIENTS, "2026-09-14 18:41")
    note = b"Copied the client list tonight. Hid a copy with my photos.\r\nDelete the original before Monday.\r\n"
    notes = deleted("NOTES.TXT", note, "2026-09-14 18:52")
    add(inside, "HOLIDAY.JPG", hidden_zip(), "2026-09-14 18:47")
    im.root.append(im.entry("PHOTOS", 0x10, folder_made, folder_made, folder_at, 0))

    # This file was deleted and its space was then used by another file.
    old = deleted("DRAFT.TXT", b"Old draft of a cover letter.\r\n" * 100, "2026-09-05 15:20")
    im.free(*old)
    todo = b"Milk, batteries, birthday card for Sam.\r\n" * 80
    add(im.root, "TODO.TXT", todo, "2026-09-10 17:33", at=old[0])
    im.free(*clients)
    im.free(*notes)

    start = DATA_START + (folder_at - 2) * CLUSTER
    data = b"".join(inside)
    im.disk[start : start + len(data)] = data
    return im.finish()


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "usb.img"
    image = build()
    with open(path, "wb") as f:
        f.write(image)
    # The web page only needs the part with data in it.
    (Path(__file__).parent / "docs" / "disk.bin").write_bytes(image[:USED])
    print(f"{path}: {len(image):,} bytes")
    print(f"SHA-256: {hashlib.sha256(image).hexdigest()}")
