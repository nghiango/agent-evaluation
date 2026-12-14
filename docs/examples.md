# Illustrative configurations

These JSON fixtures describe hypothetical projects. Repository URLs, revisions, bindings, agent and model versions are placeholders. Commands assume the described projects supply their own tooling. No example is executable here or represents measured results.

- [Java Spring Boot project](../examples/spring.json) names a build and a verification command. The build produces artifacts. Independent tests determine retry safety.
- [Node.js project](../examples/node.json) assumes an existing test script wrapping the built-in test runner. It needs no separate build step.
- [Evaluation task](../examples/task.json) binds the Spring project to public requirements and three private checks. Only the public object goes into the task prompt.
- [Baseline versus candidate](../examples/experiment.json) varies one instruction. Pair each control run with the candidate at the same repetition. Both inherit the tighter 480-second and USD 1 limits per attempt. The project’s 600-second acceptance ceiling remains unchanged.

To adapt the comparison to Node.js, create distinct task and experiment IDs, update both project references, the task list and starting revision, and bind equivalent protected evaluators. Keep the comparison within each project. Comparing different projects directly would confound project and instruction effects.

Before execution, replace placeholders, pin actual environments, verify command availability and resolve protected bindings outside the agent workspace. See [contracts](contracts/README.md) for validation and decision rules.
