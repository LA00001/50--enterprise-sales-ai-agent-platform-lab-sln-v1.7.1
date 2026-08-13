# Release v1.6.9 — automatic recovery from stale WSL VHDX attachments

Recorded incident: **12.08.2026** on the target Windows machine.

## Incident reproduced

Local vLLM setup failed before model bootstrap with `wsl_healthcheck_failed:4294967295`. Direct WSL execution exposed the real HCS error: `Wsl/Service/CreateInstance/MountDisk/HCS/ERROR_SHARING_VIOLATION`. DiskPart then reported the Ubuntu backing `ext4.vhdx` as **attached, but not open**. Manual detach followed by WslService start restored Ubuntu without a Windows reboot, and Local vLLM proceeded into model initialization.

The evidence proves the stale VHDX attachment state. It does **not** prove one unique external trigger for that stale state; a previous WSL/HCS lifecycle interruption, host component, or external process may still be the initiating cause.

## v1.6.9 fix

1. WSL healthcheck preserves both stdout and stderr, including localized HCS text.
2. Only the explicit `ERROR_SHARING_VIOLATION` signature enables privileged VHDX recovery. Ordinary WSL errors retain normal retry/failure behavior.
3. The recovery maps the selected distro to its own `ext4.vhdx`, then performs: selected-distro terminate → WslService stop → targeted `detach vdisk` → WslService start → WSL healthcheck retry.
4. Elevation is requested only for the repair path via Windows UAC; the main application remains non-elevated.
5. The repair never deletes the VHDX, never unregisters a distribution, never compacts the disk and does not use global `wsl --shutdown`.
6. Local vLLM shutdown now confirms that the selected distro actually left the running set and performs one bounded terminate retry if necessary.

## User-visible behavior

Instead of immediately returning `wsl_healthcheck_failed:4294967295`, Background Operations shows that a stale WSL disk was detected and asks the user only to approve the Windows UAC prompt. On successful repair the same `vllm_cpu_setup` job continues; the model/runtime is not reinstalled because of the repair itself.

## Verification boundary

The Linux build environment verifies Python compilation, JavaScript syntax, regression contracts, release packaging and workbook structure. The exact elevated DiskPart/WslService sequence can only be executed on Windows. Therefore the code path is implemented and regression-tested here, while the final proof is the next real Windows recurrence or controlled stale-attachment reproduction.
