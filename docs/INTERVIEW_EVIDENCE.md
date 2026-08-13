# Interview evidence map — v1.6.8

## The senior engineering case demonstrated by v1.6.8

The control question exposed separate transport, routing, semantic and evaluation failures. v1.6.8 keeps the original invalid evidence, archives A/B, and turns C v4/D into a controlled comparison: identical stable-shuffled atomic evidence, prompt/schema hash and generation settings, one call, raw output as final output, and no answer key, few-shot, revision, projection or fallback. A 24-case suite—not one convenient prompt—now gates the keep/limit/drop decision for 135M. This demonstrates diagnosis across routing, prompts, inference budget, provenance, model capability, observability and evaluation integrity before changing the resource profile.

The top-level Platform Maturity page makes the interview claim falsifiable. Layers 1–2 are marked validated, layers 3–4 remain hardening, layers 5–8 are engineering-demo coverage, and layer 9 stays future until real KPI ownership exists. The canonical recruiter narrative is loaded from an 8,369-character hashed source instead of being maintained as a second drifting paraphrase.

The resource incident added a second senior-level lesson: serialized requests are not the same as serialized model residency. The lifecycle controller retains only the target runtime for an experiment and has explicit graceful and emergency cleanup paths for WSL/vLLM, Ollama and LM Studio. It records the actual WSL `ext4.vhdx` path/size and before/after snapshots; an explicitly selected external provider skips WSL/vLLM installation. Each mutation is allowlisted; the emergency path cannot accept arbitrary process names.

Historical A/B runs explain why the earlier routes failed; they are no longer runnable. The active experiment compares C v4 on the 135M CPU model with D v4 on an explicit Qwen 1.5B endpoint under the same evidence-linked protocol and four independent gates. That is the cost-conscious engineering argument: preserve failed evidence, remove contaminated variants, and buy model capacity only when a representative eval shows it is needed.

The UI also separates four product questions: Direct AI Chat exposes the application envelope around the model, Grounded Answer enforces evidence, AI Agents execute the synthetic sales graph, and C/D measures models. This prevents a raw chat result from being sold as grounded agent behavior.

## Industrial-style Python, OOP and patterns

The source separates application, domain agents, tools, LLM providers, event buses, stores and the local Control Plane. Patterns include Strategy, Adapter, Registry, Repository, Circuit Breaker, Bulkhead, Retry, Outbox and background Job Manager. The UI does not expose arbitrary shell execution: operations are selected from a hard-coded allowlist and require a random process-lifetime token.

## LangGraph / agent frameworks

`langgraph_runtime.py` uses the real `StateGraph` API: four parallel nodes, join into Proposal, verification and conditional Reflection. The task router reserves that graph for account/sales work and directs platform Q&A to a bounded grounded path. C v4 therefore measures the model instead of accidentally measuring a six-agent CRM template.

## Queues and streaming

- Kafka: idempotent producer, `acks=all`, manual consumer commits, consumer group and DLQ topic.
- RabbitMQ: durable topic exchange/queue, publisher confirms, prefetch, explicit ack/nack and DLX.
- TaskIQ: retry-enabled task worker.
- The One-click Enterprise E2E sends commands through Kafka and RabbitMQ and checks runs stored in shared PostgreSQL.

## High load / Kubernetes / OpenShift

The repository contains stateless API design, externalized PostgreSQL state, readiness/liveness probes, requests/limits, HPA, PDB, NetworkPolicy, topology rules and OpenShift Route. The UI launches the local Docker enterprise profile and reports service readiness. Synthetic local load tests are explicitly not presented as production SLA or geo-distributed operation.

## LLM integration

The UI discovers common local OpenAI-compatible endpoints, executes a strict `/chat/completions` protocol test and activates the provider without restart. API keys stay in process memory and are not returned by status endpoints. Direct AI Chat exposes system/history/temperature/top-p/token limit and labels its text unvalidated; provider fallback text is blocked. Grounded/model-eval calls use compact prompt contracts, bounded output and explicit audit metadata.

Per-request strict preflight checks endpoint/model metadata without doing a hidden generation. The measured SmolLM2-135M grounded-QA mismatch is rejected before inference, while Direct raw and C v4 keep the weak model observable. D remains an explicit Qwen 1.5B comparison. A/B are visible only as archived history.

## Evaluation and observability

The UI runs the active C v4/D comparison as well as workflow benchmarks, unit/integration tests, load tests and failure drills. The separate 24-case eval definition covers paraphrases, typos, languages, CRM noise, prompt injection, unsupported guarantees, item counts and technical focus areas. Metrics include the four gates, finish reason, LLM calls, tokens, latency, host resource samples and WSL VHDX inventory. Real Windows scores are intentionally not claimed in the release artifact.

## Data engineering

This repository demonstrates PostgreSQL durable state, ordered event storage, Kafka/RabbitMQ contracts and idempotent processing. Deeper DWH, Data Vault, ClickHouse, Airflow and dbt evidence belongs to repository 41, not this repository.

## What is not claimed

No commercial production deployment, real CRM integration, Hadoop cluster, bank customer data, production SLA or actual multi-region operation.
