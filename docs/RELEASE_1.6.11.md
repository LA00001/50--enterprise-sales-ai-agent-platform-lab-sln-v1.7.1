# Release v1.6.11 — persistent Local vLLM across UI/release restarts

Recorded checkpoint: **13.08.2026**.

## Why this release exists

A real Windows v1.6.10 run showed that switching builds wasted about two minutes even though the vLLM environment and SmolLM2 snapshot were already installed. The previous launcher called `/api/system/shutdown`, and that shutdown path intentionally unloaded inference runtimes and terminated the selected Ubuntu distribution. The next build therefore had to cold-start and warm vLLM again.

The diagnostic evidence was explicit: system dependencies were already present, the venv already contained vLLM 0.26.0, the model snapshot was already local, yet the model server was started from zero and needed **87 seconds** to become HTTP-ready.

## v1.6.11 behavior

- Automatic launcher restart and release-folder handoff preserve Local vLLM CPU, Ollama and LM Studio.
- The explicit red **Stop all** path still releases AI memory and terminates the selected WSL distribution.
- During the first handoff from v1.6.10 or older, the v1.6.11 launcher deliberately skips the legacy graceful-shutdown endpoint because old servers always release AI runtimes; it terminates only the old project UI/API process.
- If Local vLLM is already HTTP-ready with the requested model/context, `vllm_cpu_setup` immediately reuses it and does not restart the model.
- If the server is stopped but the WSL runtime and model snapshot are intact, a new offline `runtime-ready` preflight skips `install-system`, `install-user` and `prepare-model`; only the unavoidable cold model start/warm-up remains.
- `install-user` no longer force-reinstalls identical setuptools on every run.
- `prepare-model` no longer calls Hugging Face cache/network verification when a valid local snapshot receipt already points to an intact snapshot.

## Safety boundary

Persistence is not unconditional. Explicit memory-release operations, low-RAM isolation when another provider is selected, the red Stop-all button, Windows reboot, WSL failure or an incompatible requested model/context may still stop/restart Local vLLM. The existing WSL stale-VHDX self-heal from v1.6.9 remains unchanged.

No model weights are embedded in the release ZIP. The WSL venv and Hugging Face snapshot remain in the persistent Ubuntu-managed location.

## Verification boundary

The Linux build environment verifies Python/JavaScript/shell syntax, unit/integration contracts, release validation, workbook integrity and root-flat ZIP integrity. A real Windows handoff from a running v1.6.10/v1.6.11 instance is still the target-machine verification for the no-warm-up path.
