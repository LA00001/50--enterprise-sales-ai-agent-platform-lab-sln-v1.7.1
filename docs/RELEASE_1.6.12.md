# Release v1.6.12 — human-readable grounded answers over auditable structured transport

Recorded checkpoint: **13.08.2026**.

## Why this release exists

v1.6.10 correctly bounded the C/D structured-output grammar, but real Windows runs exposed two UX/evaluation problems:

1. the main C/D cards still displayed provider JSON as if it were the user answer;
2. Qwen 1.5B returned meaningful evidence-linked text in Chinese, while the old Russian/English keyword grounding check reported `GROUNDING: FAIL` instead of classifying the language mismatch separately.

v1.6.12 keeps JSON Schema only as the internal provider/trace transport. The main UI now renders a normal numbered answer with evidence IDs, while raw JSON is collapsed under **Technical RAW JSON / trace transport**.

## C/D v6

C and D still receive the same stable-shuffled F01–F22 evidence, same system/user prompt, same JSON Schema and the same generation settings. Only the selected model/provider differs.

The model is explicitly told that:

- `capability` must be natural Russian prose;
- technical names such as REST, gRPC, LangGraph and Kafka may stay in Latin script;
- F-IDs belong only in `evidence_ids`, not inside the visible capability sentence;
- JSON is an internal machine transport, not the client-facing format.

Protocol name: `structured_capability_same_schema_v6`.
Contract: `platform_capability_evidence_json_v3`.

There is still exactly one provider call. There is no answer key, few-shot example, revision, repair, projection, translation or hidden provider fallback.

## Five independent gates

The structured answer is checked through five independent gates:

- **Schema** — exact JSON shape and bounded fields;
- **Evidence** — cited F-IDs exist and satisfy citation-count rules;
- **Grounding** — Russian capability text matches the cited evidence terms;
- **Policy** — unsupported guarantees/effects are absent;
- **Language** — capability prose is actually Russian.

If Language fails, Grounding is reported as **not evaluated** rather than manufacturing a multilingual false negative. The run still remains `invalid_output` because not every gate passed.

## Human-readable presentation

The backend deterministically converts structured items to a normal answer, for example:

```text
1. Платформа предоставляет REST API — источники: F19
2. Оркестрация поддерживает асинхронный runtime — источники: F02
3. В проекте есть unit/integration и resilience tests — источники: F16, F18
```

This conversion does **not** rewrite, translate or repair the model's capability text. It only removes duplicated F-ID tokens from the presentation layer and formats `evidence_ids` as source metadata. The original provider JSON remains untouched in trace.

For Grounded Answer, only an all-green result becomes `final.client_answer`. In Eval C/D, even an invalid model attempt may be shown in readable form for diagnosis, clearly labelled as not having passed validation.

## Persistent vLLM lifecycle retained

All v1.6.11 lifecycle changes remain: a normal UI/release restart does not unload a healthy Local vLLM/Ollama/LM Studio, READY Local vLLM is reused without restart, and cached runtime/model stages are skipped when the server itself must cold-start.

The WSL stale-VHDX self-heal from v1.6.9 also remains present.

## Verification boundary

The Linux build environment verifies Python compilation, JavaScript syntax, WSL shell syntax, unit/integration contracts, release validation, workbook structure and root-flat ZIP integrity. Real Windows C/D v6 behavior, Local vLLM persistence across the release handoff, and provider-specific structured-output behavior remain target-machine checks.
