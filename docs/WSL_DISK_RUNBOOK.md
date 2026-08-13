# WSL disk audit and safe cleanup — v1.6.8

## What grows

Local vLLM lives inside Ubuntu. Its virtual environment, compiled packages, Hugging Face cache and model files occupy the Ubuntu filesystem. Windows stores that filesystem in a dynamically growing `ext4.vhdx`.

Typical paths:

- `%LOCALAPPDATA%\wsl\{distribution-guid}\ext4.vhdx`
- legacy Store distributions: `%LOCALAPPDATA%\Packages\CanonicalGroupLimited*\LocalState\ext4.vhdx`

Deleting Linux files frees space *inside* Ubuntu, but the Windows VHDX file normally does not shrink automatically. Therefore free space can disappear during installation and not immediately return after cleanup.

## Evidence first

In Client Workspace press **Снимок CPU/RAM/диска**. v1.6.8 records:

- full path, size and last-write time of every standard WSL `ext4.vhdx`;
- free space on the project volume;
- host CPU/RAM/GPU/disk/network counters;
- related WSL/vLLM/Ollama/LM Studio processes.

The same samples are written at one-click stage transitions. Memory release and low-RAM isolation keep `snapshot_before` and `snapshot_after`.

Manual PowerShell inventory (read-only):

```powershell
Get-ChildItem "$env:LOCALAPPDATA\wsl" -Filter ext4.vhdx -Recurse -ErrorAction SilentlyContinue |
  Select-Object FullName,Length,LastWriteTime

Get-ChildItem "$env:LOCALAPPDATA\Packages" -Filter ext4.vhdx -Recurse -ErrorAction SilentlyContinue |
  Where-Object FullName -Like '*CanonicalGroupLimited*' |
  Select-Object FullName,Length,LastWriteTime
```

Linux-side audit (starts the selected distribution):

```powershell
wsl.exe -d Ubuntu-24.04 -- bash -lc "du -xh --max-depth=2 /home 2>/dev/null | sort -h | tail -40"
wsl.exe -d Ubuntu-24.04 -- bash -lc "du -sh /home/*/.enterprise-sales-ai /home/*/.cache/huggingface /home/*/.cache/pip /var/cache/apt /var/lib/apt/lists 2>/dev/null"
```

## Safe order

1. Save a resource snapshot and diagnostics archive.
2. Stop active C/D runs and press **Освободить память AI**.
3. Close terminals that are using Ubuntu, then run `wsl.exe --shutdown` and wait until `vmmemWSL` disappears.
4. Re-run the read-only VHDX inventory and compare paths/sizes.
5. Remove only identified caches or an intentionally retired runtime inside Ubuntu. Do not delete `ext4.vhdx` directly.
6. Compact only after backup and only while WSL is fully stopped. Compaction remains a manual administrator operation because the exact supported Windows/WSL command depends on the installed platform version.

If `HCS/ERROR_SHARING_VIOLATION` appears, another WSL/virtualization process still owns the VHDX. Do not force-delete or rename it. Stop the project, close WSL terminals, run `wsl.exe --shutdown`, wait, and repeat the audit.

## v1.6.8 installation rule

When `provider_priority` is explicitly `ollama`, `lmstudio`, or `remote`, one-click marks WSL and Local vLLM steps as `skipped` and does not install them. `auto` or `vllm_cpu` retains the Local vLLM branch. This prevents an external-provider demo from silently consuming disk through Ubuntu.

## Automatic stale-VHDX recovery in v1.6.9

A real Windows incident on 12.08.2026 showed `Wsl/Service/CreateInstance/MountDisk/HCS/ERROR_SHARING_VIOLATION`; DiskPart reported the selected Ubuntu `ext4.vhdx` as attached but not open. v1.6.9 handles this signature before Local vLLM bootstrap.

The application first preserves WSL stdout+stderr. Only when the mount-sharing signature is present it requests one Windows UAC confirmation and runs the allowlisted recovery helper:

1. terminate the selected distro;
2. stop `WslService`;
3. resolve that distro's backing `ext4.vhdx`;
4. `select vdisk` + `detach vdisk noerr`;
5. start `WslService`;
6. retry `/bin/true` inside the same distro.

The helper does not unregister a distro, delete/compact the VHDX or call global `wsl --shutdown`. If distro→VHDX mapping is ambiguous, recovery fails safely instead of guessing. Ordinary WSL errors do not enter this privileged repair path.
