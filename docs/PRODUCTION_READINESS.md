# Production readiness checklist — v1.6.8

## Local inference lifecycle

- Endpoint readiness is explicitly separated from task capability; a listed 135M model is not presented as suitable for the measured grounded platform-QA contract.
- Low-RAM experiments retain one target runtime and unload non-target local models.
- Launcher shutdown performs graceful provider cleanup before terminating the API.
- vLLM cleanup targets only the selected Ubuntu distribution, not global WSL/Docker state.
- LM Studio force cleanup requires explicit confirmation and accepts no arbitrary process name.
- Resource snapshots and diagnostics record loaded-model and process evidence before support conclusions are made.

## Implemented and locally validated

- idempotent commands and replay-safe local runs;
- durable ordered event trace;
- timeout, exponential retry, circuit breaker and bulkhead;
- tool allowlist, prompt-injection detection and human approval policy;
- structured evidence, provider metadata and audit trail;
- REST/SSE and local gRPC network tests;
- strict OpenAI-compatible LLM protocol probe plus deterministic fallback;
- compact prompt contracts, bounded generation, duplicate normalization and explicit fallback audit metrics;
- reliable disk outbox on broker failure;
- A/B benchmark, end-to-end load test and deterministic failure drill;
- protected one-click Control API, background jobs, progress and logs;
- correct interpolated p95/p99 calculations.
- task-aware routing that avoids a full graph for simple product Q&A;
- raw model output and prompt settings retained before semantic normalization;
- semantic acceptance with `invalid_output` rather than a false successful completion;
- archived A/B boundaries plus serialized C v4/D execution for low-RAM machines;
- transparent Direct AI Chat separated from grounded acceptance and the six-agent workflow;
- independent Schema/Evidence/Grounding/Policy gates; invalid raw output is not projected into a client answer;
- WSL VHDX path/size inventory and lifecycle before/after snapshots;
- external-provider one-click paths that skip WSL/vLLM installation;
- 24-case evaluation protocol with no generator-visible gold answer; real model results remain deliberately provisional;
- authenticated streaming export of the complete versioned log catalog.

## One-click enterprise validation

The UI can install optional packages, execute LangGraph E2E, start/stop Docker Compose and validate:

- PostgreSQL cross-process Run Store;
- Kafka event bus and command worker;
- RabbitMQ command worker and DLX configuration;
- TaskIQ worker process status;
- gRPC SubmitRun/GetRun path;
- Jaeger, Prometheus and Grafana ports;
- separate enterprise API on port 8244.

## Still required before real production

Authentication/authorization, corporate secret manager, real CRM and LLM gateways, target-cluster integration tests, SLO/error budgets, backup/restore, chaos/failover exercises, security review, data-residency review, cost controls and operational ownership.

Not claimed: bank production traffic, commercial SLA, Hadoop cluster, actual multi-region deployment or real customer data.
