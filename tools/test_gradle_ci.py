import contextlib
import io
import subprocess
import unittest
from unittest.mock import patch
from gradle_ci import build, retryable

RATE = "Could not GET 'https://repo.maven.apache.org/example.pom'. Received status code 429 from server: Too Many Requests\n"


class BuildRetryTest(unittest.TestCase):
    def run_case(self, outcomes):
        calls = []
        def run(args, stdout, stderr, timeout):
            calls.append(args)
            code, log = outcomes[len(calls)-1]
            stdout.write(log.encode())
            if code == 124:
                raise subprocess.TimeoutExpired(args, timeout)
            return subprocess.CompletedProcess(args, code)
        with patch('gradle_ci.subprocess.run', side_effect=run), patch('gradle_ci.time.sleep') as sleep, contextlib.redirect_stdout(io.StringIO()):
            status = build(':app:assembleDebug', delay=5)
        return status, len(calls), [c.args[0] for c in sleep.call_args_list]

    def test_retry_then_success(self):
        self.assertEqual(self.run_case([(1, RATE), (0, 'BUILD SUCCESSFUL')]), (0, 2, [5]))

    def test_exhaustion_fails(self):
        self.assertEqual(self.run_case([(1, RATE)]*3), (1, 3, [5, 10]))

    def test_compile_error_no_retry(self):
        self.assertEqual(self.run_case([(1, RATE + 'MainActivity.java:12: error: missing symbol')]), (1, 1, []))

    def test_unrelated_error_no_retry(self):
        for log in ('Compilation failed;', 'HTTP 429', 'Could not resolve foo. Received status code 403', 'Too Many Requests'):
            self.assertFalse(retryable(log))
            self.assertEqual(self.run_case([(1, log)]), (1, 1, []))

    def test_timeout_not_retried(self):
        self.assertEqual(self.run_case([(124, RATE)]), (124, 1, []))

    def test_first_success(self):
        self.assertEqual(self.run_case([(0, '')]), (0, 1, []))

    def test_invalid_budget(self):
        for kwargs in ({'attempts': 4}, {'delay': -1}, {'timeout': 0}):
            with self.assertRaises(ValueError):
                build(':app:assembleDebug', **kwargs)

if __name__ == '__main__':
    unittest.main()
