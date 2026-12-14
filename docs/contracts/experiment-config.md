# ExperimentConfig

**Input → output.** Combine `id`, `objective`, `projectId`, `taskIds`, `baseline` (variant ID), `variants`, `variables` (declared varying fields), `repetitions`, `budget`, `isolation`, `seed` and optional `metrics?` into a manifest and run keys.

Each variant supplies `id`, versioned `agent` and `model`, `settings`, `contextFiles` and `skills`. Resolve and hash context and skills. Require matching projects, positive integer repetitions, fresh isolation, one baseline and at least one comparator. Ignore variant IDs when comparing settings. Reject undeclared differences. Vary one field for attribution or label the comparison as a combined change.

Freeze before dispatch. Never silently substitute unavailable versions. The [paired experiment](../../examples/experiment.json) schedules six attempts with one differing setting.

[All contracts](README.md)
