# Local security preflight

**Earlier review of the containerized agent path.** The [Spring launcher](../spring-boot-product-service/README.md) uses a separate read-only host response mode with offline Docker verification. Its live preflight must pass in Terminal. The gateway requirements below apply only when running Codex itself in Docker.

 This review covers the trusted local runner and synthetic mock fixture. No model was invoked. A check on command arguments does not establish that the runtime enforced them.

## Threat model

One developer controls the machine, configuration, images, evaluator scripts and deterministic public inputs. Assume submitted code, build hooks, stdout and file names are untrusted. Protect host files, scoring rules, credentials and the other trial. Only a disposable copy may be written. No production inputs, customer data, host login mounts or Docker socket mounts. Separate OS accounts for each trial, cluster scheduling and a production secrets service are unnecessary here. Neither a private directory nor Git prevents reads by another process of the same user.

## Checks and evidence

The current local evidence is under `smoke/security/` (ignored). Test names below refer to `test_evaluate.py`. Pass applies only to the scope named in each row.

| ID | Expected condition | Status and observation | Cause, impact and action |
|---|---|---|---|
| SEC-01 | Each trial starts clean and private | **Pass, mock**. `test_comparison_and_isolation` and `test_private_workspace_and_cleanup` observed distinct paths, identical starting source, different guidance and mode 0700 | Existing disposable directories prevent accidental reuse. Keep them separate from results. |
| SEC-02 | Original code and fixture unchanged | **Pass, mock**. `integrity.json` matches 28 before/after hashes excluding Git metadata, caches and smoke output. All 12 referenced evidence hashes matched | No Git HEAD existed. Content checks avoid depending on an empty Git diff. Repeat for the real fixture. |
| SEC-03 | Scoring stays independent | **Pass, mock**. Public request omitted private checks. A submitted check.py was rejected by the critical scope gate. `test_checker_cannot_be_in_source` rejects a misplaced checker | Missing input guard fixed. A copied answer in public files still requires manual review. |
| SEC-04 | No credential inheritance by model tools or generated code | **Pass, launch policy**. Synthetic variables absent from child and Docker launch environment. Only HOME=/tmp is passed explicitly to containers. See `test_no_credentials_in_child` and `test_container_policy` | Previously the agent container received CODEX_API_KEY. This was an exposure path, with no observed secret disclosure. Removed forwarding and the key requirement. Audit image contents separately. |
| SEC-05 | No sensitive stream content persisted | **Pass, tested streams**. A synthetic Bearer value survived the old masker. `test_sensitive_streams` now finds neither sentinel in any result file | Confirmed logging defect. Withhold stream bodies and event payloads, keep lengths and known event types, disable Docker log storage. Real change bodies become hashes. Use only reviewed synthetic inputs and non-sensitive filenames. This is not universal secret detection. |
| SEC-06 | Deadlines and safe cleanup | **Pass, local**. `test_timeout` and `test_timeout_cleanup` interrupted sleeping processes and removed temporary directories. Simulated cleanup uncertainty stopped the second run | Process groups enforce ordinary subprocess timeouts. Abort scheduling on uncertain Docker removal. Live daemon cleanup remains unverified. |
| SEC-07 | Local isolation runtime available | **Fail, environment**. `docker.txt` shows Docker exit 1, permission denied on the desktop-linux Unix socket. No podman, colima, limactl, orb or finch executable found | This process cannot use Docker. Daemon state beyond the access denial is unknown. Run from an authorized local terminal with a working daemon. Do not change socket permissions. |
| SEC-08 | Native sandbox can start | **Fail, environment**. `codex-sandbox.txt` and `macos.txt` both show exit 71, sandbox_apply operation not permitted | Nested Seatbelt was refused. The precise enforcing policy is unknown. No local host fallback. A working Linux container sandbox can replace this route. |
| SEC-09 | Authentication outside submitted code | **Pass, host login only**. `codex login status` reported ChatGPT login. **Unverified, real adapter**. No isolated authentication transport verified | Host login is not a supported credential handoff into a fresh container. Do not copy login files. Use an already available, reviewed local inference relay or leave real execution blocked. |
| SEC-10 | Only a disposable workspace mounted, non-root offline verification | **Unverified, runtime**. `test_container_policy` checks one mount, disabled network, dropped capabilities, no new privileges, read-only root and non-root UID. `test_preflight_probe_failure_before_dispatch` blocks scheduling | Existing Docker controls cannot be exercised here. Probe both images and verify host canaries are inaccessible before real use. |
| SEC-11 | Only necessary inference traffic | **Unverified, runtime**. `test_network_restrictions` rejects external bridges, wrong drivers and wrong peer counts | A network name alone previously passed. An internal bridge limits routing but cannot prove peer identity or policy. Verify the sole peer, host firewall, absence of other reachable services and model-tool network denial manually. |
| SEC-12 | Hidden files, credentials, integrity and cleanup protected under live execution | **Unverified**. Neither runtime could launch. No real agent, generated Java or private Spring tests ran | Test denied reads/writes using synthetic canaries, timeout a harmless container and verify removal. An unavailable evaluator is infrastructure failure. Never score it as agent failure. |

## Recheck without model calls

```sh
python3 -B -m unittest -v
python3 -B evaluate.py sample unused --preflight-only
python3 -B evaluate.py sample "$(mktemp -d)/paired"
codex --version
codex login status
codex sandbox -- /usr/bin/true
docker info --format '{{.ServerVersion}}'
```

The mock plan cannot verify container protections. The current sample evaluates integer pricing, not Spring Boot. Its mock reports provide no evidence of real agent performance.

## Minimal real-run environment

1. Use Docker from a non-root user on a trusted local Unix socket. Prepare separate reviewed, digest-pinned local images. Include POSIX shell, id, grep, ls, touch and true for probes. The verifier needs Java 21, offline Gradle dependencies and trusted commands. Keep expected results and final scoring outside any process controlled by submitted code. The agent needs Codex 0.175.0 with working native sandbox and the mandatory policies. Bake no credentials or private evaluators into either image.
2. The only host bind is the fresh /work directory. Both containers have a read-only root, private temporary storage, dropped capabilities, no privilege escalation and resource limits. Verify offline compilation with the 1 GiB memory limit and 128 MiB temporary filesystem. No external networking is permitted for verification.
3. The current safe transport requires a dedicated internal Docker bridge with one independently reviewed local inference gateway. Configure the agent image to use that endpoint without credentials in the container. Only the external trusted peer can authenticate upstream. Restrict it to inference, deny arbitrary proxying and check that generated commands cannot use it. The toolkit does not supply a gateway or verify its identity. If this setup is unavailable, stop. Do not mount host credentials, supply an API key to the agent or disable sandboxing.
4. Test without model calls first. Place synthetic markers outside the bind, including one next to private checks. Confirm a harmless probe inside both images cannot read them, write outside permitted storage, access Docker or reach unnecessary services. Confirm timeout cleanup by checking the daemon for leftover evaluation containers. Review trusted images for hidden volumes, credentials, inherited configuration and unintended access.

## Spring experiment

Follow the [Spring fixture instructions](../spring-boot-product-service/README.md). Use its launcher to stage the text snapshot separately from the pinned Gradle build and to run the private controls. The original generic CLI does not perform those fixture-specific checks.
