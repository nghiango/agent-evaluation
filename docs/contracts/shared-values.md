# Shared values

- **Manifest** records schema version 1, input snapshots and digests, repository revisions, resolved environment, tool, agent, adapter, model and evaluator versions, execution order and seed. Retain immutable copies of referenced inputs. A run key is the tuple (experiment ID, task ID, variant ID, repetition starting at 1).
- **Budget** has positive integer `seconds` and optional nonnegative decimal `costUsd` per attempt. Use the tighter project and experiment limits. Reject unenforceable caps before dispatch. A missing price is never evidence of free execution.
- **Evidence** has an access-controlled URI, SHA-256 digest and media type. **Metric** has name, unit, value (number or null), source and optional reason, required for null. Record requested but absent metrics as null with a reason. Zero requires observation.
- **Error** has kind, code and sanitized message. Use `implementation` for demonstrated submission defects, `infrastructure` for unavailable dependencies or runtime, `evaluator` for broken verification and `agent` for adapter or agent faults. Preserve ambiguous causes as `unknown` with a limitation.

[All contracts](README.md)
