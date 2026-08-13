# Release v1.6.16 — product modes, grounded presentation and one-click 3×3 validation

Recorded checkpoint: **13.08.2026 18:22 MSK / 15:22 UTC**.

## Why this release exists

Recent Windows runs proved three different things at once: native-style Direct AI Chat works naturally in Russian; structured Grounded Answer can select useful project evidence but Qwen may switch language under JSON-constrained decoding; and the C/D laboratory is useful for engineering diagnosis but should not dominate the client workspace. v1.6.16 turns those findings into explicit product boundaries and a reproducible 3×3 smoke test.

## Product boundary

Client Workspace now treats these as three separate product experiences:

1. **Direct AI Chat** — raw selected-provider chat. No grounding is claimed.
2. **Grounded Answer** — evidence selection is internal; client presentation is plain Russian and is revalidated before success.
3. **AI Agents** — full sales-agent workflow with its own trace.

The C/D experiment remains a **Model Evaluation Lab** in Engineer Console. It stays one-call and does not translate or repair the model output.

## Direct AI Chat: provider-local history and context preflight

Direct histories are isolated by selected AI. Switching LM Studio → Ollama → Local vLLM no longer silently transfers another provider's chat history. The UI states how many messages belong to the current AI.

Before the HTTP call, the provider estimates the context budget and deterministically trims the oldest history turns when required. The current user question and system prompt are retained, and a useful output reserve is protected. Token metadata records input/sent/trimmed history counts. If a provider still returns an authoritative context-overflow response, same-provider retry drops old history before shrinking the output budget.

## Grounded Answer: structured reasoning → Russian presentation

The first call remains auditable structured reasoning over project evidence. It selects evidence-linked facts under the JSON Schema. The product path then keeps one distinct selected evidence atom per item and makes a **second plain-chat presentation call to the same provider/model, without JSON Schema**.

The second call receives only selected facts and must return exactly three short Russian lines with unchanged F-IDs. The presentation is revalidated for:

- evidence identity;
- grounding to the selected atom;
- policy;
- Russian language.

Only the revalidated presentation becomes the client answer. Raw structured output and the presentation attempt both remain in trace. C/D does not use this second call.

## One button: control matrix 3×3

Client Workspace adds **«▶ Запустить матрицу 3×3»** for one fixed control question:

> Перечисли три подтверждённые технические возможности платформы Enterprise Sales AI Agent Platform, реализованной в этом проекте.

Rows:

- Local vLLM CPU · SmolLM2-135M;
- Ollama · Qwen 1.5B;
- LM Studio · Qwen 1.5B.

Columns:

- Direct AI Chat;
- Grounded Answer;
- AI Agents.

The nine cells run **strictly sequentially**, not in parallel. Every cell uses an explicit provider override. Local 135M Grounded/Agents capability blocks are recorded as a valid matrix outcome, not a matrix crash.

Each matrix run has one `matrix_run_id` and writes:

- `logs\v1.6.16\matrices\<matrix_run_id>\matrix.json`;
- `events.jsonl`;
- one detailed `cells\NN-<cell>.json` per matrix cell;
- `REPORT.md`;
- a downloadable matrix ZIP that also contains every linked run trace (`trace.json`, `events.jsonl`, request/final metadata where present).

The UI displays 0–100% progress, current cell, per-cell result and allows **«Остановить после текущей ячейки»** without corrupting the active trace.

## Failure classes and evidence UX

The engineering layer keeps explicit `content / language / grounding / evidence / schema / policy / transport` failure classes. C/D stays raw and diagnostic. Product answers show human evidence labels such as `F19 · интерфейс REST` rather than presenting an F-ID as an external source.

## Runtime/lifecycle preserved from v1.6.9–v1.6.15

This is cumulative. It retains:

- WSL stale `ext4.vhdx` self-heal for `ERROR_SHARING_VIOLATION`;
- persistent Local vLLM across release/UI handoff;
- runtime/model fast-path without redundant reinstall/download;
- zero-thought startup auto-attach and readiness timestamps;
- inline Local vLLM start/progress in the provider card;
- strict direct provider selection without hidden substitution;
- bounded C/D structured grammar and Unicode-safe validation.

## Companion release evidence inside the main ZIP

The root of the full release ZIP contains the companion evidence files requested for each build:

- `VERSION_EVOLUTION_v1.6.16.xlsx` — cumulative workbook;
- `CUMULATIVE_HISTORY_TO_v1.6.16.md` — cumulative readable history;
- `RELEASE_1.6.16.md` — this release note;
- `SHA-256.txt` — hashes of key embedded release evidence plus explanation of final ZIP digest;
- `MANIFEST.sha256` — SHA-256 of the internal release payload.

The final ZIP digest itself is emitted beside the archive as `47-enterprise-sales-ai-agent-platform-lab-sln-v1.6.16.zip.sha256`. A ZIP cannot contain its own final digest without changing that digest, so the external sidecar is the authoritative archive SHA-256.

## Verification boundary

The build environment verifies Python compilation, JavaScript syntax, WSL shell syntax, automated contracts, release validation, spreadsheet structure, manifest and ZIP integrity. Actual Windows/WSL/vLLM/Ollama/LM Studio execution of the full 3×3 matrix remains a target-computer validation step.
