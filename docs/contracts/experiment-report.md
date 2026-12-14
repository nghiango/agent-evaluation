# ExperimentReport

**Input → output.** Aggregate the manifest and latest decision per run key into `experimentId`, `manifestRef`, `resultRefs`, `counts`, `comparisons`, `limitations`, `uncertainty` and optional `notes?`.

Reconcile scheduled keys before publication. Reject duplicates or foreign results. List missing keys and mark partial reports incomplete. Group by task and variant. Report scheduled, attempted, accepted, rejected, inconclusive, timeout and error counts separately. Report accepted/attempted separately from test pass rates. Use null for undefined ratios. Compare matched repetitions, disclose exclusions, sample sizes and spread. Never impute missing costs or usage.

Example — compare baseline and candidate acceptance rates and paired elapsed times. Flag missing pairs and avoid generalizing one task to other projects. Publish immutable revisions as reviews arrive.

[All contracts](README.md)
