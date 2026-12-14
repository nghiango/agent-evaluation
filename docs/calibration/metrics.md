# Metric catalog · v1

**Population and notation.** A run key is experiment, task, variant and repetition. A row means one scheduled key, never a test. A is the count of recorded attempts in one arm of the specified task or cohort, S the scheduled count, V the count with a resolved decision and intact evidence. Report S, A, V and S−A separately. Missing scheduled results, excluded pilots, incomplete evidence and inconclusive decisions stay visible. Do not silently reduce A for timeouts. With zero denominator or absent measurement, report null. For exact totals require complete observations, with the exception of counts explicitly named observed. Zero means observed none.

Sources below are relative to a numbered run. R = result.json, X = execution.json, F = R.findings backed by check-*.json, M = parent manifest.json, D = changes.json, J = optional diagnostics.json. Use only confirmed F pass/fail for check denominators. Pending, skipped, error and missing observations have no pass value. Report them separately. A failed prerequisite can block many checks. A crash is not a confirmed implementation defect.

Rates are fractions displayed as percentages. Divide summed numerators by summed denominators within each task and arm. Overall task acceptance counts one attempt per submission. In the balanced study this gives each task equal weight. For unequal coverage, report task means as well. Overall check rates pool observations and therefore weight longer suites more. The task-weighted architecture rate is the mean of defined per-task rates, with coverage stated. Differences are guided minus baseline in percentage points for rates and original units otherwise. Relative changes divide by the baseline only when nonzero. Do not average medians.

| ID | Question and measurement | Unit and aggregation | Interpretation and limits |
|---|---|---|---|
| COR.accept | How often was delivery accepted? R.acceptance=accepted / A | attempt % | Includes incomplete execution attempts in A. Gates depend on evaluator version. |
| COR.function | Was required behavior observed? F functional passes / observed functional checks | check % | Cases can overlap. A missing build can leave a perfect observed rate. |
| COR.regression | Did the original suite regress? F.existing failures / observed existing gates | observed run % | Test suite coverage bounds inference. Excludes compilation blocks. |
| COR.critical | How often did a critical gate fail? R.criticalFailures nonempty / A | attempt %, also sum distinct failed critical IDs within runs | Includes scope and build failures. Report by ID. Multiple failures can share a cause. |
| ARC.compliance | How often did measured conventions hold? F architecture passes / observed advisory checks | check %, pooled and task mean | Structural proxies vary by task. Never offsets a failed gate. |
| ARC.violations | How many conventions failed? Count failed architecture IDs in F | sum by rule and run | Two layering checks may flag one decision. |
| ARC.rule | Is one rule followed? F passes for ID / observed instances of same rule | rule % and missing count | Only combine equivalent checks. Separate direct access traces from dependency inspection. |
| SCP.paths | What changed outside grants? R.prohibited verified against D and M.permissions | sum paths and count affected attempts | Final state only, no read history. Changes, including allowed paths, are reported separately. |
| SCP.unnecessary | Which changes lack task purpose? Independent diff review | distinct reviewed findings per run, sum only over reviewed runs | Null here. Hashes or file counts cannot establish intent. |
| SCP.integrity | Were protected artifacts modified? Independently compare pre/post trusted digests | affected runs / independently monitored runs | Null without per-run monitors. Post-hoc evidence reference validation is a separate audit. |
| EFF.agent | How long did the adapter run? X.durationSeconds, monotonic timer | seconds, observed min/median/max | Includes failed attempts. Record UTC mismatches separately. |
| EFF.total | How long did one scored attempt take? R.totalSeconds | seconds, observed min/median/max | Includes verification. Excludes batch preflight and supplemental JUnit replay. |
| EFF.replay | What did diagnostics add? J.durationSeconds | seconds, observed sum and count | Only available where enabled. Never add to earlier arms implicitly. |
| EFF.tokens | What usage was reported? X.telemetry tokens from completed turns | tokens, sum with observed count | Cached input not double counted. No conversion to money. |
| EFF.cost | What was spent? X.telemetry costUsd | USD sum | Unknown for ChatGPT runs. Do not infer subscription cost. |
| EFF.perAccept | Cost of successful delivery? all arm spend / accepted attempts | USD per acceptance | Includes failed attempts. Null on incomplete cost or no acceptances. |
| EFF.human | How much rework? Independent intervention log | minutes per attempt and sum | Null. Operational stop/continuation documented separately from implementation edits. |
| REL.agent | Did adapter execution fail? R.errors.kind=agent on distinct attempts / A | attempt % | Provider causes can be unknown. |
| REL.infra | Did environment fail? R.errors.kind=infrastructure on distinct attempts / A | attempt % | Separately log batch-level interruptions, even between attempts. |
| REL.verifier | Did verification malfunction? R evaluator errors / A, once per affected run | attempt % | Exclude only dependent missing observations after a known gate failure. Audit raw errors before assigning. |
| REL.timeout | Was the deadline reached? X.status=timed_out / A | attempt % | Can overlap other errors. Host suspend time may differ. |
| REL.inconclusive | Did a run lack a decision? R.acceptance=inconclusive / A | attempt % | Separate missing scheduled keys. No imputation of correctness. |
| REL.retry | Were attempts repeated? Compare order, run keys, CLI event counts and workspace inventory | count documented extra attempts | Absence of a duplicate record cannot exclude invisible provider retries. |
| CAL.detect | Does one check detect its specific defect? Human label versus F failure | one independent implementation per rule, first scheduled trial only | TP = defect and fail, FN = defect and pass, FP = clean and fail, TN = clean and pass. Unknown labels, unavailable checks and blocked prerequisites stay outside the matrix. |
| CAL.precision | How often is a flag correct? TP/(TP+FP) | fraction | Sensitive to defect prevalence in curated examples. |
| CAL.recall | How often is a defect flagged? TP/(TP+FN) | fraction | No positives means undefined. |
| CAL.fpr | How often is valid behavior flagged? FP/(FP+TN) | fraction | No clean examples means undefined. |
| CAL.fnr | How often is a defect missed? FN/(TP+FN) | fraction | Review critical misses first. |
| CAL.stability | Do identical inputs agree? Compare complete check vectors across planned repetitions | number of repeated cases and disagreeing cases | Do not count repeats as independent accuracy labels. Agreement alone cannot establish correctness. |
