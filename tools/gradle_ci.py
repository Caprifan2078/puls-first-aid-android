#!/usr/bin/env python3
"""Retry only explicit dependency-server rate limits, never compiler failures."""
import argparse
import re
import subprocess
import tempfile
import time

RATE_LIMIT = re.compile(r"Received status code 429(?:\b|$)")
DEPENDENCY_FAILURE = re.compile(r"Could not (?:GET|HEAD|get resource|resolve)\b")
COMPILER_FAILURE = re.compile(r"(?:\.java:\d+: error:|\.kt:\d+(?::\d+)?: error:|Compilation failed;)")


def retryable(log):
    return bool(RATE_LIMIT.search(log) and DEPENDENCY_FAILURE.search(log)
                and not COMPILER_FAILURE.search(log))


def build(task, attempts=3, delay=30, timeout=480):
    if task not in (":app:assembleDebug", ":app:compileDebugJavaWithJavac"):
        raise ValueError("unsupported CI task")
    if not 1 <= attempts <= 3 or not 0 <= delay <= 60 or not 1 <= timeout <= 600:
        raise ValueError("invalid retry budget")
    for attempt in range(1, attempts + 1):
        with tempfile.TemporaryFile(mode="w+b") as output:
            try:
                result = subprocess.run(["gradle", "--no-daemon", task, "--stacktrace"],
                                        stdout=output, stderr=subprocess.STDOUT, timeout=timeout)
                status = result.returncode
            except subprocess.TimeoutExpired:
                status = 124
            output.seek(0)
            log = output.read().decode("utf-8", errors="replace")
            print(log, end="", flush=True)
        if status == 0:
            return 0
        if status == 124 or attempt == attempts or not retryable(log):
            return status if status > 0 else 1
        print(f"::warning::Dependency HTTP 429; retry {attempt + 1}/{attempts}", flush=True)
        time.sleep(delay * attempt)
    raise AssertionError("unreachable")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=(":app:assembleDebug", ":app:compileDebugJavaWithJavac"))
    parser.add_argument("--delay", type=int, default=30)
    parser.add_argument("--timeout", type=int, default=480)
    args = parser.parse_args()
    raise SystemExit(build(args.task, delay=args.delay, timeout=args.timeout))
