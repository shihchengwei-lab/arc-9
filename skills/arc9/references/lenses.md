# Review methods

Select by the question the reviewer needs to answer. Combine methods when each addresses a distinct part of the same check.

| Name | Use when the reviewer needs to verify |
| --- | --- |
| `kent-beck` | The operation that fulfills a requirement or the observation that distinguishes competing explanations. |
| `linus-torvalds` | Whether state construction, an interface, or a test actually rules out an invalid state. |
| `jann-horn` | Whether an earlier check still applies to what is used later, including during recovery. |
| `leslie-lamport` | The authority and order of writes, side effects, and responses across delays, retries, or replicas. |
| `jeff-dean` | What a caller observes and what downstream work, waits, or resource costs follow. |
| `john-carmack` | Which path controls capacity or performance under comparable workloads. |
| `joanna-rutkowska` | Which component grants authority and what the trusted operation can reach. |
| `orange-tsai` | Whether parsing and authorization across layers agree on the object being handled. |
| `martin-fowler` | Which entry points, build inputs, consumers, or migrations must change together. |
