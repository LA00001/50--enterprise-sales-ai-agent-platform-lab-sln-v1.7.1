# Demo scope and future roadmap

## What the public repository demonstrates now

- custom asyncio and real LangGraph orchestration;
- six specialized sales agents for a synthetic end-to-end scenario;
- task routing that separates platform-QA from account/sales work;
- strict local provider selection and explicit Gateway routing;
- trace, raw attempts, semantic contract, policy verdict and per-run evidence folders;
- separate Direct AI Chat, Grounded Answer, AI Agents and Eval surfaces;
- archived A/B evidence plus an active C v4/D one-call comparison over stable-shuffled atomic F01–F22 records and four independent gates;
- a 24-case eval decision protocol whose real model scores remain provisional;
- local lifecycle controls for WSL/vLLM, Ollama and LM Studio, including WSL VHDX inventory;
- integration contracts and deployment assets for REST, WebSocket, gRPC, Kafka, Kubernetes and OpenShift.

## What it does not claim

- no real Sber systems, clients, datasets or internal code;
- no production banking SLA, certification or security approval;
- no trained/fine-tuned project model;
- no completed company-specific CRM, IAM, Kafka or data-lake connection;
- no proven business uplift from the four synthetic accounts;
- no conclusion that one model is globally superior based on a single question.

## Separation of concerns

| Layer | Status now | Future work |
|---|---|---|
| Public demo | Implemented | Keep reproducible, synthetic and secret-free |
| Browser UI (`web/`) | Implemented as a presentation client | May be deployed separately behind an approved web gateway |
| Engine (`src/enterprise_sales_ai_lab/`) | Implemented as the owner of routing, orchestration, LLM calls, validation and trace | May be deployed as an independently scaled API/worker tier |
| HTTP boundary (`server.py`, `/api/*`) | Implemented; UI talks to the engine only through this contract | Split into a dedicated API service without changing domain behavior |
| Company configuration | Not implemented | Provider profiles, IAM, schemas, policies, prompt registry and real eval dataset |
| Production integration | Contracts/adapters only | Approved CRM/Kafka/gRPC endpoints, observability backend, deployment pipeline and SLO |
| Model adaptation | Not implemented | Start with prompt/RAG/routing; consider LoRA/fine-tuning only after eval evidence |

The local ZIP deliberately starts UI and engine together for a one-button demo. This is packaging, not a collapse of responsibilities: JavaScript renders server results and never decides semantic validity, injects an answer, calls an LLM directly or writes trace files. Those responsibilities stay in the Python engine.

## Decision gate before training

Training is not the next automatic step. First collect a representative eval set and measure routing errors, retrieval quality, instruction following, hallucination rate, latency, memory and cost. If a smaller local model still fails after prompt, structured grounding and model-selection baselines, then compare a stronger base model, constrained decoding, LoRA or fine-tuning. Record the decision and rollback criteria before spending compute.

This sequencing is the senior engineering signal: improve the system around the model, measure the capability floor, and train only for a demonstrated residual gap.
