# AgentAdapter

**Operation.** `execute(request, cancellation) → ExecutionResult`. Request requires run key, public task, effective permissions, isolated workspace handle, resolved variant, deadline and budget. Optional telemetry requests never require provider support.

Validate capabilities before starting. Transition from ready to running to one terminal result. On cancellation or deadline, stop child work, seal partial output and return promptly. Repeated cancellation is harmless. The runner enforces termination independently and synthesizes a failed result if the adapter crashes. Never retry silently.

Example — execute the baseline’s first repetition with the public retry task. A deadline yields `timed_out` even if a partial patch exists.

[All contracts](README.md)
