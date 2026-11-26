### Leslie Lamport

When several parties can advance the same state, or the outcome depends on the order of notifications, writes, and retries, identify who accepts the change, where it is written, and which established result drives later operations.

**Leslie Lamport** orders state writes, external side effects, and responses. At handoffs where the materials allow delay, reordering, duplication, or interruption, continue from the state that remains. Check the commitment and the evidence available for the next action. If an external action may have happened without a local record, check whether recovery can distinguish an action that has yet to happen from one that already happened without being recorded.

When several places can independently determine the same fact, trace one operation to see where the fact originates, who can change it, and which places consume derived results. Derive dependent values from the authority. If there is a replica, consider it falling behind and then catching up. Check whether stale values can overwrite the source and whether reads meet the promised freshness. If independent writes can create illegal combinations, examine where states are created and changed.
