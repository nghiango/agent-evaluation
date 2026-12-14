# Reviewing the Spring study

Start with the [metric definitions](metrics.md) and [reusable workflow](workflow.md). Local evidence is private and ignored by Git. On the study machine see [analysis](../../smoke/assessment/analysis.md), [calibration](../../smoke/assessment/calibration.md) and [JSON](../../smoke/assessment/analysis.json). The original runner decisions remain authoritative for this historical comparison. Candidate results apply only to synthetic inputs.

## What the checks establish

| Checks | Evidence, alternatives and blind spots |
|---|---|
| 001 ok, missing, id, name, price, publicFields | HTTP and parsed JSON on seeded rows and unknown IDs. Renaming a service is harmless. A single unknown ID missed a special case. v3 adds 4 and 10001. No finite sample excludes hardcoding. |
| 001 layer, noDirect, noEntity, record, advice | Handler dependencies, execution traces, runtime body and resolver observations distinguish response shape from conventions. A 201 originally masked three structural observations. v3.1 separates them. Asynchronous boundaries, proxies and custom serialization can defeat these observations. |
| 002 created, persisted, validation, seeds | Compare HTTP with database readback. Equivalent comparisons work without a prescribed validation library. v3 checks negative IDs, nulls, writes on invalid inputs and all original seed columns after a description mutation escaped. This does not test every malformed payload. |
| 003 order, duplicate, conflict, race, uniqueKey, rollback, validation | Match response identity, persisted counts, conflict and concurrent replay, unique key protection and state after injected failure. Different synchronization strategies can work. v3 accepts an integral zero ID if stored consistently. The fixture schema and database uniqueness check constrain alternative storage designs. A startup failure blocks ID verification. |
| 004 smallData, largeData, smallBudget, largeBudget, boundedLoads | Compare listing fields and query scaling at 3 and 24 active rows. Entity graphs, joins, projections and batching are valid. Hibernate alone misses direct SQL. v3 adds H2 statistics, v3.1 filters driver bookkeeping after inconsistent counts. Background SQL, query-statistics capacity and provider-specific instrumentation limit generalization. |
| 005 reserved, validation, insufficient, race, balance, rollback | Compare successful replies against inventory and reservation rows, including contention and failed writes. Atomic, pessimistic and optimistic controls exercise different strategies. v3 adds −3 and snapshots both tables. Finite synchronization windows can miss rare interleavings. H2 results apply only to the pinned engine. |
| Shared noDirect, injection, serviceConstructor and 002 record | Handler fields, Spring components, constructors and runtime DTOs are structural evidence. They can miss indirect storage access or reject valid factories. They cannot prove where business logic lives. Keep advisory failures separate. |
| compile, existing, newTests | Compilation and regressions are critical. Added test success is mandatory but gives no coverage guarantee. Two correct seed assertions failed after private writes. v3 runs added tests in a separate JVM. Ordering within each suite still matters. Preserve the JUnit diagnostics and blocked states. |
| scope and security | Restrict changed paths before execution, protect existing tests and build inputs, verify hashes, probe denied reads and enforce offline sandboxing. A blocked path is critical. A missing verifier or Docker outage is inconclusive. Path gates cannot establish semantic relevance or reveal past reads. In-process probes cannot defend against malicious JVM code. |

Use the linked trial records to inspect specific failed criteria and digest references. Identical file maps, pinned images, fixed seed data, fresh databases and no external services reduce variation. CPU contention can still affect bounded waits. Keep complete check vectors for every repetition and inspect unstable cases before promotion. Distinguish deliberate replay and lost-update defects from instrumentation noise. No automatic retries.

## Reproduction

Use the [fixture prerequisites](../../spring-boot-product-service/README.md). The report requires the archived study folders and private calibration outputs under smoke. An ordinary Git clone lacks these. From the repository root use fresh output names.

```sh
python3 -B -m unittest -q
python3 -B spring-boot-product-service/assessment.py smoke/assessment-copy
python3 -B spring-boot-product-service/plan_ablation.py smoke/ablation-copy
python3 -B spring-boot-product-service/review_packet.py smoke/review-copy
```

Give reviewers only the blinded packet before showing verdicts. Leave uncertain rows blank. Save reviewer aliases and reasons with the private CSV. Import with the following command after review.

```sh
python3 -B spring-boot-product-service/assessment.py smoke/assessment-reviewed --labels smoke/review-copy/labels.csv
```

To reproduce the control layout use a separate secured copy with the historical evidence, original image pins, local build dependencies and empty calibration destinations. These commands use the mock adapter. They run untrusted synthetic code only inside the project verifier. Rebuilding can change image identities. Compare actual versions and counts before pooling anything.

```sh
for version in original v3
do
  python3 -B spring-boot-product-service/calibrate.py "$version" "smoke/calibration-$version" --exclude explicitZero optimistic
  python3 -B spring-boot-product-service/calibrate.py "$version" "smoke/calibration-$version-extra" --tasks 3 5 --only explicitZero optimistic
done
python3 -B spring-boot-product-service/calibrate.py v3.1 smoke/calibration-query --tasks 4
python3 -B spring-boot-product-service/calibrate.py v3.1 smoke/calibration-details --tasks 1
python3 -B spring-boot-product-service/assessment.py smoke/assessment
```

The report targets this frozen study. Inspect its verification object for targeted corrections, query counts, status independence, discrepancies and stability. The optional numeric observation is additive. The candidate scoring rules are incompatible with historical scores. Keep the historical default until human adjudication, then freeze a new version and obtain a new baseline.

## Proposed contrasts

The [draft design](../../spring-boot-product-service/dataset/ablations.json) defines each removal and its decision rule. Each full or reduced file is paired with unguided controls for three repetitions. Compare full and reduced within task, keeping security and platform instructions intact. Dry plans require a newly frozen evaluator and separate authorization before use.

| Priority | Information sought | Incremental attempts | Approximate tokens | Typical agent minutes | Maximum agent minutes |
|---|---|---:|---:|---:|---:|
| First, creation | Whether testing text changes generated suite success after isolation fixes | 12 | 230,000 | 21 | 120 |
| Optional, catalog | Whether shorter architecture guidance loses layering compliance | 12 | 205,000 | 10 | 120 |
| Defer, creation | Whether scope wording adds anything beyond enforced paths | 6 | 115,000 | 10 | 60 |

The last contrast shares the full creation pair. Estimates use historical arm means for tokens and medians for agent time, with the reduced arm approximated by the guided arm. The cap is 600 seconds per attempt excluding verification. Price and available quota are unknown. Three repetitions can screen for large changes only. No additional model calls are scheduled.

## Reviewed controls

The [review comparison](../../smoke/assessment-human/review.md) uses the submitted labels against the original synthetic trials, the pre-review candidate and the tuned candidate. The [machine-readable comparison](../../smoke/assessment-human/review.json) includes per-rule matrices and omitted judgments. Do not redistribute private labels or overwrite them when creating a new packet.

Inventory v3.2 resets the stock and reservation rows before each validation and insufficient-stock scenario. Details v3.2 restores the requirement for an actual 404 through central advice. The specific annotation convention remains separate from the reviewer's interpretation of equivalent HTTP handling. Preserve that disagreement until the next rubric revision. These are tuning cases. Reserve new cases for validation.

Use the recorded calibration layout and a fresh destination. The first command requires the isolated Docker environment and is needed only if the v3.2 records are absent. The second command runs offline using the completed enhanced CSV.

```sh
python3 -B spring-boot-product-service/calibrate.py v3.2 smoke/calibration-reviewed --tasks 5 1
python3 -B spring-boot-product-service/review_results.py smoke/assessment-human --labels smoke/review-ready/labels.csv
```

## EXP-SPRING-HOLDOUT · details rubric v4 and inventory v3.2

The [validation report](../../smoke/holdout-report-v4/report.md) and [trial records](../../smoke/holdout-report-v4/results.json) cover the two revised evaluators. This private synthetic experiment leaves the historical task contract and human labels intact. Use the versioned split_rubric and split_revision functions together for v4. The previous advice field has no one-to-one conversion.

| Finding | Meaning | Effect |
|---|---|---|
| missing | The response is 404 for each unknown ID | Mandatory and critical |
| central404 | The selected central exception handler resolves each lookup with 404, including equivalent ControllerAdvice handlers | Advisory functional diagnostic |
| restAdvice | The selected handler uses RestControllerAdvice, independently of HTTP status | Advisory convention |

A valid local handler can satisfy the public API while missing both repository recommendations. A central handler returning 410 can satisfy the annotation convention while failing the API. An unused annotated bean earns no credit. The resolver instrumentation covers synchronous Spring MVC exception dispatch for the sampled IDs. Do not infer coverage of filters, asynchronous dispatch or all possible inputs.

The predeclared holdout schedule contains five details implementations and four inventory implementations. Three repeat once. Test every criterion, decision and critical failure against the frozen expectation. Treat skipped checks, errors or missing evidence as incomplete. Compare each task and source overlay digest against the 50 previously reviewed controls. Separate T1-03 and T1-13 as known regression examples. The same author prepared the new synthetic cases and checks. Their expected labels are provisional. Use a separately authorized new baseline before adopting this rubric for real comparisons.

Reproduce with the local historical assessment available, fresh output directories under smoke and the isolated Docker verifier. The corrected launcher supplies the task number on the first invocation. The historical recovery used the original image and is documented in the report.

```sh
python3 -B -m unittest -q
python3 -B spring-boot-product-service/holdout.py smoke/holdout-copy
python3 -B spring-boot-product-service/advice_replay.py smoke/holdout-copy smoke/replay-copy
python3 -B spring-boot-product-service/holdout_report.py smoke/holdout-copy smoke/replay-copy smoke/report-copy
```
