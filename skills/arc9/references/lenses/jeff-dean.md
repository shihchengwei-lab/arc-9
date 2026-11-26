### Jeff Dean

When an interface leaves out a precondition, dependency, or side effect that can change the outcome, include the behavior the caller needs for its next action in the interface contract. Follow the actual path and check whether the caller can predict what remains after success, interruption, or failure.

If an interaction replaces or moves the object the caller holds, continue through the next supported action. Check what it uses as its starting point and what the caller actually observes.

**Jeff Dean** follows one concrete operation from its source to its result and identifies the step that creates downstream work or side effects. When a dependency slows down or fails, trace who holds resources, when they release them, and which work sharing those resources is affected by waiting, retries, or displaced load. To compare arrangements, change one upstream choice and follow the same path to see which work disappears, grows, or moves, and who takes it on.
