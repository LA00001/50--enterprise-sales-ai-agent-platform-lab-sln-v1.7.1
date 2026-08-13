# Release v1.6.10 — bounded C/D structured generation

Recorded checkpoint: **12.08.2026**.

## Incident reproduced from v1.6.8

The C trace used Local vLLM CPU with `HuggingFaceTB/SmolLM2-135M-Instruct`. Provider-side structured output was active and the schema preflight passed, but the nested `evidence_ids` array had no maximum length after `uniqueItems` was removed for xgrammar compatibility. The 135M model copied the generator-visible service label `platform_atomic_evidence_v3` into `capability`, then repeated F-IDs until the 270-token completion budget was exhausted. The provider returned `finish_reason=length`; Schema, Evidence and Grounding correctly failed. D/Qwen 1.5B completed the same prompt successfully.

This is treated as a protocol defect plus a model capability signal: the validator behaved correctly, but the provider grammar permitted a useless repetition loop.

## v1.6.10 fix

- `SOURCE_EVIDENCE` now contains only the stable-shuffled F01–F22 records; protocol/schema labels are kept out of generator-visible data.
- Each item still contains only `capability` and `evidence_ids`.
- Root `items` remains exactly the requested count.
- Nested `evidence_ids` is constrained to **1–3** entries and each entry must be one of the existing **F01–F22** IDs.
- `uniqueItems` is still omitted from provider-facing schema for xgrammar compatibility; duplicate IDs remain rejected by the application validator.
- `capability` has a bounded maximum length.
- SOURCE_EVIDENCE JSON is serialized compactly to reduce token pressure while preserving exactly the same facts for C and D.
- The controlled comparison is versioned as `structured_capability_same_schema_v5`.

## Integrity boundary

C and D still receive the same system prompt, user prompt, source records, JSON Schema and generation settings. Each gets one provider call. There is no answer key, few-shot answer, revision, repair, projection, normalization or hidden provider fallback. Raw model output remains raw. If 135M still fails the bounded protocol, it remains `invalid_output`; the platform does not manufacture a pass.

## WSL

The stale `ext4.vhdx` self-heal introduced in v1.6.9 is retained unchanged.

## Verification boundary

Automated Linux-side tests validate schema shape, prompt parity, no service-label leakage, post-validation, release packaging and version consistency. The decisive check remains a real Windows rerun of C and D against Local vLLM/Ollama.
