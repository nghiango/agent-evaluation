# Private attempts and retrospective evaluation

Use trusted project configurations with disposable synthetic inputs. Keep the complete experiment directory under an ignored local path such as smoke. Keep access limited to the operator. The runner creates private output and attempt directories with mode 0700. Do not publish the case, manifest, review packet, source, patch, logs or host paths. Provider inference still receives the public task and starter when an authorized run takes place. The verifier receives a disposable copy and has no result directory mount.

## Evidence per attempt

- The manifest and submission.json record the original configuration, public task, starter, guidance applied to the attempt, model, environment, evaluator versions and command bindings. The submission includes the effective prompt in response mode. Keep the fixture Git pin, evaluator image and trusted case with the study.
- The patch maps relative paths to complete UTF-8 replacements. Null means deletion. Compare keys with starter and guidance to distinguish additions and edits. Initial and final Unix permission bits record executable changes. A mode-only change also appears in the patch. The snapshot digest covers final file contents. The per-attempt seal covers metadata and content together. Owner, timestamps, extended attributes and empty directories are outside the file-map contract.
- changes.json remains a digest index for real submissions. The separate submission artifact makes reconstruction possible. Execution, sanitized agent events, check records, findings, durations and acceptance remain in their existing files. Raw process streams are withheld. The integrity index binds evidence with SHA-256. For stronger custody keep a copy of the index digest in an independently controlled location. Local hashes cannot defend against replacement of every file by a privileged writer.
- Unsupported, sensitive or unsafe output can make a submission unavailable. Never fill gaps with fabricated source. Only controlled synthetic projects are supported. Inputs are restricted to regular UTF-8 files under the existing size limits. Keep credentials, caches, personal documents, binaries, dependency directories and private files outside the project. Filtering common secret patterns and sensitive filenames cannot certify that arbitrary generated text is secret-free. Review access before sharing any report.
- Temporary workspaces are removed on exit. Containers use ephemeral storage. No automatic deletion of archived experiments is scheduled. Keep the original directory, private case and pinned verifier while comparisons or audits are needed. For cleanup, have the owner authorize removal of the specific retired experiment directory and any private backups. Verify that no active replay needs the image before retiring it. Losing the patch, seal or pinned dependencies can end reproducibility.

## Reconstruct and verify

Use a separately trusted case whose task ID, public contract, permissions and starting snapshot match. Select the evaluator through its private bindings, scripts and pinned image. Do not execute commands from an untrusted retained artifact. The replay command checks hashes and the source map, creates fresh temporary directories and calls the same scope and verification functions as the original decision. It cannot launch an adapter. Submitted programs run only in the existing offline Docker verifier. The sample uses trusted data-only checks. The replay directory must be new.

```sh
python3 -B evaluate.py sample smoke/example-pair
python3 -B replay.py sample smoke/example-pair/1 smoke/example-replay
python3 -B replay.py smoke/baseline-v4/case smoke/baseline-v4/synthetic/1 smoke/repeat-control
```

The retrospective result references the original run key and result digest. Compare the outcome, critical failures, scope and complete check vector. Inspect sameVerifier before attributing differences to nondeterminism. Timings, container IDs and temporary paths change. Replays consume no model tokens and never count as coding attempts. Concurrent request schedules can vary. Preserve mismatches and investigate first. A prior failed agent execution cannot become a successful attempt through replay.

## New validation pair

Use the pinned v4 verifier in the original private holdout evidence, Docker Desktop, macOS Seatbelt and the local ChatGPT login. The staging command creates a fresh case and runs two synthetic submissions, two replays and host checks. It never requests model inference. The prepared study already exists in smoke/baseline-v4. Use a new directory to repeat preparation.

```sh
python3 -B -m unittest -q
python3 -B spring-boot-product-service/recheck.py smoke/check-copy
python3 -B spring-boot-product-service/baseline_v4.py prepare smoke/baseline-copy
python3 -B spring-boot-product-service/independent.py smoke/check-copy smoke/baseline-copy smoke/assessment-copy
```

Only after explicit authorization for two fresh calls run the following command once. The launcher verifies the plan digest, requests the experiment ID and reruns preflight. There are no automatic retries. Do not restart a partial pair. The pair report and original evidence are written before replay. Both replays use fresh isolated verification environments.

```sh
python3 -B spring-boot-product-service/baseline_v4.py execute smoke/baseline-v4
```

The older A/B/C decisions are preserved under their original rubrics. Their source hashes cannot supply missing patches. Do not treat them as trials under v4. The original CSV predates the split into central404 and restAdvice. Blank judgments stay unresolved. A different reviewer or packet needs its own validated provenance entry. The AI-assisted review and subsequent tuning do not provide independent labels for those two new checks.
