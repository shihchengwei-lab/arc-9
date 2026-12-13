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
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = Path(directory.name) / "config.toml"
        # Restoring os.environ in place drops empty Git config values on Windows.
        environment = patch.object(os, "environ", {
            **os.environ,
            "CODEX_HOME": directory.name,
            "CODEX_APP_RUNTIME_CLI_PATH": "test-codex",
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.data = {
            "request": "可否交付？",
            "materials": {
                "text": "Review src/input.txt.",
                "files": {
                    "src/input.txt": "Initial content",
                    "src-other/not-for-review.txt": "Excluded content",
                },
                "scope": ["src"],
            },
        }

    def test_only_global_model_is_inherited_and_read_for_each_review(self):
        with patch.object(runner.subprocess, "run", return_value=events("ok")) as execute:
            for model in ("first-model", "second-model"):
                self.config.write_text(
                    f'model = "{model}"\nmodel_reasoning_effort = "low"\n'
                    'service_tier = "priority"\n[other]\nmodel = "nested"\n',
                    encoding="utf-8-sig",
                )
                runner.review(self.data)
                command = execute.call_args.args[0]
                self.assertEqual(command[command.index("--model") + 1], model)
                self.assertIn("--ignore-user-config", command)
                self.assertIn('model_reasoning_effort="high"', command)
                self.assertIn('service_tier="default"', command)

    def test_missing_file_or_top_level_model_uses_cli_default(self):
        with patch.object(runner.subprocess, "run", return_value=events("ok")) as execute:
            runner.review(self.data)
            self.config.write_text('[other]\nmodel = "nested"', encoding="utf-8")
            runner.review(self.data)
        for call in execute.call_args_list:
            self.assertNotIn("--model", call.args[0])
            self.assertIn('model_reasoning_effort="high"', call.args[0])

    def test_invalid_configuration_blocks_launch(self):
        with patch.object(runner.subprocess, "run") as execute:
            for value in ('"unfinished', '""', '"  "', 'false', '"--help"'):
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "config.toml"):
                    self.config.write_text("model = " + value, encoding="utf-8")
                    runner.review(self.data)
            execute.assert_not_called()

    def test_failed_review_never_switches_models(self):
        self.config.write_text('model = "chosen"', encoding="utf-8")
        for reason in ("model unavailable", "flagged for possible cybersecurity risk"):
            failure = {"type": "turn.failed", "error": {"message": reason}}
            result = subprocess.CompletedProcess([], 1, json.dumps(failure).encode(), b"")
            with patch.object(runner.subprocess, "run", return_value=result) as execute:
                with self.assertRaisesRegex(ValueError, reason):
                    runner.review(self.data)
                execute.assert_called_once()

    def test_one_shot_reviews_share_only_material_and_contract_version(self):
        with (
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
            self.assertIn(runner.CONTRACT.read_bytes().decode("utf-8"), prompt)
            materials = json.loads(prompt.splitlines()[-1])["materials"]
            self.assertEqual(materials["files"], {"src/input.txt": "Initial content"})
            self.assertEqual(materials["scope"], ["src"])
        self.assertEqual(execute.call_count, 2)

    def test_selected_methods_are_inserted_in_order_without_changing_materials(self):
        lenses = ("leslie-lamport", "jeff-dean", "leslie-lamport")
        with patch.object(runner, "review_answer", return_value="checked") as execute:
            first = runner.review(self.data)
            focused = runner.review(self.data, lenses)

        broad, selected = (call.args[0] for call in execute.call_args_list)
        self.assertEqual(broad.splitlines()[-1], selected.splitlines()[-1])
        self.assertNotIn("### Leslie Lamport", broad)
        self.assertNotIn("### Martin Fowler", selected)
        self.assertEqual(selected.count("### Leslie Lamport"), 1)
        self.assertLess(selected.index("## Verify the evidence"), selected.index("### Leslie Lamport"))
        self.assertLess(selected.index("### Leslie Lamport"), selected.index("### Jeff Dean"))
        self.assertLess(selected.index("### Jeff Dean"), selected.index("## Reach a conclusion"))
        self.assertEqual(first["snapshot"]["materials_sha256"], focused["snapshot"]["materials_sha256"])
        self.assertEqual(first["snapshot"]["base_contract_sha256"], focused["snapshot"]["base_contract_sha256"])
        self.assertNotEqual(first["snapshot"]["contract_sha256"], focused["snapshot"]["contract_sha256"])
        self.assertEqual(focused["snapshot"]["lenses"], ["leslie-lamport", "jeff-dean"])

    def test_changed_common_contract_is_visible_with_the_same_materials_and_lens(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp) / "review.md"
            methods = base.parent / "lenses"
            methods.mkdir()
            (methods / "example.md").write_bytes(b"### Example method\n")
            with patch.object(runner, "CONTRACT", base), patch.object(runner, "review_answer", return_value="checked"):
                base.write_bytes(b"# Common A\n\n## Reach a conclusion\n")
                first = runner.review(self.data, ("example",))["snapshot"]
                base.write_bytes(b"# Common B\n\n## Reach a conclusion\n")
                later = runner.review(self.data, ("example",))["snapshot"]
        self.assertEqual(first["materials_sha256"], later["materials_sha256"])
        self.assertNotEqual(first["base_contract_sha256"], later["base_contract_sha256"])
        self.assertNotEqual(first["contract_sha256"], later["contract_sha256"])

    def test_unknown_method_fails_before_launching_reviewer(self):
        with patch.object(runner, "review_answer") as execute:
            with self.assertRaisesRegex(ValueError, "Unknown review lens"):
                runner.review(self.data, ("../review",))
            execute.assert_not_called()

    def test_physical_trade_off_criteria_precede_methods_only_when_selected(self):
        label = "## Trade-offs at a physical boundary"
        lenses = ("leslie-lamport",)
        with patch.object(runner, "review_answer", return_value="checked") as execute:
            ordinary = runner.review(self.data, lenses)
            trade_off = runner.review(self.data, lenses, physical_boundaries=True)
            trade_off_only = runner.review(self.data, physical_boundaries=True)

        ordinary_prompt, combined_prompt, criteria_prompt = (call.args[0] for call in execute.call_args_list)
        self.assertNotIn(label, ordinary_prompt)
        self.assertLess(combined_prompt.index("## Verify the evidence"), combined_prompt.index(label))
        self.assertLess(combined_prompt.index(label), combined_prompt.index("### Leslie Lamport"))
        self.assertLess(combined_prompt.index("### Leslie Lamport"), combined_prompt.index("## Reach a conclusion"))
        self.assertIn(label, criteria_prompt)
        self.assertNotIn("## Selected review methods", criteria_prompt)
        self.assertEqual(ordinary["snapshot"]["materials_sha256"], trade_off["snapshot"]["materials_sha256"])
        self.assertNotEqual(ordinary["snapshot"]["contract_sha256"], trade_off["snapshot"]["contract_sha256"])
        self.assertNotIn("physical_boundaries", ordinary["snapshot"])
        self.assertTrue(trade_off["snapshot"]["physical_boundaries"])
        self.assertTrue(trade_off_only["snapshot"]["physical_boundaries"])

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
            materials = {"text": "Provided context", "original_cwd": str(project),
                         "revision": initial, "scope": ["input.txt", "image.bin"]}

            with self.assertRaisesRegex(ValueError, "full commit ID"):
                runner.review_materials({**materials, "revision": "HEAD"})
            first, version = runner.review_materials(materials)
            tracked.write_bytes(b"changed worktree")
            git("add", "input.txt")
            git("update-ref", "HEAD", commit("later"))
            followup, followup_version = runner.review_materials(materials)

            self.assertNotEqual(git("rev-parse", "HEAD"), initial)
            self.assertEqual(first["files"], {"input.txt": "at initial revision"})
            self.assertEqual(first["omitted_paths"], ["image.bin"])
            self.assertEqual(first, followup)
            self.assertEqual(version, followup_version)

    def test_material_fields_outside_the_bundle_fail_before_review(self):
        with patch.object(runner, "review_answer") as execute:
            with self.assertRaisesRegex(ValueError, "Expected exactly request and materials"):
                runner.review({**self.data, "scope": ["."]})
            execute.assert_not_called()

    def test_git_snapshot_omits_non_utf8_path_without_discarding_other_files(self):
        with tempfile.TemporaryDirectory() as temp:
            def git(*args, data=None):
                return subprocess.run(["git", "-C", temp, *args], input=data,
                                      capture_output=True, check=True).stdout.strip()

            git("init", "--bare")
            blob = git("hash-object", "-w", "--stdin", data=b"readable source")
            entry = b"100644 blob " + blob + b"\t"
            directory = git("mktree", "-z", data=entry + b"ok.txt\0" + entry + b"odd-\xff.txt\0")
            tree = git("mktree", "-z", data=b"040000 tree " + directory + b"\tsrc\0" + entry + b"other.txt\0")
            rev = git("-c", "user.name=arc9", "-c", "user.email=arc9@example.invalid", "-c",
                      "commit.gpgsign=false", "commit-tree", tree.decode(), "-m", "fixture").decode()
            data = {"text": "", "original_cwd": temp, "revision": rev}

            for scope, names, omitted in (
                (["."], {"src/ok.txt", "other.txt"}, [r"b'src/odd-\xff.txt'"]),
                (["src"], {"src/ok.txt"}, [r"b'src/odd-\xff.txt'"]),
                (["other.txt"], {"other.txt"}, []),
            ):
                with self.subTest(scope=scope):
                    materials, snapshot = runner.review_materials({**data, "scope": scope})
                    self.assertEqual(materials["files"], dict.fromkeys(names, "readable source"))
                    self.assertEqual(snapshot["omitted_paths"], omitted)

    def test_missing_scope_fails_before_launching_reviewer(self):
        with patch.object(runner, "review_answer") as execute:
            with self.assertRaisesRegex(ValueError, "Snapshot scope path not found"):
                runner.review({**self.data, "materials": {**self.data["materials"], "scope": ["missing.txt"]}})
            execute.assert_not_called()

    def test_text_only_scope_does_not_send_supplied_files(self):
        materials, version = runner.review_materials({**self.data["materials"], "scope": []})
        self.assertEqual(materials["text"], self.data["materials"]["text"])
        self.assertEqual(materials["files"], {})
        self.assertEqual(version["scope"], [])

    def test_partial_answer_is_not_delivered(self):
        with (
            patch.object(runner.subprocess, "run", return_value=events("partial", completed=False)),
            self.assertRaisesRegex(ValueError, "No completed review answer"),
        ):
            runner.review(self.data)


if __name__ == "__main__":
    unittest.main()
