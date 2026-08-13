# Release 1.5.3

## Low-RAM Local vLLM CPU

- Default real vLLM profile: `HuggingFaceTB/SmolLM2-135M-Instruct`.
- Context reduced to 512 tokens for the 8 GB RAM validation path.
- KV cache remains 1 GiB because the official vLLM CPU environment variable accepts a positive integer number of GiB.
- Qwen 2.5 0.5B remains available as an optional higher-memory profile.
- Memory preflight now returns a structured `skipped` result instead of failing the whole operation when RAM is insufficient.
- Full bootstrap continues to Ollama, LM Studio, or remote vLLM/TGI when Local vLLM CPU is skipped.

## Preserved fixes

- Client Workspace is the default page.
- Engineer Console is collapsed by default.
- WSL cold-start retries use 30, 60, and 120 second attempts.
- Process-group cleanup and OOM diagnostics remain enabled.

## Diagnostics

`COLLECT_DIAGNOSTICS.cmd` creates one ZIP with Windows, WSL, memory, process, port, control-plane, vLLM, and kernel/OOM logs.

Real Windows/WSL execution is still the final acceptance test.
