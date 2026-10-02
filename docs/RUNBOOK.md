# Operations Runbook

## Workflow stuck
Inspect checkpoint state and node results. Confirm all incoming edge predicates can become satisfied.

## Connector failures
Check Connector Gateway health, provider quotas, tool policy and upstream status. Avoid manually replaying write nodes without idempotency/reconciliation.

## Redis unavailable
New durable checkpoints and approval state are unavailable. For consequential workflows, fail closed.

## Excessive queue/concurrency
Reduce admission, cap tenant concurrency, identify slow connector classes, and move long-running work to an asynchronous worker queue.

## Suspected bad compiled plan
Disable execution, preserve the WorkflowSpec and audit context, compare goal-to-plan, and tighten compiler/tool-discovery policy before reenabling.
