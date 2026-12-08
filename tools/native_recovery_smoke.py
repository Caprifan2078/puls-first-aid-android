"""Strict offline Android smoke: retry UI transport, never waive assertions."""
from pathlib import Path
import os
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = os.environ.get("PULS_QA_PACKAGE", "com.puls.firstaid.rebuild.ui83")
if PACKAGE not in ("com.puls.firstaid.rebuild.ui83", "com.puls.firstaid.rebuild.ui83.liteqa"):
    raise ValueError("Unsupported QA application ID")
ACTIVITY = PACKAGE + "/com.puls.firstaid.rebuild.MainActivity"
APK = os.environ.get("PULS_QA_APK", "app/build/outputs/apk/debug/app-debug.apk")
REMOTE_XML = "/sdcard/puls-qa-window.xml"


def adb(*args, check=True, timeout=45):
    p = subprocess.run(["adb", *args], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=timeout, check=False)
    if check and p.returncode:
        raise RuntimeError(f"adb {args}: {p.stderr.decode(errors='replace')}")
    return p


def no_default_network(output):
    """Require one explicit, unambiguous default-network field."""
    matches = re.findall(r"^\s*Active default network:\s*([^\r\n]+)$",
                         output, re.MULTILINE)
    return len(matches) == 1 and matches[0].strip().lower() == "none"


def checked_command(args, attempts, delay):
    for attempt in range(attempts):
        try:
            result = adb(*args, check=False, timeout=10)
            message = (result.stdout + result.stderr).decode(errors="replace").strip()
            transient = any(x in message.lower() for x in (
                "can't find service", "device offline", "device not found"))
            if result.returncode == 0 and not message:
                return
            if not transient:
                raise RuntimeError(f"Failed {args}: {message} (exit {result.returncode})")
        except subprocess.TimeoutExpired as exc:
            message = str(exc)
        if attempt + 1 == attempts:
            raise RuntimeError(f"Offline setup failed for {args} after {attempts} attempts: {message}")
        time.sleep(delay)


def verify_offline(attempts=12, delay=2, evidence_path="native-network-state.txt", repair_setup=False):
    """Check actual connectivity plus airplane and Wi-Fi state, not a legacy SIM key."""
    if attempts < 1:
        raise ValueError("At least one offline verification attempt is required")
    consecutive = 0
    last = ""
    for attempt in range(attempts):
        observations = {}
        for name, args in (
            ("airplane_mode_on", ("shell", "settings", "get", "global", "airplane_mode_on")),
            ("wifi_on", ("shell", "settings", "get", "global", "wifi_on")),
            ("connectivity", ("shell", "dumpsys", "connectivity")),
        ):
            try:
                result = adb(*args, check=False, timeout=10)
                value = result.stdout.decode(errors="replace").strip()
                observations[name] = value if result.returncode == 0 and not result.stderr.strip() else None
            except subprocess.TimeoutExpired:
                observations[name] = None
        connectivity = observations["connectivity"]
        valid = (observations["airplane_mode_on"] == "1"
                 and observations["wifi_on"] in ("0", "3")
                 and connectivity is not None
                 and no_default_network(connectivity))
        consecutive = consecutive + 1 if valid else 0
        last = (f"attempt={attempt + 1}, airplane={observations['airplane_mode_on']!r}, "
                f"wifi={observations['wifi_on']!r}, no_default_network="
                f"{connectivity is not None and no_default_network(connectivity)}")
        Path(evidence_path).write_text(last + "\n" + (connectivity or "<unavailable>"),
                                       encoding="utf-8")
        if consecutive >= 2:
            print("PASS: airplane mode, Wi-Fi off, no default network (two consecutive observations)", flush=True)
            return
        if attempt + 1 < attempts:
            # Android may asynchronously restore Wi-Fi after airplane-mode entry.
            # Only setup may repair this. The post-test verifier is read-only.
            if repair_setup and not valid:
                if observations["airplane_mode_on"] != "1":
                    checked_command(("shell", "cmd", "connectivity", "airplane-mode", "enable"), 2, delay)
                checked_command(("shell", "svc", "wifi", "disable"), 2, delay)
                checked_command(("shell", "svc", "data", "disable"), 2, delay)
            time.sleep(delay)
    raise RuntimeError("Offline state not confirmed: " + last)


def disable_network(attempts=12, delay=2):
    """Isolate the CI emulator; SIM-specific settings are diagnostic, not proof."""
    if attempts < 2:
        raise ValueError("At least two offline setup attempts are required")
    for args in (
        ("shell", "cmd", "connectivity", "airplane-mode", "enable"),
        ("shell", "svc", "wifi", "disable"),
        ("shell", "svc", "data", "disable"),
    ):
        checked_command(args, attempts, delay)
    verify_offline(attempts, delay, repair_setup=True)


def screenshot(name):
    data = adb("exec-out", "screencap", "-p").stdout
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("Invalid screenshot")
    Path(name + ".png").write_bytes(data)


def evidence(name):
    for suffix, args in [
        ("-crash.txt", ("logcat", "-d", "-b", "crash")),
        ("-qa.txt", ("logcat", "-d", "-s", "PULS_QA:I", "AndroidRuntime:E", "-v", "brief")),
        ("-window.txt", ("shell", "dumpsys", "window", "windows")),
    ]:
        try:
            Path(name + suffix).write_bytes(adb(*args, check=False).stdout)
        except Exception as exc:
            print(f"Evidence capture {suffix}: {exc}")
    try:
        screenshot(name)
    except Exception as exc:
        print(f"Screenshot capture: {exc}")


def bounds(node):
    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
    if not match:
        return None
    x1, y1, x2, y2 = map(int, match.groups())
    return (x1, y1, x2, y2) if x2 > x1 and y2 > y1 else None


def app_nodes(xml):
    root = ET.fromstring(xml)
    if root.tag != "hierarchy":
        raise ValueError("Invalid UI hierarchy")
    return [n for n in root.iter("node") if n.get("package") == PACKAGE and bounds(n)]


def button(nodes, labels):
    return next((n for n in nodes if n.get("text") in labels
                 and n.get("clickable") == "true" and n.get("enabled") == "true"), None)


def require_button(nodes, labels):
    node = button(nodes, labels)
    if node is None:
        raise AssertionError(f"Missing enabled app button: {labels}")
    return node


def launcher_anr_close(xml):
    """Recognize only the observed emulator launcher ANR, never an app ANR."""
    root = ET.fromstring(xml)
    if root.tag != "hierarchy":
        return None
    nodes = list(root.iter("node"))
    if any(n.get("package") != "android" for n in nodes):
        return None
    titles = [n for n in nodes if n.get("resource-id") == "android:id/alertTitle"]
    if len(titles) != 1 or titles[0].get("text") != "Pixel Launcher isn't responding":
        return None
    buttons = [n for n in nodes if n.get("resource-id") == "android:id/aerr_close"
               and n.get("text") == "Close app" and n.get("clickable") == "true"
               and n.get("enabled") == "true" and bounds(n)]
    return buttons[0] if len(buttons) == 1 else None


_launcher_anr_handled = False


def check_launcher_anr_guard():
    """Fail closed on app ANRs, unrelated dialogs, duplicate or disabled buttons."""
    fixture = """<hierarchy><node package="android" resource-id="android:id/alertTitle" text="Pixel Launcher isn't responding"/><node package="android" resource-id="android:id/aerr_close" text="Close app" clickable="true" enabled="true" bounds="[70,1170][1010,1296]"/></hierarchy>"""
    assert launcher_anr_close(fixture) is not None
    for other in (fixture.replace("Pixel Launcher", "PULS"),
                  fixture.replace("Pixel Launcher", "System UI"),
                  fixture.replace('enabled="true"', 'enabled="false"'),
                  fixture.replace('package="android"', 'package="com.puls.firstaid.rebuild.ui83"'),
                  fixture.replace("</hierarchy>", fixture[fixture.index('<node package="android" resource-id="android:id/aerr_close"'):fixture.index("</hierarchy>")] + "</hierarchy>")):
        assert launcher_anr_close(other) is None


def dump(name, predicate=lambda nodes: bool(nodes), timeout=30):
    """Retry null roots, missing files and unrelated foreground windows.
    Never accept stale XML: remove the remote file before each attempt.
    """
    global _launcher_anr_handled
    deadline = time.monotonic() + timeout
    last = "no attempt"
    attempt = 0
    while time.monotonic() < deadline:
        attempt += 1
        try:
            adb("shell", "rm", "-f", REMOTE_XML)
            result = adb("shell", "uiautomator", "dump", REMOTE_XML, check=False, timeout=15)
            last = (result.stdout + result.stderr).decode(errors="replace").strip()
            raw = adb("exec-out", "cat", REMOTE_XML, check=False, timeout=8)
            if raw.returncode == 0:
                nodes = app_nodes(raw.stdout)
                Path(name + ".xml").write_bytes(raw.stdout)
                if predicate(nodes):
                    screenshot(name)
                    return nodes
                obstruction = launcher_anr_close(raw.stdout)
                if obstruction is not None and not _launcher_anr_handled:
                    evidence("native-launcher-anr-obstruction")
                    Path("native-launcher-anr-obstruction.xml").write_bytes(raw.stdout)
                    _launcher_anr_handled = True
                    print("INFRA: closing unresponsive emulator Pixel Launcher once; app assertions still required", flush=True)
                    tap(obstruction)
                    continue
                last += " (expected app nodes not yet present)"
        except (RuntimeError, ValueError, ET.ParseError, subprocess.TimeoutExpired) as exc:
            last = str(exc)
        print(f"{name}: retry {attempt}: {last}", flush=True)
        time.sleep(1)
    evidence(name + "-failed")
    raise AssertionError(f"{name}: UI unavailable or expected controls absent: {last}")


def wait_log(marker, filename, seconds=45):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        data = adb("logcat", "-d", "-s", "PULS_QA:I", "AndroidRuntime:E", "-v", "brief").stdout
        Path(filename).write_bytes(data)
        if marker in data.decode(errors="replace"):
            return
        time.sleep(1)
    raise AssertionError(f"Missing log marker: {marker}")


def app_crash_detected(output):
    """AndroidRuntime emits a Process line for an uncaught Java exception."""
    return bool(re.search(r"\bProcess:\s*" + re.escape(PACKAGE)
                          + r"(?::[\w.-]+)?\s*,\s*PID:\s*\d+", output))


def assert_no_app_crash(name):
    result = adb("logcat", "-d", "-b", "crash", "-v", "brief")
    output = result.stdout.decode(errors="replace")
    Path(name + "-crash.txt").write_text(output, encoding="utf-8")
    if app_crash_detected(output):
        raise AssertionError("App process crash detected: " + name)


def launch_timings(output):
    """Parse ActivityManager metrics without confusing them with WebView readiness."""
    result = {}
    for field in ("TotalTime", "WaitTime"):
        matches = re.findall(r"^" + field + r":\s*(\d+)\s*$", output, re.MULTILINE)
        if len(matches) == 1:
            result[field + "_ms"] = int(matches[0])
    state = re.findall(r"^LaunchState:\s*(COLD|WARM|HOT)\s*$", output, re.MULTILINE)
    if len(state) == 1:
        result["launch_state"] = state[0]
    return result


def total_pss_kb(output):
    """Only accept the explicit total PSS field, not a subtotal or RSS."""
    matches = re.findall(r"\bTOTAL PSS:\s*(\d+)\b", output)
    return int(matches[0]) if len(matches) == 1 else None


STARTUP_PHASES = ('web_start', 'panel_ready', 'web_created', 'load_dispatched', 'page_finished', 'ui_ready')


def startup_phase_timings(output):
    """One complete generation from the current launch; monotonic elapsed ms."""
    matches = re.findall(r'^I/PULS_QA\s*\(\s*(\d+)\): STARTUP_PHASE:(\d+):([a-z_]+):(\d+)\s*$', output, re.MULTILINE)
    if len(matches) != len(STARTUP_PHASES):
        raise ValueError('Missing or duplicate startup phase markers')
    if len({(pid, generation) for pid, generation, _, _ in matches}) != 1:
        raise ValueError('Mixed startup processes or generations')
    if tuple(phase for _, _, phase, _ in matches) != STARTUP_PHASES:
        raise ValueError('Unexpected startup phase order')
    times = [int(value) for _, _, _, value in matches]
    if times[0] != 0 or any(a > b for a, b in zip(times, times[1:])):
        raise ValueError('Invalid monotonic startup timings')
    return {phase + '_ms': value for phase, value in zip(STARTUP_PHASES, times)}


def capture_ready_metrics(started, launch):
    # The accessibility predicate has already passed. Keep raw memory evidence.
    result = dict(launch, accessible_home_observed_ms=round((time.monotonic()-started)*1000))
    # wait_log saved the exact current-launch process markers before accessibility polling.
    result["app_startup_elapsed"] = startup_phase_timings(Path("native-restart.txt").read_text(encoding="utf-8", errors="replace"))
    try:
        mem = adb("shell", "dumpsys", "meminfo", PACKAGE, check=False, timeout=15)
        Path("native-home-meminfo.txt").write_bytes(mem.stdout)
        if mem.returncode == 0:
            pss = total_pss_kb(mem.stdout.decode(errors="replace"))
            if pss is not None:
                result["total_pss_kb"] = pss
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        result["memory_measurement_error"] = type(exc).__name__
    Path("native-performance.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print("PERFORMANCE: " + json.dumps(result), flush=True)


def start(extra=None):
    assert_no_app_crash("native-before-restart")
    adb("shell", "am", "force-stop", PACKAGE)
    adb("logcat", "-c")
    adb("logcat", "-b", "crash", "-c")
    args = ["shell", "am", "start", "-W", "-n", ACTIVITY]
    if extra:
        args += ["--ez", extra, "true"]
    started = time.monotonic()
    result = adb(*args, timeout=60).stdout.decode(errors="replace")
    print(result, flush=True)
    if "Status: ok" not in result:
        raise AssertionError("Activity did not report successful launch")
    return started, launch_timings(result)


def tap(node):
    x1, y1, x2, y2 = bounds(node)
    adb("shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2))


DIAL = ("112 · Открыть набор номера", "112 · Open dialer")
OPEN = ("Открыть офлайн-инструкции сейчас", "Open offline guides now")
STOP = ("Остановить озвучивание", "Stop speech")


def guide_controls(nodes):
    return bool(button(nodes, DIAL) is not None and button(nodes, STOP) is not None)


def scroll(nodes):
    candidates = [bounds(n) for n in nodes if n.get("scrollable") == "true"]
    if not candidates:
        raise AssertionError("No visible scrollable guide")
    x1, y1, x2, y2 = max(candidates, key=lambda b: (b[2]-b[0])*(b[3]-b[1]))
    x = (x1+x2)//2
    adb("shell", "input", "swipe", str(x), str(y1+(y2-y1)*4//5),
        str(x), str(y1+(y2-y1)//5), "450")


def visible_search(nodes):
    return next((n for n in nodes if n.get("class") == "android.widget.EditText"
                 and n.get("enabled") == "true"), None)


def seek_control(nodes, label, name, attempts=5):
    for i in range(attempts):
        match = button(nodes, (label,))
        if match is not None:
            return match
        if i + 1 < attempts:
            scroll(nodes)
            nodes = dump(f"{name}-{i}", lambda n: button(n, DIAL) is not None)
    raise AssertionError(f"Control not reachable: {label}")


def verify_interactive_search(nodes):
    # Exercise real EditText input and visible result navigation, not just JVM data.
    search = visible_search(nodes)
    if search is None:
        scroll(nodes)
        nodes = dump("native-search-field")
        search = visible_search(nodes)
    assert search is not None, "Missing accessible native search input"
    tap(search)
    adb("shell", "input", "text", "baby%snot%sbreathing")
    adb("shell", "input", "keyevent", "66")
    nodes = dump("native-query", lambda n: button(n, DIAL) is not None)
    target = seek_control(nodes, "SOS · Ребёнок или младенец не дышит нормально", "native-search-result")
    tap(target)
    wait_log("NATIVE_GUIDE_READY:child-cpr:4", "native-child-guide.txt")
    dump("native-child-guide", guide_controls)
    adb("shell", "input", "keyevent", "4")
    nodes = dump("native-search-return", lambda n: button(n, DIAL) is not None)
    clear = seek_control(nodes, "Очистить поиск", "native-clear-query")
    tap(clear)
    nodes = dump("native-search-cleared", lambda n: visible_search(n) is not None)
    search = visible_search(nodes)
    tap(search)
    adb("shell", "input", "text", "zznotfound123")
    adb("shell", "input", "keyevent", "66")
    nodes = dump("native-no-matches", lambda n: any(
        x.get("text") == "Нет совпадений" for x in n))
    assert not any(x.get("text", "").startswith("SOS · ") for x in nodes)
    print("PASS: real offline query, child guide navigation, back, clear, no false matches")


def check_browse_layout(nodes, english=False):
    search = visible_search(nodes)
    retry = button(nodes, ("Retry main screen",) if english else ("Повторить запуск",))
    language = button(nodes, ("Русский",) if english else ("English",))
    if search is None or retry is None or language is None:
        return False
    return (search.get("content-desc") == ("Search guides" if english else "Поиск инструкций")
            and bounds(search)[3] <= bounds(retry)[1]
            and bounds(search)[3] <= bounds(language)[1])


def home_web_visible(nodes):
    """Reject a bare WebView or startup overlay even when the activity is alive."""
    heading = any(n.get("text") in ("Первая помощь", "First aid") for n in nodes)
    language = button(nodes, ("Переключить на английский", "Switch to Russian")) is not None
    search = visible_search(nodes) is not None
    return heading and language and search


def english_sos_visible(nodes):
    """Match the recovered SOS route and require enabled, clickable controls."""
    heading = any(n.get("text") == "Emergency first aid" for n in nodes)
    question = any(n.get("text") == "What happened?" for n in nodes)
    language = button(nodes, ("Switch to Russian",)) is not None
    call = any(n.get("content-desc") == "Call emergency"
               and n.get("clickable") == "true" and n.get("enabled") == "true"
               for n in nodes)
    return heading and question and language and call


def russian_sos_visible(nodes):
    """Require the Russian route and its interactive controls after a real tap."""
    heading = any(n.get("text") == "Экстренная помощь" for n in nodes)
    question = any(n.get("text") == "Что случилось?" for n in nodes)
    language = button(nodes, ("Переключить на английский",)) is not None
    call = any(n.get("content-desc") == "Вызвать помощь"
               and n.get("clickable") == "true" and n.get("enabled") == "true"
               for n in nodes)
    return heading and question and language and call


def web_control(nodes, label, prefix=False):
    # WebView anchors expose content-desc rather than text on Android.
    for node in nodes:
        if node.get("enabled") != "true" or node.get("clickable") != "true" or not bounds(node):
            continue
        for name in (node.get("text", ""), node.get("content-desc", "")):
            if name == label or (prefix and name.startswith(label + " ")):
                return node
    return None


def medicine_browse_visible(nodes):
    return (any(n.get("text") == "534 / 534" for n in nodes)
            and visible_search(nodes) is not None
            and web_control(nodes, "Боль и температура", prefix=True) is not None)


def verify_medicine_browse(nodes):
    """Exercise the packaged WebView medicine catalogue, not the Python fixtures."""
    kits = web_control(nodes, "Аптечки")
    if kits is None:
        raise AssertionError("Missing accessible kits navigation")
    tap(kits)
    nodes = dump("native-medicine-kits", lambda n: web_control(n, "Лекарства") is not None)
    tap(web_control(nodes, "Лекарства"))
    nodes = dump("native-medicine-browse", medicine_browse_visible, timeout=45)
    # A real disclosure of the first pain/fever group must reveal the medicine row.
    tap(web_control(nodes, "Боль и температура", prefix=True))
    def paracetamol_visible(n):
        return (any(x.get("text") == "Парацетамол" for x in n)
                and web_control(n, "О препарате") is not None)
    nodes = dump("native-medicine-group", paracetamol_visible, timeout=35)
    tap(web_control(nodes, "О препарате"))
    # The first row contains a local reference and emergency warning.
    # No external reference is opened during this offline test.
    nodes = dump("native-medicine-detail",
                 lambda n: any("Обезболивающее и жаропонижающее" in x.get("text", "") for x in n),
                 timeout=35)
    assert web_control(nodes, "О препарате") is not None
    print("PASS: offline Android medicine catalogue, group and lazy reference disclosure", flush=True)


def verify_language_recovery():
    """Change language in native UI and retry the WebView, with no network."""
    start("puls_qa_hold_startup")
    wait_log("STARTUP_EMERGENCY_READY", "native-language-start.txt")
    nodes = dump("native-language-start", lambda n: button(n, OPEN) is not None, timeout=35)
    tap(require_button(nodes, OPEN))
    wait_log("NATIVE_PHRASES_READY:", "native-language-index.txt")
    nodes = dump("native-language-ru", lambda n: button(n, DIAL) is not None and check_browse_layout(n))
    toggle = seek_control(nodes, "English", "native-language-toggle")
    tap(toggle)
    nodes = dump("native-language-en", lambda n: button(n, ("112 · Open dialer",)) is not None and check_browse_layout(n, True))
    retry = seek_control(nodes, "Retry main screen", "native-language-retry")
    tap(retry)
    wait_log("NATIVE_LANGUAGE_SYNC:en", "native-language-sync.txt")
    wait_log("UI_READY:true", "native-language-web.txt")
    nodes = dump("native-language-web", english_sos_visible, timeout=45)
    # Exercise the recovered accessible control, not just the rendered pixels.
    tap(require_button(nodes, ("Switch to Russian",)))
    dump("native-language-web-ru", russian_sos_visible, timeout=30)
    print("PASS: native English choice survives WebView recovery and accessible language toggle works", flush=True)


def verify_corrupt_mirror_recovery():
    """Corrupt only synthetic native settings after proving the intact local precondition."""
    # The preceding test ends on a deliberately held startup, not a ready WebView.
    # Start normally with the valid native mirror, observe the exact local copy,
    # and only then stop the process and inject the synthetic damage.
    start()
    wait_log("UI_READY:true", "native-corrupt-precondition-ready.txt")
    dump("native-corrupt-precondition-home", home_web_visible, timeout=45)
    subprocess.run(["node", "tools/android_backup_smoke.mjs", "snapshot"], check=True, timeout=90)
    local = json.loads(Path("native-local-snapshot-fixture.json").read_text(encoding="utf-8"))
    adb("shell", "am", "force-stop", PACKAGE)
    name = "shared_prefs/puls_emergency.xml"
    raw = adb("shell", "run-as", PACKAGE, "cat", name).stdout
    root = ET.fromstring(raw)
    snapshot = root.find("./string[@name='settings_snapshot']")
    revision = root.find("./long[@name='settings_revision']")
    assert snapshot is not None and revision is not None
    original = json.loads(snapshot.text)
    old_rev = int(revision.get("value"))
    assert original["rev"] == old_rev and original["values"]["num"] == "112"
    assert original["values"]["lang"] == "ru"
    assert local == original, "Corruption fixture precondition: native and local snapshots differ"
    assert root.find("./string[@name='lang']").text == original["values"]["lang"]
    assert root.find("./string[@name='num']").text == original["values"]["num"]
    snapshot.text = "{bad"
    corrupt = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    # The package is allowlisted; the fixed path is private to the debug app.
    command = f"run-as {PACKAGE} sh -c 'cat > {name}.qa-temp && mv {name}.qa-temp {name}'"
    subprocess.run(["adb", "shell", command], input=corrupt, check=True, timeout=15)
    changed = ET.fromstring(adb("shell", "run-as", PACKAGE, "cat", name).stdout)
    assert changed.find("./string[@name='settings_snapshot']").text == "{bad"
    assert changed.find("./long[@name='settings_revision']").get("value") == str(old_rev)
    start()
    wait_log("UI_READY:true", "native-corrupt-mirror-ready.txt")
    dump("native-corrupt-mirror-home", home_web_visible, timeout=45)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            fixed = ET.fromstring(adb("shell", "run-as", PACKAGE, "cat", name).stdout)
            fixed_snapshot = json.loads(fixed.find("./string[@name='settings_snapshot']").text)
            fixed_rev = int(fixed.find("./long[@name='settings_revision']").get("value"))
            if fixed_snapshot["rev"] == fixed_rev and fixed_rev > old_rev:
                assert fixed_snapshot["values"] == original["values"]
                print("PASS Android: damaged native settings repaired from exact intact local copy", flush=True)
                return
        except (ValueError, ET.ParseError, AttributeError, RuntimeError):
            pass
        time.sleep(.5)
    raise AssertionError("Native mirror was not durably repaired")


def main():
    check_launcher_anr_guard()
    disable_network()
    adb("install", "-r", APK, timeout=120)
    count = int(Path("native-guide-count.txt").read_text())
    start("puls_qa_hold_startup")
    wait_log("STARTUP_EMERGENCY_READY", "native-startup.txt")
    evidence("native-startup-initial")
    nodes = dump("native-startup", lambda n: button(n, DIAL) is not None and button(n, OPEN) is not None, timeout=35)
    require_button(nodes, DIAL)
    tap(require_button(nodes, OPEN))
    wait_log(f"NATIVE_DATABASE_READY:{count}", "native-manual-recovery.txt")
    phrase_count=int(Path("native-phrase-count.txt").read_text())
    wait_log(f"NATIVE_PHRASES_READY:{phrase_count}", "native-phrases.txt")
    nodes = dump("native-manual-recovery", lambda n: button(n, DIAL) is not None)
    verify_interactive_search(nodes)
    start("puls_qa_native_fallback")
    wait_log(f"NATIVE_DATABASE_READY:{count}", "native-database.txt")
    wait_log("NATIVE_GUIDE_READY:cpr:5", "native-log.txt")
    nodes = dump("native-screen", guide_controls)
    assert any("Резервный режим" in n.get("text", "") for n in nodes)
    scroll(nodes)
    nodes = dump("native-scrolled", guide_controls)
    for i in range(5):
        if any(re.fullmatch(r"Озвучить шаг \d+", n.get("text", "")) and n.get("clickable") == "true" for n in nodes):
            break
        scroll(nodes)
        nodes = dump(f"native-speech-{i}", guide_controls)
    else:
        raise AssertionError("No accessible step narration control")
    adb("shell", "pidof", PACKAGE)
    evidence("native-fallback-final")
    started, launch = start()
    wait_log("UI_READY:true", "native-restart.txt")
    nodes = dump("native-restart", home_web_visible, timeout=45)
    capture_ready_metrics(started, launch)
    verify_medicine_browse(nodes)
    verify_language_recovery()
    # The debug WebView test restores synthetic settings through the packaged UI.
    subprocess.run(["node", "tools/android_backup_smoke.mjs", "import"], check=True, timeout=90)
    start("puls_qa_hold_startup")
    wait_log("STARTUP_EMERGENCY_READY", "native-backup-start.txt")
    nodes = dump("native-backup-start", lambda n: button(n, ("999 · Open dialer",)) is not None and button(n, OPEN) is not None, timeout=35)
    tap(require_button(nodes, OPEN))
    wait_log("NATIVE_PHRASES_READY:", "native-backup-fallback.txt")
    dump("native-backup-fallback", lambda n: button(n, ("999 · Open dialer",)) is not None)
    start()
    wait_log("UI_READY:true", "native-backup-restart.txt")
    dump("native-backup-restart", home_web_visible, timeout=45)
    subprocess.run(["node", "tools/android_backup_smoke.mjs", "restore"], check=True, timeout=90)
    start("puls_qa_hold_startup")
    wait_log("STARTUP_EMERGENCY_READY", "native-backup-restored.txt")
    dump("native-backup-restored", lambda n: button(n, ("112 · Открыть набор номера",)) is not None and button(n, OPEN) is not None)
    print("PASS: atomic backup survives force-stop, startup and native fallback; original fixture restored")
    assert_no_app_crash("native-before-corrupt-mirror")
    verify_corrupt_mirror_recovery()
    assert_no_app_crash("native-final")
    verify_offline(evidence_path="native-network-final.txt")
    print("PASS: offline launch, manual recovery, exact guide count, fixed dialer, narration controls, main UI restart")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        evidence("native-failure")
        raise
