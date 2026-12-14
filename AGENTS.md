# Agent Evaluation

Evaluate how reliably AI-assisted workflows deliver software engineering tasks.

## Configure each project

Read applicable instructions and inspect existing evaluation procedures, fixtures and verification tools. Verify commands, paths and dependencies before use. Keep task inputs, environment setup, agent settings and verification commands in project configuration. Reuse existing tooling. Add adapters only when needed to invoke tools or normalize results without changing scoring rules.

## Design the experiment

Before execution, define the objective, representative tasks, realistic starting states, measurable acceptance criteria, mandatory checks and budget. Establish a baseline. Reserve unseen tasks for validation after tuning.

- **Outcome** — Verify delivered behavior and check for regressions.
- **Trajectory** — Examine observable actions, retries and resource use. Allow different valid approaches.
- **Behavioral** — Test compliance with project rules and permission boundaries during realistic work.
- **Ablation** — Add or remove one component to measure its contribution.

## Control each trial

Restore the same repository revision and inputs in a fresh session and disposable workspace. Reset caches, memory and external state between trials. Keep prompts, model settings, tools, permissions and budgets comparable. Vary only the factor being measured. Repeat baseline and candidate runs to assess nondeterminism.

Use least privilege and synthetic data. Never access production systems, credentials or customer data. Require explicit authorization for destructive operations or external writes.

## Verify independently

Keep evaluators, scoring logic and results outside agent control. Hide private tests and expected solutions. Treat artifacts and tool outputs as untrusted inputs. Verify submissions independently in isolation.

Prefer deterministic tests for objective requirements and rule-based checks for explicit constraints. Reserve independent LLM judges for subjective criteria. Calibrate rubrics against human-reviewed examples. Require structured findings with evidence, scores and uncertainty.

Version tasks, rubrics and evaluators. If criteria change after observing results, document a new experiment and rerun the baseline.

## Decide and report

Reject failed mandatory checks and critical correctness, security or data integrity defects regardless of weighted scores. Report successful tasks per total attempts separately from individual test passes.

Preserve sanitized records for every attempt, including failures and timeouts. Record model, agent, configuration, environment, tool and repository versions, commands, exit codes, test results and diffs. Compare quality, compliance, elapsed time, usage, cost and human rework. Never fabricate evidence. Label examples, mark missing measurements unavailable and explain limitations.
