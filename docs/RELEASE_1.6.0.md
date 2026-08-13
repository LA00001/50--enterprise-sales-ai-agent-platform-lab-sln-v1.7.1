# Release 1.6.0 — Honest Task Routing and Low-Resource A/B/C/D Lab

## Why this release exists

The v1.5.9 Local vLLM transport fix worked: the same strict SmolLM2 endpoint retried inside its 2048-token context and no other AI was substituted. The resulting answer was still wrong for the question “Назови три преимущества нашей Sales Agent Platform.” The platform sent a simple product question through a six-agent CRM sales workflow and then filled missing semantic sections from trusted defaults. The visible result described an unrelated metallurgy account and pilot, contained zero requested advantages, yet the run was shown as completed.

v1.6.0 treats this as an architecture and quality-gate defect, not merely a model-size problem.

## Four explicit buttons

The Client Workspace now contains four independently runnable variants:

- **A — Baseline:** the previous six-agent LangGraph/custom workflow on the currently selected AI.
- **B — Direct:** one compact direct prompt on the same selected AI, without CRM tools or account context.
- **C — Grounded:** the same selected mode with three verified platform facts, a format example and at most one transparent revision. Strict-direct mode keeps the same provider; explicitly selected Gateway mode may route each attempt according to its visible policy and records both upstreams.
- **D — Qwen 1.5B:** variant C on an explicitly selected Ollama `qwen2.5:1.5b` or LM Studio `qwen2.5-1.5b-instruct` endpoint. It does not mutate the AI selected for the normal chat.

The cards expose actual AI, semantic validity, answer origin, revision use, LLM calls, tokens and latency. There is no hidden provider substitution in B/C/D.

## Task-aware chat route

The normal client chat now classifies simple questions about platform advantages as `platform_qa` and uses the compact grounded direct workflow. CRM discovery, opportunity scoring and proposal agents are reserved for real account/sales tasks. This removes irrelevant account contamination and reduces latency, prompt size and memory pressure.

## Honest output provenance

- The raw provider output is retained before normalization.
- `semantic_contract` checks exactly three list items, platform relevance and known CRM contamination.
- A semantically wrong answer is stored as `invalid_output`; it is never promoted to successful `completed`.
- `answer_origin` is `model`, `mixed` or `template`.
- `semantic_default_injection_used`, `injected_sections`, `provider_fallback_used`, `content_repair_used` and every model attempt are explicit.
- A same-provider revision is logged separately and never confused with deterministic section insertion.

## Complete logs

The UI button **Скачать все логи одним ZIP** packages the complete local catalog rooted at:

```text
%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\logs
```

It includes every version directory, root `latest-run.json`, `runs.jsonl`, existing ZIPs, v1.6.0 raw model attempts and per-experiment JSON reports. The authenticated endpoint is `/api/control/logs/export`; `/api/control/logs/catalog` reports versions, file count and total bytes.

Because the audit deliberately preserves prompts and raw model output, review the archive before sharing it outside the machine. The diagnostics collector redacts common API-key/token patterns in text files, but it is not a business-data anonymizer and cannot rewrite older nested ZIP archives.

`COLLECT_DIAGNOSTICS.cmd` remains included. It now builds its working snapshot under `%TEMP%` to avoid recursion, copies the complete logs catalog without a file-count limit, adds Windows/WSL/vLLM diagnostics, redacts supported text secrets and writes the final archive to:

```text
%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\logs\diagnostics\v1.6.0
```

## Preserved behavior

- Strict provider errors still block; another AI and deterministic fallback are not used.
- The v1.5.9 same-provider context-overflow retry remains enabled.
- Gateway routing remains available only through the explicit Gateway mode.
- WSL2/vLLM assets and model cache remain resumable across releases.

## Honest build boundary

Linux build validation covers Python, JavaScript, shell syntax, API smoke tests, semantic routing tests and ZIP integrity. The Windows .NET launcher source and manifests are version-synchronized, but the launcher and real Windows/WSL endpoints cannot be executed in the Linux packaging environment.
