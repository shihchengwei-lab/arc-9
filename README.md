![Architecture Review Core 9](docs/images/arc9-hero.png)

# arc-9 — Software Architecture Review Skill for Codex

[繁中快速入口](#繁中快速入口)

arc-9 (Architecture Review Core 9) is a read-only architecture review skill for Codex. Invoke `$arc9` to assess whether a software design meets its requirements and what needs to change or be verified before implementation or delivery.

Can an old CSV import overwrite a correction when it retries? Can an accepted job start within the promised time? arc-9 traces data, permissions, and the order of operations to find where a design can fail. It also checks which scenarios the available evidence actually covers.

Each review sends one question and a fixed set of materials to a separate, read-only Codex CLI session. When a change affects release inputs, the first review checks how they reach the step that uses them. If the same materials can resolve a fact that would change the assessment, arc-9 can run one independent follow-up.

The [reviewer](skills/arc9/references/review.md) recommends a course of action and identifies the supporting evidence and open questions. The [primary model](skills/arc9/references/output.md) checks each finding, weighs the remaining risks and decides what to change and whether to deliver within the authority you grant.

## Architecture review examples: CSV imports, tenant isolation, and overload

[See the full questions and answers for all four cases](examples/csv-import/README.md).

| Proposed system | What the review found |
|---|---|
| A small import adds support for more formats and a queue. Retrying an old job can overwrite a later correction. | Define which write takes precedence. Even with a single transaction per import, verify that replaying an old job after a correction preserves the corrected value. |
| The system checks an authorized directory, but opening the file can reach someone else’s directory. | Use the trusted tenant identity to determine which file to open. Apply the same restriction to jobs already in the queue. |
| Twenty jobs arrive per second while two finish, with a maximum wait of 30 seconds. | Acknowledge only jobs the service can reliably accept, and poll the original job ID. Verify rejection at capacity, the wait limit, and end-to-end response time. |
| The requirements allow resubmissions to overwrite data and require 1–500 rows per CSV file. | Accept the defined overwrite policy. Verify the row limits and whether two concurrent imports near the 2 MiB file limit meet the performance requirements. |

## Why a reproduction can still lead to the wrong finding

A project’s unwritten assumptions often live in how its components work together. A test can reproduce a failure while leaving out something the real system guarantees, or asking a component to support a use its callers never make.

- **Apache Felix #606.** The review reported a service leak after a late `ADDED` event. Its test used a stand-in that sent `ADDED` and omitted the matching `REMOVED`. The author tested with the real service tracker and verified that the service was released even when `ADDED` arrived late. The stand-in had left out the very event responsible for cleanup. [Author’s verification](https://github.com/apache/felix-dev/pull/606#issuecomment-7222478477)
- **Xray-core #7511.** Two readers each read one byte from the same buffered prefix, `AB`. In 5 of 20 runs they got `AA`. The author pointed out that the core does not read the connection concurrently. A follow-up traced the ordinary and multiplexed connection paths and found no such pair of readers. The duplicate byte was real. Whether a user could encounter it remained unconfirmed. [Original test](https://github.com/XTLS/Xray-core/pull/7511#issuecomment-7239150772) · [Author’s reply](https://github.com/XTLS/Xray-core/pull/7511#issuecomment-7241870795)

When weighing an arc-9 finding, ask which assumption connects the test to a supported use of the project. In Felix, that meant checking which events the tracker delivers. In Xray-core, it meant finding a caller that actually shares the connection between readers.

## Install and use arc9

Use a Codex environment that can run terminal commands, Python 3.10 or later, and a signed-in Codex CLI. Python 3.10 needs `tomli` to read an existing Codex configuration. On Windows, complete Codex sandbox setup first.

Each review uses the top-level `model` in your global Codex configuration with high reasoning effort. If the file or model setting is absent, the CLI selects its default model. Changing the model only in a conversation does not change the reviewer.

1. Get a local copy of this repository and copy the entire [skills/arc9](skills/arc9) folder into Codex’s skills directory. The default Windows location is `C:\Users\<username>\.codex\skills\`. If you set a different Codex data directory with `CODEX_HOME`, use its `skills` subdirectory.
2. On the next turn, invoke arc9 in the current task discussion:

```text
$arc9 Review this proposal and identify any necessary changes.
```

The answer follows the request’s language by default. You can specify a language or length.

You can also provide the full path to [SKILL.md](skills/arc9/SKILL.md) and ask the model to read and use it. Keep the complete `arc9` folder, including `references` and `scripts`.

See the [maintenance instructions](MAINTENANCE.md) for tests and release instructions.

## 繁中快速入口

`$arc9` 是 Codex 的唯讀軟體架構審查技能。想知道目前方案能否交付，或還需要改什麼、查證什麼，可以直接用繁體中文提問。審查者提出建議與證據，主模型逐項核實，在你授權的範圍內決定如何處理及能否交付。

[安裝與使用](#install-and-use-arc9) · [繁中 CSV 匯入案例與完整回答](examples/csv-import/README.md)

```text
$arc9 請審查目前方案是否可交付，指出必要改動與待查證事項。
```

## License

This project uses the [MIT License](LICENSE).
