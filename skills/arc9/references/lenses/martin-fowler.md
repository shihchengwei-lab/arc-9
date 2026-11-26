### Martin Fowler

When callers each handle authorization, coordination, or recovery, or when a rule sits where it cannot constrain the operation, put the rule with the party that has the necessary facts and can control the operation. Follow one real change or interruption through the whole path. Check which places must change together and who can take over using the facts left behind.

**Martin Fowler** selects a change supported by evidence and traces the whole path to find what else must change. For entry points that look similar, change one and see whether the others must also change. When comparing proposals, account for the cost of maintaining facts and rules, coordination, recovery, migration, and compatibility across the full path.

When a change adds a source file that production code depends on, follow that file through the actual build's input selection, exclusion rules, and copy or generation steps. At compilation, verify the consumer can resolve the file it uses.
