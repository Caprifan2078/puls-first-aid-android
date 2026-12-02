"""Strict offline Android smoke: retry UI transport, never waive assertions."""
from pathlib import Path
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = "com.puls.firstaid.rebuild.ui83"
ACTIVITY = PACKAGE + "/com.puls.firstaid.rebuild.MainActivity"
APK = os.environ.get("PULS_QA_APK", "app/build/outputs/apk/debug/app-debug.apk")
REMOTE_XML = "/sdcard/puls-qa-window.xml"


def adb(*args, check=True, timeout=45):
    p = subprocess.run(["adb", *args], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=timeout, check=False)
    if check and p.returncode:
        raise RuntimeError(f"adb {args}: {p.stderr.decode(errors='replace')}")
    return p


def disable_network(attempts=12, delay=2):
    """Wait for emulator services after boot; never continue after a failed disable."""
    if attempts < 1:
        raise ValueError("At least one offline setup attempt is required")
    for service in ("wifi", "data"):
        for attempt in range(attempts):
            try:
                result = adb("shell", "svc", service, "disable", check=False, timeout=10)
                message = (result.stdout + result.stderr).decode(errors="replace").strip()
                lower = message.lower()
                transient = any(x in lower for x in (
                    "can't find service", "device offline", "device not found"))
                if result.returncode == 0 and not transient and not message:
                    break
                if not transient:
                    raise RuntimeError(f"Failed to disable {service}: {message} (exit {result.returncode})")
            except subprocess.TimeoutExpired as exc:
                message = str(exc)
            if attempt + 1 == attempts:
                raise RuntimeError(f"Offline setup failed for {service} after {attempts} attempts: {message}")
            print(f"Waiting for {service} service ({attempt + 1}/{attempts}): {message}", flush=True)
            time.sleep(delay)
    # Confirm the persisted radio settings. Do not waive the check if unreadable.
    for setting in ("wifi_on", "mobile_data"):
        for attempt in range(attempts):
            try:
                result = adb("shell", "settings", "get", "global", setting, check=False, timeout=10)
                if result.returncode == 0 and result.stdout.strip() == b"0":
                    break
            except subprocess.TimeoutExpired:
                pass
            if attempt + 1 == attempts:
                raise RuntimeError(f"Offline state not confirmed: {setting}")
            time.sleep(delay)
    print("PASS: Wi-Fi and mobile data disabled and settings verified", flush=True)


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


def dump(name, predicate=lambda nodes: bool(nodes), timeout=30):
    """Retry null roots, missing files and unrelated foreground windows.
    Never accept stale XML: remove the remote file before each attempt.
    """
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


def start(extra=None):
    adb("shell", "am", "force-stop", PACKAGE)
    adb("logcat", "-c")
    args = ["shell", "am", "start", "-W", "-n", ACTIVITY]
    if extra:
        args += ["--ez", extra, "true"]
    result = adb(*args, timeout=60).stdout.decode(errors="replace")
    print(result, flush=True)
    if "Status: ok" not in result:
        raise AssertionError("Activity did not report successful launch")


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


def main():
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
    start()
    wait_log("UI_READY:true", "native-restart.txt")
    dump("native-restart")
    print("PASS: offline launch, manual recovery, exact guide count, fixed dialer, narration controls, main UI restart")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        evidence("native-failure")
        raise
