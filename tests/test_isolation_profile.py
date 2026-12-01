"""Static regression check for the optional offline lab, not a VM attestation."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET


class IsolationProfileTests(unittest.TestCase):
    def test_no_host_sharing_or_automatic_commands(self) -> None:
        path = Path(__file__).resolve().parents[1] / "tools" / "windows" / "isolated-proposer.wsb"
        root = ET.fromstring(path.read_bytes())
        self.assertEqual(root.tag, "Configuration")
        self.assertEqual(root.attrib, {})
        expected = {
            "vGPU": "Disable",
            "Networking": "Disable",
            "AudioInput": "Disable",
            "VideoInput": "Disable",
            "ProtectedClient": "Enable",
            "PrinterRedirection": "Disable",
            "ClipboardRedirection": "Disable",
        }
        self.assertEqual(len(root), len(expected))
        self.assertEqual({element.tag: element.text for element in root}, expected)
        for element in root:
            self.assertEqual(element.attrib, {})
            self.assertEqual(len(element), 0)


if __name__ == "__main__":
    unittest.main()
