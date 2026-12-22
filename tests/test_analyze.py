import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analyze import Fat16, examine, matches
from make_image import CLIENTS, build

IMAGE = build()
HASH = "b4365ce564f0168bf093b3aa328dd044e99e6c99361a228d28196e6f6023cd4e"


class CaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files, cls.contents, _ = examine(IMAGE)
        cls.files = {f.path: f for f in files}

    def test_image_is_the_same_every_time(self):
        self.assertEqual(hashlib.sha256(IMAGE).hexdigest(), HASH)

    def test_deleted_spreadsheet_comes_back_whole(self):
        self.assertEqual(self.files["_LIENTS.CSV"].state, "recovered")
        self.assertEqual(self.contents["_LIENTS.CSV"], CLIENTS)

    def test_reused_space_is_not_called_recovered(self):
        self.assertEqual(self.files["_RAFT.TXT"].state, "overwritten")
        self.assertNotIn("_RAFT.TXT", self.contents)

    def test_only_the_fake_photo_is_flagged(self):
        flagged = {p: f.really for p, f in self.files.items() if f.really}
        self.assertEqual(flagged, {"PHOTOS/HOLIDAY.JPG": "ZIP archive"})

    def test_links_the_hidden_copy_to_the_deleted_file(self):
        [match] = matches(self.files.values())
        self.assertEqual(
            match["paths"], ["_LIENTS.CSV", "PHOTOS/HOLIDAY.JPG > client_list.csv"]
        )

    def test_times(self):
        self.assertEqual(self.files["_OTES.TXT"].modified, "2026-09-14 18:52")


class DamagedImageTests(unittest.TestCase):
    def test_not_an_image(self):
        for data in (b"", b"hello" * 200, bytes(1024)):
            with self.assertRaises(ValueError):
                Fat16(data)

    def test_looping_chain_ends(self):
        volume = Fat16(IMAGE)
        volume.fat = (0, 0, 3, 2) + volume.fat[4:]
        self.assertEqual(volume.chain(2), [2, 3])

    def test_page_has_the_same_disk(self):
        page = (Path(__file__).parent.parent / "docs" / "disk.bin").read_bytes()
        image = build()
        self.assertEqual(page, image[: len(page)])
        self.assertFalse(any(image[len(page) :]))


if __name__ == "__main__":
    unittest.main()
