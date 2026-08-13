# Release 1.5.6 — Smart Token Budget and Gateway HTTP failover

## Fixed from the v1.5.5 diagnostics

The real Local vLLM CPU server was healthy, but the 512-token context could not hold the sales-agent prompts plus requested output. vLLM returned HTTP 400, while the Gateway incorrectly counted that response as successful and did not try Ollama or LM Studio.

## Changes

- Default Low RAM profile: `HuggingFaceTB/SmolLM2-135M-Instruct`, `max_model_len=2048`, KV cache 1 GiB.
- Prefill remains bounded at 512 tokens to reduce CPU warm-up pressure on an 8 GB laptop.
- Added dependency-free prompt-token estimation and context-aware `max_tokens` calculation.
- Added `generation.token_budget` with requested/applied output, estimated prompt, context window, safety margin and policy.
- Gateway success now requires HTTP 2xx. Non-2xx responses increment upstream-failure metrics and participate in failover.
- Added `upstream_failures_total`, `upstream_errors`, `last_status` and `last_failover_error` to Gateway statistics.
- HTTP error response bodies are included in `fallback_reason` for precise diagnosis.
- Fixed the PowerShell diagnostics collector and added visible 6.1–6.7 WSL/vLLM substeps.

## Upgrade

The WSL virtual environment and Hugging Face model cache are reused. After launching v1.5.6, open `09 One-click Setup` and run the Local vLLM CPU one-click action once so the existing model restarts with context 2048. No full model re-download is expected when the cache is intact.

## Validation performed in the build environment

- Python test suite: 64 passed, 1 skipped.
- Python sources: compiled successfully.
- Browser JavaScript: `node --check` passed.
- Local HTTP smoke test: `/api/health` returned project version 1.5.6.
- The Windows .NET launcher source was version-synchronized, but could not be compiled here because the .NET SDK is not installed in the build environment.
