# Real Windows 3×3 baseline · v1.6.16

Recorded from the user-provided Windows matrix archive used to design v1.6.17. Raw personal diagnostic archive is intentionally **not embedded** in the release package; this sanitized baseline preserves the engineering evidence needed for regression work without publishing machine-local data.

- Matrix run: `matrix-47f5d5042e1a`
- Processed: `9 / 9`
- Source archive SHA-256: `198eb4a2a03abcccaa7a7b3dd0ef4eb1b26bfd43bdef774c5d16f3295008240d`

| # | Provider | Mode | v1.6.16 result | Duration | Run ID | v1.6.17 interpretation |
|---|---|---|---|---:|---|---|
| 1 | Local vLLM 135M | Direct | completed | 39.009 s | `run-6309c6644a73` | RAW execution only; quality not validated |
| 2 | Local vLLM 135M | Grounded | capability blocked | 0.006 s | `run-1ca2011d8a54` | Expected capability boundary |
| 3 | Local vLLM 135M | AI Agents | capability blocked | <0.001 s | `run-d6688653d1a1` | Expected capability boundary |
| 4 | Ollama Qwen 1.5B | Direct | completed | 16.391 s | `run-0219da2f6b55` | RAW execution only; quality not validated |
| 5 | Ollama Qwen 1.5B | Grounded | schema_failure | 24.386 s | `run-2b556b2ad05a` | Misclassified: initial evidence selection passed; presentation grouped F-IDs and failed shape |
| 6 | Ollama Qwen 1.5B | AI Agents | semantic_failure | 43.945 s | `run-c725a235e740` | Wrong route: platform question entered synthetic six-agent sales workflow |
| 7 | LM Studio Qwen 1.5B | Direct | completed | 22.047 s | `run-893814198c2f` | RAW execution only; quality not validated |
| 8 | LM Studio Qwen 1.5B | Grounded | schema_failure | 17.236 s | `run-da6373785e8e` | Misclassified: initial evidence selection passed; presentation grouped F-IDs and failed shape |
| 9 | LM Studio Qwen 1.5B | AI Agents | semantic_failure | 35.860 s | `run-bb9ef755a9ac` | Wrong route: platform question entered synthetic six-agent sales workflow |

## Load-bearing observations

- Both Qwen Grounded runs selected `F19`, `F02`, `F16`, used two LLM calls, and failed because presentation item 1/2 did not satisfy the expected per-line shape. v1.6.17 therefore removes model-owned F-ID placement and gives provenance ownership to the platform.
- Both Qwen AI Agents runs were routed to `six_agent_sales_workflow`; semantic validation then reported irrelevant account context / extra injected sections. v1.6.17 introduces `platform_qa_agents_v1` and does not inject CRM context for the fixed matrix question.
- v1.6.16 matrix reported `completed` for Direct cells. v1.6.17 separates execution from validation and reports Direct as RAW/unvalidated (or RAW degraded when generation itself is incomplete).
- v1.6.16 agent `cost_proxy_tokens=156` did not represent aggregate LLM usage. v1.6.17 sums prompt/completion/total tokens across all calls in each cell.

This document is a regression baseline, not a claim that v1.6.17 has passed Windows acceptance.
