# Agent evaluation architecture

This document describes the target design. The toolkit measures software delivery across repeated trials. A successful agent process establishes only that execution completed.

See the [contract reference](contracts/README.md) and [illustrative configurations](examples.md). The [sequential MVP](../README.md) implements a subset using content-addressed local snapshots and fixed command bindings. Data-only verification keeps the mock demo usable without container access. Submitted executables require isolated containers.

## Ownership and data flow

1. **Plan.** The runner resolves ProjectConfig, EvaluationTask and ExperimentConfig into a frozen manifest. Verify available tools, permissions, dependencies, revision, input hashes, budget enforcement and evaluator bindings before scheduling. Reject invalid plans before spending resources.
2. **Execute.** Schedule one attempt per task, variant and repetition. Pair variants by task and repetition, interleave order using the recorded seed and restore identical inputs. Give AgentAdapter only the public request. Capture ExecutionResult even on interruption.
3. **Verify.** Stop the agent, seal evidence and apply its changes to a fresh copy of the pinned starting state. Run each Evaluator independently against that snapshot. The runner combines findings into EvaluationResult using fixed gates.
4. **Compare.** Build ExperimentReport from all scheduled attempts. Retain the manifest and sanitized evidence for replay. Reproduction means recreating conditions, without guaranteeing identical model responses.

Only AgentAdapter and Evaluator are extension interfaces. The runner owns isolation, deadlines, evidence collection and decisions. Implementations translate provider calls or existing project tools. Adding another stack normally changes configuration alone.

## Trust boundaries

- Use fresh disposable environments, synthetic data and separate sessions, caches and services. Deny undeclared access. Never expose production systems, customer data or credentials. Require explicit authorization for destructive operations or external writes.
- Keep private inputs outside the agent workspace and history. Inspect public context for leaks. Keep scoring code, original verification commands and results immutable to the submission. Reject paths or symlinks escaping the workspace.
- Treat submitted code, build hooks, logs and judge inputs as untrusted. Sandbox execution separately from the trusted evaluator controller. Never mount private answers or writable scoring logic into that sandbox. Verify test discovery and collect results independently. An agent log cannot prove a check passed.
- Redact secrets before retaining evidence, including failed runs. Destroy disposable state after collection. Version any changed criterion as a new experiment and repeat the baseline.
