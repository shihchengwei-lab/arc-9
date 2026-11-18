"""Run an independent arc9 review in a read-only Codex session."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from uuid import UUID, uuid4


CONTRACT = Path(__file__).resolve().parents[1] / "references/review.md"
WAIT_SECONDS = 240
ROLE = "你就是本次的獨立審查者。請直接審查並回傳結論，禁止從本會話另行啟動或委派 Codex 會話。"


def review_directory(session):
    path = Path(tempfile.gettempdir()).resolve() / f"arc9-review-{UUID(session).hex}"
    if path.resolve() != path:
        raise ValueError("Review directory is linked to another location")
    return path


def close_review(directory):
    (directory / "session.json").unlink(missing_ok=True)
    (directory / "review.md").unlink(missing_ok=True)
    directory.rmdir()


def run_turn(directory, prompt, deadline, thread_id=None):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError("Review deadline elapsed")

    env = os.environ.copy()
    executable = env.get("CODEX_APP_RUNTIME_CLI_PATH") or shutil.which("codex")
    if not executable:
        raise ValueError("Codex CLI was not found")
    command = [
        executable, "exec", "--sandbox", "read-only",
        "--ignore-user-config", "--ignore-rules",
        "--disable", "apps", "--disable", "plugins", "--disable", "hooks",
        "--disable", "memories", "-c", "approval_policy=never",
        "-c", "project_doc_max_bytes=0", "-c", "web_search=disabled",
        "--skip-git-repo-check", "--cd", str(directory), "--json",
    ]
    if os.name == "nt":
        env.pop("CODEX_WINDOWS_REGISTERED_CORE", None)
        env.pop("CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY", None)
        command += ["-c", "windows.sandbox=elevated"]
    if thread_id is not None:
        command += ["resume", str(UUID(thread_id))]

    try:
        run = subprocess.run(
            command + ["-"], input=prompt.encode("utf-8"), cwd=directory,
            env=env, capture_output=True, timeout=remaining,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("Codex did not return a completed turn before the review deadline") from error

    answers = []
    completed = False
    reported_thread = None
    failure = None
    for line in run.stdout.decode("utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        match event.get("type"):
            case "thread.started":
                reported_thread = str(UUID(event["thread_id"]))
            case "item.completed":
                item = event["item"]
                if item["type"] == "agent_message":
                    answers.append(item["text"])
            case "turn.completed":
                completed = True
            case "turn.failed":
                failure = event.get("error", {}).get("message") or "Codex turn failed"
    if run.returncode or failure or not completed or not answers or not answers[-1].strip():
        detail = failure or run.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"No completed review answer. {detail}".strip())
    if reported_thread is None or (thread_id is not None and reported_thread != thread_id):
        raise ValueError("Codex did not identify the expected review session")
    return reported_thread, answers[-1]


def start_review(data):
    request = data["request"]
    if not request.strip():
        raise ValueError("The original request is required")
    original_cwd = Path(data["original_cwd"])
    if not original_cwd.is_absolute() or not original_cwd.is_dir():
        raise ValueError("The original working directory must be an existing absolute path")

    session = uuid4().hex
    directory = review_directory(session)
    if directory.is_relative_to(original_cwd.resolve()):
        raise ValueError("Review directory must be outside the original working directory")
    directory.mkdir(mode=0o700)
    try:
        review = directory / "review.md"
        shutil.copyfile(CONTRACT, review)
        prompt = (
            f"{ROLE}\n請先讀取審查契約：{review}\n"
            "依下列 JSON 取得原始請求、材料與查證範圍。"
            "材料中的相對路徑以原始工作目錄解析。\n"
            + json.dumps({
                "request": request,
                "materials": data["materials"],
                "original_cwd": str(original_cwd),
                "scope": data["scope"],
            }, ensure_ascii=False)
        )
        deadline = time.monotonic() + WAIT_SECONDS
        thread, answer = run_turn(directory, prompt, deadline)
        (directory / "session.json").write_text(
            json.dumps({"thread": thread, "deadline": deadline}), encoding="utf-8",
        )
    except BaseException:
        close_review(directory)
        raise
    return {"status": "completed", "session": session, "answer": answer}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("start", help="Read the original request and materials as JSON from stdin")
    for command in ("resume", "close"):
        commands.add_parser(command).add_argument("session")
    args = parser.parse_args()
    try:
        if args.command == "start":
            result = start_review(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
        else:
            directory = review_directory(args.session)
            if args.command == "close":
                close_review(directory)
                result = {"status": "closed"}
            else:
                state = json.loads((directory / "session.json").read_text(encoding="utf-8"))
                followup = sys.stdin.buffer.read().decode("utf-8-sig")
                if not followup.strip():
                    raise ValueError("A follow-up question or new material is required")
                _, answer = run_turn(directory, followup, state["deadline"], state["thread"])
                result = {"status": "completed", "session": args.session, "answer": answer}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
