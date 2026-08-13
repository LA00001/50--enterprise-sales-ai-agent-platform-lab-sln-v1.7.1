# Release v1.6.14 — clean sessions, Russian Grounded Answer and validator integrity

Recorded checkpoint: **13.08.2026**.

## Why this release exists

Real Windows runs exposed two remaining UX/evaluation defects: terminal C/D results from an older browser launch were restored into a fresh working screen, and the duplicate detector erased CJK characters before comparison. Qwen could therefore produce three different Chinese capabilities while the validator falsely reported duplicates. The model also demonstrated that it can choose useful evidence but violate the required Russian language. v1.6.14 separates those failures instead of hiding them behind one `invalid_output`.

## Clean C/D session boundary

- a new application/browser launch starts with empty C/D result cards;
- current C/D IDs live in `sessionStorage` scoped to the launcher `run` query parameter;
- page refresh can restore only the current launch;
- historical terminal results remain in Trace History/logs and are never presented as current-version measurements;
- **Новая чистая C/D-сессия** clears only the current UI state, never trace files.

## C/D v7 evaluation integrity

C and D still receive the same stable-shuffled F01–F22, prompt, JSON Schema and generation settings. Each benchmark variant has exactly one provider call and no answer key, translation, revision, repair, claim projection or fallback.

Validator changes:

- Unicode NFKC normalization keeps letters/digits from all scripts, fixing the CJK duplicate false positive;
- obvious degenerate outputs such as digit-only/repetition strings are classified as **CONTENT FAILURE**;
- non-Russian but non-degenerate text is **LANGUAGE FAILURE**; Grounding remains not evaluated until Russian prose exists;
- failures are surfaced as CONTENT / LANGUAGE / GROUNDING / EVIDENCE / SCHEMA / POLICY / TRANSPORT rather than one opaque label.

## Human evidence presentation

F01–F22 are internal **project fact IDs**, not external sources. User-facing text now says `подтверждение` and expands IDs, for example `F19 · интерфейс: REST`. Unknown IDs are still rejected by the Evidence gate. Raw provider JSON remains collapsed in technical trace details.

## Russian product answer without corrupting the benchmark

Direct AI Chat has a visible editable Russian system prompt by default.

Grounded Answer may make one explicit second call only when the initial result already passes Schema, Evidence, Content and Policy and fails only Language. That second call may rewrite `capability` prose into Russian, but item order and `evidence_ids` must remain exactly unchanged. A changed evidence signature fails the retry. Trace stores both attempts, original language classification and retry metadata.

C/D Eval never uses this retry and remains a one-call measurement.

## Operational UX

LM Studio OFFLINE now points the operator to **Developer → Local Server → Running** and explicitly says reinstall is not required for a stopped local API. v1.6.13 zero-thought startup auto-attach, v1.6.11 persistent Local vLLM lifecycle and v1.6.9 WSL stale-VHDX self-heal remain intact.

## Verification boundary

Linux build verification covers Python/JavaScript syntax, unit/integration contracts, release validation, package manifest/ZIP integrity and workbook structure. Real Windows behavior for the new clean-session UX, native Ollama/LM Studio language behavior and product language retry still requires target-machine smoke runs.
