# Threat Model

The workflow compiler treats natural-language plans, LLM output, connector output and external content as untrusted.

Primary threats:
- prompt injection changing intended workflow;
- generated graph bypassing approval;
- arbitrary code expression injection;
- cross-tenant checkpoint access;
- duplicate side effects caused by retries;
- malicious connector output;
- DAG explosion/resource exhaustion;
- unauthorized tool selection.

Controls:
- deterministic typed workflow IR;
- graph validation before execution;
- no Python `eval`;
- authorization outside planner;
- tool effects delegated to Connector Gateway;
- tenant-scoped checkpoints;
- bounded concurrency, retries and timeouts;
- approval nodes;
- idempotency keys per run/node.

Production should additionally bind approval cryptographically to workflow hash, node, tool, arguments, tenant and expiry.
