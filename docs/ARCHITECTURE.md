# Architecture

## UI and engine boundary

| Component | Owns | Must not own |
|---|---|---|
| `web/index.html`, `web/app.js`, `web/styles.css` | user input, API calls, polling, rendering and case-level comparison views | prompts, provider calls, semantic/policy verdicts, answer repair or trace persistence |
| `src/enterprise_sales_ai_lab/` | task routing, agents, LLM/provider selection, grounding, validation, policies, lifecycle and trace storage | browser layout or DOM state |
| `src/enterprise_sales_ai_lab/server.py` | `/api/*` transport and static-file delivery | domain decisions |

The public demo packages both layers in one local process to keep installation reproducible. The API boundary already permits a future split into a separately hosted UI and independently scaled engine; that deployment split is planned, not claimed as implemented.

```text
REST / SSE / WebSocket / gRPC / Kafka / RabbitMQ / TaskIQ
                         │
                         ▼
             API & command boundary
       validation · idempotency · correlation ID
                         │
                         ▼
                   task router
          ┌──────────────┴─────────────────┐
          ▼                                ▼
     platform Q&A                  account sales task
 grounded direct answer      asyncio / LangGraph StateGraph
          │                 ┌────────┬────────┬────────┐
          │                 ▼        ▼        ▼        ▼
          │              Research  Scoring  Actions  Risk Guard
          │                 └────────┴────────┴────────┘
          │                              │ fan-in
          │                              ▼
          │                      Proposal Composer
          │                              │
          │                              ▼
          │                    Sales Manager / Verifier
          └──────────────────┬───────────┘
                             ▼
             semantic contract & provenance gate
               completed / invalid_output / failed
                             │
        ┌────────────────────┼────────────────────┐
        ▼                    ▼                    ▼
 PostgreSQL/JSON      Kafka/Rabbit outbox    Metrics/traces
 durable state       events + DLQ            Prometheus/OTel
```

## Boundaries

- **Domain/application:** agent contracts, orchestration, policies and evaluation.
- **Infrastructure:** LLM provider, event buses, stores, HTTP/gRPC gateways and workers.
- **Reliability:** retry, timeout, circuit breaker, bulkhead, idempotency and outbox.
- **Deployment:** Docker Compose, Kubernetes/OpenShift, health probes, HPA, PDB and NetworkPolicy.

The default core is dependency-free. Enterprise adapters are explicit and replaceable; unavailable external dependencies do not silently pretend to be active.

The full sales graph shown above remains the account-task branch. A simple platform question does not traverse CRM research, scoring, proposal and manager nodes. Provider selection is orthogonal to task routing: strict direct mode never substitutes an AI; explicit Gateway mode may route according to its visible policy.
