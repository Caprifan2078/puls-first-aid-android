import unittest
import xml.etree.ElementTree as ET
from native_recovery_smoke import PACKAGE, app_nodes, bounds, button, require_button, guide_controls, DIAL, STOP


def fixture(package=PACKAGE, labels=(), rect="[0,0][100,50]", enabled="true"):
    root = ET.Element("hierarchy")
    for label in labels:
        ET.SubElement(root, "node", package=package, text=label, bounds=rect, clickable="true", enabled=enabled)
    return ET.tostring(root)


class RecoveryHarnessTest(unittest.TestCase):
    def test_valid_controls(self):
        nodes = app_nodes(fixture(labels=(DIAL[0], STOP[0])))
        self.assertTrue(guide_controls(nodes))
        self.assertIsNotNone(require_button(nodes, DIAL))

    def test_foreign_window_is_never_accepted(self):
        self.assertEqual(app_nodes(fixture("com.android.systemui", (DIAL[0], STOP[0]))), [])

    def test_zero_area_not_visible(self):
        self.assertEqual(app_nodes(fixture(labels=DIAL, rect="[0,0][0,0]")), [])

    def test_disabled_controls_not_accepted(self):
        nodes = app_nodes(fixture(labels=DIAL, enabled="false"))
        self.assertIsNone(button(nodes, DIAL))
        with self.assertRaises(AssertionError):
            require_button(nodes, DIAL)

    def test_malformed_xml_fails(self):
        with self.assertRaises(ET.ParseError):
            app_nodes(b"ERROR: null root")

    def test_wrong_document_fails(self):
        with self.assertRaises(ValueError):
            app_nodes(b"<node/>")

    def test_no_fake_bounds(self):
        self.assertIsNone(bounds(ET.Element("node", bounds="garbage")))


if __name__ == "__main__":
    unittest.main()
