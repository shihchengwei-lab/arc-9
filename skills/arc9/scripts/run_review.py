"""Run an independent arc9 review in a read-only Codex session."""

import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
from queue import Empty, Queue
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import time
from uuid import UUID


CONTRACT = Path(__file__).resolve().parents[1] / "references/review.md"
WAIT_SECONDS = 240
ROLE = "你就是本次的獨立審查者。請直接審查並回傳結論，禁止從本會話另行啟動或委派 Codex 會話。"


class ReviewExpired(ValueError):
    pass


def remaining_seconds(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ReviewExpired("Review deadline elapsed")
    return remaining


def run_turn(directory, prompt, deadline, thread_id=None):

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
            env=env, capture_output=True, timeout=remaining_seconds(deadline),
        )
    except subprocess.TimeoutExpired as error:
        raise ReviewExpired("Codex did not return a completed turn before the review deadline") from error

    remaining_seconds(deadline)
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


def send(response):
    print(json.dumps(response), flush=True)


def snapshot_path(root, name):
    parts = name.split("/")
    if any(
        not part or part in (".", "..") or part.casefold() == ".git"
        or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
        or any(char in '<>:"\\\\|?*' or ord(char) < 32 for char in part)
        for part in parts
    ):
        raise ValueError(f"Unsupported snapshot path: {name}")
    return root.joinpath(*parts)


def write_snapshot_file(root, name, content):
    target = snapshot_path(root, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(content)


def git_bytes(cwd, deadline, *arguments):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1")
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "--literal-pathspecs", "-C", str(cwd), *arguments],
            capture_output=True, env=env, timeout=remaining_seconds(deadline),
        )
    except subprocess.TimeoutExpired as error:
        raise ReviewExpired("Review deadline elapsed while preparing the Git snapshot") from error
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip()
                         or "Could not read Git snapshot")
    return result.stdout


def snapshot_scope(value):
    if not isinstance(value, list) or any(not isinstance(path, str) for path in value):
        raise ValueError("scope must be a list of snapshot-relative paths")
    for path in value:
        if path != ".":
            snapshot_path(Path(), path)
    return ["."] if "." in value else sorted(set(value))


def select_scoped_files(entries, scope):
    if scope == ["."]:
        return entries

    selected = {}
    for path in scope:
        matches = {
            name: entry for name, entry in entries.items()
            if name == path or name.startswith(path + "/")
        }
        if not matches:
            raise ValueError(f"Snapshot scope path not found: {path}")
        selected.update(matches)
    return selected


def git_snapshot(cwd, revision, scope, deadline):
    if not scope:
        raise ValueError("A Git snapshot requires a nonempty scope")
    commit = git_bytes(
        cwd, deadline, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}",
    ).decode("ascii").strip()
    paths = [] if scope == ["."] else scope
    tree = git_bytes(cwd, deadline, "ls-tree", "-rz", "--full-tree", commit, "--", *paths)
    entries = {}
    for entry in tree.split(b"\0")[:-1]:
        descriptor, name = entry.split(b"\t", 1)
        mode, _, blob = descriptor.decode("ascii").split()
        entries[name.decode("utf-8")] = (mode, blob)
    return commit, select_scoped_files(entries, scope)


def freeze_materials(data, original_cwd, target, deadline):
    scope = snapshot_scope(data["scope"])
    material = data["materials"]
    files = data.get("files", {})
    revision = data.get("revision")
    version = {"scope": scope}
    target.mkdir()
    if revision is not None:
        if files:
            raise ValueError("Choose a Git revision or supplied files for the snapshot")
        commit, entries = git_snapshot(original_cwd, revision, scope, deadline)
        omitted = []
        for name, (mode, blob) in entries.items():
            if mode not in ("100644", "100755"):
                omitted.append(name)
                continue
            write_snapshot_file(target, name, git_bytes(original_cwd, deadline, "cat-file", "blob", blob))
        version.update(revision=commit, omitted_paths=omitted)
    else:
        files = select_scoped_files(files, scope)
        for name, content in files.items():
            remaining_seconds(deadline)
            write_snapshot_file(target, name, content.encode("utf-8"))

    fingerprint = json.dumps({"materials": material, "files": files}, sort_keys=True).encode("utf-8")
    return {**version, "materials_sha256": hashlib.sha256(fingerprint).hexdigest()}


def hold_windows_path(path, is_directory, stack):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_path = kernel.CreateFileW
    open_path.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    open_path.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    generic_read = 0x80000000
    share_read, share_write = 1, 2
    open_existing = 3
    backup_semantics = 0x02000000
    handle = open_path(
        str(path), generic_read, share_read | share_write if is_directory else share_read,
        None, open_existing, backup_semantics if is_directory else 0, None,
    )
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    stack.callback(kernel.CloseHandle, handle)


def set_snapshot_acl(directory, *arguments, deadline=None):
    try:
        exit_code = subprocess.call(
            ["icacls", str(directory), *arguments], stdout=subprocess.DEVNULL,
            timeout=None if deadline is None else remaining_seconds(deadline),
        )
    except subprocess.TimeoutExpired as error:
        raise ReviewExpired("Review deadline elapsed while protecting the snapshot") from error
    if exit_code:
        raise OSError(f"icacls could not update snapshot permissions (exit {exit_code})")


@contextmanager
def seal_snapshot(directory, deadline):
    # Existing file handles exclude writers that opened the files before the ACL was sealed.
    if os.name == "nt":
        everyone = "*S-1-1-0"
        with ExitStack() as stack:
            hold_windows_path(directory, True, stack)
            stack.callback(set_snapshot_acl, directory, "/remove:d", everyone)
            set_snapshot_acl(
                directory, "/deny", everyone + ":(OI)(CI)(WD,AD,WEA,WA,DE,DC)", deadline=deadline,
            )
            for path in directory.rglob("*"):
                remaining_seconds(deadline)
                if path.is_file():
                    hold_windows_path(path, False, stack)
            yield
    else:
        with ExitStack() as stack:
            for path in (*directory.rglob("*"), directory):
                remaining_seconds(deadline)
                mode = path.stat().st_mode & 0o777
                path.chmod(mode & ~0o222)
                stack.callback(path.chmod, mode)
            yield


def followup_paths(message, available):
    if set(message) != {"command", "paths"} or message["command"] != "resume":
        raise ValueError("Expected close or resume with paths from the original snapshot")
    paths = message["paths"]
    if not isinstance(paths, list) or any(not isinstance(path, str) for path in paths):
        raise ValueError("Resume paths must be a list of files from the original snapshot")
    if any(path not in available for path in paths):
        raise ValueError("Resume paths must be files from the original snapshot")
    return sorted(set(paths))


def review_session(data, receive, deadline):
    request = data["request"]
    if not request.strip():
        raise ValueError("The original request is required")
    original_cwd = Path(data["original_cwd"])
    if not original_cwd.is_absolute() or not original_cwd.is_dir():
        raise ValueError("The original working directory must be an existing absolute path")
    temp_root = Path(tempfile.gettempdir()).resolve()
    if temp_root.is_relative_to(original_cwd.resolve()):
        raise ValueError("Review directory must be outside the original working directory")

    with tempfile.TemporaryDirectory(prefix="arc9-review-", dir=temp_root) as temporary:
        directory = Path(temporary)
        review = directory / "review.md"
        shutil.copyfile(CONTRACT, review)
        snapshot = directory / "materials"
        version = freeze_materials(data, original_cwd, snapshot, deadline)
        review_spec = (
            f"{ROLE}\n請先讀取審查契約：{review}\n"
            "依下列 JSON 取得原始請求、材料與查證範圍。"
            "僅從本次固定材料取得證據。相對路徑以快照目錄解析。\n"
            + json.dumps({
                "request": request,
                "materials": data["materials"],
                "snapshot_directory": str(snapshot),
                "snapshot_version": version,
            }, ensure_ascii=False)
        )
        with seal_snapshot(directory, deadline):
            available = frozenset(
                path.relative_to(snapshot).as_posix()
                for path in snapshot.rglob("*") if path.is_file()
            )
            thread, answer = run_turn(directory, review_spec, deadline)
            send({"status": "completed", "snapshot": version, "answer": answer})
            while (line := receive(deadline)) is not None:
                remaining_seconds(deadline)
                message = json.loads(line.decode("utf-8-sig"))
                if message == {"command": "close"}:
                    break
                paths = followup_paths(message, available)
                followup = (
                    review_spec + "\n這是原問題的補查。重新核對前答的依據與缺證。"
                    "優先檢查下列既有檔案。清單為空時，沿原查證範圍補查。\n"
                    + json.dumps({"focus_paths": paths}, ensure_ascii=False)
                )
                _, answer = run_turn(directory, followup, deadline, thread)
                send({"status": "completed", "snapshot": version, "answer": answer})
    send({"status": "closed"})


def read_commands(stream, inbox):
    # Use raw input so a blocked read never holds a buffered stdio lock at shutdown.
    pending = bytearray()
    try:
        while chunk := stream.read(4096):
            pending.extend(chunk)
            while (end := pending.find(b"\n")) >= 0:
                line = bytes(pending[:end])
                del pending[:end + 1]
                inbox.put((line, time.monotonic()))
        if pending:
            inbox.put((bytes(pending), time.monotonic()))
        inbox.put((None, None))
    except OSError as error:
        inbox.put((error, None))


def receive_line(inbox, deadline=None):
    try:
        line, received_at = inbox.get(
            timeout=None if deadline is None else remaining_seconds(deadline),
        )
    except Empty as error:
        raise ReviewExpired("Review deadline elapsed while waiting for a command") from error
    if isinstance(line, OSError):
        raise line
    return line, received_at


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    inbox = Queue(maxsize=1)
    reader = Thread(target=read_commands, args=(sys.stdin.buffer.raw, inbox), daemon=True)
    reader.start()
    try:
        first, received_at = receive_line(inbox)
        if first is None:
            raise ValueError("The original request is required")
        deadline = received_at + WAIT_SECONDS
        review_session(
            json.loads(first.decode("utf-8-sig")),
            lambda end: receive_line(inbox, end)[0],
            deadline,
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        send({"status": "blocked", "reason": str(error)})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
