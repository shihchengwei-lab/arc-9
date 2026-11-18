from contextlib import ExitStack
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
            "materials": "Review src/input.txt.",
            "files": {
                "src/input.txt": "Initial content",
                "src-other/not-for-review.txt": "Excluded content",
            },
            "original_cwd": str(self.project),
            "scope": ["src"],
        }

    def review_session(self, data, commands):
        incoming = iter(commands)
        runner.review_session(data, lambda deadline: next(incoming, None), runner.time.monotonic() + 240)

    def test_review_process_orders_resume_before_close(self):
        scheduled = iter([
            b'{"command":"resume","paths":["src/input.txt"]}',
            b'{"command":"close"}',
            b'{"command":"resume","paths":[]}',
        ])
        directories = []
        prompts = []
        now = [100]

        def execute_review(command, **arguments):
            directory = arguments["cwd"]
            directories.append(directory)
            prompts.append(arguments["input"].decode())
            self.assertEqual((directory / "review.md").read_bytes(), runner.CONTRACT.read_bytes())
            self.assertFalse((directory / "materials/src-other").exists())
            self.assertEqual(
                (directory / "materials/src/input.txt").read_text(encoding="utf-8"),
                "Initial content",
            )
            if len(directories) == 1:
                self.assertEqual(command[command.index("--sandbox") + 1], "read-only")
                prompt = arguments["input"].decode()
                self.assertIn(self.data["request"], prompt)
                self.assertNotIn(str(self.project), prompt)
                self.assertNotIn("Excluded content", prompt)
                (self.project / "input.txt").write_text("Unrelated live edit", encoding="utf-8")
                self.assertEqual(arguments["timeout"], 240)
                now[0] += 30
                return events("intermediate", "初審")
            self.assertEqual(command[-3:], ["resume", THREAD, "-"])
            self.assertTrue(prompts[1].startswith(prompts[0] + "\n"))
            self.assertEqual(json.loads(prompts[1].splitlines()[-1]), {
                "focus_paths": ["src/input.txt"],
            })
            self.assertEqual(arguments["timeout"], 210)
            return events("補查")

        with (
            patch.object(runner.time, "monotonic", side_effect=lambda: now[0]),
            patch.object(runner.subprocess, "run", side_effect=execute_review),
            patch.object(runner, "send") as send,
        ):
            self.review_session(self.data, scheduled)
            first, followup, closed = (call.args[0] for call in send.call_args_list)
            self.assertEqual(first["answer"], "初審")
            self.assertEqual(followup["answer"], "補查")
            self.assertEqual(first["snapshot"], followup["snapshot"])
            self.assertEqual(closed, {"status": "closed"})
        self.assertEqual(len(directories), 2)
        self.assertEqual(directories[0], directories[1])
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_git_snapshot_uses_commit_bytes_and_does_not_follow_later_edits(self):
        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(self.project), *args], stderr=subprocess.PIPE,
            ).decode().strip()

        def commit(message):
            tree = git("write-tree")
            return git("-c", "user.name=arc9", "-c", "user.email=arc9@example.invalid",
                       "-c", "commit.gpgsign=false", "commit-tree", tree, "-m", message)

        git("init")
        tracked = self.project / "input.txt"
        tracked.write_bytes(b"at initial revision")
        (self.project / "excluded.txt").write_bytes(b"outside the scope")
        git("add", "input.txt", "excluded.txt")
        expected = commit("first")
        git("update-ref", "HEAD", expected)
        tracked.write_bytes(b"live worktree only")

        data = {**self.data, "files": {}, "revision": "HEAD", "scope": ["input.txt"]}
        scheduled = iter([b'{"command":"resume","paths":["input.txt"]}'])
        snapshots = []

        def execute_review(directory, prompt, deadline, thread_id=None):
            snapshots.append((directory / "materials/input.txt").read_bytes())
            self.assertFalse((directory / "materials/excluded.txt").exists())
            if thread_id is None:
                git("add", "input.txt")
                git("update-ref", "HEAD", commit("second"))
            return THREAD, "review result"

        with patch.object(runner, "run_turn", side_effect=execute_review), patch.object(runner, "send") as send:
            self.review_session(data, scheduled)

        self.assertNotEqual(git("rev-parse", "HEAD"), expected)
        self.assertEqual(snapshots, [b"at initial revision", b"at initial revision"])
        self.assertEqual(send.call_args_list[0].args[0]["snapshot"]["revision"], expected)
        self.assertEqual(send.call_args_list[1].args[0]["snapshot"]["revision"], expected)
        self.assertEqual(send.call_args_list[1].args[0]["snapshot"]["scope"], ["input.txt"])
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_unknown_or_unstructured_scope_blocks_before_review(self):
        for scope, reason in (
            (["missing.txt"], "Snapshot scope path not found"),
            ("src", "scope must be a list"),
        ):
            with self.subTest(scope=scope):
                with patch.object(runner, "run_turn") as execute, self.assertRaisesRegex(ValueError, reason):
                    self.review_session({**self.data, "scope": scope}, ())
                execute.assert_not_called()
                self.assertEqual(list(self.scratch.iterdir()), [])

    def test_text_only_scope_does_not_materialize_files(self):
        with patch.object(runner, "run_turn") as execute, patch.object(runner, "send"):
            def check_snapshot(directory, prompt, deadline):
                self.assertEqual(list((directory / "materials").iterdir()), [])
                self.assertIn("Review src/input.txt.", prompt)
                self.assertNotIn("Initial content", prompt)
                return THREAD, "review result"

            execute.side_effect = check_snapshot
            self.review_session({**self.data, "scope": []}, ())
            execute.assert_called_once()

    def test_resume_cannot_supply_new_material(self):
        for payload in (
            {"command": "resume", "paths": [], "files": {"file.txt": "new"}},
            {"command": "resume", "prompt": "New premise"},
            {"command": "resume", "paths": ["src-other/not-for-review.txt"]},
        ):
            with self.subTest(payload=payload):
                scheduled = iter([json.dumps(payload).encode()])
                with patch.object(runner, "run_turn", return_value=(THREAD, "first")) as execute:
                    with patch.object(runner, "send"), self.assertRaisesRegex(ValueError, "original snapshot"):
                        self.review_session(self.data, scheduled)
                execute.assert_called_once()
                self.assertEqual(list(self.scratch.iterdir()), [])

    @unittest.skipUnless(os.name == "nt", "requires Windows snapshot permissions")
    def test_windows_snapshot_rejects_edits_until_followup_finishes(self):
        seen = []

        def check_session(directory, prompt, deadline, thread_id=None):
            material = directory / "materials/src/input.txt"
            contract = directory / "review.md"
            seen.append((directory, material.read_bytes(), contract.read_bytes()))
            for operation in (
                lambda: material.write_bytes(b"changed"),
                lambda: contract.unlink(),
                lambda: (material.parent / "new.txt").touch(),
                lambda: directory.rename(directory.with_name("moved-snapshot")),
            ):
                with self.assertRaises(PermissionError):
                    operation()
            return THREAD, "review result"

        with patch.object(runner, "run_turn", side_effect=check_session), patch.object(runner, "send"):
            self.review_session(self.data, [b'{"command":"resume","paths":[]}'])

        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_unfinished_review_cleans_up_without_returning_partial_answer(self):
        for reply, reason in (
            (events("partial", completed=False), "No completed review answer"),
            (subprocess.TimeoutExpired("test-codex", 240), "review deadline"),
        ):
            with self.subTest(reason=reason):
                with patch.object(runner.subprocess, "run", side_effect=[reply]):
                    with self.assertRaisesRegex(ValueError, reason):
                        self.review_session(self.data, ())
                self.assertEqual(list(self.scratch.iterdir()), [])

    def test_snapshot_preparation_expires_before_starting_a_review(self):
        data = {**self.data, "revision": "HEAD", "files": {}}
        with (
            patch.object(runner.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 1)) as execute,
            patch.object(runner, "run_turn") as review,
            self.assertRaisesRegex(runner.ReviewExpired, "preparing the Git snapshot"),
        ):
            self.review_session(data, ())
        self.assertIn("rev-parse", execute.call_args.args[0])
        self.assertLessEqual(execute.call_args.kwargs["timeout"], 240)
        review.assert_not_called()
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_idle_deadline_releases_snapshot_with_input_still_open(self):
        inbox = runner.Queue()
        with (
            patch.object(runner, "run_turn", return_value=(THREAD, "first")),
            patch.object(runner, "send") as send,
            patch.object(inbox, "get", side_effect=runner.Empty) as wait,
            self.assertRaisesRegex(runner.ReviewExpired, "waiting for a command"),
        ):
            runner.review_session(self.data, lambda end: runner.receive_line(inbox, end)[0],
                                  runner.time.monotonic() + 240)
        send.assert_called_once()
        self.assertGreater(wait.call_args.kwargs["timeout"], 0)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_elapsed_deadline_does_not_launch_a_second_process(self):
        with patch.object(runner.subprocess, "run") as execute:
            with self.assertRaisesRegex(ValueError, "Review deadline elapsed"):
                runner.run_turn(self.scratch, "補查", 0, THREAD)
            execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
