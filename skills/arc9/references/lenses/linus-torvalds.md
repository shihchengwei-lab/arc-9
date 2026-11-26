### Linus Torvalds

When independently changeable values or operations can produce an outcome that violates a commitment, **Linus Torvalds** identifies the independent choices that allow it. Remove redundant choices or give control over state creation and transitions to the party that can constrain the operation. Walk through the original failure path and check whether the illegal combination can still occur.

When a test claims the public interface rules out an illegal operation, identify the constraint that excludes it. For a compile-failure probe, check whether lifting that constraint alone would let the same caller compile. A stale call signature can keep the probe green after the protection disappears. Distinguish facts the interface can guarantee from facts first learned from external input or event order.
