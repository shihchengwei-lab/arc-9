"""Own the complete Windows review worker and its descendants."""

from contextlib import closing
import subprocess
import sys
import tempfile

from windows_job import WindowsProcessJob


class ReviewStopped(Exception):
    def __init__(self, code, reason):
        super().__init__(reason)
        self.code = code


def run_worker(script, arguments, timeout):
    command = [sys.executable, "-B", "-X", "utf8", str(script), "--windows-worker", *arguments]
    try:
        with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
            with closing(WindowsProcessJob()) as job:
                job.start(command, stdin=sys.stdin.buffer, stdout=stdout, stderr=stderr)
                returncode = job.wait(timeout=timeout)

            stdout.seek(0)
            stderr.seek(0)
            return subprocess.CompletedProcess(command, returncode, stdout.read(), stderr.read())
    except subprocess.TimeoutExpired as exc:
        raise ReviewStopped("timeout", f"arc9 review exceeded its {timeout:g}-second deadline.") from exc
    except KeyboardInterrupt as exc:
        raise ReviewStopped("cancelled", "arc9 review cancelled by keyboard interrupt.") from exc
