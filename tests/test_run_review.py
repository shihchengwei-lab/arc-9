import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "skills/arc9/scripts/run_review.py"
SPEC = importlib.util.spec_from_file_location("run_review", SOURCE)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def events(answer, completed=True):
    events = [{"type": "item.completed", "item": {"type": "agent_message", "text": answer}}]
    if completed:
        events.append({"type": "turn.completed"})
    return subprocess.CompletedProcess(
        [], 0, "\n".join(map(json.dumps, events)).encode(), b"",
    )


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "request": "可否交付？",
            "materials": "Review src/input.txt.",
            "files": {
                "src/input.txt": "Initial content",
                "src-other/not-for-review.txt": "Excluded content",
            },
            "scope": ["src"],
        }

    def test_one_shot_reviews_share_only_material_and_contract_version(self):
        with (
            patch.dict(os.environ, {"CODEX_APP_RUNTIME_CLI_PATH": "test-codex"}),
            patch.object(runner.subprocess, "run", side_effect=[events("初審"), events("補查")]) as execute,
        ):
            first = runner.review(self.data)
            followup = runner.review({**self.data, "request": "核對先前範圍內的證據"})

        self.assertEqual(first["answer"], "初審")
        self.assertEqual(followup["answer"], "補查")
        self.assertEqual(first["snapshot"], followup["snapshot"])
        for call in execute.call_args_list:
            command = call.args[0]
            self.assertIn("--ephemeral", command)
            self.assertEqual(command[command.index("--sandbox") + 1], "read-only")
            self.assertEqual(command[-1], "-")
            prompt = call.kwargs["input"].decode("utf-8")
            self.assertIn(runner.CONTRACT.read_text(encoding="utf-8"), prompt)
            materials = json.loads(prompt.splitlines()[-1])
            self.assertEqual(materials["files"], {"src/input.txt": "Initial content"})
            self.assertEqual(materials["scope"], ["src"])
        self.assertEqual(execute.call_count, 2)

    def test_git_input_pins_commit_and_reports_non_text_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(project), *args], stderr=subprocess.PIPE,
                ).decode().strip()

            def commit(message):
                tree = git("write-tree")
                return git("-c", "user.name=arc9", "-c", "user.email=arc9@example.invalid",
                           "-c", "commit.gpgsign=false", "commit-tree", tree, "-m", message)

            git("init")
            tracked = project / "input.txt"
            tracked.write_bytes(b"at initial revision")
            (project / "image.bin").write_bytes(b"\x00\xff")
            (project / "outside.txt").write_bytes(b"out of scope")
            git("add", "input.txt", "image.bin", "outside.txt")
            initial = commit("initial")
            git("update-ref", "HEAD", initial)
            data = {"request": "Review", "materials": "", "original_cwd": str(project),
                    "revision": "HEAD", "scope": ["input.txt", "image.bin"]}

            first, version = runner.review_materials(data)
            tracked.write_bytes(b"changed worktree")
            git("add", "input.txt")
            git("update-ref", "HEAD", commit("later"))
            followup, followup_version = runner.review_materials({**data, "revision": version["revision"]})

            self.assertNotEqual(git("rev-parse", "HEAD"), initial)
            self.assertEqual(first["files"], {"input.txt": "at initial revision"})
            self.assertEqual(first["omitted_paths"], ["image.bin"])
            self.assertEqual(first, followup)
            self.assertEqual(version, followup_version)

    def test_missing_scope_fails_before_launching_reviewer(self):
        with patch.object(runner, "review_answer") as execute:
            with self.assertRaisesRegex(ValueError, "Snapshot scope path not found"):
                runner.review({**self.data, "scope": ["missing.txt"]})
            execute.assert_not_called()

    def test_text_only_scope_does_not_send_supplied_files(self):
        materials, version = runner.review_materials({**self.data, "scope": []})
        self.assertEqual(materials["materials"], self.data["materials"])
        self.assertEqual(materials["files"], {})
        self.assertEqual(version["scope"], [])

    def test_partial_answer_is_not_delivered(self):
        with (
            patch.dict(os.environ, {"CODEX_APP_RUNTIME_CLI_PATH": "test-codex"}),
            patch.object(runner.subprocess, "run", return_value=events("partial", completed=False)),
            self.assertRaisesRegex(ValueError, "No completed review answer"),
        ):
            runner.review(self.data)


if __name__ == "__main__":
    unittest.main()
