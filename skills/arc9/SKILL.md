---
name: arc9
description: "When invoked, arc9 reviews a proposal using the supplied task materials in read-only mode, explains unknowns, and recommends necessary changes."
license: MIT
---

# arc9

## Input

Identify the review question, subject, and scope from the user's request. Resolve the [review script](scripts/run_review.py) and [editing contract](references/output.md) relative to this file, then load the editing contract.

Send one UTF-8 JSON object to the standard input of `python <absolute-script-path>`, then close standard input. Use the execution environment to manage the read-only sandbox, the deadline, and process cleanup.

The input has two fields. Assemble the full `materials` object before calling the script.

- `request` is the question to answer in this review.
- `materials` is the complete material object to reuse as supplied. Put written background and accepted constraints in `text`, or use an empty string. In `scope`, list the relative paths of the files or directories to include, using `/` as the separator. `["."]` selects the whole source. `[]` is for text-only material.
- For Git material, set `materials.original_cwd` to the absolute project path and `materials.revision` to the full commit ID. Use `git rev-parse HEAD` to get the current commit ID. Interpret paths relative to the repository root. Special files and files that are not UTF-8 text appear in `omitted_paths`. Report omissions that affect the result.
- For uncommitted or non-Git files, provide their fixed contents in `materials.files` as a mapping from relative paths to UTF-8 text.

## Review and handoff

The script sends the fixed materials and the [review contract](references/review.md) in full to one independent, read-only Codex CLI turn and returns one result. Edit the `answer` and use `snapshot` to identify the materials it applies to. If there is no completed answer, report the review as blocked and give the `reason`.

Start a new independent review for a follow-up. Reuse the entire `materials` object from the original input as supplied and replace only `request`. If the materials change, assess the new version separately.
