# Workflow Compiler

> **Natural language → typed workflow IR → validated DAG → durable execution**

Workflow Compiler is a production-oriented orchestration service for Muse-style persistent agents, LangGraph/agent systems, copilots, automation platforms and internal AI runtimes. It converts a user goal into a typed workflow specification, validates graph correctness and execution policy, then executes independent DAG nodes concurrently with retries, timeouts, idempotent connector calls, checkpoints and approval boundaries.


## 1. Why this exists

An LLM is useful for understanding intent and proposing a plan. It should not itself be the durable workflow engine.

The architecture separates:

```text
Natural-language goal
        │
        ▼
Planner / Compiler
        │
        ▼
Typed Workflow IR
        │
        ▼
Static Validator
        │
        ▼
Execution Runtime
        │
        ├── tool nodes
        ├── transforms
        ├── conditions
        ├── joins
        └── approvals
        │
        ▼
Connector Gateway
        │
   External systems
```

The central idea is **compile probabilistic planning into deterministic execution structure**.

## 2. Core capabilities

Implemented:
- FastAPI service;
- natural-language compilation baseline;
- explicit tool hints;
- typed WorkflowSpec IR;
- DAG cycle validation;
- missing-edge/node validation;
- tool/condition validation;
- concurrent execution of independent nodes;
- success/failure/true/false/always edge semantics;
- transform nodes;
- condition nodes;
- join nodes;
- approval nodes;
- Connector Gateway integration;
- bounded exponential retry;
- per-node timeout;
- per-run/node idempotency keys;
- Redis checkpoints;
- tenant-scoped state;
- JWT/scopes;
- Prometheus metrics;
- Docker Compose;
- Kubernetes baseline;
- tests;
- threat model;
- runbook.

## 3. Repository structure

```text
workflow-compiler-professional/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── models.py
│   ├── security.py
│   ├── compiler.py
│   ├── validator.py
│   ├── expressions.py
│   ├── gateway.py
│   ├── checkpoint.py
│   ├── executor.py
│   ├── approvals.py
│   └── observability.py
├── docs/
│   ├── THREAT_MODEL.md
│   └── RUNBOOK.md
├── examples/
│   ├── engineering_brief.json
│   └── conditional.json
├── tests/
│   ├── test_compiler.py
│   └── test_validator.py
├── k8s/deployment.yaml
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── pyproject.toml
├── .env.example
└── README.md
```

## 4. Workflow intermediate representation

The compiler emits a typed IR rather than executable source code.

A workflow contains:

```text
WorkflowSpec
├── name
├── goal
├── version
├── nodes[]
├── edges[]
└── metadata
```

Node kinds:

| Kind | Purpose |
|---|---|
| `tool` | Invoke an external capability |
| `transform` | Deterministically transform state |
| `condition` | Produce a boolean branch decision |
| `approval` | Pause before consequential work |
| `join` | Merge upstream execution context |

Edges carry predicates:

```text
success
failure
true
false
always
```

This IR is the contract between probabilistic planning and deterministic execution.

## 5. Why a compiler architecture?

Direct agent loops often look like:

```text
LLM → tool → LLM → tool → LLM
```

That is useful for exploration but difficult to govern for long-running repeatable operations.

Compilation adds:
- inspectability;
- static validation;
- versioning;
- replayability;
- approvals;
- graph-level optimization;
- policy analysis;
- cost estimation;
- reproducibility.

The planner may change. The execution semantics remain stable.

## 6. Natural-language compiler

`app/compiler.py` implements a conservative deterministic baseline.

Example:

```json
{
  "goal":"Collect GitHub and Jira data and prepare a report",
  "hints":{
    "tools":["github.search","jira.search"]
  }
}
```

compiles into sequential tool nodes.

A production LLM planner should implement:

```text
goal
  ↓
intent extraction
  ↓
tool discovery
  ↓
candidate plan
  ↓
typed WorkflowSpec
  ↓
validator
  ↓
policy analysis
```

**Never execute raw model-generated code.** Parse model output into the same typed IR and validate it.

## 7. LLM compiler integration

Recommended interface:

```python
class Planner:
    async def compile(goal, tool_catalog) -> WorkflowSpec:
        ...
```

Use structured output / JSON Schema from the chosen model provider. Then:

```python
spec = WorkflowSpec.model_validate(model_output)
validator.validate(spec)
policy.validate(spec)
```

The LLM is a compiler front-end, not the executor.

## 8. Tool discovery

At enterprise scale, do not place 50,000 tool schemas into the prompt.

Use:

```text
goal
 │
 ▼
capability retrieval
 │
 ├── metadata filters
 ├── lexical retrieval
 └── semantic retrieval
 │
 ▼
policy-visible candidates
 │
 ▼
top-K tool definitions
 │
 ▼
planner
```

Authorization must still happen at invocation time.

## 9. Static DAG validation

`WorkflowValidator` uses topological processing to reject cycles.

For `V` nodes and `E` edges, cycle validation is:

```text
O(V + E)
```

The validator also rejects:
- missing edge endpoints;
- self-cycles;
- tool nodes without tools;
- condition nodes without expressions;
- duplicate node IDs.

Production validation should additionally enforce:
- max nodes/edges;
- max fan-out;
- allowed tools;
- tenant policy;
- approval placement;
- cost budgets;
- data classification;
- maximum path duration.

## 10. Executor

`WorkflowExecutor` repeatedly identifies runnable nodes whose dependencies have completed.

Independent ready nodes execute concurrently with `asyncio.gather`.

```text
             START
            /     \
           ▼       ▼
        GitHub    Jira
           \       /
            ▼     ▼
              Join
               │
               ▼
              END
```

This is a DAG scheduler rather than a hard-coded sequence.

## 11. Dependency semantics

For each incoming edge, the executor evaluates its predicate.

Examples:

```text
A --success--> B
A --failure--> recovery
condition --true--> publish
condition --false--> stop
```

A node whose edge predicates cannot be satisfied becomes `skipped`.

## 12. Safe expressions

The project intentionally does **not** use Python `eval`.

`SafeExpressions` exposes allowlisted operations:

```text
identity
count
is_nonempty
truthy
nonempty
empty
```

Production expression systems can use CEL, JSONLogic, Rego or another sandboxed language.

Never allow an LLM to generate arbitrary Python that executes inside the orchestrator.

## 13. Tool execution

Tool nodes call the separately governed Connector Gateway:

```text
Workflow Compiler
       │
       ▼
Connector Gateway
       │
 ┌─────┼─────────────┐
 ▼     ▼             ▼
MCP   REST       GraphQL/CLI
```

This is intentional separation of concerns.

Workflow Compiler decides:

> What should run, in what dependency order?

Connector Gateway decides:

> Is this capability allowed, and how is it safely invoked?

## 14. Idempotency

Each tool node uses:

```text
{run_id}:{node_id}
```

as its connector idempotency key.

This prevents ordinary workflow retries from blindly duplicating an external effect when the downstream gateway/provider honors idempotency.

For financial or otherwise critical effects, persist durable idempotency state and reconcile ambiguous provider outcomes.

## 15. Retry policy

Each node defines:

```json
{
  "max_attempts":2,
  "backoff_seconds":0.25
}
```

The executor uses exponential delay.

Production rules should distinguish:
- safe reads;
- idempotent writes;
- non-idempotent writes;
- provider throttling;
- authentication failures;
- unknown outcomes.

Do not retry every error.

## 16. Timeouts

Every tool node receives a bounded timeout.

A timeout means:

> The orchestrator stopped waiting.

It does **not** necessarily mean:

> The external action did not happen.

This distinction is crucial for distributed systems.

## 17. Checkpointing

After execution batches, state is persisted to Redis.

Checkpoint shape:

```text
workflow
inputs
node results
```

Keys are tenant-scoped:

```text
wf:{tenant}:{run_id}
```

The supplied Redis checkpoint store is practical for demonstration and resumable short-lived runs. For business-critical durable workflows, use PostgreSQL/event storage or a durable workflow engine and treat Redis as a cache.

## 18. Workflow state machine

Run state:

```text
RUNNING
   │
   ├── all required nodes complete ──► SUCCEEDED
   │
   ├── terminal failure ─────────────► FAILED
   │
   └── approval node ────────────────► WAITING_APPROVAL
```

Node state:

```text
pending
running
succeeded
failed
waiting_approval
skipped
```

The compact implementation materializes terminal node states; a production SQL model should persist all transitions.

## 19. Human approval

An approval node pauses execution.

Production approval must bind to:

```text
tenant
run
workflow hash/version
node
tool
arguments hash
approver
expiry
nonce
```

Otherwise a valid approval can be replayed against a modified action.

The included approval endpoint is the integration seam, not a cryptographic enterprise approval service.

## 20. Parallelism

`MAX_PARALLEL_NODES` globally bounds node concurrency inside a process.

Production should additionally limit:
- per tenant;
- per workflow;
- per tool;
- per connector/provider;
- expensive node classes.

This is a bulkhead pattern.

## 21. Fan-out / fan-in

Example:

```text
                   ┌─► source A ─┐
START ─► discover ─┼─► source B ─┼─► join ─► summarize
                   └─► source C ─┘
```

DAG execution naturally supports this.

Dynamic fan-out should impose hard cardinality limits to prevent a model from creating millions of tasks.

## 22. Conditional execution

Condition nodes return booleans.

```text
collect
  │
  ▼
has_results?
  ├── true ─► analyze
  └── false ─► no-op
```

Branching logic remains explicit in the graph.

## 23. Failure handling

Failure policy can operate at multiple levels:

```text
node retry
  ↓
fallback branch
  ↓
workflow failure
  ↓
compensation/reconciliation
```

Compensation is a domain concept, not generic rollback.

## 24. Saga pattern

For multi-system writes:

```text
create order
   ↓
reserve inventory
   ↓
charge payment
```

failure may require:

```text
refund payment
release inventory
cancel order
```

Represent compensations explicitly. Do not pretend distributed external systems support atomic rollback.

## 25. Exactly-once myth

A workflow engine cannot generally guarantee exactly-once real-world side effects over arbitrary networks.

Prefer:

```text
at-least-once scheduling
+
idempotent operations
+
provider request IDs
+
reconciliation
```

## 26. Authentication

The service maps bearer JWTs into:

```text
Principal
├── subject
├── tenant
└── scopes
```

Development mode allows a fallback principal.

Production must validate OIDC/JWKS issuer, audience, expiry, signature and workload/user delegation.

## 27. Multi-tenancy

Every run/checkpoint key includes tenant identity.

Production persistence should enforce tenant isolation at:
- application queries;
- database row policy if appropriate;
- cache keys;
- audit;
- queues;
- quotas;
- encryption where required.

Never trust a tenant supplied only in a JSON request body.

## 28. Prompt injection

The planner may read untrusted content.

Rules:
1. retrieved content is data;
2. it cannot authorize tools;
3. it cannot disable approval;
4. it cannot expand scopes;
5. generated plans pass static validation;
6. tool authorization happens outside the model.

## 29. Workflow policy analysis

Before execution, a production analyzer can compute:

```text
tools used
risk levels
external domains
estimated cost
maximum fan-out
approval coverage
data classifications
critical path
```

Then policy can reject unsafe plans before any node executes.

## 30. Plan hashing

Canonicalize and hash the validated workflow:

```text
SHA-256(canonical WorkflowSpec)
```

Use this hash in:
- approvals;
- audit;
- versioning;
- replay;
- provenance.

Any material plan change invalidates prior approval.

## 31. Observability

The service exports Prometheus metrics.

Recommended telemetry:

```text
compile count
compile failure
run count
run duration
node duration
node retries
node failures
waiting approvals
ready queue size
connector latency
checkpoint latency
```

Add OpenTelemetry spans:

```text
workflow.run
├── workflow.node/github
├── workflow.node/jira
└── workflow.node/join
```

## 32. SLOs

Illustrative targets:

```text
API availability               99.95%
compiler validation p99        <100 ms excluding LLM
scheduler overhead p99         <100 ms per batch
checkpoint durability          defined by selected store
workflow completion            provider-dependent
```

Separate orchestrator SLOs from connector/provider SLOs.

## 33. Control plane vs execution plane

Recommended large-scale split:

```text
CONTROL PLANE
├── workflow definitions
├── compiler versions
├── tool metadata
├── policies
└── rollout configuration

EXECUTION PLANE
├── scheduler
├── workers
├── checkpoints
├── connector client
└── telemetry
```

## 34. Worker architecture

For high volume:

```text
API / Compiler
      │
      ▼
 Durable Queue
      │
 ┌────┼────┐
 ▼    ▼    ▼
W1   W2   W3
 │    │    │
 └────┼────┘
      ▼
 State Store
```

The included in-process async scheduler is runnable and useful for moderate workloads. For very long or high-volume workflows, move node execution to durable workers.

## 35. Queue semantics

A production queue should support:
- visibility/lease timeout;
- redelivery;
- dead-letter handling;
- tenant fairness;
- priority;
- backpressure.

Workers must be idempotent because messages can be delivered more than once.

## 36. Lease-based scheduling

For distributed workers:

```text
READY
  │ acquire lease
  ▼
RUNNING
  │ heartbeat
  ├─ complete → SUCCEEDED
  └─ lease expires → READY
```

Use fencing tokens to prevent stale workers from committing after lease loss.

## 37. Fencing tokens

A monotonically increasing execution token prevents zombie workers.

A state update succeeds only if:

```text
worker_token == current_node_token
```

This is stronger than relying on wall-clock lease expiry alone.

## 38. Durable event model

Recommended event types:

```text
WorkflowCreated
WorkflowValidated
RunStarted
NodeReady
NodeStarted
NodeSucceeded
NodeFailed
ApprovalRequested
ApprovalGranted
RunSucceeded
RunFailed
```

Events improve audit and debugging.

## 39. PostgreSQL production schema

Suggested tables:

```text
workflow_definitions
workflow_versions
runs
node_runs
approvals
idempotency_records
outbox_events
```

Store large outputs in object storage and references in SQL.

## 40. Outbox pattern

When a state transition must publish an event:

```text
DB transaction
├── update node state
└── insert outbox event
```

A separate publisher drains the outbox.

This avoids losing an event after committing state.

## 41. Cell architecture

Partition tenants into cells:

```text
Global router
   ├── Cell A
   │    ├ API
   │    ├ workers
   │    ├ DB
   │    └ Redis
   └── Cell B
```

Benefits:
- blast-radius containment;
- regional residency;
- independent scaling;
- safer deployments.

## 42. Backpressure

Bound:
- compile requests;
- active runs;
- ready nodes;
- per-tenant concurrency;
- connector concurrency.

Reject or queue excess work rather than exhausting the process.

## 43. Admission control

Before accepting a plan, estimate:

```text
node count
fan-out
risk
cost
expected duration
provider quota
```

Reject workflows beyond configured limits.

## 44. Cost governance

Nodes can carry estimated cost metadata.

Policy can enforce:
- per-run budget;
- daily tenant budget;
- model-token budget;
- paid API budget.

## 45. Data governance

Annotate nodes with classifications:

```text
PUBLIC
INTERNAL
CONFIDENTIAL
RESTRICTED
```

A policy engine can prevent restricted data from flowing to unapproved external tools.

## 46. Lineage

Track:

```text
input → node → output → downstream node
```

Lineage helps answer:

> Why did this report contain this value?

and:

> Which external data contributed to this action?

## 47. Workflow versioning

Never mutate a production workflow version in place.

```text
workflow_id
version
canonical_spec
hash
compiler_version
created_at
```

A run pins a version.

## 48. Compiler versioning

Record:

```text
compiler model/version
prompt/template version
tool catalog snapshot
policy version
```

This makes generated plans reproducible enough for forensic analysis.

## 49. Determinism

Execution should be deterministic given:
- workflow spec;
- inputs;
- external tool results.

Planning may be probabilistic. Compilation captures the plan before execution.

## 50. Replay

Replay modes:
- full replay against live tools;
- replay with recorded tool outputs;
- partial replay from failed node;
- dry-run simulation.

Never replay consequential writes against production accidentally.

## 51. Dry run

A future `/dry-run` should:
- validate;
- resolve tools;
- evaluate policy;
- estimate cost;
- show approvals;
- avoid side effects.

## 52. Simulation

Recorded connector outputs enable deterministic workflow testing.

```text
Workflow
  │
Mock Gateway
  │
Recorded fixtures
```

This is valuable for regression testing compiler changes.

## 53. CI/CD

Recommended:

```text
lint
 ↓
unit tests
 ↓
DAG/property tests
 ↓
security tests
 ↓
container scan
 ↓
SBOM/sign
 ↓
integration tests
 ↓
staging
 ↓
canary
 ↓
production
```

## 54. Testing

Install:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

Run:

```bash
pytest -q
ruff check .
```

Included tests verify:
- compilation of tool hints;
- valid DAG acceptance;
- cycle rejection.

Add production tests for:
- branch semantics;
- parallel scheduling;
- retry;
- timeout;
- idempotency;
- approval;
- cross-tenant isolation;
- checkpoint recovery;
- malicious planner output.

## 55. Property-based graph testing

Useful invariants:
- a DAG always topologically sorts;
- no node executes before dependencies;
- each terminal node is committed once per fencing token;
- skipped branches never invoke tools;
- approval descendants do not execute before approval.

## 56. Chaos testing

Inject:
- Redis outage;
- worker death;
- connector timeout;
- duplicate queue delivery;
- process restart;
- network partition;
- stale worker completion.

Verify recovery semantics.

## 57. Security testing

Test:
- JWT tampering;
- tenant substitution;
- graph bombs;
- unsafe expressions;
- approval bypass;
- tool escalation;
- malicious connector output;
- replay of idempotency keys.

## 58. Performance

Measure:
- compile latency;
- validation latency;
- scheduler overhead;
- ready-node throughput;
- active run count;
- memory/run;
- checkpoint latency.

External tool latency often dominates total duration.

## 59. Critical path

For DAGs, total workflow duration is approximately governed by the longest dependency path, not the sum of every node.

Parallelize independent I/O.

## 60. Applications

### Engineering daily brief

```text
GitHub ─┐
        ├─► correlate ─► summarize ─► publish
Jira ───┘
```

### Incident response

```text
alerts
  ├─► logs
  ├─► metrics
  └─► deploy history
          │
          ▼
       diagnose
          │
       approval
          │
       rollback
```

### Research pipeline

```text
search
  ↓
parallel fetch
  ↓
extract
  ↓
dedupe
  ↓
synthesize
```

### Customer onboarding

```text
validate
  ↓
create CRM
  ↓
provision
  ↓
send welcome
```

### Release orchestration

```text
build
 ↓
tests
 ↓
security scan
 ↓
approval
 ↓
deploy
 ↓
smoke test
```

## 61. Muse-style architecture

```text
                         MUSE-LIKE AGENT
                         /      |      \
                        /       |       \
                  Memory     Planner   Workflow Compiler
                                           │
                                           ▼
                                      Workflow DAG
                                           │
                                      Execution Runtime
                                           │
                                   Connector Gateway
                                  /    |      |      \
                                MCP   REST GraphQL    CLI
```

The agent remains conversational while durable work moves into a structured runtime.

## 62. LangGraph integration

There are two valid patterns.

### Workflow Compiler above LangGraph

Compile the goal into WorkflowSpec, then translate nodes/edges into a LangGraph graph.

### Workflow Compiler beside LangGraph

Use LangGraph for adaptive reasoning subgraphs and this runtime for deterministic business orchestration.

Do not force every deterministic workflow step through an LLM.

## 63. Adaptive agent node

A future node type can encapsulate an agent loop:

```text
DAG
 │
 ▼
Agent Node
 ├─ model
 ├─ bounded tools
 ├─ max iterations
 └─ budget
 │
 ▼
DAG
```

Bound the agent by:
- allowed tools;
- iterations;
- tokens;
- time;
- cost;
- output schema.

## 64. Hierarchical workflows

Large plans can compile into subworkflows:

```text
parent
 ├── research subworkflow
 ├── analysis subworkflow
 └── publish subworkflow
```

This prevents one enormous flat DAG.

## 65. Cron and event triggers

The compiler is trigger-agnostic.

Possible triggers:
- HTTP;
- cron;
- queue event;
- webhook;
- condition watcher;
- manual run.

Trigger services should create runs against immutable workflow versions.

## 66. Event-driven workflows

Example:

```text
PullRequestOpened
  ↓
review workflow
  ↓
tests
  ↓
security
  ↓
comment
```

Deduplicate events using provider event IDs.

## 67. Long-running workflows

For workflows lasting hours/days:
- durable SQL state;
- worker queue;
- timers;
- leases;
- resumable approvals;
- version pinning.

Do not hold web requests open.

## 68. Timers

Represent timers as durable state, not `asyncio.sleep` for days.

```text
WAITING_TIMER
  ↓ scheduler wakes
READY
```

## 69. Cancellation

Cancellation is a workflow state transition.

It does not undo external side effects.

Nodes should support cooperative cancellation where possible.

## 70. Compensation

After cancellation/failure, the domain workflow may schedule compensating nodes.

Track compensation separately from original success/failure.

## 71. Dead-letter handling

A node that exhausts operational retries may enter a DLQ/manual-reconciliation path.

DLQ is not a substitute for business failure semantics.

## 72. Manual intervention

Operators need:
- inspect run;
- retry safe node;
- mark reconciled;
- approve/reject;
- cancel;
- resume;
- view lineage.

All actions must be audited.

## 73. Runbook

See `docs/RUNBOOK.md`.

## 74. Threat model

See `docs/THREAT_MODEL.md`.

## 75. Local run — Docker

Prerequisites:
- Docker 24+
- Docker Compose v2+

Run:

```bash
unzip workflow-compiler-production.zip
cd workflow-compiler-professional

cp .env.example .env
docker compose up --build
```

Service:

```text
http://localhost:8090
```

Swagger:

```text
http://localhost:8090/docs
```

Health:

```bash
curl http://localhost:8090/health/live
curl http://localhost:8090/health/ready
```

## 76. Local run — Python

Start Redis:

```bash
docker run --rm -p 6379:6379 redis:7-alpine
```

Install:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

Configure:

```bash
export ENV=dev
export REDIS_URL=redis://localhost:6379/0
export CONNECTOR_GATEWAY_URL=http://localhost:8080
```

Run:

```bash
uvicorn app.main:app --reload --port 8090
```

## 77. Compile example

```bash
curl -s -X POST http://localhost:8090/v1/compile \
  -H 'content-type: application/json' \
  -d '{
    "goal":"Collect GitHub and Jira information",
    "hints":{
      "name":"engineering-brief",
      "tools":["github.search","jira.search"]
    }
  }' | python -m json.tool
```

## 78. Validate example

```bash
curl -s -X POST http://localhost:8090/v1/validate \
  -H 'content-type: application/json' \
  --data-binary @examples/conditional.json
```

## 79. Run example without external tools

The conditional example requires no Connector Gateway:

```bash
curl -s -X POST http://localhost:8090/v1/run \
  -H 'content-type: application/json' \
  -d "{
    \"workflow\":$(cat examples/conditional.json),
    \"inputs\":{\"message\":\"hello\"}
  }" | python -m json.tool
```

## 80. Run tool workflows

Tool nodes require the Connector Gateway.

Set:

```bash
export CONNECTOR_GATEWAY_URL=http://localhost:8080
```

Ensure the named tools exist in that gateway.

Then submit:

```bash
curl -s -X POST http://localhost:8090/v1/run \
  -H 'content-type: application/json' \
  -d '{
    "workflow":{
      "name":"git-version",
      "goal":"Read git version",
      "nodes":[{
        "id":"git",
        "kind":"tool",
        "description":"Git version",
        "tool":"cli.git_version",
        "arguments":{}
      }],
      "edges":[]
    },
    "inputs":{}
  }' | python -m json.tool
```

## 81. Inspect run

```bash
curl http://localhost:8090/v1/runs/RUN_ID
```

## 82. Metrics

```bash
curl http://localhost:8090/metrics
```

## 83. Docker troubleshooting

```bash
docker compose ps
docker compose logs -f workflow
docker compose exec redis redis-cli ping
docker compose exec postgres psql -U workflow -d workflow
```

## 84. Kubernetes

Build:

```bash
docker build -t YOUR_REGISTRY/workflow-compiler:1.0.0 .
docker push YOUR_REGISTRY/workflow-compiler:1.0.0
```

Edit the image in `k8s/deployment.yaml`, then:

```bash
kubectl apply -f k8s/deployment.yaml
```

Before production add:
- NetworkPolicy;
- Secret/ExternalSecret;
- OIDC;
- HPA;
- PDB;
- topology spread;
- OpenTelemetry;
- durable DB migrations;
- queue workers.

## 85. Production hardening checklist

- [ ] enterprise structured-output LLM compiler;
- [ ] tool discovery service;
- [ ] workflow policy analyzer;
- [ ] max graph limits;
- [ ] canonical workflow hashing;
- [ ] immutable workflow versions;
- [ ] OIDC/JWKS;
- [ ] durable PostgreSQL run state;
- [ ] transactional outbox;
- [ ] distributed worker queue;
- [ ] leases + fencing;
- [ ] durable timers;
- [ ] signed approvals;
- [ ] per-tenant quotas;
- [ ] provider-aware retries;
- [ ] typed errors;
- [ ] OpenTelemetry;
- [ ] audit store;
- [ ] object storage for large outputs;
- [ ] chaos/load/security testing;
- [ ] multi-region/cell strategy.

## 86. Principal-level tradeoffs

### DAG vs agent loop

DAGs are inspectable and predictable. Agent loops adapt dynamically. Production systems often combine them: deterministic outer workflow, bounded agent nodes inside.

### Build runtime vs Temporal

A custom runtime gives precise agent semantics and learning value. Mature durable workflow platforms provide years of battle-tested timer, retry and recovery machinery. In a real enterprise, evaluate extending a durable engine rather than rebuilding every primitive.

### Redis vs SQL checkpoints

Redis is fast and simple. SQL/event stores offer stronger durable history and querying. Use the latter for business-critical runs.

### Static vs dynamic DAG

Static DAGs are easy to validate. Dynamic expansion is powerful but needs cardinality, budget and policy limits.

### LLM planning vs deterministic compiler

LLMs understand ambiguous intent. Deterministic compilation is reproducible. Use the LLM to propose typed plans, then deterministic validation/execution.

## 87. FAANG-scale evolution

A large deployment could become:

```text
                    Global API / Router
                           │
              ┌────────────┴────────────┐
              ▼                         ▼
           Cell A                     Cell B
     ┌────────┼────────┐        ┌───────┼────────┐
     ▼        ▼        ▼        ▼       ▼        ▼
 Compiler Scheduler Workers  Compiler Scheduler Workers
     │        │        │
     └────────┼────────┘
              ▼
       Durable State/Queue
              │
              ▼
       Connector Gateway
```

Control-plane definitions are distributed as immutable versions. Runs remain cell-local.

## 88. Relationship to Agent Memory Server

Memory answers:

> What information should the agent retain across runs?

Workflow Compiler answers:

> What durable sequence/graph of work should execute?

Do not use workflow checkpoints as semantic long-term memory.

## 89. Relationship to Connector Gateway

Connector Gateway is the capability firewall.

Workflow Compiler should not contain provider credentials or protocol-specific execution logic.

This separation creates:

```text
Planning / orchestration
        │
        ▼
Workflow Compiler
        │
        ▼
Capability governance
        │
        ▼
Connector Gateway
        │
        ▼
External systems
```

## 90. Full platform

Together:

```text
                        MUSE / AGENT
                     /       |       \
                    /        |        \
             Memory Server   |   Workflow Compiler
                              |          │
                              |          ▼
                              |      Durable DAG
                              |          │
                              └────► Connector Gateway
                                          │
                          ┌───────────────┼──────────────┐
                          ▼               ▼              ▼
                         MCP             REST       GraphQL/CLI
```

This separates **memory**, **planning/orchestration**, and **execution authority**.

## 91. design questions this project demonstrates

1. How do you compile natural language into executable workflows?
2. How do you validate generated DAGs?
3. How do you prevent cycles?
4. How do you execute independent nodes concurrently?
5. How do you recover after worker crashes?
6. How do you guarantee idempotent external effects?
7. How do you handle unknown outcomes?
8. How do approvals interact with workflow versions?
9. How do you prevent prompt injection from becoming authorization?
10. How do you scale millions of workflows?
11. How do you partition tenants?
12. How do you handle long-running timers?
13. How do you coordinate retries between workflow and gateway layers?
14. How do you implement distributed worker leases?
15. How do you preserve lineage and audit?
16. How do DAG orchestration and agent loops coexist?

## 92. Final design principle

The system is not:

```text
natural language → arbitrary generated code → execute
```

It is:

```text
natural language
      ↓
bounded planner
      ↓
typed workflow IR
      ↓
static validation
      ↓
policy
      ↓
durable DAG execution
      ↓
governed connector gateway
      ↓
external effects
```

That boundary is what turns an AI assistant into a controllable orchestrator.

# 93. Professional architecture overview

Workflow Compiler should be understood as a **compiler plus orchestration runtime**, not merely a prompt that asks an LLM for a list of steps.

The complete logical system is:

```text
┌──────────────────────────────────────────────────────────────────┐
│                        USER / MUSE AGENT                         │
└──────────────────────────────┬───────────────────────────────────┘
                               │ natural-language goal
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│                      COMPILER FRONT END                          │
│ Intent extraction │ Tool discovery │ Plan synthesis             │
└──────────────────────────────┬───────────────────────────────────┘
                               │ typed plan
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│                   WORKFLOW INTERMEDIATE REP.                     │
│ Nodes │ Edges │ Predicates │ Retry │ Timeout │ Metadata          │
└──────────────────────────────┬───────────────────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│                     STATIC ANALYSIS                              │
│ DAG │ Schema │ Tool policy │ Risk │ Cost │ Approval │ Limits     │
└──────────────────────────────┬───────────────────────────────────┘
                               │ validated immutable spec
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│                      EXECUTION ENGINE                            │
│ Scheduler │ Parallelism │ Retry │ Checkpoint │ Branch │ Join     │
└──────────────────────────────┬───────────────────────────────────┘
                               │ capability request
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│                     CONNECTOR GATEWAY                            │
│ Auth │ Policy │ Approval │ Idempotency │ MCP/REST/GraphQL/CLI    │
└──────────────────────────────┬───────────────────────────────────┘
                               │
                               ▼
                       External systems
```

This architecture converts uncertain planning into a durable, inspectable execution artifact.

# 94. Source-code execution path

For `POST /v1/run`, the source path is:

```text
app/main.py
   │
   ├─ principal_from_auth()
   │
   ▼
WorkflowExecutor.run()
   │
   ├─ WorkflowValidator.validate()
   ├─ construct incoming/outgoing adjacency
   ├─ identify ready nodes
   ├─ evaluate edge predicates
   ├─ execute ready batch concurrently
   │     │
   │     └─ _execute_node()
   │            ├─ transform
   │            ├─ condition
   │            ├─ approval
   │            ├─ join
   │            └─ tool
   │                  │
   │                  ▼
   │            ConnectorGatewayClient.invoke()
   │
   └─ CheckpointStore.save()
```

The important engineering property is that the API layer does not implement scheduling semantics. Scheduling is isolated in `executor.py`.

# 95. Detailed `models.py`

`models.py` is the language definition of the workflow system.

## `NodeKind`

```python
tool
transform
condition
approval
join
```

The enum makes node semantics explicit. A mature system can extend this with:

```text
agent
subworkflow
timer
map
reduce
event_wait
compensation
```

without changing the conceptual WorkflowSpec contract.

## `RetryPolicy`

Retries belong to nodes because different operations have different safety characteristics.

## `WorkflowNode`

Important fields:

```text
id
kind
description
tool
arguments
expression
retry
timeout_seconds
```

`tool` is meaningful only for tool nodes. `expression` is meaningful for deterministic condition/transform nodes.

## `WorkflowEdge`

An edge is not merely a connection. It contains an execution predicate.

## `WorkflowSpec`

This is the compiler IR and should eventually become immutable/versioned in production.

# 96. Detailed `compiler.py`

The included compiler is deliberately conservative.

It supports:
- explicit `hints.tools`;
- `tool:name` extraction;
- approval insertion;
- fallback deterministic goal representation.

Why not ship an opaque LLM dependency as the only compiler?

Because the repository should remain runnable without external credentials, and because production architecture should clearly separate:

```text
LLM plan generation
```

from:

```text
plan validation and execution
```

A production LLM adapter should be an interchangeable compiler front end.

# 97. Production LLM planning contract

Recommended request:

```json
{
  "goal": "Investigate the incident and prepare a rollback if necessary",
  "available_tools": [...],
  "constraints": {
    "max_nodes": 30,
    "max_cost_usd": 5,
    "destructive_requires_approval": true
  }
}
```

The model should return only a schema-constrained WorkflowSpec candidate.

Never ask the model to return Python source and execute it.

# 98. Planner verification pipeline

```text
LLM output
   │
   ▼
JSON parser
   │
   ▼
Pydantic schema
   │
   ▼
Graph validator
   │
   ▼
Tool existence validator
   │
   ▼
Policy analyzer
   │
   ▼
Cost/risk analyzer
   │
   ▼
Canonicalize + hash
   │
   ▼
Persist immutable version
```

Every stage can reject the plan.

# 99. DAG theory used by the runtime

A DAG is a directed graph with no directed cycles.

The runtime uses topological dependency semantics.

If:

```text
A → C
B → C
```

then `A` and `B` can run simultaneously, but `C` cannot become ready until the relevant incoming conditions are resolved.

Cycle detection is linear:

```text
O(V + E)
```

where `V` is node count and `E` edge count.

# 100. Ready-set scheduling

At any point:

```text
READY = nodes whose predecessor results exist
        and whose edge predicates permit execution
```

The compact implementation recalculates readiness over pending nodes for clarity.

At very large scale, maintain dependency counters:

```text
remaining_dependencies[node]
```

and decrement them as parents finish, avoiding repeated full scans.

# 101. Parallel scheduling

Independent I/O operations should run concurrently.

Example:

```text
             ┌─ GitHub ─┐
START ───────┼─ Jira ───┼── Join
             └─ Slack ──┘
```

Sequential execution would cost approximately:

```text
Tgithub + Tjira + Tslack
```

Parallel execution approaches:

```text
max(Tgithub, Tjira, Tslack)
```

plus scheduler overhead.

# 102. Join semantics

A join node represents synchronization.

Production variants can include:
- all-of;
- any-of;
- quorum;
- N-of-M;
- first-success;
- collect-successful.

The current DAG semantics naturally implement all-of dependency completion.

# 103. Branch semantics

Condition result:

```text
True / False
```

can activate:

```text
--true-->
--false-->
```

edges.

Operational success is distinct from business boolean output.

A condition node may successfully compute `False`; that is not a node failure.

# 104. Failure edges

Example:

```text
deploy
 ├─ success ─► smoke_test
 └─ failure ─► notify_failure
```

Failure branches make recovery explicit instead of burying it in exception handlers.

# 105. Transform nodes

Transforms should remain deterministic and side-effect free.

Good:
- select fields;
- count;
- merge;
- map;
- normalize.

Bad:
- arbitrary network call;
- shell command;
- hidden database mutation.

External effects belong in tool nodes.

# 106. Why arbitrary `eval` is prohibited

If model-generated text reaches Python `eval`, the planner effectively gains code execution authority.

The supplied `SafeExpressions` is intentionally tiny.

A richer implementation should use a constrained language such as CEL/JSONLogic with:
- no filesystem;
- no network;
- bounded execution;
- bounded memory;
- explicit functions.

# 107. Tool node semantics

A tool node describes capability intent, not transport mechanics.

```text
tool = "jira.issue.create"
```

The Workflow Compiler does not care whether the gateway ultimately implements it through:
- MCP;
- REST;
- GraphQL;
- CLI;
- internal RPC.

That is the architectural value of Connector Gateway.

# 108. Agent node design

A production extension can add:

```text
kind = agent
```

with:

```text
model
system_policy
allowed_tools
max_iterations
max_tokens
max_cost
timeout
output_schema
```

The agent node should be a bounded computation inside the larger deterministic workflow.

# 109. Agent node lifecycle

```text
READY
  ↓
create bounded agent context
  ↓
reason
  ↓
optional gateway tool calls
  ↓
schema-constrained result
  ↓
SUCCEEDED / FAILED
```

Never allow an inner agent to mutate the outer workflow definition without explicit dynamic-plan policy.

# 110. Dynamic replanning

Some tasks need replanning.

Recommended model:

```text
workflow reaches replan node
          │
          ▼
planner receives current structured state
          │
          ▼
proposes subgraph
          │
          ▼
validate + policy
          │
          ▼
append versioned subgraph
```

Do not silently rewrite already executed history.

# 111. Hierarchical DAGs

Large workflows should be decomposed:

```text
IncidentResponse
├── EvidenceCollection
├── Diagnosis
├── Mitigation
└── PostIncidentReport
```

Each subworkflow can have its own version, policy and SLO.

# 112. Map/reduce nodes

Future `map`:

```text
items
 │
 ├─ worker(item1)
 ├─ worker(item2)
 └─ worker(itemN)
```

Then reduce:

```text
results[] → aggregate
```

Hard-limit `N`.

# 113. Human-in-the-loop

Humans may:
- approve;
- reject;
- edit safe parameters;
- provide missing data;
- select alternatives.

Human input should become an auditable state transition, not an invisible prompt mutation.

# 114. Approval security

An approval should authorize the exact planned effect.

Bind:

```text
workflow_hash
run_id
node_id
tool
arguments_hash
tenant
expiry
nonce
```

A changed plan must require a new approval.

# 115. Resume after approval

Production flow:

```text
WAITING_APPROVAL
      │
ApprovalGranted event
      │
      ▼
scheduler verifies binding
      │
      ▼
node becomes READY
```

The included repository exposes the approval storage seam. A production distributed scheduler should consume the approval event and resume automatically.

# 116. Durable execution

Durability means the process can crash without losing logical progress.

It requires:
- persisted state transitions;
- replayable scheduling;
- idempotent node effects;
- durable timers;
- worker leases.

Redis snapshots alone are not the strongest durability model; use SQL/event state for critical workflows.

# 117. Recommended run schema

```text
runs
----
run_id
tenant_id
workflow_id
workflow_version
workflow_hash
status
input_ref
created_at
updated_at
started_at
completed_at
```

# 118. Recommended node-run schema

```text
node_runs
---------
run_id
node_id
attempt
status
lease_token
worker_id
input_ref
output_ref
error_code
started_at
completed_at
```

Unique constraints should prevent duplicate terminal commits.

# 119. State transition transaction

A worker completing a node should atomically:

```text
verify lease/fencing token
update node status
persist output reference
insert outbox event
```

Then commit.

# 120. Scheduler architecture at scale

```text
                    Run State DB
                         │
                         ▼
                    Scheduler
                  /      |      \
                 /       |       \
           Queue A    Queue B    Queue C
              │          │          │
           Workers    Workers    Workers
```

Queues can be partitioned by workload class.

# 121. Workload classes

Examples:

```text
interactive
batch
LLM-heavy
connector-I/O
sandbox
high-risk
```

Separate pools prevent one workload from starving another.

# 122. Tenant fairness

Without fairness, one large tenant can monopolize workers.

Use:
- per-tenant concurrency;
- weighted fair queues;
- token buckets;
- quotas.

# 123. Priority

Priority should be bounded.

Avoid a permanent high-priority stream starving normal work.

Use aging or reserved capacity.

# 124. Worker leases

A scheduler grants a lease:

```text
node_id
worker_id
lease_expiry
fencing_token
```

Worker heartbeats extend it.

If the worker dies, the lease expires and the node can be rescheduled.

# 125. Zombie worker protection

Suppose worker A pauses, loses lease, and worker B executes the node.

When A wakes, it must not commit stale output.

Fencing token:

```text
A token = 10
B token = 11
current = 11
```

A's commit is rejected.

# 126. Timers

Never implement a 24-hour wait as:

```python
await asyncio.sleep(86400)
```

in a production durable runtime.

Persist:

```text
wake_at
```

and have a timer service enqueue the node when due.

# 127. Event waits

Future node:

```text
wait_for:
  event_type: payment.completed
  correlation_id: order-123
```

The event ingestion layer correlates and wakes the workflow.

# 128. Webhooks

External provider webhook:

```text
provider
  ↓
webhook ingress
  ↓
signature verification
  ↓
dedupe
  ↓
event bus
  ↓
workflow correlation
```

Never trust unsigned provider callbacks.

# 129. Long-running operations

For asynchronous provider jobs:

```text
start_export
   ↓
operation_id
   ↓
wait/poll
   ↓
fetch_result
```

Model this explicitly instead of keeping a connector HTTP call open.

# 130. Polling

Polling needs:
- exponential intervals;
- maximum duration;
- provider rate awareness;
- durable next-poll timestamp.

# 131. Workflow cancellation

States:

```text
CANCEL_REQUESTED
CANCELLED
```

Running external effects may not be reversible.

Cancellation should prevent future eligible nodes while allowing reconciliation of in-flight effects.

# 132. Pause/resume

Operational pause is useful during incidents.

```text
RUNNING → PAUSED → RUNNING
```

A pause should not discard leases blindly; define behavior for already-running nodes.

# 133. Retry ownership

If:
- workflow retries 3 times;
- Connector Gateway retries 3 times;
- provider SDK retries 3 times;

one logical node may trigger many attempts.

Assign responsibility:
- SDK: minimal transport retry;
- gateway: bounded short transient retry;
- workflow: semantic task retry/reconciliation.

# 134. Unknown outcome

Most important distributed-systems case:

```text
send write
provider commits
response lost
```

The node cannot safely be labeled simply failed.

Production state should support:

```text
INDETERMINATE
```

followed by reconciliation.

# 135. Reconciliation node

Example:

```text
payment.create → timeout/unknown
       │
       ▼
payment.lookup_by_idempotency_key
       │
       ├─ found → treat original as success
       └─ absent → safe retry
```

# 136. Saga design

Sagas provide semantic compensation, not ACID rollback.

Track both forward and compensating actions.

Example:

```text
reserve inventory ✓
charge card ✓
shipment creation ✗
refund card
release inventory
```

# 137. Workflow lineage

For every output record:

```text
producer node
input references
tool invocation ID
provider request ID
workflow version
timestamp
```

Lineage improves audit and debugging.

# 138. Large outputs

Do not place 100 MB tool outputs in Redis/SQL rows.

Store:
- object in object storage;
- checksum;
- URI/reference;
- metadata/classification in state DB.

# 139. Data passing

Prefer references between nodes for large data:

```text
artifact://tenant/run/node/output
```

Small structured values can remain inline.

# 140. Data retention

Different artifacts require different retention:
- run metadata;
- audit;
- tool outputs;
- model prompts;
- approvals.

Define policy by classification and legal requirements.

# 141. Secrets

Workflow specs should reference secrets symbolically:

```text
secret_ref
```

The executor should not expose plaintext credentials to the planner.

Ideally external credentials are entirely handled by Connector Gateway.

# 142. Policy engine

A mature pre-execution policy can answer:

```text
Can tenant X run workflow Y?
Can this workflow use tool Z?
Does node N require approval?
Can classified data flow to destination D?
Is budget B exceeded?
```

# 143. Data-flow policy

Example:

```text
RESTRICTED data
     │
     ├─ internal approved tool ✓
     └─ public SaaS tool ✗
```

Static workflow analysis can detect prohibited flows before execution.

# 144. Tool provenance

A planner should know:
- tool owner;
- version;
- risk;
- schema;
- environment;
- reliability;
- deprecation.

Tool descriptions are not enough for enterprise planning.

# 145. Compiler prompt architecture

A production planner prompt should provide:
1. user goal;
2. trusted orchestration rules;
3. candidate tool schemas;
4. constraints;
5. output schema.

Retrieved web/tool content should never be inserted into trusted instruction sections.

# 146. Plan quality evaluation

Offline dataset:

```text
goal
expected capabilities
expected dependencies
forbidden actions
required approvals
```

Metrics:
- valid graph rate;
- correct tool selection;
- dependency correctness;
- unsafe-plan rate;
- unnecessary-node count;
- cost;
- execution success.

# 147. Compiler regression tests

Whenever:
- model changes;
- prompt changes;
- tool catalog changes;

run the evaluation suite.

A higher-capability model is not automatically a safer compiler.

# 148. Workflow optimization

After validation, an optimizer may:
- parallelize independent nodes;
- remove duplicate reads;
- combine compatible fetches;
- cache deterministic reads.

Optimization must preserve semantics and policy.

# 149. Common-subexpression elimination

If two branches request the same immutable read with identical authorization context, a planner/runtime can reuse it.

Do not deduplicate writes.

# 150. Critical-path optimization

Prioritize nodes on the estimated critical path when worker capacity is constrained.

This can reduce end-to-end latency without increasing total work.

# 151. Speculative execution

For safe read-only alternatives, execute candidates in parallel and accept first successful result.

Never use speculative execution for consequential writes.

# 152. Caching

Cache only when semantics allow.

Cache key may need:

```text
tenant
tool version
arguments
authorization context
data version
```

# 153. Observability architecture

```text
Workflow API
   │ trace
   ▼
Scheduler
   │
   ├ node spans
   ▼
Connector Gateway
   │
   ▼
Provider
```

Propagate correlation IDs across the whole path.

# 154. Structured logs

Recommended event:

```json
{
  "run_id":"...",
  "workflow":"incident-response",
  "workflow_version":7,
  "node_id":"logs_search",
  "attempt":2,
  "tenant":"...",
  "status":"succeeded",
  "duration_ms":381
}
```

Never log secrets.

# 155. Metrics taxonomy

API:
- request rate;
- error rate;
- latency.

Compiler:
- valid-plan rate;
- validation failures;
- node count distribution.

Runtime:
- active runs;
- ready nodes;
- node latency;
- retries;
- failures.

Infrastructure:
- queue depth;
- worker utilization;
- DB/Redis latency.

# 156. SLO decomposition

Overall workflow success depends on:
- compiler;
- runtime;
- gateway;
- providers.

Measure each separately.

Otherwise provider outages appear as orchestrator reliability regressions.

# 157. Alert examples

- scheduler cannot make progress;
- queue age above threshold;
- checkpoint errors;
- approval backlog;
- abnormal retry rate;
- node INDETERMINATE spike;
- compiler invalid-plan spike;
- provider-specific failures.

# 158. Capacity model

Approximate active I/O concurrency:

```text
node_start_rate × average_node_duration
```

Example:

```text
5,000 nodes/s × 0.4 s ≈ 2,000 active I/O nodes
```

Use async I/O, but still size:
- sockets;
- connection pools;
- memory;
- queues;
- provider quota.

# 159. Scaling the scheduler

Options:
- shard by run ID;
- shard by tenant;
- shard by cell;
- partition ready queues.

Avoid two schedulers owning the same run without fencing.

# 160. Cell-based deployment

```text
                Global routing
               /              \
          Cell India        Cell EU
         /    |    \       /   |   \
       API Scheduler DB   API Scheduler DB
```

This limits blast radius and supports residency.

# 161. Multi-region

Choose between:
- active/passive per tenant;
- home-region execution;
- active/active with careful state ownership.

Durable workflow state is difficult to multi-master safely. Prefer clear ownership.

# 162. Disaster recovery

Define:
- workflow-state RPO;
- audit RPO;
- registry RPO;
- RTO.

Test restoration, not just backups.

# 163. Deployment safety

Use:
- canary;
- backward-compatible state schema;
- versioned workers;
- workflow-version pinning;
- graceful draining.

Old runs may outlive several deployments.

# 164. Worker compatibility

A run created under compiler/runtime version X may resume under Y.

Persist version metadata and define compatibility.

For breaking semantics, keep old workers available until old runs complete/migrate.

# 165. Database migrations

Use expand/contract:

```text
add new nullable field
deploy compatible code
backfill
switch reads/writes
remove old field later
```

Avoid breaking active long-running workflows.

# 166. CI pipeline

```text
ruff
pytest
graph property tests
security tests
integration tests
container build
SBOM
scan
sign
staging
load test
canary
production
```

# 167. Production local stack

Recommended development stack:

```text
Workflow Compiler :8090
Redis             :6379
Postgres          :5432
Connector Gateway :8080
```

The included Compose starts the first three; Connector Gateway is a separately deployable project.

# 168. Full run sequence

Terminal 1 — Connector Gateway:

```bash
cd connector-gateway-professional
cp .env.example .env
docker compose up --build
```

Terminal 2 — Workflow Compiler:

```bash
cd workflow-compiler-complete-professional
cp .env.example .env
docker compose up --build
```

If both run in independent Docker Compose networks, configure `CONNECTOR_GATEWAY_URL` to a host/network address reachable from the workflow container.

# 169. Native run sequence

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'

export ENV=dev
export REDIS_URL=redis://localhost:6379/0
export CONNECTOR_GATEWAY_URL=http://localhost:8080

uvicorn app.main:app --host 0.0.0.0 --port 8090
```

# 170. API reference

## `POST /v1/compile`

Input:

```json
{
  "goal":"...",
  "hints":{}
}
```

Output: `WorkflowSpec`.

## `POST /v1/validate`

Input: `WorkflowSpec`.

Output:

```json
{"valid":true}
```

## `POST /v1/run`

Input:

```json
{
  "workflow":{},
  "inputs":{},
  "idempotency_key":"optional"
}
```

Output: run state/results.

## `GET /v1/runs/{run_id}`

Returns checkpointed state.

## `POST /v1/runs/{run_id}/approvals/{node_id}`

Records an approval seam.

## `GET /metrics`

Prometheus exposition.

# 171. Example: incident workflow

```text
                 alerts
                   │
        ┌──────────┼──────────┐
        ▼          ▼          ▼
       logs      metrics    deploys
        └──────────┼──────────┘
                   ▼
                diagnose
                   │
               condition
              /          \
          benign         rollback needed
            │                 │
          report          approval
                              │
                           rollback
                              │
                         verify health
```

This is a strong example of combining read-only autonomous investigation with controlled write actions.

# 172. Example: software engineering workflow

```text
issue
  ↓
analyze
  ↓
agent implementation
  ↓
tests
  ↓
security scan
  ↓
human review
  ↓
create PR
```

The coding agent is a bounded node, not the entire orchestration runtime.

# 173. Example: research workflow

```text
query expansion
       │
  ┌────┼────┐
  ▼    ▼    ▼
source source source
  └────┼────┘
       ▼
    extract
       ▼
    dedupe
       ▼
   evidence map
       ▼
    synthesis
```

# 174. Example: data pipeline

```text
discover data
      ↓
parallel extract
      ↓
validate
      ↓
transform
      ↓
quality gate
      ↓
publish
```

# 175. Example: customer-support resolution

```text
ticket
  ↓
classify
  ├─ informational → knowledge search → response
  └─ account action → inspect account → approval/policy → action
```

# 176. Example: security response

```text
alert
  ↓
enrichment fan-out
  ↓
risk assessment
  ↓
condition
  ├─ low → record
  └─ high → approval → isolate resource
```

# 177. Example: deployment workflow

```text
build
 ↓
unit tests
 ↓
integration tests
 ↓
security scan
 ↓
approval
 ↓
canary
 ↓
observe
 ↓
condition
 ├─ healthy → rollout
 └─ unhealthy → rollback
```

# 178. Example: document-processing workflow

```text
ingest
 ↓
extract
 ↓
classify
 ├─ invoice
 ├─ contract
 └─ report
 ↓
domain processing
 ↓
archive
```

# 179. Example: multi-agent workflow

```text
                    Planner
                 /     |      \
                ▼      ▼       ▼
          Researcher Coder  Analyst
                \      |       /
                 \     |      /
                    Reviewer
                       │
                    Publisher
```

Each agent receives only the tools required by its node.

# 180. Muse orchestration model

A Muse-like persistent assistant benefits from three independent state domains:

```text
conversation / memory
workflow execution state
external system state
```

Map them to:

```text
Agent Memory Server
Workflow Compiler
Connector Gateway/providers
```

Conflating them makes recovery and security harder.

# 181. Memory interaction

Before compiling:

```text
goal + relevant durable memories
```

may help the planner.

During execution, store only selected durable facts back to memory.

Do not dump every checkpoint into semantic memory.

# 182. Workflow Compiler + Memory Server

```text
Muse
 │
 ├─ recall relevant context ─────► Memory Server
 │
 ├─ compile/run task ────────────► Workflow Compiler
 │                                    │
 │                                    ▼
 │                              Connector Gateway
 │
 └─ remember useful outcome ─────► Memory Server
```

# 183. Workflow Compiler + Connector Gateway

The two layers intentionally duplicate some reliability concepts such as timeout and idempotency because they operate at different scopes.

Workflow:
- task semantics;
- dependencies;
- task retry.

Gateway:
- capability policy;
- transport;
- short transient retry;
- provider idempotency.

Coordinate them to avoid multiplication.

# 184. Three-project platform

```text
┌──────────────────────────────────────────────────────────┐
│                    MUSE / AGENT                          │
└──────┬──────────────────┬───────────────────────┬────────┘
       │                  │                       │
       ▼                  ▼                       ▼
┌─────────────┐    ┌────────────────┐     ┌────────────────┐
│Memory Server│    │Workflow Compiler│     │Agent reasoning │
└──────┬──────┘    └───────┬────────┘     └────────────────┘
       │                    │
       │                    ▼
       │            ┌────────────────┐
       └───────────►│Connector Gateway│
                    └───────┬────────┘
                            │
                  MCP / REST / GraphQL / CLI
```

# 185. What makes this Principal-level

The project is not Principal-level merely because it uses an LLM.

The important architecture topics are:
- stable IR design;
- compiler/runtime separation;
- deterministic safety boundary;
- DAG scheduling;
- durable execution;
- distributed leases/fencing;
- idempotency;
- ambiguous side effects;
- sagas;
- multi-tenancy;
- cell architecture;
- governance;
- observability;
- failure semantics;
- version compatibility;
- agent/tool security.

# 186. Design review checklist

Before approving a new workflow capability ask:

**Correctness**
- Is graph semantics deterministic?
- Are retries safe?
- What happens after crash?

**Security**
- Can planner escalate authority?
- Are approvals exact?
- Is untrusted content separated?

**Reliability**
- Are side effects idempotent?
- Are unknown outcomes reconciled?
- Are queues bounded?

**Scale**
- What is max fan-out?
- Which quota is limiting?
- Is tenant fairness enforced?

**Operations**
- Can operators inspect/recover?
- Are transitions auditable?
- Are versions reproducible?

# 187. Common anti-patterns

## LLM as scheduler

Bad:

```text
Ask model every second what should run next.
```

Use deterministic scheduling after compilation.

## Arbitrary generated code

Bad:

```text
model → Python → exec()
```

Use typed IR.

## Infinite agent loops

Bound iterations/time/cost.

## Hidden side effects in transforms

Transforms should be pure.

## Retry everything

Understand side-effect semantics.

## Approval by free-text message

Bind approval to exact plan/action.

## Workflow state only in process memory

Persist critical state.

# 188. Operational maturity levels

### Level 1
Single-process DAG execution.

### Level 2
Redis checkpoints, bounded retries, gateway integration.

### Level 3
SQL state, queue workers, audit, OIDC, signed approvals.

### Level 4
leases/fencing, durable timers, multi-cell, policy-as-code.

### Level 5
multi-region, semantic discovery, adaptive bounded agent nodes, automated plan evaluation and governance.

The repository implements a strong Level 2 foundation and documents the concrete evolution path.

# 189. Recommended production extensions directory

A future repository can add:

```text
app/
├── planners/
│   ├── openai.py
│   └── deterministic.py
├── scheduler/
│   ├── leases.py
│   └── ready_queue.py
├── persistence/
│   ├── postgres.py
│   └── outbox.py
├── policy/
│   └── client.py
├── workers/
│   └── node_worker.py
├── timers/
│   └── scheduler.py
└── agents/
    └── bounded_agent.py
```

# 190. Quick-start from zero

```bash
# Extract
unzip workflow-compiler-complete-professional.zip
cd workflow-compiler-complete-professional

# Configure
cp .env.example .env

# Start
docker compose up --build

# Verify
curl http://localhost:8090/health/live
curl http://localhost:8090/health/ready

# Compile
curl -X POST http://localhost:8090/v1/compile \
  -H 'content-type: application/json' \
  -d '{"goal":"Understand this task","hints":{}}'

# Run local no-tool workflow
curl -X POST http://localhost:8090/v1/run \
  -H 'content-type: application/json' \
  -d "{
    \"workflow\":$(cat examples/conditional.json),
    \"inputs\":{\"message\":\"hello\"}
  }"

# Tests
docker compose exec workflow pytest -q

# Metrics
curl http://localhost:8090/metrics

# Logs
docker compose logs -f workflow

# Stop
docker compose down
```

# 191. Production-readiness statement

This repository contains functioning application code and demonstrates the architecture with runnable local infrastructure.

A universally “production-ready” distributed workflow system cannot truthfully ship preconfigured identity, organization policy, cloud networking, secrets, provider credentials, compliance controls, regional topology and operational SLOs because those are deployment-specific.

Accordingly, the project:
- implements the core compiler/DAG runtime;
- implements concrete safety boundaries;
- provides deployment artifacts;
- documents missing enterprise integrations explicitly;
- exposes clean extension seams rather than hiding them behind placeholders.

That distinction is important in professional infrastructure engineering.

# 192. Final architecture principle

A capable orchestrator should make this transition:

```text
"Please investigate the incident and roll back if necessary."
```

into:

```text
Goal
 ↓
Validated plan
 ↓
Immutable workflow
 ↓
Parallel evidence collection
 ↓
Deterministic decision structure
 ↓
Approval boundary
 ↓
Governed external action
 ↓
Durable result
```

The LLM supplies semantic intelligence.

The Workflow Compiler supplies structure.

The execution runtime supplies durability.

The Connector Gateway supplies authority and isolation.

The Memory Server supplies continuity.

Together they turn a conversational agent into a controllable long-running orchestration platform.

## Meta / Facebook engineering — repository-specific visual gallery

**Compiled Meta business workflows with deterministic execution.** Reuse app/models.py, compiler.py, validator.py, executor.py, gateway.py, checkpoint.py and approvals.py. Add typed Meta report and message-draft capabilities through governed Connector Gateway.

Independent proposed adaptations; no live Meta integration, official affiliation, internal architecture or measured outcomes claimed. Validate API version, app review, permissions and platform terms before implementing.

### 01. Natural language to business IR

![Workflow-Compiler-Muse-Orchestration-Platform: Natural language to business IR](docs/graphics/meta-facebook/01-natural-language-to-business-ir.svg)

**Concept and step-by-step workflow:** Compile goal into typed nodes and edges rather than executable model-generated code; validate graph, tool effects and dependencies before starting.

**Diagram reading guide:** Business goal → Compile typed WorkflowSpec → Static DAG validator → Resolve tool contracts → Durable execution. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse compiler.py and validator.py; add approved Meta capability hints and explicit result schemas.

**Expected outputs, failure handling and validation:** Reject cycles, unknown tools and undeclared mutation.

### 02. Parallel campaign report workflow

![Workflow-Compiler-Muse-Orchestration-Platform: Parallel campaign report workflow](docs/graphics/meta-facebook/02-parallel-campaign-report-workflow.svg)

**Concept and step-by-step workflow:** Schedule independent read nodes concurrently, wait at join, reconcile metric grain/attribution/currency, then summarize with evidence.

**Diagram reading guide:** Account-scoped run → Read ad-set report; Account-scoped run → Read placement report; Read ad-set report → Join compatible metrics; Read placement report → Join compatible metrics; Join compatible metrics → Reviewed summary. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse executor.py concurrent independent nodes and join semantics; add gateway tool contracts for Meta read adapters.

**Expected outputs, failure handling and validation:** Incompatible report or failed predecessor prevents complete summary.

### 03. Conditional business support flow

![Workflow-Compiler-Muse-Orchestration-Platform: Conditional business support flow](docs/graphics/meta-facebook/03-conditional-business-support-flow.svg)

**Concept and step-by-step workflow:** Normalize authorized event, route on validated intent condition, execute correct read branch and prepare draft only when policy allows.

**Diagram reading guide:** Inbound business event → Validate metadata; Validate metadata → Catalog inquiry; Validate metadata → Support inquiry; Catalog inquiry → Policy condition; Support inquiry → Policy condition; Policy condition → Draft handoff. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse condition nodes, expressions.py and typed edges; webhook ingress is a proposed separate adapter.

**Expected outputs, failure handling and validation:** Unknown condition routes to clarification/handoff; no automatic outbound message.

### 04. Workflow IR contract matrix

![Workflow-Compiler-Muse-Orchestration-Platform: Workflow IR contract matrix](docs/graphics/meta-facebook/04-workflow-ir-contract-matrix.svg)

**Concept and step-by-step workflow:** Define every node's typed inputs, dependencies, condition and failure handling before execution; preserve policy metadata in compiled IR.

**Diagram reading guide:** Independent dimensions: Node kind; Input schema; Success or failure edge; Condition expression; Timeout and retry; Idempotency key. No measured values are implied.

**How to adapt the current repository:** Reuse WorkflowSpec and validator; add capability-specific Meta resource/account fields with explicit allowlist.

**Expected outputs, failure handling and validation:** Test missing node, invalid condition and unbounded retry; reject before runtime.

### 05. Approval checkpoint lifecycle

![Workflow-Compiler-Muse-Orchestration-Platform: Approval checkpoint lifecycle](docs/graphics/meta-facebook/05-approval-checkpoint-lifecycle.svg)

**Concept and step-by-step workflow:** Persist exact proposal and checkpoint before pausing; resume only under same run and approved payload, revalidate current authorization.

**Diagram reading guide:** Run persisted → Draft generated → Approval waiting → Restart and resume → Manual handoff. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse Redis checkpoints and approvals.py; future message send needs reconciliation and durable provider correlation.

**Expected outputs, failure handling and validation:** Test restart during approval and changed payload; no live send.

### 06. Retry and uncertain effects

![Workflow-Compiler-Muse-Orchestration-Platform: Retry and uncertain effects](docs/graphics/meta-facebook/06-retry-and-uncertain-effects.svg)

**Concept and step-by-step workflow:** Retry transient reads within limits; distinguish uncertain external writes and reconcile before possible retry. Persist attempts and deadline.

**Diagram reading guide:** Node failure → Classify error → Bounded backoff → Reconcile ambiguous effect → Continue or fail. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse executor retry/timeout and per-run/node idempotency; add provider-specific status handling for future approved effects.

**Expected outputs, failure handling and validation:** Rate limit exhaustion and unknown send status stop safely; no duplicate action.

### 07. Gateway capability isolation

![Workflow-Compiler-Muse-Orchestration-Platform: Gateway capability isolation](docs/graphics/meta-facebook/07-gateway-capability-isolation.svg)

**Concept and step-by-step workflow:** Executor submits typed capability ID and scope, gateway resolves approved provider manifest and validates effect policy, then returns bounded evidence.

**Diagram reading guide:** Workflow executor → Connector Gateway; Connector Gateway → Meta report tool; Connector Gateway → Catalog read tool; Connector Gateway → Draft tool; Connector Gateway → Policy and audit. Arrows indicate proposed processing or dependency relationships, not proof of causality.

**How to adapt the current repository:** Reuse gateway.py/JWT scopes and existing Connector Gateway integration; register proposed Meta tool contracts separately.

**Expected outputs, failure handling and validation:** No arbitrary Graph URL or token in model context; unauthorized call rejected.

### 08. Workflow validation suite

![Workflow-Compiler-Muse-Orchestration-Platform: Workflow validation suite](docs/graphics/meta-facebook/08-workflow-validation-suite.svg)

**Concept and step-by-step workflow:** Use synthetic report and business event workflows, mock gateway, assert node ordering, deterministic outputs and side-effect absence.

**Diagram reading guide:** Independent dimensions: DAG acyclicity; Join barrier; Condition routing; Retry bound; Tenant checkpoint; Approval integrity. No measured values are implied.

**How to adapt the current repository:** Extend test_compiler.py, test_validator.py and executor tests with specific provider fixtures.

**Expected outputs, failure handling and validation:** No actual Meta API execution or measured runtime SLA claimed.

Official references: [Meta Marketing API](https://developers.facebook.com/docs/marketing-api/) · [Graph API](https://developers.facebook.com/docs/graph-api/overview/) · [WhatsApp Business Platform](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview).

## Microsoft / Azure engineering — repository-specific visual gallery

**Typed Copilot-style workflow compilation and Azure-hosted execution.** Reuse app/models.py, compiler.py, validator.py, executor.py, gateway.py, checkpoint.py, approvals.py and observability.py. Add Microsoft-specific tool contracts, not arbitrary model-generated executable code.

Independent proposed adaptations; no claim of live Microsoft integration, internal architecture, certification or measured results.

### 01. Copilot goal to typed workflow IR

![Workflow-Compiler-Muse-Orchestration-Platform: Copilot goal to typed workflow IR](docs/graphics/microsoft-azure/01-copilot-goal-to-typed-workflow-ir.svg)

**Concept and step-by-step workflow:** Convert user goal into typed tool, transform, condition, join and approval nodes; validate edges, schema and effects before execution.

**Diagram reading guide:** Natural-language business goal → Compile WorkflowSpec; Compile WorkflowSpec → Validate typed DAG; Validate typed DAG → Bind tool contracts; Bind tool contracts → Run. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Reuse compiler.py and validator.py; register approved Work IQ/Graph/Power Platform capability hints with explicit input/output contracts.

**Expected outputs, failure handling and validation:** Reject cycle, missing node and unknown tool; no unapproved mutation.

### 02. Parallel briefing workflow

![Workflow-Compiler-Muse-Orchestration-Platform: Parallel briefing workflow](docs/graphics/microsoft-azure/02-parallel-briefing-workflow.svg)

**Concept and step-by-step workflow:** Schedule independent read tasks concurrently; join required outputs with compatible event IDs and source permissions before synthesis.

**Diagram reading guide:** Meeting brief → Calendar read; Meeting brief → Authorized file search; Meeting brief → Mail context; Calendar read → Join evidence; Authorized file search → Join evidence; Mail context → Join evidence. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Reuse executor.py independent-node concurrency and join semantics; integrate approved MCP/REST reads through gateway.py.

**Expected outputs, failure handling and validation:** Slow branch must complete or report explicit failure; no unsupported final briefing.

### 03. Conditional enterprise approval path

![Workflow-Compiler-Muse-Orchestration-Platform: Conditional enterprise approval path](docs/graphics/microsoft-azure/03-conditional-enterprise-approval-path.svg)

**Concept and step-by-step workflow:** Evaluate deterministic condition and route to safe read or approval path; only selected branches execute. Join handles skipped branches explicitly.

**Diagram reading guide:** Requested action → Risk condition; Risk condition → Read-only route; Risk condition → Review route; Read-only route → Typed disposition; Review route → Typed disposition. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Reuse conditions, expressions.py and typed edge semantics; add Microsoft connector effect classification and human approval payload schema.

**Expected outputs, failure handling and validation:** Test false condition and blocked dependency; no accidental execution of unselected branch.

### 04. Redis checkpoint and resume

![Workflow-Compiler-Muse-Orchestration-Platform: Redis checkpoint and resume](docs/graphics/microsoft-azure/04-redis-checkpoint-and-resume.svg)

**Concept and step-by-step workflow:** Persist node state before waiting, reload checkpoint on restart, validate payload and workflow version before resume. Keep completed effects immutable.

**Diagram reading guide:** Run ID → Persist node status; Persist node status → Approval waiting; Approval waiting → Restart and reload; Restart and reload → Resume eligible node. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Reuse checkpoint.py and approvals.py; evaluate Azure-managed Redis persistence/recovery configuration or durable store extension explicitly.

**Expected outputs, failure handling and validation:** No stale approval, lost decision or duplicate node execution in recovery fixtures.

### 05. Gateway deadlines and safe retry

![Workflow-Compiler-Muse-Orchestration-Platform: Gateway deadlines and safe retry](docs/graphics/microsoft-azure/05-gateway-deadlines-and-safe-retry.svg)

**Concept and step-by-step workflow:** Set timeout per node within run deadline, honor retry safety and provider throttling, stop when remaining budget exhausted. Uncertain writes require reconciliation.

**Diagram reading guide:** Node invocation → Deadline budget; Deadline budget → Retryable read error; Retryable read error → Bounded backoff; Bounded backoff → Result or failure. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Reuse executor retry/idempotency and gateway.py; map Microsoft provider retry and correlation semantics to typed errors.

**Expected outputs, failure handling and validation:** Rate-limit exhaustion and timeout remain explicit; no blind retry of send/update.

### 06. Workflow compilation and execution tests

![Workflow-Compiler-Muse-Orchestration-Platform: Workflow compilation and execution tests](docs/graphics/microsoft-azure/06-workflow-compilation-and-execution-tests.svg)

**Concept and step-by-step workflow:** Compile synthetic business goals, compare typed IR, execute against scripted Microsoft tools and verify expected ordering, scope and effects.

**Diagram reading guide:** Golden plan → DAG validity; Golden plan → Join and condition checks; Golden plan → Approval and replay; DAG validity → Release decision; Join and condition checks → Release decision; Approval and replay → Release decision. Arrows describe proposed processing/dependencies, with branching semantics explained above.

**How to adapt the current repository:** Extend test_compiler.py/test_validator.py and executor fixtures with mock Microsoft resource operations; optional Azure Monitor export.

**Expected outputs, failure handling and validation:** No native Copilot Studio or Power Automate deployment implied; gate on deterministic orchestration.

References: [Azure architecture center](https://learn.microsoft.com/en-us/azure/architecture/) · [Microsoft Graph](https://learn.microsoft.com/en-us/graph/overview) · [Foundry Agent Service](https://learn.microsoft.com/en-us/azure/foundry/agents/overview).

## Netflix engineering — repository-specific visual gallery

**Compiled studio production workflow IR.** Reuse typed WorkflowSpec, compiler, validator, executor, conditions, joins, checkpoints and approval. Add media capability contracts rather than model-generated executable scripts.

Independent proposed adaptations inspired by public engineering writing; no private Netflix access, deployed integration, certification or measured results. Examples use fictional or appropriately licensed data.

### 01. Studio request compilation

![Workflow-Compiler-Muse-Orchestration-Platform: Studio request compilation](docs/graphics/netflix/01-studio-request-compilation.svg)

**Concept and step-by-step architecture:** Compile editorial or media-processing goal into typed nodes, dependencies and required output artifacts; reject unsupported capabilities before executing.

**Diagram reading guide:** Production goal → Typed media WorkflowSpec; Typed media WorkflowSpec → Static DAG validation; Static DAG validation → Capability binding; Capability binding → Durable run. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse app/compiler.py, validator.py and models.py; add shot analysis, package validation and draft-review capability contracts.

**Expected outputs, failure handling and validation:** Reject cycles, unknown tool and undeclared write; no live Netflix service.

### 02. Shot analysis concurrent DAG

![Workflow-Compiler-Muse-Orchestration-Platform: Shot analysis concurrent DAG](docs/graphics/netflix/02-shot-analysis-concurrent-dag.svg)

**Concept and step-by-step architecture:** Dispatch independent typed nodes on one asset revision, enforce join completion and validate output schema and source digest before next stage.

**Diagram reading guide:** Pinned asset digest → Visual metadata tool; Pinned asset digest → Audio metadata tool; Visual metadata tool → Join validated outputs; Audio metadata tool → Join validated outputs; Join validated outputs → Reviewable manifest. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse executor.py parallel execution and join; add media-specific input/output models and deterministic artifact-reference checks.

**Expected outputs, failure handling and validation:** Slow branch cannot be skipped; invalid output blocks manifest.

### 03. Conditional media review routing

![Workflow-Compiler-Muse-Orchestration-Platform: Conditional media review routing](docs/graphics/netflix/03-conditional-media-review-routing.svg)

**Concept and step-by-step architecture:** Use deterministic condition to route accepted package or revision request; only selected branch executes. Keep skipped branch distinct from failure.

**Diagram reading guide:** Validated artifact → Technical quality condition; Technical quality condition → Pass route; Technical quality condition → Revision route; Pass route → Typed outcome; Revision route → Typed outcome. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse condition nodes and expressions.py; define technical quality predicates and revision limits outside model.

**Expected outputs, failure handling and validation:** Test invalid predicate and false branch; no unapproved publication.

### 04. Version-bound editorial approval

![Workflow-Compiler-Muse-Orchestration-Platform: Version-bound editorial approval](docs/graphics/netflix/04-version-bound-editorial-approval.svg)

**Concept and step-by-step architecture:** Bind reviewer to exact asset and destination; persist approval pause and revalidate current revision and rights on resume.

**Diagram reading guide:** Proposed export → Exact artifact digest; Exact artifact digest → Approval pause; Approval pause → Checkpoint restore; Checkpoint restore → Resume or deny. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse checkpoint.py and approvals.py; add media digest and expiry to existing approval contract.

**Expected outputs, failure handling and validation:** Changed digest requires new review; test restart and duplicate signal.

### 05. Tool gateway and media retry

![Workflow-Compiler-Muse-Orchestration-Platform: Tool gateway and media retry](docs/graphics/netflix/05-tool-gateway-and-media-retry.svg)

**Concept and step-by-step architecture:** Enforce per-node deadline and scope; retry safe reads or deterministic idempotent transforms only, reconcile ambiguous external writes before repeat.

**Diagram reading guide:** Typed activity → Gateway scope; Gateway scope → Read or transform attempt; Read or transform attempt → Outcome reconciliation; Outcome reconciliation → Retry or terminal. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Reuse gateway.py and executor retry semantics; register approved local media tools with explicit effects and output digest.

**Expected outputs, failure handling and validation:** No arbitrary shell or unbounded encoding; reject unknown effect.

### 06. Studio compiler regression

![Workflow-Compiler-Muse-Orchestration-Platform: Studio compiler regression](docs/graphics/netflix/06-studio-compiler-regression.svg)

**Concept and step-by-step architecture:** Compile synthetic production tasks and compare expected IR, dependency order, effects and approval transitions against scripted tools.

**Diagram reading guide:** Golden production goals → DAG validity; Golden production goals → Join and branch checks; Golden production goals → Approval replay; DAG validity → Release verdict; Join and branch checks → Release verdict; Approval replay → Release verdict. Arrows represent proposed processing dependencies; conditions and joins follow the workflow above.

**How to adapt the current repository:** Extend compiler/validator/executor tests with media fixtures, retain existing Muse and Microsoft galleries.

**Expected outputs, failure handling and validation:** No Netflix workflow parity or deployed integration.

Public inspiration: [Netflix Technology Blog](https://netflixtechblog.com/production-media-management-transforming-media-workflows-by-leveraging-the-cloud-1174699e4a08). The diagrams are independent application proposals, not a reproduction of Netflix's architecture.
