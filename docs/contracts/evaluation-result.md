# EvaluationResult

**Input → output.** Reduce ExecutionResult and findings to one reportable attempt. Require `runKey`, `manifestRef`, `agent`, `model`, `executionStatus`, `findings`, `metrics`, `criticalFailures`, `evidence`, `acceptance`, `limitations` and `uncertainty`. Optional `errors?` records multiple causes.

Validate identities, units and criterion coverage. Apply in order:

1. Reject confirmed critical security, correctness or data integrity failures, failed mandatory checks or missed thresholds. Scores cannot override gates.
2. Mark incomplete execution, missing mandatory evidence, unresolved required checks or unavailable threshold metrics inconclusive. Record timeouts and cancellations separately.
3. Accept only completed runs satisfying all gates.

Preserve prior decisions when pending reviews resolve. Example — a completed submission with duplicate writes is rejected regardless of other passes.

[All contracts](README.md)
