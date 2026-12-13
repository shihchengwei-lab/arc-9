"""Run one independent arc9 review with fixed input."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys


CONTRACT = Path(__file__).resolve().parents[1] / "references/review.md"


def validate_material_path(name):
    parts = name.split("/")
    if any(
        not part or part in (".", "..") or part.casefold() == ".git"
        or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
        or any(char in '<>:"\\\\|?*' or ord(char) < 32 for char in part)
        for part in parts
    ):
        raise ValueError(f"Unsupported snapshot path: {name}")


def git_bytes(cwd, *arguments):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1")
    result = subprocess.run(
        ["git", "--no-replace-objects", "--literal-pathspecs", "-C", str(cwd), *arguments],
        capture_output=True, env=env,
    )
    if result.returncode:
        reason = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(reason or "Could not read Git materials")
    return result.stdout


def snapshot_scope(value):
    if not isinstance(value, list) or any(not isinstance(path, str) for path in value):
        raise ValueError("scope must be a list of snapshot-relative paths")
    for path in value:
        if path != ".":
            validate_material_path(path)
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


def git_snapshot(cwd, revision, scope):
    if not scope:
        raise ValueError("A Git snapshot requires a nonempty scope")
    commit = git_bytes(
        cwd, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}",
    ).decode("ascii").strip()
    if revision != commit:
        raise ValueError("Git materials require a full commit ID")
    paths = [] if scope == ["."] else scope
    tree = git_bytes(cwd, "ls-tree", "-rz", "--full-tree", commit, "--", *paths)
    entries = {}
    for entry in tree.split(b"\0")[:-1]:
        descriptor, name = entry.split(b"\t", 1)
        mode, _, blob = descriptor.decode("ascii").split()
        entries[name.decode("utf-8", errors="surrogateescape")] = (mode, blob)
    return commit, select_scoped_files(entries, scope)


def review_materials(data):
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        raise ValueError("materials must be an object with a text field")
    git_source = "revision" in data
    allowed = {"text", "scope"} | ({"revision", "original_cwd"} if git_source else {"files"})
    if data.keys() - allowed:
        raise ValueError("Choose one material source: a Git commit or supplied files")
    scope = snapshot_scope(data["scope"])
    files = data.get("files", {})
    revision = data.get("revision")
    source = {"scope": scope, "omitted_paths": []}
    if git_source:
        if not isinstance(revision, str):
            raise ValueError("Git materials require a full commit ID")
        cwd = Path(data["original_cwd"])
        if not cwd.is_absolute() or not cwd.is_dir():
            raise ValueError("Git source requires an existing absolute working directory")
        commit, entries = git_snapshot(cwd, revision, scope)
        source["revision"] = commit
        for name, (mode, blob) in entries.items():
            try:
                name.encode("utf-8")
            except UnicodeEncodeError:
                raw_name = name.encode("utf-8", errors="surrogateescape")
                source["omitted_paths"].append(repr(raw_name))
                continue
            if mode in ("100644", "100755"):
                content = git_bytes(cwd, "cat-file", "blob", blob)
                try:
                    decoded = content.decode("utf-8")
                except UnicodeDecodeError:
                    pass
                else:
                    if "\x00" not in decoded:
                        files[name] = decoded
                        continue
            source["omitted_paths"].append(name)
    else:
        if not isinstance(files, dict):
            raise ValueError("files must map relative paths to text")
        files = select_scoped_files(files, scope)

    for name, content in files.items():
        validate_material_path(name)
        if not isinstance(content, str):
            raise ValueError(f"Expected UTF-8 text for {name}")
    materials = {**source, "text": data["text"], "files": files}
    fingerprint = hashlib.sha256(json.dumps(materials, sort_keys=True).encode("utf-8")).hexdigest()
    return materials, {**source, "materials_sha256": fingerprint}


def configured_model(config_path):
    try:
        contents = config_path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None

    if sys.version_info >= (3, 11):
        import tomllib
    else:
        try:
            import tomli as tomllib
        except ImportError as error:
            raise ValueError("Reading config.toml on Python 3.10 requires tomli.") from error

    try:
        model = tomllib.loads(contents).get("model")
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"Invalid Codex configuration at {config_path}: {error}") from error
    if model is not None and (
        not isinstance(model, str) or not model or model.startswith("-")
        or any(char.isspace() for char in model)
    ):
        raise ValueError(f"Invalid model in {config_path}: expected a model identifier.")
    return model


def review_answer(prompt):
    env = os.environ.copy()
    executable = env.get("CODEX_APP_RUNTIME_CLI_PATH") or shutil.which("codex")
    if not executable:
        raise ValueError("Codex CLI was not found")
    config_dir = Path(env["CODEX_HOME"]) if env.get("CODEX_HOME") else Path.home() / ".codex"
    model = configured_model(config_dir / "config.toml")
    command = [
        executable, "exec", "--ephemeral", "--sandbox", "read-only",
        "-c", 'model_reasoning_effort="high"', "-c", 'service_tier="default"',
        "--ignore-user-config", "--ignore-rules", "--disable", "apps",
        "--disable", "plugins", "--disable", "hooks", "--disable", "memories",
        "-c", "approval_policy=never", "-c", "project_doc_max_bytes=0",
        "-c", "web_search=disabled", "--skip-git-repo-check", "--json",
    ]
    if model is not None:
        command += ["--model", model]
    if os.name == "nt":
        env.pop("CODEX_WINDOWS_REGISTERED_CORE", None)
        env.pop("CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY", None)
        command += ["-c", "windows.sandbox=elevated"]
    result = subprocess.run(command + ["-"], input=prompt.encode("utf-8"), env=env, capture_output=True)
    answer = None
    completed = False
    failure = None
    for line in result.stdout.decode("utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        match event.get("type"):
            case "item.completed":
                item = event["item"]
                if item["type"] == "agent_message":
                    answer = item["text"]
            case "turn.completed":
                completed = True
            case "turn.failed":
                failure = event.get("error", {}).get("message") or "Codex turn failed"
    if result.returncode or failure or not completed or not answer or not answer.strip():
        detail = failure or result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"No completed review answer. {detail}".strip())
    return answer


def review_contract(contract, lenses, physical_boundaries=False):
    if not lenses and not physical_boundaries:
        return contract

    heading = b"## Reach a conclusion"
    opening, separator, closing = contract.partition(heading)
    if not separator:
        raise ValueError("Review contract is missing its conclusion section")
    sections = [opening.rstrip()]
    if physical_boundaries:
        sections.append((CONTRACT.parent / "physical-boundaries.md").read_bytes().strip())
    if lenses:
        available = {path.stem: path for path in (CONTRACT.parent / "lenses").glob("*.md")}
        sections.append(b"## Selected review methods")
        for name in lenses:
            if name not in available:
                raise ValueError(f"Unknown review lens: {name}")
            sections.append(available[name].read_bytes().strip())
    sections.append(heading + closing)
    return b"\n\n".join(sections)


def review(data, lenses=(), *, physical_boundaries=False):
    if not isinstance(data, dict) or data.keys() != {"request", "materials"}:
        raise ValueError("Expected exactly request and materials")
    request = data["request"]
    if not isinstance(request, str) or not request.strip():
        raise ValueError("The original request is required")
    materials, source = review_materials(data["materials"])
    lenses = tuple(dict.fromkeys(lenses))
    base_contract = CONTRACT.read_bytes()
    contract = review_contract(base_contract, lenses, physical_boundaries)
    prompt = (
        "你就是本次的獨立審查者。請直接回傳結論。\n"
        "以下是審查契約，接續的 JSON 含原始請求及本次固定材料。"
        "以 JSON 內的材料為證據，引用其中的相對路徑與行號。\n\n"
        + contract.decode("utf-8")
        + "\n\n"
        + json.dumps({"request": request, "materials": materials}, ensure_ascii=False)
    )
    source["base_contract_sha256"] = hashlib.sha256(base_contract).hexdigest()
    source["contract_sha256"] = hashlib.sha256(contract).hexdigest()
    if lenses:
        source["lenses"] = list(lenses)
    if physical_boundaries:
        source["physical_boundaries"] = True
    return {"status": "completed", "snapshot": source, "answer": review_answer(prompt)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lens", action="append", default=[], metavar="NAME",
                        help="Include a review method by name. Repeat to combine methods.")
    parser.add_argument("--physical-boundaries", action="store_true",
                        help="Apply physical-boundary criteria to a trade-off.")
    parser.add_argument("--timeout-seconds", type=float, help="Windows review deadline (default: 300).")
    parser.add_argument("--windows-worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if os.name == "nt" and not args.windows_worker:
            from windows_review import ReviewStopped, run_worker

            timeout = 300 if args.timeout_seconds is None else args.timeout_seconds
            if timeout <= 0 or not math.isfinite(timeout):
                raise ValueError("The Windows review deadline must be positive and finite.")
            try:
                worker = run_worker(Path(__file__).resolve(), sys.argv[1:], timeout)
            except ReviewStopped as error:
                print(json.dumps({"status": "blocked", "code": error.code, "reason": str(error)}))
                return 1
            if not worker.stdout:
                detail = worker.stderr.decode("utf-8", errors="replace").strip()
                raise ValueError(f"The Windows review worker exited without a result. {detail}".strip())
            sys.stdout.buffer.write(worker.stdout)
            return worker.returncode
        if os.name != "nt" and args.timeout_seconds is not None:
            raise ValueError("The timeout is a Windows review option.")
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        result = review(data, args.lens, physical_boundaries=args.physical_boundaries)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
