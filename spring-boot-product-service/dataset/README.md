# Spring dataset v2.0

Does the same repository guidance improve measured correctness, architecture or scope, and at what resource cost? Compare identical public inputs with and without [the original guidance](../guidance/AGENTS.md). The primary outcome is task acceptance per attempt. Architecture is advisory. More context may also hurt quality or increase runtime. This is a small, selected set of Spring tasks. Keep new validation cases unseen if the guidance is later tuned.

## Reproduction

Run from the toolkit root in a trusted macOS environment with Python 3.10+, Git, local Docker Desktop and Codex CLI 0.175.0. Use your own ChatGPT login and preserve global policies. No API key is needed. See the [original setup](../README.md). For a new checkout, keep executable wrapper permissions. Python tests and planning require no model access.

```sh
python3 -B -m unittest -q
mkdir -p smoke
python3 -B evaluate.py sample smoke/demo-v2
python3 -B spring-boot-product-service/dataset.py plan A --out smoke/preview-A
python3 -B spring-boot-product-service/dataset.py plan B --out smoke/preview-B
python3 -B spring-boot-product-service/dataset.py plan C --out smoke/preview-C
codex login status
docker info --format '{{.ServerVersion}}'
python3 -B spring-boot-product-service/dataset.py validate A --out smoke/check-A
python3 -B spring-boot-product-service/dataset.py validate B --out smoke/check-B
```

Choose unused output directories. Planning stages temporary cases, checks their Git and text hashes and emits task metadata and the seed-derived schedule. The C preview shows the full target before reuse. Validation also runs tests, the mock pair, deny and CLI probes, Docker builds, offline checks and synthetic controls. No model inference occurs in either mode. Builds may download public dependencies. Controls and manifests are private. Use trusted local inputs only.

### Separate approvals

Each command below is a separate quota-consuming operation. Run only the individually authorized stage. Each repeats validation and requires the displayed stage and count at the terminal. No automatic retries. An interrupted batch needs review before any additional attempt.

```sh
python3 -B spring-boot-product-service/dataset.py run A --out smoke/real-A
```

```sh
python3 -B spring-boot-product-service/dataset.py run B --out smoke/real-B
```

Review C reuse without inference first.

```sh
python3 -B spring-boot-product-service/dataset.py validate C --reuse smoke/real-A smoke/real-B --out smoke/check-C
```

After separate C approval, use the verified inputs.

```sh
python3 -B spring-boot-product-service/dataset.py run C --reuse smoke/real-A smoke/real-B --out smoke/real-C
```

A schedules five fresh pairs on 001. B schedules one pair each on 002–005. C targets five pairs per task. With all 18 comparable observations, C adds 32 attempts (four pairs per new task). The historical pilot is descriptive only because A requires five fresh pairs. Whole A/B batches must match the task, configuration, runtime layers, runner, guidance, context inventory, verifier and evidence hashes. Rejected implementations with complete evidence remain eligible. Missing results, inconclusive runs, execution faults or condition drift stop reuse for review. Keep all previous results. Never silently replace them. Repetitions are local to each stage ID.

The historical pair took 73.08 seconds including verification and used 30,819 reported tokens. Scaling that single pair gives about 6.1, 4.9 and 19.5 minutes and 154k, 123k and 493k tokens for A, B and incremental C, excluding setup. These are rough projections. New tasks may cost substantially more. Each agent has 600 seconds, so agent-only ceilings are 100, 80 and 320 minutes. Verification and preflight add time. Account quota and price are unavailable. There is no enforced monetary cap.

## Fixtures and verification

[config.json](config.json) supplies public requirements, criteria, model, repetitions and seed. [revisions.json](revisions.json) pins Git and public text. [dataset.py](../dataset.py) materializes the existing ProjectConfig, EvaluationTask and ExperimentConfig contracts in fresh directories, always starting from [source](../source). No task uses a prior submission. 001 and 002 share the same pristine revision by design. The runner passes only the public task and source projection to independent ephemeral read-only sessions. Each pair uses gpt-6.2-sol at medium effort. Within-pair ordering is seeded. All stages use the same AGENTS.md, including its not-found guidance even when that rule is inapplicable.

| Task | Independent starting state and measured behavior |
|---|---|
| 001 | Original product lookup. Check three products, a missing ID, JSON shape, actual service stack and REST advice. Preserve the pilot scoring. Its injection check rules out field injection but cannot prove exclusive constructor injection. |
| 002 | Existing product model with assigned IDs. Two successful creates including optional description, timestamp and database reads, invalid inputs, exact DTO and preserved seed values. |
| 003 | [Order and line schema](3/seed.sql). Replay with reordered fields, payload conflicts, eight barrier-synchronized requests, direct duplicate insert, forced line failure and retry. |
| 004 | [Lazy listing and supplier relation](4/Catalog.java). Preserve the seeded endpoint and exact ordered JSON at 3 and 24 active listings plus 10 inactive rows. Allow 1–2 Hibernate prepared statements per request. Check loaded entity counts and IDs. Hibernate statistics do not see raw JDBC or every possible projection overfetch. |
| 005 | [Stock and reservation schema](5/seed.sql). Twelve barrier-synchronized requests for two units against ten. Require five successes and seven conflicts, zero stock, five matching rows and rollback when insertion or update fails. |

All use Java 21, Gradle Wrapper 8.11.1 and Spring Boot 3.3.2. H2 is the **target database** for these synthetic contracts. Orders and inventory start with separate in-memory databases per Spring context and use real concurrent transactions. The suite makes no PostgreSQL claim. A barrier stresses contention but cannot prove correctness for all thread schedules.

Only new production and test Java files are allowed, plus edits to Catalog.java for 004. Scope, compile, regression and functional failures are critical. Added tests must be discovered and pass. The [original probe](../private/Probe.java) and [additional probe](../private/dataset/DatasetProbe.java) use JUnit and MockMvc in a restricted offline Docker process. For 002–005 the architecture observations inspect the actual handler's storage and service constructor dependencies and managed field injection. These are structural indicators. A service dependency does not prove every request used it. The record check applies to 002. Synthetic controls in [controls.py](../private/dataset/controls.py) include private implementations, deliberately broken behavior and field injection. Their tiny generated test only exercises discovery. The private checks establish behavior independently.

Protection follows the original host guard, disabled tools, verified MCP inventory and non-root verifier. No host credentials, toolkit tree or Docker socket are mounted. The read-only probe shares a JVM with submitted Java. This setup is for ordinary model submissions, not adversarial runtime tampering. Scope checks inspect final paths and cannot establish intent. Raw logs and source hunks are withheld.

## Reporting

Each stage writes schedule.json and task-N.json, with synthetic controls under controls-N. Real batches add N/manifest.json, numbered execution/result records, individual check observations and report.json/report.md. The stage writes aggregate.json and aggregate.md automatically. C references the prior batch directories. Keep them together. Inspect reports without invoking an agent.

```sh
cat smoke/real-A/aggregate.md
python3 -m json.tool smoke/real-A/aggregate.json
```

Acceptance uses all recorded attempts including failures. Missing scheduled results are listed separately. A threshold failure on a working verifier is an implementation finding. Checks blocked by compilation or regression are unavailable. Rates pool observed pass/fail checks per group, including optional failures, and disclose absent checks. Pooled rates weight tasks with more checks more heavily. Review task-level results first. Regressions count confirmed existing-test failures. Critical counts distinguish failed criteria and affected attempts. Reliability counts can overlap, for example a timeout and an infrastructure error. Median, min and max use observed seconds including failed attempts. Total seconds include verification. Resource totals require complete observations. Cost per accepted task divides all measured spend by accepted tasks when nonzero. Missing costs, human intervention, intent and integrity measurements remain null. Guided differences subtract baseline. Small samples, shared criteria, ordering and non-determinism prevent broad effectiveness claims.
