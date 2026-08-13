# Release 1.6.1 — capability-aware low-RAM lifecycle

## Why this release exists

The v1.6.0 experiment produced useful evidence but also exposed two new defects. First, the A/B/C/D textarea accepted arbitrary input while every variant was still judged by the `platform_advantages_v1` contract. A greeting could therefore never be a valid experiment. Second, sequential requests did not guarantee sequential residency: vLLM in WSL, Ollama and LM Studio could all keep models or services in memory after inference.

The measured result is now explicit: SmolLM2-135M does not reliably follow the grounded three-item contract on this machine, while the explicitly selected Qwen 1.5B variants do. The product no longer spends two long generations trying to hide that model-capability boundary.

## Routing and quality changes

- The A/B/C/D control question is read-only in Client Workspace and independently enforced by the API.
- Greetings in the normal chat use `local_smalltalk`: zero LLM calls, zero sales agents and no provider wake-up.
- A normal platform-QA request with strict SmolLM2-135M is stopped by `capability_gate` before generation. A/B/C still run the 135M model so the failure remains reproducible.
- Grounded output is rejected for guarantee, unproven accuracy/performance/completeness and unsupported change-control claims.
- `policy_verdict.unsupported_claims` now affects terminal semantic validity instead of appearing only as passive metadata.
- `AUTO_C` provenance is retained, `cost_proxy_tokens` no longer double-counts `total_tokens`, and direct routes are labelled by the executed workflow rather than the submitted sales strategy.
- Ordered lists with blank lines render as 1, 2, 3 instead of three independent 1 items.
- Strict request preflight uses `/models` health/capability metadata and does not perform a second hidden generation.

## Resource lifecycle

The control plane adds four allowlisted operations:

- `resource_snapshot` — endpoint and relevant Windows-process evidence;
- `low_ram_prepare` — unload every non-target local runtime while retaining the selected experiment target;
- `release_ai_memory` — reset the active provider, stop Gateway, terminate managed vLLM/Ubuntu, unload Ollama and stop the LM Studio inference runtime;
- `force_lmstudio_runtime_stop` — an explicit emergency operation requiring the exact confirmation token and using a fixed process-name allowlist.

Graceful release uses native lifecycle controls: Ollama `keep_alive=0`, LM Studio CLI unload/server/daemon commands, and `wsl --terminate <selected Ubuntu>`. It never performs global `wsl --shutdown`, so unrelated Docker WSL distributions are not targeted. The emergency action preserves the LM Studio GUI and cannot accept arbitrary process names.

Closing the Windows launcher calls the same graceful release before the API process is terminated. The launcher HTTP shutdown timeout was extended to allow cleanup to finish.

## Diagnostics

`COLLECT_DIAGNOSTICS.cmd` writes its final archive into:

```text
%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\logs\diagnostics\v1.6.1
```

In addition to the complete log catalog, Windows/WSL/vLLM evidence and endpoint snapshots, the collector records relevant process command lines, `ollama ps`, `ollama list`, Ollama `/api/ps`, `lms ps --json`, `lms server status` and `lms daemon status`.

## Expected Windows verification

1. Start vLLM, Ollama and LM Studio once, then capture **Снимок ресурсов**.
2. Run D with Low-RAM isolation enabled and verify vLLM/Ubuntu plus the non-target Qwen runtime are released.
3. Press **Освободить память AI** and verify `vmmemWSL` falls and loaded-model lists become empty.
4. Use the emergency LM Studio action only if the graceful CLI path leaves one of the fixed runtime processes alive.
5. Close the launcher and confirm no managed inference process remains.

The Linux packaging environment validates source, contracts, HTTP behavior and mocked lifecycle commands. It cannot execute the real Windows/WSL/LM Studio process lifecycle; that final verification remains a target-machine check.
