# ProjectConfig

**Input → output.** Resolve project settings into the runner’s immutable environment and policy for all selected tasks.

- `id`, `repository` (location, immutable revision), `environment` (requirement map), `commands` (name to nonempty argument array), `tools` (test tool names), `constraints` (architecture rules), `budget`, `permissions` (allowed actions), `thresholds` (metric name to operator, numeric value and unit). Optional `build?` names a command.
- Validate during planning. Check tool compatibility and command references. Execute arguments without implicit shell interpolation. Reject unsupported rules or thresholds without a measurement source. Threshold operators are `>=` and `<=`.
- Example — resolve [Spring Boot](../../examples/spring.json) or [Node.js](../../examples/node.json) before binding a task’s verification command.

[All contracts](README.md)
