![Architecture Review Core 9](docs/images/arc9-hero.png)

# arc-9

[繁體中文](README.md)

A proposal can look workable while allowing old data to overwrite corrections, exposing someone else’s files, or failing when interrupted work is retried.

`$arc9` is a review tool you invoke manually in Codex. It traces data and operations, explains whether a proposal meets its requirements, and identifies what needs to change and why. When the proposal already meets the requirements, it says so.

Reviews look for changes to data, permissions and operations that prevent the failure from occurring. The reviewer runs in a separate Codex CLI process where a read-only sandbox blocks file writes.

## Representative cases

See the [full inputs and answers](examples/csv-import/README.md) for the four CSV import cases.

| Proposed system | What the review found |
|---|---|
| A small import adds support for more formats and a queue. Retrying an old job can overwrite a later correction. | Define which write takes precedence. Even with a single transaction per import, verify that replaying an old job after a correction preserves the corrected value. |
| The system checks an authorized directory, but opening the file can reach someone else’s directory. | Use the trusted tenant identity to determine which file to open. Apply the same restriction to jobs already in the queue. |
| Twenty jobs arrive per second while two finish, with a maximum wait of 30 seconds. | Acknowledge only jobs the service can reliably accept, and poll the original job ID. Verify rejection at capacity, the wait limit, and end-to-end response time. |
| The requirements allow resubmissions to overwrite data and require 1–500 rows per CSV file. | Accept the defined overwrite policy. Verify the row limits and whether two concurrent imports near the 2 MiB file limit meet the performance requirements. |

## Get started

Use a Codex environment that can run terminal commands and a signed-in Codex CLI. On Windows, complete Codex sandbox setup first.

1. [Download the ZIP](dist/arc-9.zip), extract it, and place the `arc9` folder in Codex’s skills directory. The default Windows location is `C:\Users\<username>\.codex\skills\`. If you set a different Codex data directory with `CODEX_HOME`, use its `skills` subdirectory.
2. On the next turn, invoke it in the current task discussion:

```text
$arc9 Review this proposal and identify any necessary changes.
```

The response explains the verdict, reasons and next steps, separating required fixes from questions that need verification. It follows the request’s language by default. You can specify a language or length.

You can also provide the full path to [SKILL.md](dist/skills/arc9/SKILL.md) and ask the model to read and use it. Keep the complete `arc9` folder, including `references`.

See the [maintenance instructions](MAINTENANCE.md) for rebuild and test commands.

## License

This project uses the [MIT License](LICENSE).
