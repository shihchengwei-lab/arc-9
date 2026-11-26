![Architecture Review Core 9](docs/images/arc9-hero.png)

# arc-9 — Software Architecture Review Skill for Codex

[繁中快速入口](#繁中快速入口)

arc-9 (Architecture Review Core 9) is a read-only architecture review skill for Codex. Invoke `$arc9` to assess whether a software design meets its requirements and what needs to change or be verified before implementation or delivery.

Can an old CSV import overwrite a correction when it retries? Can an accepted job start within the promised time? arc-9 traces data, permissions, and the order of operations to find where a design can fail. It also checks which scenarios the available evidence actually covers.

Each review sends one question and a fixed set of materials to a separate, read-only Codex CLI session. When a change affects release inputs, the first review checks how they reach the step that uses them. If the same materials can resolve a fact that would change a finding or the verdict, arc-9 starts one independent follow-up. The answer gives a verdict, its basis, and any changes or checks needed. [See the review rules](skills/arc9/references/review.md)

## Architecture review examples: CSV imports, tenant isolation, and overload

[See the full questions and answers for all four cases](examples/csv-import/README.md).

| Proposed system | What the review found |
|---|---|
| A small import adds support for more formats and a queue. Retrying an old job can overwrite a later correction. | Define which write takes precedence. Even with a single transaction per import, verify that replaying an old job after a correction preserves the corrected value. |
| The system checks an authorized directory, but opening the file can reach someone else’s directory. | Use the trusted tenant identity to determine which file to open. Apply the same restriction to jobs already in the queue. |
| Twenty jobs arrive per second while two finish, with a maximum wait of 30 seconds. | Acknowledge only jobs the service can reliably accept, and poll the original job ID. Verify rejection at capacity, the wait limit, and end-to-end response time. |
| The requirements allow resubmissions to overwrite data and require 1–500 rows per CSV file. | Accept the defined overwrite policy. Verify the row limits and whether two concurrent imports near the 2 MiB file limit meet the performance requirements. |

## Install and use arc9

Use a Codex environment that can run terminal commands, Python 3.10 or later, and a signed-in Codex CLI. On Windows, complete Codex sandbox setup first.

1. Get a local copy of this repository and copy the entire [skills/arc9](skills/arc9) folder into Codex’s skills directory. The default Windows location is `C:\Users\<username>\.codex\skills\`. If you set a different Codex data directory with `CODEX_HOME`, use its `skills` subdirectory.
2. On the next turn, invoke arc9 in the current task discussion:

```text
$arc9 Review this proposal and identify any necessary changes.
```

The answer follows the request’s language by default. You can specify a language or length.

You can also provide the full path to [SKILL.md](skills/arc9/SKILL.md) and ask the model to read and use it. Keep the complete `arc9` folder, including `references` and `scripts`.

See the [maintenance instructions](MAINTENANCE.md) for tests and release instructions.

## 繁中快速入口

`$arc9` 是 Codex 的唯讀軟體架構審查技能。想知道目前方案能否交付，或還需要改什麼、查證什麼，可以直接用繁體中文提問。

[安裝與使用](#install-and-use-arc9) · [繁中 CSV 匯入案例與完整回答](examples/csv-import/README.md)

```text
$arc9 請審查目前方案是否可交付，指出必要改動與待查證事項。
```

## License

This project uses the [MIT License](LICENSE).
