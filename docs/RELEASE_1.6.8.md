# Release v1.6.8 — honest model chat, grounded gates and WSL disk evidence

Recorded checkpoint: **11.08.2026 22:00 CEST**.

## Why this release exists

The native Ollama and LM Studio chats showed that an OpenAI-compatible endpoint is only transport. Their applications also choose a chat template, system message, history and generation settings. Earlier platform versions mixed that raw-model question with CRM routing, grounding, answer repair and one semantic verdict. The result was difficult to interpret and could display fluent but unsupported text.

v1.6.8 separates four questions:

1. **Direct AI Chat** — what does the selected endpoint return with explicitly visible settings?
2. **Grounded Answer** — can the answer be linked to permitted project evidence and pass policy?
3. **AI Agents** — can the full synthetic sales workflow execute and remain auditable?
4. **Eval C/D** — how do 135M and Qwen 1.5B compare under one controlled protocol?

## Direct AI Chat

- one provider call;
- visible system prompt, prior conversation, temperature, `top_p` and `max_tokens`;
- no CRM account, tools, RAG, answer key, semantic validator or hidden normalizer;
- provider text is preserved as raw output and labelled **unvalidated**;
- a provider/application fallback is never promoted to a successful model answer;
- provider, model, upstream, token usage, settings and full trace remain auditable.

This mode is intentionally similar to a native model chat, while making the normally hidden application envelope visible.

## Grounded Answer and C/D v4

C and D receive identical stable shuffled evidence F01–F22, one prompt, one JSON Schema and one call. The schema asks for `capability`, not an invented advantage or promised effect. There is no generator-visible reference answer, few-shot sample, rejected-output revision, repair, projection or provider fallback.

Acceptance is split into independent gates:

| Gate | Question |
|---|---|
| Schema | Is the JSON exactly shaped and complete? |
| Evidence | Are three existing, distinct F-IDs cited correctly? |
| Grounding | Does each capability actually match the cited records? |
| Policy | Are unsupported guarantees, performance or business-effect claims absent? |

Only an all-green result produces `final.client_answer`. Invalid raw output is retained in trace/eval, not shown as a successful client answer.

Real v1.6.7 evidence remains the baseline: C damaged/truncated its JSON; D returned the expected shape and F01–F06 but added unsupported performance/effect language. Both are invalid. v1.6.8 changes the measurement protocol; it does not fabricate a winner.

## WSL and disk ownership

Resource snapshots now inventory every standard WSL `ext4.vhdx` with full Windows path, size and last-write time. Low-RAM isolation and memory release retain `snapshot_before` and `snapshot_after`. The UI explains that deleting Linux files frees blocks inside Ubuntu but normally does not shrink the Windows VHDX automatically.

When one-click receives explicit `provider_priority=ollama`, `lmstudio` or `remote`, WSL and Local vLLM stages are marked `skipped`. They are installed only for `auto` or `vllm_cpu`. This prevents an external-provider demo from silently growing Ubuntu storage.

Safe audit and cleanup are documented in `docs/WSL_DISK_RUNBOOK.md`; the build never deletes or compacts a VHDX automatically.

## Platform Maturity

`01 Platform Maturity` records:

- real D/v1.6.7 evidence at **11.08.2026 20:52:07 CEST**;
- v1.6.8 code/package checkpoint at **11.08.2026 22:00 CEST**;
- completed implementation items separately from future Windows validation;
- the 24 cases × minimum 3 runs decision gate for C and D;
- the still-unproven production layers: approved integrations, load/SLO, ownership and real product KPI.

The canonical 8,369-character maturity explanation remains byte-audited by length and SHA-256.

## Persistence and package

- one trace directory per run: `logs\v1.6.8\traces\<run-id>`;
- cumulative workbook: `docs/VERSION_EVOLUTION_v1.6.8.xlsx`;
- release ZIP is root-flat;
- diagnostics target `logs\diagnostics\v1.6.8`;
- no model weights or user logs are embedded in the release.

## Verification boundary

The Linux build environment verifies Python compilation, JavaScript syntax, unit/integration contracts, release validation, workbook structure/rendering, manifest and ZIP integrity. Actual Windows/WSL/vLLM/Ollama/LM Studio execution and the 24×3 C/D evaluation remain explicitly pending on the target computer.
