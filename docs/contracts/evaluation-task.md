# EvaluationTask

**Input → output.** Split an authored case into a public adapter request and a private verification plan.

- `id`, `projectId`, `category`, `difficulty`, `start` (revision, optional fixture digest), `public` (description, requirements, allowed and prohibited actions), `private` (criteria, evaluators, criticalFailures, optional solutionRef).
- Require a matching project revision, nonempty requirements and criteria, and evaluator coverage for every criterion. Each criterion has id, statement and mandatory flag. Critical failures reference criterion IDs. Denials override grants. Task permissions cannot expand project access.
- Freeze before scheduling. Restore and verify the starting state per trial. A failed restore is infrastructure failure. Never serialize the private section into agent context.
- Example — [retry safety](../../examples/task.json) exposes duplicate-request behavior while withholding the test binding.

[All contracts](README.md)
