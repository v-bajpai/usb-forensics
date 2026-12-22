"""Compare analyze.py with The Sleuth Kit, the engine inside Autopsy.

pip install pytsk3, then: python3 check_sleuthkit.py usb.img
"""

import hashlib
import sys
from pathlib import Path

import pytsk3

from analyze import examine


def sleuthkit_files(path):
    volume = pytsk3.FS_Info(pytsk3.Img_Info(path))
    found = {}

    def walk(folder, prefix):
        for item in folder:
            name = item.info.name.name.decode()
            kind = item.info.name.type
            if name in (".", "..") or name.startswith("$") or "(Volume Label" in name:
                continue
            if not item.info.meta:
                continue
            if kind == pytsk3.TSK_FS_NAME_TYPE_DIR:
                walk(item.as_directory(), f"{prefix}{name}/")
            elif kind == pytsk3.TSK_FS_NAME_TYPE_REG:
                size = item.info.meta.size
                body = item.read_random(0, size) if size else b""
                deleted = bool(int(item.info.name.flags) & int(pytsk3.TSK_FS_NAME_FLAG_UNALLOC))
                digest = hashlib.sha256(body).hexdigest()
                found[f"{prefix}{name}".upper()] = (deleted, size, digest)

    walk(volume.open_dir("/"), "")
    return found


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "usb.img"
    files, _, _ = examine(Path(path).read_bytes())
    theirs = sleuthkit_files(path)
    wrong = 0
    for f in files:
        deleted, size, digest = theirs.pop(f.path.upper(), (None, None, None))
        same = (deleted, size) == (f.deleted, f.size) and f.sha256 in (None, digest)
        wrong += not same
        print(f"{'same' if same else 'DIFFERENT':<10}{f.path}")
    print(f"\nThe Sleuth Kit {pytsk3.TSK_VERSION_STR}: {len(files) - wrong} of {len(files)} files match")
    if wrong or theirs:
        sys.exit(f"Only in The Sleuth Kit: {sorted(theirs)}")


if __name__ == "__main__":
    main()
