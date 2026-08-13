# Release v1.6.13 — zero-thought startup auto-attach

Recorded checkpoint: **13.08.2026**.

## Why this release exists

After v1.6.11 the platform could preserve a healthy Local vLLM between ZIPs, but the UI still made the operator decide whether to press the vLLM setup button. v1.6.13 removes that decision from the normal upgrade path.

## Startup auto-attach

At UI startup the control plane performs a lightweight inspection only. It probes Local vLLM, Ollama, LM Studio, optional remote vLLM/TGI and the Local Gateway. If one or more configured endpoints are already READY, the new process configures and starts Gateway :8080 from those existing endpoints.

The startup path explicitly records:

- `installs_started=false`;
- `cold_model_start_started=false`;
- exact local `checked_at`;
- selected existing upstreams;
- readiness receipt path.

It does **not** install WSL, reinstall Python/vLLM packages, download models, cold-start an stopped vLLM process or run privileged WSL repair. Those actions remain explicit recovery paths.

## Local vLLM maintenance states

The setup button is now a state/action indicator:

- **READY / no reinstall** — endpoint is healthy and publishes the requested model; the button is disabled to prevent redundant reruns.
- **Installed / start only** — WSL dependencies, vLLM environment and model snapshot passed the persistent `runtime-ready` check, but the HTTP server is stopped.
- **Install required** — WSL/Ubuntu is missing.
- **Repair/reinstall required** — saved runtime integrity could not be confirmed or one of system/environment/model layers is incomplete.

This distinction prevents an OFFLINE process from being confused with a broken installation.

## Timestamped provider inventory

Every discovery row records the exact local check time and the last known READY time. READY cards explicitly say that reinstall is unnecessary. Offline cards show whether the likely next action is start/configure, model correction or diagnostics. The cumulative receipt lives under the shared runtime directory, outside release ZIP folders.

## Verification boundary

Linux CI/build validation covers Python compilation, JavaScript syntax, API/UI contracts, startup attach unit tests, release validator, workbook structure, manifest and ZIP integrity. The actual Windows handoff with an already-running WSL vLLM and the UI timestamps must still be confirmed on the target machine.
