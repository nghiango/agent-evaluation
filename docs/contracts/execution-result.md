# ExecutionResult

**Input → output.** Normalize adapter events and runner observations into one immutable record consumed by verification.

Require `runKey`, `status` (completed, failed, timed_out, cancelled), `durationSeconds`, `artifacts`, `logs` (both evidence lists) and `telemetry` (metrics). Optional `exitCode?`, `error?` (required on failure). Validate nonnegative duration, matching key and evidence integrity. Quarantine corrupt outputs and record infrastructure failure.

Example — completed execution with a patch and null token count (provider unavailable) proceeds to independent checks.

[All contracts](README.md)

### Retained submission extension

For new attempts the artifacts list also references submission.json. Schema version 1 includes the original run key and configuration, task, applied guidance, effective prompt, source revision, runtime and runner identity. Available records include a UTF-8 starter map, a final replacement or deletion map, initial and final permission bits, and the reconstructed snapshot digest. Unavailable records state a reason. The local integrity index binds the original result and its evidence. A retrospective result links to the run key and original result digest and is never an ExecutionResult. See [retention](../retention.md).
