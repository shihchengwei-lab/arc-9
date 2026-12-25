---
name: arc9
description: "When invoked, arc9 reviews a proposal using the supplied task materials in read-only mode, explains unknowns, and recommends necessary changes."
license: MIT
---

# arc9

## Input

Identify the review question, subject, and scope from the user's request. Resolve the [review script](scripts/run_review.py) and [output contract](references/output.md) relative to this file, then load the output contract.

Send one UTF-8 JSON object to the standard input of `python <absolute-script-path>`, then close standard input. The reviewer uses the Codex CLI read-only sandbox.

On Windows, the runner owns its process tree and enforces a 300-second deadline. Use `--timeout-seconds N` to change it and allow the execution environment time to receive the result. On other platforms the execution environment manages deadlines and cleanup.

The input has two fields. Assemble the full `materials` object before calling the script.

- `request` is the question to answer in this review.
- `materials` is the complete material object to reuse as supplied. Put written background and accepted constraints in `text`, or use an empty string. In `scope`, list the relative paths of the files or directories to include, using `/` as the separator. `["."]` selects the whole source. `[]` is for text-only material.
Choose one source for the entire review scope before collecting materials. The caller is responsible for covering the authorized scope.

- For a review of one Git commit, set `materials.original_cwd` to the absolute project path and `materials.revision` to the full commit ID. Use `git rev-parse HEAD` to get the current commit ID. Interpret paths relative to the repository root. `omitted_paths` lists special files, non-UTF-8 content and non-UTF-8 filenames. The latter use escaped byte notation, such as `b'src/odd-\xff.txt'`. Report omissions that affect the result.
- For a working-tree review that includes uncommitted content, or a non-Git review, capture the full authorized scope in `materials.files` before the first call. Map existing relative paths to their fixed UTF-8 text, including unchanged files, edits, and additions. Record deletions or omissions that matter in `materials.text` and keep the scope consistent with the captured files. Use the resulting materials object for each call in that review.

## Review and handoff

Use the user's original question and scope for the first review. The script sends the fixed materials and the [review contract](references/review.md) in full to one independent, read-only Codex CLI turn and returns one result. If there is no completed first answer, report the review as blocked and give the `reason` in the user's language.

When a question calls for a specialized method, consult the [review method index](references/lenses.md). Pass `--lens NAME` to the same script, repeating it to combine relevant methods. The runner inserts the selected guidance between the common evidence rules and the conclusion. A broad first review can start with the common contract and select a method when a later check needs one.

### Trade-offs at a physical boundary

When preparing a review call, check the question and materials for competing commitments that depend on a concrete limit on capacity, time, communication, or event order. If the tension is already visible, pass `--physical-boundaries` from the first call, together with any relevant review methods. The runner puts the [physical-boundary criteria](references/physical-boundaries.md) before the selected methods so the criteria define the conditions and evidence to check. If the tension first emerges during review, enable the criteria at the start of the independent follow-up with the original materials.

### Focused follow-up

After the first answer, follow up once only if you can name an unresolved fact that the fixed materials can help settle and explain how different answers would change a finding or the verdict. If the evidence needed is outside those materials, report what is missing.

Append one concrete check to the original question. Name the operation or rule to inspect and the observable result or condition to verify. Leave the outcome open and omit previous review conclusions. Select the method for this check and run it independently with the entire original `materials` object.

Before combining answers, compare `materials_sha256` and `base_contract_sha256`. Both must match. A different `contract_sha256` can record a deliberate change in selected guidance. If the materials or base contract differ, keep the answers separate and review the desired version independently.

### Final answer

Apply the output contract to evaluate the completed answers independently and use `snapshot` to identify the materials the result covers. If a follow-up fails to complete, retain the completed first answer and report the unresolved check.
