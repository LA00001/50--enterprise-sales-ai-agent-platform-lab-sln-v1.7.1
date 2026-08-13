# Reproducible v1.5.3 reports

Current release artifacts:

- `sample_one_click_validation_v1.5.3.json` — memory-safe one-button setup, client provider selector and Gateway activation contract.
- `sample_full_bootstrap_contract_v1.5.3.json` — structured ten-step resumable state machine, including low-memory CPU skip.
- `sample_benchmark_v1.5.3.json` — fixed-case A/B benchmark retained from the controlled regression suite.
- `sample_load_completion_v1.5.3.json` — 60 synthetic local workflows at concurrency 12.
- `sample_failure_drill_v1.5.3.json` — retry/circuit-breaker drill.
- `sample_gateway_e2e_v1.5.3.json` — controlled OpenAI-compatible workflow routed through Local AI Gateway.
- `sample_vllm_cpu_gateway_contract_v1.5.3.json` — memory preflight and process-group lifecycle contract.

Controlled reports validate code paths and contracts, not a real external GPU server or production SLA. Windows/WSL/GPU execution must be confirmed on the target machine. Previous release reports are retained for comparison.
