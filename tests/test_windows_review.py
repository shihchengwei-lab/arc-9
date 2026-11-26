import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


RUNNER = Path(__file__).resolve().parents[1] / "skills/arc9/scripts/run_review.py"


@unittest.skipUnless(os.name == "nt", "requires a Windows Job Object")
class WindowsReviewTests(unittest.TestCase):
    def test_deadline_applies_even_if_worker_is_waiting_for_input(self):
        command = [sys.executable, "-B", "-X", "utf8", str(RUNNER), "--timeout-seconds", "1"]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as controller:
            try:
                self.assertEqual(controller.wait(timeout=8), 1)
                self.assertEqual(controller.stderr.read(), b"")
                result = json.load(controller.stdout)
            finally:
                if controller.poll() is None:
                    controller.kill()

        self.assertEqual(result, {
            "status": "blocked", "code": "timeout", "reason": "arc9 review exceeded its 1-second deadline.",
        })
