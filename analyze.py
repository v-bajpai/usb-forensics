"""Examine a FAT16 image: python3 analyze.py usb.img --recover recovered

The image is opened read-only and hashed before and after.
"""

import argparse
import hashlib
import io
import json
import struct
import sys
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

SIGNATURES = [
    (b"\x89PNG\r\n\x1a\n", "PNG image", {"PNG"}),
    (b"\xff\xd8\xff", "JPEG image", {"JPG", "JPEG"}),
    (b"PK\x03\x04", "ZIP archive", {"ZIP", "DOCX", "XLSX", "PPTX", "JAR"}),
    (b"%PDF-", "PDF document", {"PDF"}),
    (b"GIF8", "GIF image", {"GIF"}),
]
KNOWN = {ext for _, _, names in SIGNATURES for ext in names}


@dataclass
class File:
    path: str
    size: int
    created: str | None
    modified: str | None
    clusters: list[int]
    deleted: bool
    state: str = "live"  # live, recovered or overwritten
    sha256: str | None = None
    really: str | None = None  # the true type, when the name is misleading
    contains: list[dict] = field(default_factory=list)


def read_time(time, date):
    try:
        return datetime(
            (date >> 9) + 1980, date >> 5 & 15, date & 31, time >> 11, time >> 5 & 63, (time & 31) * 2
        ).isoformat(" ", "minutes")
    except ValueError:
        return None


class Fat16:
    def __init__(self, data):
        if len(data) < 512 or data[510:512] != b"\x55\xaa":
            raise ValueError("no boot sector found")
        self.data = data
        (sector, per_cluster, reserved, fats, entries, small, _, fat_size) = struct.unpack_from(
            "<HBHBHHBH", data, 11
        )
        total = small or struct.unpack_from("<I", data, 32)[0]
        if sector not in (512, 1024, 2048, 4096) or not per_cluster or not fats or not fat_size:
            raise ValueError("not a FAT16 volume")
        self.cluster = sector * per_cluster
        self.root = (reserved + fats * fat_size) * sector
        self.root_size = entries * 32
        self.start = self.root + self.root_size
        self.count = (total * sector - self.start) // self.cluster
        if not 4085 <= self.count < 65525:
            raise ValueError("not a FAT16 volume")
        self.fat = struct.unpack_from(f"<{self.count + 2}H", data, reserved * sector)

    def valid(self, n):
        return 2 <= n < self.count + 2

    def chain(self, n):
        found = []
        while self.valid(n) and n not in found:
            found.append(n)
            n = self.fat[n]
        return found

    def read(self, clusters, size=None):
        parts = (self.start + (n - 2) * self.cluster for n in clusters)
        return b"".join(self.data[p : p + self.cluster] for p in parts)[:size]

    def files(self):
        root = self.data[self.root : self.root + self.root_size]
        yield from self._folder(root, "", set())

    def _folder(self, raw, prefix, seen):
        for at in range(0, len(raw) - 31, 32):
            entry = raw[at : at + 32]
            if entry[0] == 0:
                return
            attributes = entry[11]
            if attributes & 0x08 or entry[0] == ord("."):  # labels, long names, . and ..
                continue
            deleted = entry[0] == 0xE5
            base = (b"_" + entry[1:8] if deleted else entry[:8]).decode("cp437").rstrip()
            ext = entry[8:11].decode("cp437").rstrip()
            path = prefix + base + (f".{ext}" if ext else "")
            ctime, cdate = struct.unpack_from("<HH", entry, 14)
            mtime, mdate, first, size = struct.unpack_from("<HHHI", entry, 22)
            if attributes & 0x10:
                if not deleted and first not in seen:
                    seen.add(first)
                    yield from self._folder(self.read(self.chain(first)), path + "/", seen)
                continue
            if deleted:
                # The links are gone after deletion, so assume the clusters sat in a row.
                needed = -(-size // self.cluster)
                clusters = [n for n in range(first, first + needed) if self.valid(n)]
                intact = len(clusters) == needed and not any(self.fat[n] for n in clusters)
                state = "recovered" if intact else "overwritten"
            else:
                clusters, state = self.chain(first) if size else [], "live"
            yield File(
                path, size, read_time(ctime, cdate), read_time(mtime, mdate), clusters, deleted, state
            )


def examine(data):
    """Return every file with its hash, true type and, for ZIPs, its contents."""
    volume = Fat16(data)
    files, contents = [], {}
    for f in volume.files():
        files.append(f)
        if f.state == "overwritten":
            continue
        body = volume.read(f.clusters, f.size)
        contents[f.path] = body
        f.sha256 = hashlib.sha256(body).hexdigest()
        ext = f.path.rpartition(".")[2].upper()
        kind = next(((name, exts) for sig, name, exts in SIGNATURES if body.startswith(sig)), None)
        if kind and ext not in kind[1]:
            f.really = kind[0]
        elif not kind and ext in KNOWN:
            f.really = "unknown data"
        if body.startswith(b"PK\x03\x04"):
            try:
                with zipfile.ZipFile(io.BytesIO(body)) as z:
                    f.contains = [
                        {"name": n, "sha256": hashlib.sha256(z.read(n)).hexdigest()} for n in z.namelist()
                    ]
            except (zipfile.BadZipFile, RuntimeError):
                pass
    return files, contents, volume


def matches(files):
    """Find identical content, including files inside ZIPs."""
    places = {}
    for f in files:
        if f.sha256 and f.size:
            places.setdefault(f.sha256, []).append(f.path)
        for inner in f.contains:
            places.setdefault(inner["sha256"], []).append(f"{f.path} > {inner['name']}")
    return [{"sha256": h, "paths": p} for h, p in places.items() if len(p) > 1]


def main(argv=None):
    p = argparse.ArgumentParser(description="Examine a FAT16 disk image.")
    p.add_argument("image")
    p.add_argument("--recover", metavar="FOLDER", help="save recovered deleted files")
    p.add_argument("--json", metavar="FILE", help="save the results as JSON")
    args = p.parse_args(argv)

    try:
        data = Path(args.image).read_bytes()
        before = hashlib.sha256(data).hexdigest()
        files, contents, volume = examine(data)
    except (OSError, ValueError, struct.error) as error:
        sys.exit(f"Could not examine the image: {error}")

    print(f"SHA-256 {before}\n")
    for f in files:
        note = f"  <- really a {f.really}" if f.really else ""
        print(f"{f.state:<12}{f.size:>7}  {f.modified}  {f.path}{note}")
    same = matches(files)
    for m in same:
        print(f"\nIdentical content: {' and '.join(m['paths'])}")

    if args.recover:
        folder = Path(args.recover)
        folder.mkdir(parents=True, exist_ok=True)
        for number, f in enumerate((f for f in files if f.state == "recovered"), 1):
            safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in f.path)
            (folder / f"{number}-{safe}").write_bytes(contents[f.path])
        print(f"\nRecovered files saved in {folder}")
    if args.json:
        result = {
            "sha256": before,
            "size": len(data),
            "cluster_size": volume.cluster,
            "allocated": [n for n in range(2, volume.count + 2) if volume.fat[n]],
            "files": [asdict(f) for f in files],
            "identical": same,
        }
        Path(args.json).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    after = hashlib.sha256(Path(args.image).read_bytes()).hexdigest()
    print(f"\nImage unchanged: {'yes' if after == before else 'NO'}")


if __name__ == "__main__":
    main()
