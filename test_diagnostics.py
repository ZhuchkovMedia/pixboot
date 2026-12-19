import unittest
from diagnostics import parse_devices, assess

class DiagnosticsTests(unittest.TestCase):
    def test_devices(self):
        self.assertEqual(parse_devices("List of devices attached\nabc\tdevice\ndef\tunauthorized"), [("abc", "device"), ("def", "unauthorized")])
    def test_unknown(self):
        self.assertEqual(assess({})["Bootloader"], "Unknown")
    def test_dsu(self):
        self.assertEqual(assess({"DSU service": "Service dynamic_system: not found"})["DSU"], "Not detected or unavailable")
    def test_locked(self):
        self.assertEqual(assess({"Bootloader locked": "1"})["Bootloader"], "Locked")

if __name__ == "__main__":
    unittest.main()
