# Senior AI-engineer (AI-Агенты), Сбер — evidence map v1.6.8

This repository is aligned to the vacancy's engineering problem: end-to-end agents for corporate sales, production reliability, parallel/asynchronous orchestration, integration boundaries and measurable effect. v1.6.8 adds explicit product-mode boundaries, a concrete model-evaluation decision gate and a recruiter-facing maturity map instead of presenting a long technology list as proof of production readiness.

## The interview story

The selected strict Local vLLM completed transport recovery correctly, but the application returned an irrelevant account/pilot brief for a request asking for three platform advantages. The diagnosis separates four layers:

1. **Inference transport:** the same provider recovered from context overflow; no hidden model substitution occurred.
2. **Task routing:** a simple product question was wrongly sent to a six-agent CRM workflow.
3. **Content provenance:** the model omitted semantic sections and the old normalizer inserted trusted defaults, making the visible result look better than the raw output.
4. **Product acceptance:** the old structural contract checked headings, not whether the answer actually addressed the question.

The v1.6.8 solution keeps task-aware routing, raw-output provenance, semantic `invalid_output` and one self-contained evidence package under `logs/v1.6.8/traces/<run-id>`. Direct raw chat, grounded acceptance, agents and eval are no longer conflated. It archives misleading A/B runs and compares C v4/D only when prompt hash, evidence set, schema and call budget match. The 24-case eval—not a single hand-picked answer—gates the 135M decision. This is the low-cost senior decision: optimize and measure the system, acknowledge contaminated experiments, and choose a larger resource profile only after representative evidence justifies it.

The Windows resource incident is also treated as a product defect, not an operator mistake. One-at-a-time requests still left multiple local models resident. The new lifecycle layer unloads non-target providers before each experiment, terminates only the selected Ubuntu WSL distribution, gracefully releases all AI memory on launcher shutdown, and exposes a separately confirmed fixed-allowlist emergency action for a stuck LM Studio runtime.

## Ten-minute recruiter demo

- Open **01 Platform Maturity** and distinguish the validated foundation, demo coverage and unclaimed production layers.
- Show **A/B** as archived evidence of failed hypotheses; their new-run buttons and API variants are blocked.
- Run **C v4** and **D v4** sequentially on the same control prompt; compare four gates, evidence links, actual AI, raw answer, one-call budget, tokens and latency.
- Open trace and show `task.routed`, each `llm.attempt.completed`, `semantic.validated` and the honest terminal event.
- Download the full logs ZIP and open one `traces/<run-id>` directory containing `trace.json`, `events.jsonl` and the optional `experiment.json` to prove reproducibility.
- Open `data/platform_qa_eval_v2.json` and explain that 24 cases × at least 3 repetitions per model are required before declaring 135M keep/limit/drop.
- Show **Снимок CPU/RAM/диска**, the exact WSL VHDX path/size, Low-RAM isolation and **Освободить память AI** to demonstrate production support beyond prompt engineering.

## Vacancy requirements mapped to code and runnable evidence

- **End-to-end AI agents:** six roles, UI, APIs, durable workflow, evaluation and release assets.
- **Parallel/asynchronous execution:** long-lived asyncio loop, fan-out/fan-in, bulkhead and timeout.
- **LangGraph:** actual `StateGraph` source with parallel branches, fan-in, verification and conditional Reflection.
- **Industrial-style Python:** OOP contracts, Strategy/Adapter/Registry/Repository, type hints, tests and CI.
- **Integration protocols:** REST, SSE, WebSocket, gRPC, Kafka, RabbitMQ and TaskIQ.
- **Reliability:** idempotency, PostgreSQL unique keys, disk outbox, retry, circuit breaker, DLQ/DLX and traceability.
- **High-load preparation:** stateless service boundary, external PostgreSQL store, HPA, PDB, topology spread and resource limits.
- **OpenShift/Kubernetes:** hardened container security context, probes, NetworkPolicy and Route.
- **Data engineering:** event contracts, PostgreSQL JSONB event/run model and ordered audit events.
- **Make agents smarter, faster and more reliable:** intent-based workflow selection, zero-LLM smalltalk, capability-aware fast fail, bounded grounded prompts, semantic/policy acceptance and one-target low-RAM lifecycle isolation.
- **Production support and releases:** version-synchronized launcher/API, immutable run evidence, complete versioned log export, full diagnostics collector, manifest checks and explicit environment limitations.

Honest limitation: this mapping demonstrates a production-style laboratory implementation, not 3–6 years of commercial operation.
