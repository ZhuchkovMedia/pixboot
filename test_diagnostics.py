import unittest
from diagnostics import assess, parse_devices
from firmware import CATALOG, image_hint


class DiagnosticsTests(unittest.TestCase):

    def test_devices(self):
        self.assertEqual(parse_devices("List of devices attached\nabc\tdevice\ndef\tunauthorized"), [("abc", "device"), ("def", "unauthorized")])

    def test_unknown(self):
        self.assertEqual(assess({})["Bootloader"], "Unknown")

    def test_dsu(self):
        self.assertEqual(assess({"DSU service": "Service dynamic_system: not found"})["DSU"], "Not detected or unavailable")

    def test_locked(self):
        self.assertEqual(assess({"Bootloader locked": "1"})["Bootloader"], "Locked")

class FirmwareTests(unittest.TestCase):

    def test_catalog_scope(self):
        self.assertEqual(
            [entry[0] for entry in CATALOG],
            ["PixelOS", "PixelOS GSI (unofficial)", "Google AOSP GSI"],
        )

    def test_arm64_hint(self):
        data = {"Treble": "true", "CPU ABI": "arm64-v8a"}
        self.assertIn("ARM64 GSI", image_hint(data))

    def test_missing_data(self):
        self.assertIn("Insufficient", image_hint({}))


if __name__ == "__main__":
    unittest.main()
