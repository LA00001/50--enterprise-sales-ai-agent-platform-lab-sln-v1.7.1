# Release 1.6.6 — Structured Output and offline Local vLLM

## Outcome

This release does not declare either local model a winner. It replaces the prompt-only C/D formatting experiment with one measurable structured-output contract and makes repeated Local vLLM startup independent of the network after the model snapshot has been prepared.

The Windows evidence from v1.6.5 remains the baseline:

- C / SmolLM2-135M returned two of three requested items, cited no evidence IDs and ended with `finish_reason=length` after 41.0 seconds;
- D / Ollama Qwen 1.5B returned three coherent items, but cited no evidence IDs and included unsupported claims; it ended with `finish_reason=stop` after 29.1 seconds;
- both used one call and the same prompt SHA-256, both were `invalid_output`, therefore there was no winner.

## C v3 and D v3: the same JSON Schema

C and D now receive the same strict JSON Schema. The only intended experimental difference is the selected model endpoint:

- C uses Local vLLM CPU / `HuggingFaceTB/SmolLM2-135M-Instruct` through OpenAI-compatible `response_format`;
- D uses Qwen 1.5B. Native Ollama receives the same schema through `format`; LM Studio receives it through OpenAI-compatible `response_format`.

The schema requires exactly the requested number of items. Every item contains only `advantage` and a non-empty array of evidence IDs matching `F01`–`F22`. The schema SHA-256, requested transport and provider capability metadata are stored in the trace.

The generator still receives no:

- `answer key`, gold answer or reference answer;
- few-shot answer sentence;
- rejected output or revision instruction;
- deterministic content projection, normalization or repair;
- alternate-model fallback.

`raw_model_output` equals `final_output`. JSON fences, missing or extra fields, unknown evidence IDs, duplicates, prompt echo, CRM contamination and unsupported promises are rejected rather than rewritten. A JSON Schema constrains shape; it does not prove semantic correctness, so the semantic and policy gates remain separate.

## Offline Local vLLM restart

The model preparation stage writes a receipt containing the repository ID and resolved local Hugging Face snapshot. Startup verifies that receipt and `config.json`, then starts vLLM from the local snapshot path with `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`. The served model name remains the stable configured alias.

This removes a Hugging Face lookup from repeated startup of an already downloaded model. Initial preparation can still require network access. WSL, Linux packages and the first model download remain external installation dependencies.

## Platform Maturity: completed versus pending

The top-level **01 Platform Maturity** page now contains two explicit checkpoints.

### Completed in v1.6.6 code

- one shared C/D JSON Schema and schema hash;
- capability-aware vLLM/LM Studio/Ollama transport;
- one call, raw equals final, no answer key or hidden repair;
- offline Local vLLM startup from a verified local snapshot;
- one directory per trace and cumulative progress workbook;
- A/B remain archived and cannot be executed.

### Pending after installation on Windows

- run C v3 and D v3 and confirm that each runtime accepts the schema;
- preserve the raw output and trace from both runs;
- execute the 24-case suite at least three times per model;
- collect CPU, RAM, latency and token telemetry;
- make only one evidence-based decision for 135M: `keep`, `limit_to_narrow_tasks` or `drop`.

Layers 1–2 remain a validated local foundation. Layers 3–4 are hardening/evaluation. Layers 5–8 are production-style demo/contracts rather than production proof. Layer 9 remains future work until a real product owner, baseline, target and measured business effect exist.

## Release contents and boundary

- Automated verification: 109 tests passed; 2 optional environment-dependent tests were skipped.
- The cumulative `docs/VERSION_EVOLUTION_v1.6.6.xlsx` includes the v1.6.5 C/D baseline, v1.6.6 checkpoint and nine-layer maturity table.
- The archive is root-flat: `INSTALL_AND_START.cmd`, `VERSION`, `src`, `web` and `docs` are immediately visible after extraction.
- Every run is stored under `logs/v1.6.6/traces/<run-id>/` with canonical JSON evidence.
- Real Windows launcher, WSL/vLLM, Ollama and LM Studio runs were not executed in the Linux build environment. The UI therefore labels them as pending instead of reporting a fabricated success.
