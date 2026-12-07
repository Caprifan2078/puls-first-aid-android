import unittest
import subprocess
from unittest.mock import patch
import xml.etree.ElementTree as ET
from native_recovery_smoke import PACKAGE, app_nodes, bounds, button, require_button, guide_controls, DIAL, STOP, disable_network, verify_offline, no_default_network, app_crash_detected, english_sos_visible, russian_sos_visible, home_web_visible, launch_timings, total_pss_kb, web_control, medicine_browse_visible, startup_phase_timings, STARTUP_PHASES


def fixture(package=PACKAGE, labels=(), rect="[0,0][100,50]", enabled="true"):
    root = ET.Element("hierarchy")
    for label in labels:
        ET.SubElement(root, "node", package=package, text=label, bounds=rect, clickable="true", enabled=enabled)
    return ET.tostring(root)


class RecoveryHarnessTest(unittest.TestCase):
    def test_startup_phase_timings(self):
        trace = '\n'.join(f'I/PULS_QA( 123): STARTUP_PHASE:1:{phase}:{value}'
                          for phase, value in zip(STARTUP_PHASES, (0, 620, 650, 700, 1600, 1680)))
        self.assertEqual(startup_phase_timings(trace + '\nI/PULS_QA( 123): UI_READY:true'),
                         dict(zip((p + '_ms' for p in STARTUP_PHASES), (0, 620, 650, 700, 1600, 1680))))
        for bad in (trace.rsplit('\n', 1)[0], trace + '\n' + trace.splitlines()[-1],
                    trace.replace(':1:ui_ready:', ':2:ui_ready:'),
                    trace.replace('123): STARTUP_PHASE:1:ui_ready:', '456): STARTUP_PHASE:1:ui_ready:'),
                    trace.replace(':ui_ready:1680', ':ui_ready:10'),
                    trace.replace(':web_start:0', ':web_start:1'),
                    trace.replace(':page_finished:', ':unexpected:'),
                    '\n'.join(reversed(trace.splitlines()))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                startup_phase_timings(bad)
        self.assertEqual(startup_phase_timings(trace.replace(':panel_ready:620', ':panel_ready:0'))['panel_ready_ms'], 0)

    def test_medicine_accessibility_controls(self):
        root = ET.fromstring(fixture(labels=("534 / 534",)))
        search = ET.SubElement(root, "node", package=PACKAGE, **{
            "class":"android.widget.EditText","enabled":"true","bounds":"[0,50][100,100]"})
        group = ET.SubElement(root, "node", package=PACKAGE, text="", **{
            "content-desc":"Боль и температура · 12","enabled":"true","clickable":"true","bounds":"[0,100][100,150]"})
        check = lambda: medicine_browse_visible(app_nodes(ET.tostring(root)))
        self.assertTrue(check())
        for node, attr, bad in ((search,"enabled","false"),(group,"clickable","false"),
                                (group,"bounds","[0,0][0,0]"),(group,"package","other"),
                                (root[0],"text","533 / 534")):
            original = node.get(attr)
            node.set(attr,bad)
            self.assertFalse(check())
            node.set(attr,original)
        group.set("content-desc","Боль и температура extra")
        nodes = app_nodes(ET.tostring(root))
        self.assertIsNone(web_control(nodes,"Боль и температура"))
        self.assertIsNotNone(web_control(nodes,"Боль и температура",prefix=True))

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

    def test_english_sos_requires_independent_visible_markers(self):
        # Actual accessibility roles captured in run 46979296133.
        root = ET.fromstring(fixture(labels=("Emergency first aid", "What happened?", "Switch to Russian")))
        call = ET.SubElement(root, "node", package=PACKAGE, text="", **{
            "content-desc": "Call emergency", "bounds": "[0,50][100,100]",
            "clickable": "true", "enabled": "true"})
        check = lambda: english_sos_visible(app_nodes(ET.tostring(root)))
        self.assertTrue(check())
        for node in list(root):
            old = node.get("bounds")
            node.set("bounds", "[0,0][0,0]")
            self.assertFalse(check())
            node.set("bounds", old)
        for node in (call, root.findall("node")[2]):
            for attr in ("enabled", "clickable"):
                node.set(attr, "false")
                self.assertFalse(check())
                node.set(attr, "true")
        call.set("package", "com.android.systemui")
        self.assertFalse(check())
        call.set("package", PACKAGE)
        root.find("node").set("text", "Emergency help")
        self.assertFalse(check())
        root.find("node").set("text", "Emergency first aid")
        root.findall("node")[2].set("text", "Switch to English")
        self.assertFalse(check())

    def test_bare_webview_restart_is_not_success(self):
        root = ET.fromstring(fixture(labels=("ПУЛЬС — первая помощь",)))
        root[0].set("class", "android.webkit.WebView")
        nodes = app_nodes(ET.tostring(root))
        self.assertTrue(bool(nodes))  # the old default predicate passed
        self.assertFalse(home_web_visible(nodes))
        for heading, toggle in (("Первая помощь", "Переключить на английский"), ("First aid", "Switch to Russian")):
            root = ET.fromstring(fixture(labels=(heading, toggle)))
            search = ET.SubElement(root, "node", package=PACKAGE,
                                   **{"class":"android.widget.EditText","enabled":"true","bounds":"[0,50][100,100]"})
            check = lambda: home_web_visible(app_nodes(ET.tostring(root)))
            self.assertTrue(check())
            search.set("enabled", "false")
            self.assertFalse(check())
            search.set("enabled", "true")
            root[1].set("clickable", "false")
            self.assertFalse(check())

    def test_russian_sos_requires_exact_current_ui_and_controls(self):
        root = ET.fromstring(fixture(labels=("Экстренная помощь", "Что случилось?", "Переключить на английский")))
        call = ET.SubElement(root, "node", package=PACKAGE, text="", **{
            "content-desc":"Вызвать помощь","bounds":"[0,50][100,100]","clickable":"true","enabled":"true"})
        check = lambda: russian_sos_visible(app_nodes(ET.tostring(root)))
        self.assertTrue(check())
        root[1].set("text","Что произошло?")
        self.assertFalse(check())
        root[1].set("text","Что случилось?")
        call.set("enabled","false")
        self.assertFalse(check())
        call.set("enabled","true")
        root[2].set("clickable","false")
        self.assertFalse(check())

    def test_performance_parser_distinguishes_activity_from_ready(self):
        report = "Status: ok\nLaunchState: COLD\nTotalTime: 1606\nWaitTime: 1694\nComplete\n"
        self.assertEqual(launch_timings(report), {"launch_state":"COLD","TotalTime_ms":1606,"WaitTime_ms":1694})
        self.assertEqual(launch_timings("TotalTime: 1\nTotalTime: 2\nWaitTime: -1\n"), {})
        self.assertEqual(launch_timings("LaunchState: HOT\nTotalTime: 0\n"), {"launch_state":"HOT","TotalTime_ms":0})
        self.assertEqual(total_pss_kb(" TOTAL PSS: 123456  TOTAL RSS: 234567"),123456)
        self.assertIsNone(total_pss_kb("TOTAL RSS: 234567"))
        self.assertIsNone(total_pss_kb("TOTAL PSS: 1\nTOTAL PSS: 2"))

    def test_no_fake_bounds(self):
        self.assertIsNone(bounds(ET.Element("node", bounds="garbage")))


class OfflineSetupTest(unittest.TestCase):
    @staticmethod
    def response(code=0, stdout=b"", stderr=b""):
        return subprocess.CompletedProcess([], code, stdout, stderr)

    def good(self):
        return [self.response(stdout=b"1\n"), self.response(stdout=b"0\n"),
                self.response(stdout=b"Active default network: none\n")]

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
    def test_airplane_wifi_disabled_state_three(self, adb, sleep, write):
        good = self.good()
        good[1] = self.response(stdout=b"3\n")
        adb.side_effect = good * 2
        verify_offline(attempts=2, delay=0)
        self.assertEqual(adb.call_count, 6)

    @patch("native_recovery_smoke.Path.write_text")
    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_setup_repairs_airplane_wifi_override(self, adb, sleep, write):
        bad = self.good()
        bad[1] = self.response(stdout=b"2\n")
        bad[2] = self.response(stdout=b"Active default network: 42\n")
        adb.side_effect = [self.response()] * 3 + bad + [self.response()] * 2 + self.good() * 2
        disable_network(attempts=3, delay=0)
        self.assertEqual(adb.call_count, 14)

    @patch("native_recovery_smoke.Path.write_text")
    @patch("native_recovery_smoke.time.sleep")
    @patch("native_recovery_smoke.adb")
    def test_final_verification_never_repairs_wifi_override(self, adb, sleep, write):
        bad = self.good()
        bad[1] = self.response(stdout=b"2\n")
        adb.side_effect = bad * 3
        with self.assertRaisesRegex(RuntimeError, "Offline state not confirmed"):
            verify_offline(attempts=3, delay=0)
        self.assertEqual(adb.call_count, 9)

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
