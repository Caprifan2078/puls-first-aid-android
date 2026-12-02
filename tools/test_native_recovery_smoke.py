import unittest
import subprocess
from unittest.mock import patch
import xml.etree.ElementTree as ET
from native_recovery_smoke import PACKAGE, app_nodes, bounds, button, require_button, guide_controls, DIAL, STOP, disable_network, verify_offline, no_default_network, app_crash_detected, english_sos_ready, OfflineStateError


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

    def test_app_crash_parser(self):
        for process in (PACKAGE, PACKAGE + ":renderer"):
            self.assertTrue(app_crash_detected("E/AndroidRuntime( 123): Process: " + process + ", PID: 123"))
        for output in ("", "Process: com.android.settings, PID: 123",
                       "Process: " + PACKAGE + ".other, PID: 123",
                       "Previous process name " + PACKAGE):
            self.assertFalse(app_crash_detected(output), output)

    def test_english_sos_recovery_requires_actual_route(self):
        # Observed in native-language-web.xml, run 46979296133.
        root = ET.fromstring(fixture(labels=("Emergency first aid", "What happened?", "Switch to Russian")))
        call = ET.SubElement(root, "node", package=PACKAGE, text="", **{
            "content-desc": "Call emergency", "bounds": "[0,50][100,100]",
            "clickable": "true", "enabled": "true"})
        self.assertTrue(english_sos_ready(app_nodes(ET.tostring(root))))
        self.assertFalse(any(n.get("text") == "Emergency help" or n.get("content-desc") == "Emergency help"
                             for n in app_nodes(ET.tostring(root))))
        call.set("enabled", "false")
        self.assertFalse(english_sos_ready(app_nodes(ET.tostring(root))))
        call.set("enabled", "true")
        call.set("bounds", "[0,0][0,0]")
        self.assertFalse(english_sos_ready(app_nodes(ET.tostring(root))))
        call.set("bounds", "[0,50][100,100]")
        call.set("package", "com.android.systemui")
        self.assertFalse(english_sos_ready(app_nodes(ET.tostring(root))))
        call.set("package", PACKAGE)
        root.find("node").set("text", "Emergency help")
        self.assertFalse(english_sos_ready(app_nodes(ET.tostring(root))))
        root.find("node").set("text", "Emergency first aid")
        root.findall("node")[2].set("text", "Switch to English")
        self.assertFalse(english_sos_ready(app_nodes(ET.tostring(root))))

    def test_no_fake_bounds(self):
        self.assertIsNone(bounds(ET.Element("node", bounds="garbage")))


class OfflineSetupTest(unittest.TestCase):
    @staticmethod
    def response(code=0, stdout=b"", stderr=b""):
        return subprocess.CompletedProcess([], code, stdout, stderr)

    def good(self):
        return [self.response(stdout=b"1\n"), self.response(stdout=b"0\n"),
                self.response(stdout=b"Active default network: none\n")]

    @patch("native_recovery_smoke.verify_offline")
    @patch("native_recovery_smoke.checked_command")
    def test_radio_convergence_failure_reapplies_commands_once(self, command, verify):
        verify.side_effect = [OfflineStateError("wifi=2, active default network"), None]
        disable_network(attempts=3, delay=0)
        self.assertEqual(command.call_count, 6)
        self.assertEqual(command.call_args_list[:3], command.call_args_list[3:])
        self.assertEqual(verify.call_count, 2)
        self.assertEqual(verify.call_args_list[0].kwargs["evidence_path"], "native-network-state.txt")
        self.assertEqual(verify.call_args_list[1].kwargs["evidence_path"], "native-network-retry.txt")

    @patch("native_recovery_smoke.verify_offline")
    @patch("native_recovery_smoke.checked_command")
    def test_persistent_network_failure_stays_failed(self, command, verify):
        verify.side_effect = OfflineStateError("still online")
        with self.assertRaises(OfflineStateError):
            disable_network(attempts=3, delay=0)
        self.assertEqual(command.call_count, 6)
        self.assertEqual(verify.call_count, 2)

    def test_default_network_parser(self):
        self.assertTrue(no_default_network("Header\nActive default network: none\n"))
        for value in ("", "Active default network: 100", "Active default network: null",
                      "Active default network: none\nActive default network: 101",
                      "No Active default network: none"):
            self.assertFalse(no_default_network(value), value)

    @patch("native_recovery_smoke.Path.write_text")
    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_late_phone_service_and_two_samples(self, adb, sleep, write):
        adb.side_effect = [self.response(), self.response(),
                           self.response(1, stderr=b"cmd: Can't find service: phone"),
                           self.response(), *self.good(), *self.good()]
        disable_network(attempts=4, delay=0)
        self.assertEqual(adb.call_count, 10)
        self.assertEqual(write.call_count, 2)

    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_permission_error_is_not_ignored(self, adb, sleep):
        adb.return_value = self.response(1, stderr=b"SecurityException")
        with self.assertRaisesRegex(RuntimeError, "Failed"):
            disable_network(attempts=4, delay=0)
        self.assertEqual(adb.call_count, 1)
        sleep.assert_not_called()

    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_missing_service_exhausts_retry_budget(self, adb, sleep):
        adb.return_value = self.response(1, stderr=b"cmd: Can't find service: connectivity")
        with self.assertRaisesRegex(RuntimeError, "after 3 attempts"):
            disable_network(attempts=3, delay=0)
        self.assertEqual(adb.call_count, 3)

    @patch("native_recovery_smoke.Path.write_text")
    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_active_network_never_passes(self, adb, sleep, write):
        bad = self.good()
        bad[2] = self.response(stdout=b"Active default network: 100\n")
        adb.side_effect = bad * 3
        with self.assertRaisesRegex(RuntimeError, "Offline state not confirmed"):
            verify_offline(attempts=3, delay=0)

    @patch("native_recovery_smoke.Path.write_text")
    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_wifi_on_never_passes(self, adb, sleep, write):
        bad = self.good()
        bad[1] = self.response(stdout=b"1\n")
        adb.side_effect = bad * 3
        with self.assertRaisesRegex(RuntimeError, "Offline state not confirmed"):
            verify_offline(attempts=3, delay=0)

    @patch("native_recovery_smoke.Path.write_text")
    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_transient_disconnection_not_enough(self, adb, sleep, write):
        bad = self.good()
        bad[2] = self.response(stdout=b"Active default network: 42\n")
        adb.side_effect = self.good() + bad + self.good()
        with self.assertRaisesRegex(RuntimeError, "Offline state not confirmed"):
            verify_offline(attempts=3, delay=0)

    @patch("native_recovery_smoke.Path.write_text")
    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_timeout_and_unreadable_state_fail_closed(self, adb, sleep, write):
        bad = self.good()
        bad[2] = subprocess.TimeoutExpired("adb", 10)
        adb.side_effect = bad * 2
        with self.assertRaisesRegex(RuntimeError, "Offline state not confirmed"):
            verify_offline(attempts=2, delay=0)


if __name__ == "__main__":
    unittest.main()
