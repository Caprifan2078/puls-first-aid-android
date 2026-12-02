import unittest
import subprocess
from unittest.mock import patch
import xml.etree.ElementTree as ET
from native_recovery_smoke import PACKAGE, app_nodes, bounds, button, require_button, guide_controls, DIAL, STOP, disable_network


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


class OfflineSetupTest(unittest.TestCase):
    @staticmethod
    def response(code=0, stdout=b"", stderr=b""):
        return subprocess.CompletedProcess([], code, stdout, stderr)

    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_phone_service_starts_late_and_state_converges(self, adb, sleep):
        adb.side_effect = [
            self.response(),
            self.response(1, stderr=b"cmd: Can't find service: phone"),
            self.response(0, stdout=b"cmd: Can't find service: phone"),
            self.response(),
            self.response(stdout=b"1\n"),
            self.response(stdout=b"0\n"),
            self.response(stdout=b"0\n"),
        ]
        disable_network(attempts=4, delay=0)
        self.assertEqual(adb.call_count, 7)
        self.assertEqual(sleep.call_count, 3)

    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_permission_error_is_not_ignored(self, adb, sleep):
        adb.return_value = self.response(1, stderr=b"SecurityException")
        with self.assertRaisesRegex(RuntimeError, "Failed to disable wifi"):
            disable_network(attempts=4, delay=0)
        self.assertEqual(adb.call_count, 1)
        sleep.assert_not_called()

    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_missing_service_exhausts_retry_budget(self, adb, sleep):
        adb.return_value = self.response(1, stderr=b"cmd: Can't find service: wifi")
        with self.assertRaisesRegex(RuntimeError, "after 3 attempts"):
            disable_network(attempts=3, delay=0)
        self.assertEqual(adb.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_enabled_radio_fails_even_after_successful_commands(self, adb, sleep):
        adb.side_effect = [self.response(), self.response()] + [
            self.response(stdout=b"1\n")] * 3
        with self.assertRaisesRegex(RuntimeError, "Offline state not confirmed: wifi_on"):
            disable_network(attempts=3, delay=0)
        self.assertEqual(adb.call_count, 5)

    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_timeout_retried_but_offline_state_verified(self, adb, sleep):
        adb.side_effect = [subprocess.TimeoutExpired("adb", 10), self.response(),
                           self.response(), self.response(stdout=b"0\n"),
                           self.response(stdout=b"0\n")]
        disable_network(attempts=2, delay=0)
        self.assertEqual(adb.call_count, 5)


if __name__ == "__main__":
    unittest.main()
