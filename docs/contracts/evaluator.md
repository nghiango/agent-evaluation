# Evaluator

**Operation.** `evaluate(input) → findings[]`. Bind `id`, `version`, `kind`, `criterionIds` and `source` (command name or protected rule, rubric or suite reference). Supported kinds are command, test, rule, judge and human.

Input requires run key, sealed submission, private criteria, trusted binding and ExecutionResult. Optional reference evidence stays private. Emit one finding per criterion with evaluator ID, criterion ID, status (pass, fail, error, pending), evidence, metrics and rationale. Include error details for error status and optional uncertainty for subjective findings.

Run after sealing. Prefer deterministic commands and tests, use rules for explicit constraints and calibrated independent judges or humans for subjective review. Require structured, cited judgments. Human review may remain pending until signed off. Reject malformed findings as evaluator errors. A missing test suite is never a pass.

Example — a verified duplicate write fails the retry criterion. A database outage yields an infrastructure error instead.

[All contracts](README.md)
