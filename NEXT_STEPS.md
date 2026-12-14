# Next steps after EXP-SPRING-001-V4

**Review the 28 split-criterion judgments before spending more model quota.** Both real submissions passed the six required API checks and reproduced their decisions offline. The guided implementation passed six of six conventions and the baseline passed three. One pair provides an example of different design choices, with too little evidence to estimate a general effect.

## 1. Complete the independent review

Give a reviewer the [blank v4 worksheet](smoke/independent-final/split-review.csv), the corresponding source diffs and the starter. Withhold automated results until the reviewer returns the worksheet. Save the completed CSV under a new name and preserve the blank template. Record the reviewer's alias, assistance used and rationale for each judgment.

| Criterion | Question to answer |
|---|---|
| central404 | Does a central exception handler actually produce HTTP 404 for each missing product? |
| restAdvice | Does the active exception handler use @RestControllerAdvice? |

Keep the mandatory HTTP 404 check separate. A local handler can satisfy it. Leave uncertain labels blank. Validate the new worksheet against its own version and case hashes before importing it. The existing importer is pinned to the original packet. Never copy the old combined advice label into either new field.

**Completion check** — Report coverage and disagreement by criterion. Investigate every missed defect and document unresolved cases separately. The previous 411 comparable judgments excluded 14 retired labels and 29 unavailable results. Another 231 rows were blank. Only two build and test judgments were comparable, so prioritize independent review of those checks next.

## 2. Confirm reproducibility

Run the toolkit tests and replay the retained pair from the repository root using new output paths. These commands do not call a model.

```sh
python3 -B -m unittest -q
python3 -B replay.py smoke/baseline-v4/case smoke/baseline-v4/pair/1 smoke/replay-baseline-check
python3 -B replay.py smoke/baseline-v4/case smoke/baseline-v4/pair/2 smoke/replay-guided-check
```

Check that both replay results have sameVerifier and matchesOriginal set to true. Investigate any mismatch before expanding the study. Repeat the calibration checks under one frozen runner digest because earlier plan files recorded edits made during the batch.

The worksheet, run evidence and pinned Docker images are local prerequisites. Git excludes the private smoke directory. A fresh clone can run toolkit tests but cannot reconstruct these attempts without the private artifacts. Follow the [retention guide](docs/retention.md) for storage and replay.

## 3. Decide whether to repeat the experiment

Once review and reproducibility checks pass, freeze the rubric and propose four more paired repetitions of EVAL-SPRING-001. This would require eight separately authorized calls. Include the original pair only if the evaluator, model, prompt, permissions, environment and starting revision remain comparable. Otherwise establish a fresh baseline. Keep historical A/B/C results separate.

Compare task acceptance, centralized handling, individual conventions, duration and tokens. Report variability across pairs. Defer skill creation until review gaps and any critical disagreements have been addressed.

## Local evidence

- [Calibration and coverage](smoke/independent-final/calibration.md)
- [Real comparison and replay](smoke/baseline-v4/audit/pair.md)
- [Reusable workflow](docs/calibration/workflow.md)
