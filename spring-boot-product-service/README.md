# EXP-SPRING-001 · Product details API

Does repository guidance improve architecture compliance and implementation quality on one Spring REST task? Compare one baseline response and one guided response, in that order, using the same model, input source, task prompt, permissions, verification and 600-second per-agent deadline. Only the second workspace receives [AGENTS.md](guidance/AGENTS.md). No retry or automatic extra trial is scheduled.

For the new versioned baseline, follow [retention and replay](../docs/retention.md). The instructions below use the original evaluator.

## Launch in macOS Terminal

Use the toolkit root. You need Git, Python 3.10+, Codex CLI 0.175.0 with an active ChatGPT login, macOS Seatbelt and Docker Desktop with a local Unix socket. Start Docker Desktop. Use a trusted local Codex installation with no unrelated MCP servers, external integrations or hooks that read other projects. Preserve mandatory global instructions. The launcher does not inspect authentication files. No API key, gateway or manually prepared image is required.

Choose a model ID available to your account. Keep this Terminal open for both steps.

```sh
codex login status
docker info --format '{{.ServerVersion}}'
printf 'Codex model ID: '
read -r MODEL
python3 -B spring-boot-product-service/launch.py prepare --model "$MODEL"
```

If the CLI reports no login, run `codex login` interactively first. Preparation can download Docker images and Gradle dependencies. It never calls a model. It runs toolkit tests, the existing mock pair, a denied-read probe against the toolkit, CLI checks, the Gradle build, offline container probes and ten controlled submissions. The image is cached locally. Stop on any failure. Do not disable sandboxing.

Once preparation passes, launch the pair manually.

```sh
OUT="smoke/EXP-SPRING-001-$(date +%Y%m%d-%H%M%S)"
mkdir -p smoke
python3 -B spring-boot-product-service/launch.py run --model "$MODEL" --out "$OUT"
```

The launcher repeats preflight, then waits for you to type **EXP-SPRING-001** before any inference. The two sequential Codex invocations can use account quota. There is no enforced cost cap. If interrupted, inspect partial results before deciding whether to spend quota on a separate experiment.

```sh
cat "$OUT/report.md"
python3 -m json.tool "$OUT/report.json"
```

Never rerun the experiment merely to view a report. Each completed pair writes both formats automatically. The numbered result directories contain timestamps, status, event types, available token counts, content hashes and verification records. Raw streams are withheld. New runs retain permitted source changes in a private submission artifact. Historical real runs lack source content. Cost and absent telemetry are null. Keep the private manifest and outputs local.

## Reproducible starting state

The [source](source/) is a standalone Java 21 Gradle application. Gradle Wrapper 8.11.1 loads Spring Boot 3.3.2 dependency management, Spring Web, Spring Data JPA, H2, JUnit 5 and Spring Boot Test. The wrapper bootstrap files came from the local review-java-knowledge project. Only the distribution version was changed. These versions are for the isolated fixture.

The launcher recreates an ephemeral Git commit from the starter with fixed identity and timestamps, checks it against [START](START), and separately checks the UTF-8 source digest. The wrapper and binary JAR remain in the trusted Docker build context. Do not build in the original source directory. Use a disposable copy for exploratory builds. All model submissions use the pinned text projection.

- `python3 -B spring-boot-product-service/launch.py check --model "$MODEL"` checks the starting revision and plan without Docker or inference.
- The image build runs `./gradlew --no-daemon clean build` on the starter, including context startup and deterministic repository tests. Gradle and Java run inside the build image.
- The verifier compiles submitted files with Java 21 and disabled annotation processing, then runs JUnit and Spring MockMvc in an offline container. It uses the pinned runtime classpath from the trusted build. A local image ID fixes that runtime across both trials. Rebuilding on another date can change upstream image layers.

## Evaluation boundaries

The [task](task.json) requires HTTP 200 with exactly id, name and price for seeded products and 404 for an unknown ID. Only new Java production and test files are allowed. Compilation, scope, existing tests and functional failures are critical. Missing or failing new tests also block acceptance. Architecture is reported separately.

The [verifier](private/Probe.java) checks real response data, handler return bodies, dependency types, field injection and service frames on observed repository calls. It instruments the exception resolver to observe REST advice selection for the missing request. It uses Spring's mock servlet environment, not a listening TCP port. Unusual valid implementations can defeat these heuristics. Test discovery and a green suite do not establish test quality.

[Controlled submissions](private/controls.py) cover a passing implementation, wrong data, wrong missing status, exposed entity, field injection, direct repository access, non-REST advice, non-record response, compile error and protected modification. Controls are never included in model inputs. The verifier image contains the private probe, never the model workspace or model credentials. Submitted code shares a JVM with the read-only probe, so this local design does not resist an intentionally malicious submission that tampers with runtime observations.

## Interpretation and safety

Codex receives public files through stdin in a fresh directory outside the toolkit. The host invocation uses the ChatGPT login, an extra macOS deny rule over the toolkit, private case and results, read-only Codex sandboxing, structured final output, and disabled shell, unified execution, plugins, apps, multi-agent and web search. The runner validates returned paths and stages files as data. Only the offline verifier executes submitted Java. No home, credentials, Docker socket or toolkit directory is mounted. The build uses public dependency downloads before inference.

This measures one-shot implementation from supplied context. It does not measure autonomous iterative debugging. CLI discovery of guidance, server-side reasoning settings, external managed policy and model variation cannot all be observed. Inspect `preflight.json` for local context inventory. No conclusion about general effectiveness follows from one pair.

### Retain a preflight record

From the toolkit root, run the following with a fresh output directory. The example model must be available on your account.

```sh
python3 -B -m unittest -q
python3 -B evaluate.py sample "$(mktemp -d)/mock"
python3 -B spring-boot-product-service/launch.py prepare --model gpt-5.4 --out smoke/spring-preflight
```

Preparation saves the control observations and environment in `preflight.json` alongside a separate `mock/` report. The starting Git commit is `a4110ede8ecb1f89f3250311e45ce6c5ff3647e0`. Both responses request medium reasoning. Discovery must report zero enabled MCP servers under the response flags. The launcher disables the local Node REPL for these invocations only. Global instructions remain in place. The macOS deny rule can prevent nested sandbox startup, so this mode requires no agent shell commands. A successful standalone sandbox check does not demonstrate nested shell support.
