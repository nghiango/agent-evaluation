# Agent evaluation MVP

Run a paired software engineering task from a pinned local snapshot. The runner uses Python 3.10+ and the standard library for JSON, subprocesses, hashing and disposable directories. No package installation, Git checkout, container or model account is needed for the mock demo. Use a POSIX host. Tested with Python 3.15.1 on macOS.

## First real experiment on macOS

Use the [Spring product service launcher](spring-boot-product-service/README.md). It supports your local ChatGPT login in read-only response mode. Docker runs the verifier offline. The separate containerized-agent mode and its inference gateway are not needed for this experiment.

## Run locally

From this directory, use a fresh output path for each invocation.

```sh
python3 -B -m unittest -v
python3 -B evaluate.py sample smoke
cat smoke/report.md
```

The [sample task](sample/task.json) asks for integer quantity discounts. The baseline receives the pinned source. The guided variant also receives [AGENTS.md](sample/guidance/AGENTS.md). The prompt, starting revision, checks, permissions and deadline are identical. The [mock](sample/mock.json) writes the same predetermined patch for both. It tests the pipeline and cannot measure instruction effectiveness.

Read acceptance in the report. A successful runner exit means the report was written, even if a submission was rejected. Compare accepted attempts separately from check passes. One pair cannot establish a performance effect.

- `manifest.json` freezes input contents, versions, order and settings. Treat it as private.
- Each numbered directory contains stream lengths, known event types, execution metadata, verification evidence and a decision. Real runs keep a hash index alongside a restricted reconstructable patch when permitted. See [retention and replay](docs/retention.md). Null means deletion. Evidence URIs resolve relative to that directory.
- `report.json` pairs results by repetition. `report.md` links the decisions. Token totals sum reported input and output across completed turns. Cached input is not added again. Free-form streams and event payloads are withheld. Missing values are null. No cost estimate is inferred.

## Configure another project

Copy the [sample](sample/) outside the source being evaluated. Trust and review the case configuration and checker scripts as controller code. Never load those from an agent submission. The [architecture](docs/architecture.md) and [contracts](docs/contracts/README.md) describe the broader design.

1. Point `repository.location` at a clean, secret-free local directory relative to the case or an absolute path. Use UTF-8 regular files only, up to 1,000 files and 4 MB total. Exclude VCS metadata and generated dependencies. No symlinks, hard links, executable modes or empty directories are reproduced. Put mandatory policies in both variants. This comparison refuses an existing root AGENTS.md to avoid suppressing policy.
2. Pin both revision fields to the same content digest. For the sample, calculate it with

   ```sh
   python3 -B -c 'import evaluate as e; print("sha256:"+e.digest(e.dump(e.snapshot(e.Path("sample/source"))).encode()))'
   ```

3. Set project permissions and public allowed paths to the same exact file list. Keep private checks outside the source. Only final file changes are gated. Natural-language prohibitions are instructions, not runtime enforcement.
4. Bind each criterion to one versioned command. Keep a critical `["@scope"]` check. For trusted data-only checks use `["@data", "check.py", "behavior"]`. The frozen script runs on the host in isolated Python mode with a minimal environment, receives a JSON file map on stdin, and must print PASS (exit 0) or FAIL (exit 1). Never import or execute submitted code in this mode. The [sample checker](sample/check.py) interprets a limited arithmetic syntax against 30 cases. It is neither a general Python executor nor proof of correctness.
5. For build, lint, test or other commands use direct argument arrays and set `project.environment.image` to a trusted local Docker image pinned by digest, with `true` and required tools on PATH. Each command runs in a separate offline container with a fresh snapshot. Use a trusted entrypoint that detects absent tests, distinguishes assertion failures and protects scoring from submitted build hooks. Exit 0 means pass, 1 means confirmed failure, 125–127 or timeout indicate infrastructure issues, other exits indicate evaluator errors. Keep hidden answers outside containers running submitted code. Use external data checks for private comparisons.
6. Change `repetitions` and `seed` as needed. The smaller time budget limits agent execution. Each verification command gets the project timeout. This MVP supports one task and two context variants per run. Other experimental variables, skills, cost caps, threshold maps and separate tool or architecture declarations are unsupported. Encode mandatory checks in commands.

## Security preflight

Read the [local security checklist and execution requirements](docs/security-preflight.md) before using Codex. A local ChatGPT login alone does not authenticate a new container. Do not pass credentials into the agent or evaluation workspace.

```sh
python3 -B evaluate.py sample unused --preflight-only
```

This checks the configured mock plan without scheduling a run. It cannot verify Docker, Codex or provider access. Real plans probe their configured images and network before scheduling. Never use the data-only checker to run submitted code on the host.

## Repeatability and dataset expansion

See [Spring dataset v2.0](spring-boot-product-service/dataset/README.md) for the five pinned cases, offline controls, stage budgets and reporting commands. [aggregate.py](aggregate.py) reads existing runner evidence without executing submissions or changing decisions. Stages require separate authorization.

## Study review

See the [evaluator review, historical analysis and reproduction guide](docs/calibration/README.md).

See [recommended next steps](NEXT_STEPS.md) for independent review and replay checks.
