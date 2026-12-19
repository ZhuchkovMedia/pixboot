import gzip
import hashlib
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from gsi import inspect_image, prepare_image


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw = bytearray(4096)
        self.raw[1080:1082] = b"\x53\xef"

    def test_raw(self):
        source = self.root / "source.img"
        source.write_bytes(self.raw)
        result = prepare_image(source, self.root / "system.img")
        self.assertIn("ext", result["Format"])
        self.assertEqual(result["Checksum"], "Not verified")

    def test_gzip_and_checksum(self):
        source = self.root / "source.img.gz"
        with gzip.open(source, "wb") as stream:
            stream.write(self.raw)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        result = prepare_image(source, self.root / "system.img", digest)
        self.assertEqual(result["Checksum"], "Matched supplied value")

    def test_bad_checksum(self):
        source = self.root / "source.img"
        source.write_bytes(self.raw)
        with self.assertRaises(ValueError):
            prepare_image(source, self.root / "system.img", "0" * 64)

    def test_multi_image_zip(self):
        source = self.root / "source.zip"
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr("system.img", self.raw)
            archive.writestr("boot.img", self.raw)
        with self.assertRaises(ValueError):
            prepare_image(source, self.root / "system.img")

    def test_sparse_header(self):
        source = self.root / "sparse.img"
        source.write_bytes(struct.pack(
            "<I4H4I", 0xED26FF3A, 1, 0, 28, 12, 4096, 8, 1, 0
        ))
        self.assertEqual(inspect_image(source)["Expanded bytes"], "32768")

    def test_unrecognized(self):
        source = self.root / "unknown.img"
        source.write_bytes(b"not an image")
        with self.assertRaises(ValueError):
            inspect_image(source)


if __name__ == "__main__":
    unittest.main()
