# Release v1.6.15 — inline Local vLLM start and progress in Client Workspace

Recorded checkpoint: **13.08.2026**.

## Why this release exists

v1.6.14 correctly distinguished a stopped-but-installed Local vLLM from a broken installation, but the recovery action still lived in Engineer Console / One-click Setup. In normal Client Workspace use that forced the operator to remember where the technical button was and to leave the AI selection surface just to start an already prepared runtime.

v1.6.15 removes that navigation burden. The provider card itself becomes the operational control surface for a stopped Local vLLM.

## Inline Local vLLM start

When Local vLLM CPU is OFFLINE and the shared runtime/model are already present, the Client Workspace card shows **Запустить Local vLLM здесь**. The action starts the existing `vllm_cpu_setup` background job through the same control-plane path as Engineer Console; it does not introduce a second startup implementation.

While the job is active, the same provider card shows:

- current percentage from the background job;
- current job message/stage;
- elapsed time;
- an inline progress bar;
- disabled launch button so the user cannot start a duplicate job.

When HTTP readiness becomes true, startup auto-attach refreshes discovery and the card returns to READY automatically.

## Maintenance semantics

The inline action keeps the v1.6.13+ readiness distinctions:

- READY: no launch/reinstall button is shown;
- installed but stopped: start locally from the card;
- confirmed incomplete/broken runtime: the card says diagnostics/recovery is required;
- LM Studio OFFLINE: the card offers an inline re-check and keeps the Local Server guidance; it does not pretend ChatGPT can start an externally managed LM Studio process.

No `wsl --unregister`, VHDX deletion, hidden provider substitution or automatic reinstall is added by this release.

## Preserved boundaries

v1.6.15 retains the cumulative behavior from v1.6.9–v1.6.14: targeted stale-VHDX self-heal, persistent Local vLLM lifecycle, zero-thought startup attach, clean C/D sessions, Unicode-safe validation, explicit failure classes, human-readable grounded output, and product-only auditable language retry while C/D remains one-call.

## Verification boundary

The Linux build environment verifies Python compilation, JavaScript syntax, unit/integration contracts, release validation, workbook structure, manifest and ZIP integrity. The real Windows proof still belongs to the target machine: stop Local vLLM, confirm the Client Workspace card shows the inline start button, launch it there, observe percentage/stage updates, and confirm the card becomes READY without opening One-click Setup.
