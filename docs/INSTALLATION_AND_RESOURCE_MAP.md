# Installation and resource map

## One-click objective

The bootstrap takes a clean Windows workstation to a working public demo while leaving an auditable receipt. It does not pretend that every dependency belongs to the application: project-managed files, Windows platform components and external AI products are recorded separately.

## Storage ownership

| Owner | Location | Contents | Removal/upgrade boundary |
|---|---|---|---|
| Release | Extracted ZIP directory | source, UI, contracts, tests and launcher | replace with a newly extracted root-flat release |
| Project | `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\runtime` | managed Python venv and future runtime assets | reusable across release folders |
| Project | `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\state` | process and idempotency state | project-managed |
| Project | `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\logs\v1.6.8` | sessions, one-folder-per-trace evidence, experiments and installation receipts | append-only diagnostic evidence |
| Project inside Ubuntu | `$HOME/.enterprise-sales-ai/vllm-cpu` | vLLM venv, Hugging Face cache, PID/PGID and server log | reusable; stopped through the trusted lifecycle script |
| Windows/WSL | Windows optional feature and selected Ubuntu distribution | Linux VM/platform storage | externally managed; never deleted by the demo |
| Windows/WSL dynamic disk | `%LOCALAPPDATA%\wsl\{guid}\ext4.vhdx` or legacy Store path | Ubuntu filesystem backing file | can grow during vLLM/pip/HF writes; never deleted or compacted automatically |
| Ollama / LM Studio / Docker | vendor-selected installation/model locations | external provider or optional infrastructure | externally managed; demo only uses documented APIs/lifecycle commands |

If no base Python exists, `INSTALL_AND_START.cmd` may install Python through `winget`. That base interpreter is a Windows prerequisite. Project dependencies are then isolated in `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\runtime\python-venv`.

## Evidence produced by each full bootstrap

`logs\v1.6.8\installations\<job-id>\` contains:

- `installation-receipt.json` — status, timestamps, purpose, storage ownership, every bootstrap step and artifact paths;
- `resource-samples.jsonl` — a structured sample at each step transition and terminal state;
- a reference to the corresponding control-job log.

The diagnostics collector copies the complete versioned log catalog and adds current Windows/WSL/provider inventory.

## Resource fields

- CPU load percentage;
- total/free physical memory and pagefile;
- disk capacity plus read/write bytes per second;
- cumulative network bytes plus receive/send bytes per second per adapter;
- GPU controller/driver and maximum sampled engine utilization;
- related Python, vmmem/WSL, vLLM, Ollama and LM Studio processes;
- endpoint readiness for vLLM, Ollama and LM Studio.
- full path, size and last-write time of each standard WSL `ext4.vhdx`.

Host counters are intentionally labelled as host-wide. Their timestamps can be correlated with `preflight`, `python`, `wsl`, `vllm`, `providers`, `gateway`, `agent_e2e`, `validation`, `docker`, `inventory` and `ready`, but they are not presented as exact per-process network billing. Local vLLM CPU explicitly records `gpu_used=false`; Ollama and LM Studio can use GPU according to their own settings.

Explicit Ollama/LM Studio/remote selection skips the WSL/vLLM installation branch. `auto` or `vllm_cpu` retains it. Deleting Linux caches does not automatically shrink `ext4.vhdx`; see `WSL_DISK_RUNBOOK.md` before any manual cleanup or compaction.

## UI/engine boundary

The browser displays receipt paths and structured job results through `/api/control/*`. Collection, persistence, provider lifecycle and validation remain in the Python engine. A future production deployment may host UI and engine separately; the public demo keeps one process for reproducibility.
