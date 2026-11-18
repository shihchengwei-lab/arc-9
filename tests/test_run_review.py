from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "drafts/scripts/run_review.py"
SPEC = importlib.util.spec_from_file_location("run_review", SOURCE)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)
THREAD = "01a1e922-2c40-7a11-9962-902a1dddd107"


def events(*answers, completed=True):
    items = [{"type": "thread.started", "thread_id": THREAD}]
    items.extend(
        {"type": "item.completed", "item": {"type": "agent_message", "text": answer}}
        for answer in answers
    )
    if completed:
        items.append({"type": "turn.completed"})
    return subprocess.CompletedProcess(
        [], 0, "\n".join(map(json.dumps, items)).encode(), b"",
    )


class ReviewTests(unittest.TestCase):
    def setUp(self):
        resources = ExitStack()
        self.addCleanup(resources.close)
        temp = resources.enter_context(tempfile.TemporaryDirectory())
        self.project = Path(temp) / "project"
        self.project.mkdir()
        self.scratch = Path(temp) / "scratch"
        self.scratch.mkdir()
        resources.enter_context(patch.object(runner.tempfile, "gettempdir", return_value=str(self.scratch)))
        resources.enter_context(patch.dict(os.environ, {"CODEX_APP_RUNTIME_CLI_PATH": "test-codex"}))
        self.data = {
            "request": "可否交付？",
            "materials": ["src/input.txt"],
            "original_cwd": str(self.project),
            "scope": str(self.project),
        }

    def test_review_resumes_with_same_contract_and_remaining_time(self):
        with (
            patch.object(runner.time, "monotonic", side_effect=[100, 100, 130]),
            patch.object(runner.subprocess, "run", side_effect=[
                events("intermediate", "初審"), events("補查"),
            ]) as execute,
        ):
            result = runner.start_review(self.data)
            self.assertEqual(result["answer"], "初審")
            directory = runner.review_directory(result["session"])
            self.assertEqual((directory / "review.md").read_bytes(), runner.CONTRACT.read_bytes())
            first, = execute.call_args_list
            self.assertEqual(first.kwargs["cwd"], directory)
            self.assertIn(self.data["request"], first.kwargs["input"].decode())
            self.assertIn("--sandbox", first.args[0])
            self.assertEqual(first.args[0][first.args[0].index("--sandbox") + 1], "read-only")
            self.assertEqual(first.kwargs["timeout"], 240)
            state = json.loads((directory / "session.json").read_text(encoding="utf-8"))
            _, answer = runner.run_turn(directory, "補查", state["deadline"], state["thread"])
            self.assertEqual(answer, "補查")
            second = execute.call_args_list[1]
            self.assertEqual(second.args[0], first.args[0][:-1] + ["resume", THREAD, "-"])
            self.assertEqual(second.kwargs["cwd"], directory)
            self.assertEqual(second.kwargs["timeout"], 210)

        runner.close_review(directory)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_unfinished_review_cleans_up_without_returning_partial_answer(self):
        for reply, reason in (
            (events("partial", completed=False), "No completed review answer"),
            (subprocess.TimeoutExpired("test-codex", 240), "review deadline"),
        ):
            with self.subTest(reason=reason):
                with patch.object(runner.subprocess, "run", side_effect=[reply]):
                    with self.assertRaisesRegex(ValueError, reason):
                        runner.start_review(self.data)
                self.assertEqual(list(self.scratch.iterdir()), [])

    def test_elapsed_deadline_does_not_launch_a_second_process(self):
        with patch.object(runner.subprocess, "run") as execute:
            with self.assertRaisesRegex(ValueError, "Review deadline elapsed"):
                runner.run_turn(self.scratch, "補查", 0, THREAD)
            execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
