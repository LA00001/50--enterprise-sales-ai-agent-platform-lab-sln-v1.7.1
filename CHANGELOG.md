# Changelog

## 1.7.1 — 2026-08-13

- Grounded/Platform-QA Agents: удалён второй generative presentation call; один LLM-вызов выбирает evidence IDs, клиентский русский текст рендерится платформой из trusted atomic claims.
- Canonical rendered claims проходят path-aware Grounding, Language и Policy; provenance/numbering остаются platform-owned.
- Trace: `presentation.rendered`, `presentation_model_call_used=false`, `presentation_platform_render_used=true`, `call_budget=1`.
- Добавлен санитизированный baseline реального Windows v1.7.0 matrix `matrix-1ad6eb060732`: 9/9, 0/4 PASS, четыре Grounding Failure после успешных upstream gates.
- RC target неизменен: 4/4 PASS для Ollama/LM Studio × Grounded/AI Agents, затем feature freeze.

## 1.7.0 — 2026-08-13

- GitHub-RC hardening driven by the real Windows v1.6.17 3×3 matrix, not synthetic mocks.
- Removed the `N.` prompt/parser contradiction: presentation text no longer owns numbering or F-ID provenance.
- Added deterministic presentation extraction for harmless list markers and the observed LM Studio one-paragraph/three-sentence form, with no semantic repair.
- Downstream Grounding/Language/Policy become `NOT EVALUATED` when presentation shape is invalid.
- Replaced loose substring grounding with path-aware per-claim/per-fact anchor groups; F10 now requires trace/log context plus model semantics.
- Added product-only trusted Russian fact descriptions after evidence selection; C/D evaluation remains leak-free and never receives those descriptions.
- Removed legacy `d_provider` noise from product/matrix telemetry; benchmark D keeps its explicit provider selector.
- Limited Local vLLM 135M Direct output to 160 tokens only inside matrix smoke to cut repeated RAW-degraded latency.
- Preserved platform-QA Agents routing, provider isolation, truthful matrix telemetry, native context metadata and inline LM Studio server startup.
- Added sanitized real v1.6.17 matrix baseline and an explicit 4/4 validated PASS Windows acceptance gate before public GitHub RC publication.

## 1.6.17 — 2026-08-13

- Grounded product structured stage reduced to evidence-ID selection only; presentation is same-provider plain Russian with platform-owned provenance.
- Strict one-line↔one-fact grounding and `presentation_format_failure` classification.
- AI Agents platform task router prevents hardcoded CRM/full-sales workflow for platform questions.
- 3×3 matrix now reports truthful RAW/PASS/BLOCKED/failure statuses, aggregate LLM tokens, route/evidence/context metadata and richer report.
- LM Studio Local Server can be started from the provider card through the control plane, with live progress and no hidden provider fallback.
- Ollama/LM Studio context metadata discovery hardened.
- Automated suite updated for the new product contracts.

## 1.6.15 — 2026-08-13

- Added an inline Local vLLM start/recovery action directly to the Client Workspace provider card when the endpoint is OFFLINE.
- Mirrored the existing background `vllm_cpu_setup` job into the same card with live percentage, current stage, elapsed time and an inline progress bar.
- Prevented duplicate starts while the inline job is active and automatically returned the card to READY after startup auto-attach succeeds.
- Added an inline LM Studio endpoint re-check without pretending to own the externally managed LM Studio server lifecycle.
- Preserved readiness semantics: READY means no reinstall, installed/stopped means start only, confirmed damaged/incomplete runtime means diagnose/repair.
- Preserved all v1.6.9–v1.6.14 WSL/vLLM/eval/product-language behavior.

## 1.6.14 — 2026-08-13

- Started every application launch with a clean C/D working session while preserving all historical traces.
- Added Unicode-safe capability normalization and explicit failure classes: content, language, grounding, evidence, schema, policy and transport.
- Added one transparent same-provider Russian language retry for product Grounded Answer only; C/D benchmark remains one-call and unchanged by repair.
- Reworded F01–F22 as internal project facts/confirmations rather than external sources and added human evidence descriptions.
- Added a visible Russian Direct Chat system prompt by default and clear LM Studio Local Server recovery guidance.
- Preserved zero-thought endpoint auto-attach, persistent Local vLLM and WSL stale-VHDX self-heal.

## 1.6.13 — 2026-08-13

- Added zero-thought startup auto-attach: healthy existing OpenAI-compatible endpoints are discovered and reconnected to Local Gateway without install or model cold-start.
- Added persistent readiness receipt with exact check/last-ready timestamps under the shared runtime directory.
- Turned Local vLLM setup into a stateful maintenance button: READY disables redundant rerun; installed-but-stopped asks only for start; incomplete runtime explicitly requests repair/reinstall.
- Added timestamped provider cards and maintenance semantics so OFFLINE is not automatically mislabelled as reinstall-required.
- Preserved v1.6.11 persistent runtime handoff and v1.6.9 WSL stale-VHDX self-heal.

## 1.6.12 — 2026-08-13

- Moved provider JSON out of the primary C/D answer surface; cards now show deterministic human-readable numbered capabilities with evidence IDs.
- Kept untouched raw JSON in collapsed technical details and trace for audit/reproducibility.
- Added an independent Russian Language gate; non-Russian text remains invalid while Grounding becomes not-evaluated instead of a multilingual false negative.
- Versioned the fair one-call benchmark as `structured_capability_same_schema_v6` / `platform_capability_evidence_json_v3`.
- Kept C/D identical in prompt/schema/evidence/settings, with no answer key, revision, repair, translation, projection or fallback.
- Preserved persistent Local vLLM lifecycle from v1.6.11 and WSL VHDX self-heal from v1.6.9.

## 1.6.11 — 2026-08-13

- Separated UI/release restart from explicit AI-memory release so healthy Local vLLM/Ollama/LM Studio survive ordinary handoff.
- Added READY-server reuse plus cached runtime/model fast paths to avoid repeated install checks and unnecessary cold starts.
- Preserved explicit Stop-all semantics for deliberate memory release.

## 1.6.10 — 2026-08-12

- Reproduced the v1.6.8 C trace: SmolLM2-135M copied the internal `platform_atomic_evidence_v3` label into `capability`, then generated repeated F-IDs until `max_tokens=270` and `finish_reason=length`.
- Removed protocol/schema metadata from generator-visible SOURCE_EVIDENCE; only neutral F01–F22 records remain.
- Bounded nested `evidence_ids` to 1–3 items and enumerated the existing F01–F22 IDs in the provider schema, while duplicate rejection remains in the post-validator.
- Added a maximum capability length and compact SOURCE_EVIDENCE serialization to reduce unnecessary prompt/token pressure.
- Versioned the fair one-call comparison as `structured_capability_same_schema_v5`; C and D still receive identical prompt/schema/settings with no answer key, revision, repair, projection or provider substitution.
- Preserved raw model output and invalid verdicts for audit; this release prevents the specific grammar-permitted runaway but does not fabricate a successful 135M answer.
- Preserved the targeted WSL stale-VHDX self-heal from v1.6.9.

## 1.6.9 — 2026-08-12

- Reproduced the Windows WSL failure as a stale Ubuntu `ext4.vhdx` attachment: DiskPart reported `Attached, but not open`, while WSL failed with `MountDisk/HCS/ERROR_SHARING_VIOLATION`.
- Fixed WSL health diagnostics to preserve stdout as well as stderr instead of collapsing the incident to return code `4294967295`.
- Added targeted elevated self-heal for the selected distro only: terminate distro, stop WslService, detach its mapped VHDX, restart WslService and retry the healthcheck.
- Kept destructive/global actions out of the repair path: no unregister, no VHDX deletion and no global `wsl --shutdown`.
- Added bounded confirmation after distro termination to reduce lifecycle races before subsequent starts.
- Added regression tests for localized sharing-violation output, self-heal dispatch and repair-script safety invariants.

## 1.6.8 — 2026-08-11

- Split Client Workspace into Direct AI Chat, Grounded Answer and AI Agents; kept C/D as a separate controlled evaluation surface.
- Added transparent raw-chat controls for system prompt, history, temperature, top-p and token limit; raw output is explicitly unvalidated and provider fallback text is blocked.
- Replaced the C/D `advantage` target with technical `capability`, stable-shuffled F01–F22 evidence and four independent Schema/Evidence/Grounding/Policy gates.
- Kept invalid grounded raw output in trace/eval while exposing a client answer only after every gate passes.
- Added WSL ext4.vhdx path/size inventory and before/after resource snapshots; external-provider one-click choices skip the WSL/vLLM installation branch.
- Updated dated Platform Maturity evidence, the cumulative v1.0.0→v1.6.8 workbook, diagnostics/runbook, release validation and root-flat packaging.

## 1.6.7 — 2026-08-11

- Replayed the v1.6.6 C trace and classified it as a structured-output transport failure before inference: vLLM/xgrammar rejected `uniqueItems`; there was no model answer and no token usage.
- Removed `uniqueItems` only from the provider-facing C/D schema while retaining duplicate evidence-ID rejection in the application post-validator.
- Added an xgrammar common-subset schema preflight and explicit `schema_unsupported` failure metadata, including unsupported keywords and preserved raw provider detail.
- Replaced the raw runtime error in Client Workspace and A/B/C/D cards with a concise explanation that no inference or fallback occurred.
- Updated Platform Maturity and the cumulative workbook with the incident, completed hotfix and pending Windows C/D rerun.
- Preserved archived A/B, one-call raw=final C/D, no answer key/repair/fallback, one-directory-per-trace logs and root-flat packaging.

## 1.6.6 — 2026-08-11

- Replaced prompt-only C/D formatting with one strict shared JSON Schema; vLLM/LM Studio use OpenAI-compatible `response_format`, while native Ollama receives the identical schema through `format`.
- Preserved raw JSON as final output and kept semantic/policy validation separate from schema validation; no answer key, few-shot, revision, projection, normalization or provider fallback is used.
- Added schema SHA-256, structured-output transport and provider capability metadata to traces and the C/D comparison UI.
- Changed repeated Local vLLM startup to a verified local Hugging Face snapshot with offline environment flags, avoiding a network lookup after initial preparation.
- Added explicit **Выполнено** and **Предстоит** checkpoints to `01 Platform Maturity`, including the honest v1.6.5 baseline where both C and D were invalid and there was no winner.
- Extended the cumulative workbook with a dedicated C/D baseline sheet and retained the 24-case repeated Windows eval as pending evidence.
- Preserved one-directory-per-trace storage and the root-flat release layout.

## 1.6.5 — 2026-08-11

- Added a top-level Platform Maturity recruiter/demo page with a nine-layer engineering pyramid and explicit validated/demo/future boundaries.
- Embedded the canonical 8,369-character maturity text as a separately hashed source and verified it in UI and tests.
- Archived A/B at both UI and API boundaries; retained their historical traces without allowing new misleading runs.
- Introduced C v2 and D as a same-prompt, one-call evidence-linked comparison over neutral F01–F22 records, with no answer key, few-shot example, rejected-answer revision, projection or fallback.
- Added a 24-case Platform QA Eval v2 whose generator-visible inputs contain no gold answer; kept the model decision provisional until repeated Windows runs are available.
- Hardened strict context recovery for repeated vLLM lower-bound token errors and preserved correction history plus exact successful usage.
- Updated the cumulative v1.0.0→v1.6.5 Excel ledger and root-flat release contract.

## 1.6.4 — 2026-08-11

- Replaced the contaminated C/D repair experiment with a leak-free protocol: identical structured source, identical prompt hash and exactly one call per model.
- Removed few-shot examples and the three prepared answer claims from C/D; disabled revision for both variants.
- Removed automatic evidence projection from working platform-QA, so invalid model text is never replaced by a hidden gold answer.
- Added prompt SHA-256, call budget and revision policy to trace metadata and the experiment comparison table.
- Limited UI conclusions to the measured control case instead of declaring a universal model winner.
- Marked all accounts as synthetic demo fixtures and separated sales workflow from account-free platform-QA.
- Added public-demo scope, GitHub publication checklist and a future configuration/training roadmap; no training is claimed or implemented.
- Updated the cumulative v1.0.0→v1.6.4 Excel ledger and root-flat release contract.

## 1.6.3 — 2026-08-11

- Moved the canonical local run store into `logs/v1.6.3/traces/<run-id>` with one directory per trace.
- Added complete `trace.json`, synchronized `events.jsonl` and per-trace `experiment.json`; separated launcher sessions.
- Added non-destructive legacy trace import and made the all-logs ZIP include normal-chat traces.
- Added deterministic A/B/C/D comparison conclusions with relevance, category, tokens and latency deltas.
- Replaced the ambiguous benchmark question and clearly labelled input versus AI output.
- Added rejection patterns for fluent unsupported 24/7, instant-processing, personalization-at-scale and more-deals claims.
- Packaged the release without an extra top-level project directory.

## 1.6.2 — 2026-08-11

- Fixed the production Qwen repair path: rejected model text is no longer copied into the revision prompt.
- Added explicit evidence projection for structurally correct AUTO_C answers whose only defect is unsupported marketing claims; raw model attempts remain in trace and no alternate AI is used.
- Reset the persisted client-mode key so the measured 135M benchmark selection is not silently carried into the working chat after upgrade.
- Labelled Local vLLM CPU 135M as an A/B/C benchmark mode in the client selector.
- Suppressed benign loopback `ConnectionAbortedError`/broken-pipe tracebacks when a browser cancels a Gateway response.
- Preserved BOM-less UTF-8 Cyrillic while the PowerShell diagnostics collector redacts secrets.
- Added a maintained v1.0.0→v1.6.2 evolution tracker in XLSX, CSV and Markdown, including vacancy evidence and explicit confidence limits for undocumented intermediate builds.

## 1.6.1 — 2026-08-11

- Fixed the A/B/C/D benchmark boundary: the control question is now immutable in the UI and validated by the API.
- Added deterministic smalltalk routing with zero model calls and a measured capability gate for the strict 135M platform-QA route.
- Added one-target Low-RAM isolation before experiments and unified graceful memory release for vLLM/WSL, Ollama and LM Studio.
- Added an explicitly confirmed, fixed-allowlist LM Studio runtime emergency stop; the GUI is never targeted.
- Launcher shutdown now waits for graceful provider cleanup before terminating the API process.
- Added provider lifecycle diagnostics (`ollama ps`, `lms ps`, server/daemon status and process command lines).
- Integrated policy unsupported claims into terminal semantic acceptance and fixed token accounting, route labels and ordered-list rendering.

## 1.6.0 — 2026-08-10

- Added four explicit low-resource experiment variants A/B/C/D to Client Workspace.
- Added task-aware routing: platform Q&A uses a compact grounded workflow; account sales work uses the six-agent graph.
- Added semantic validation, `invalid_output`, raw model attempts and explicit answer provenance.
- Added explicit Qwen 1.5B comparison without changing the active chat provider.
- Added complete local log catalog/export APIs and a one-click UI download.
- Moved full diagnostics output under the versioned local logs catalog and removed the 500-file log snapshot limit.

## 1.5.9 — 2026-08-10

- Retry the same strict provider once after authoritative context-overflow HTTP 400.
- Increase token safety margin to 128.
- Preserve provider/model/token metadata on blocked runs.
- Improve client-facing blocked-request message.

## 1.5.8 — 2026-08-09

- Replaced ambiguous “provider first, others failover” client choices with explicit strict-direct modes and a separate Local Gateway 8080 mode.
- Strict direct providers now block on endpoint/model failure instead of returning another AI or a deterministic fallback template.
- Added preflight verification before every strict client request.
- Added selected mode, actual AI and Gateway failover count to generation metadata and client-visible results.
- Preserved v1.5.7 safe vLLM restart, RAM recheck and timestamped background-operation history.

## 1.5.6 — 2026-08-09

- Raised the Low RAM SmolLM2 context from 512 to 2048 while retaining a 512-token prefill batch and 1 GiB KV cache.
- Added context-aware dynamic `max_tokens` and persisted token-budget metadata in every real LLM generation.
- Fixed Gateway accounting and failover: HTTP 4xx/5xx is no longer counted as success.
- Added precise upstream error details and per-upstream failure statistics.
- Fixed and expanded the Windows diagnostics collector.

## 1.5.5 — 2026-08-09

- Fixed WinForms launcher/server version mismatch.
- Added root VERSION as the launcher runtime source of truth.
- Added immediate version mismatch diagnostics instead of a misleading 60-second timeout.
- Preserved v1.5.4 trace history and v1.5.3 low-RAM vLLM/Gateway functionality.

## 1.5.4 — 2026-08-09

- Human-readable chronological trace history.
- Filters, strict success selector, reference stars and direct chat-to-trace navigation.
- Exact Gateway upstream captured in generation metadata.
- JSON store chronology fixed.

# Changelog

## 1.5.3 — 2026-08-09

- Restored the client-first sidebar: only `00 Client Workspace` is visible by default.
- Added a collapsed `Engineer Console` containing tabs 01–09.
- Added WSL cold-start health checks, 30/60/120-second retries and safe distro termination between attempts.
- Replaced the fragile 15-second script-sync timeout with resilient WSL execution.

## 1.5.3 — 2026-08-09

- Added WSL memory preflight before vLLM CPU warm-up; low-memory machines receive a precise requirement instead of a hanging worker.
- Added process-group lifecycle management for APIServer, EngineCore and Worker, including orphan detection and full cleanup.
- Full one-click bootstrap now treats Local vLLM CPU as an optional prepared backend and continues through ready Ollama, LM Studio or remote vLLM/TGI.
- Changed automatic Gateway order to GPU/remote-first: Ollama → LM Studio → Remote → Local vLLM CPU.
- Added a client-side AI selector with animated availability indicators and failover-preserving provider choice.
- Added resumable pause when no ready AI provider exists, without repeating downloaded WSL/vLLM/model assets.

## 1.5.0 — 2026-08-08

- Added **00 Client Workspace** with one-button zero-to-chat bootstrap.
- Added structured resumable `full_bootstrap` job with per-step state.
- Added animated blue current-step circles, green success, yellow paused/skipped and red failure states.
- Added client chat that runs the real multi-agent workflow.
- Added `INSTALL_AND_START.cmd` with Python detection/winget fallback.
- Added full build guide and explicit success criteria.
- Reuses persistent WSL/vLLM/model caches across releases.

## 1.5.0 — 2026-08-08

- Fixed the real vLLM CPU dependency conflict by pinning `setuptools==77.0.3` and running `pip check` before startup.
- Added a separate persistent model download/verification stage before the API server starts, so model transfer is visible and reusable.
- Added `--enforce-eager` and `--max-num-seqs 1` for a more reliable laptop CPU startup without the long `torch.compile` initialization path.
- Added automatic Intel OpenMP preload when `libiomp5.so` is present, while retaining TCMalloc and NUMA setup.
- Replaced repeated `WinError 10061` readiness noise with explicit `initializing` state lines containing process, CPU and memory status.
- Reduced the post-download readiness ceiling to 10 minutes and fail immediately if the vLLM process exits. Existing WSL, vLLM packages and model cache are reused.

## 1.4.5 — 2026-08-08

- Added required `libnuma1` and `numactl` runtime packages for the official x86 vLLM CPU wheel.
- Added a post-install `libnuma.so.1` verification before vLLM startup.
- Moved the trusted WSL bootstrap script from volatile `/tmp` to persistent `/usr/local/lib/enterprise-sales-ai/vllm_cpu.sh`.
- Added early detection when the vLLM server exits during model initialization, avoiding a long readiness timeout.
- Existing WSL, vLLM environment and Hugging Face model cache are reused; no full re-download is required.

## 1.4.4 — 2026-08-08

- Fixed the real Windows/WSL bootstrap failure `wsl_script_sync_failed:bash: line 1: : No such file or directory`.
- Removed `bash -lc`, `$HOME`, shell variables and quoting from the script transfer path.
- The trusted `vllm_cpu.sh` is now copied directly with `wsl.exe ... tee /tmp/enterprise-sales-ai-vllm_cpu.sh`, then marked executable with a separate direct `chmod` call.
- Added a regression test that verifies the copy path contains neither Bash nor a Windows filesystem path.

## 1.4.3 — 2026-08-08

- Fixed Windows-to-WSL bootstrap script delivery: the control plane now copies the trusted `vllm_cpu.sh` into the selected Linux distribution instead of passing an unquoted Windows path through `wslpath`.
- Fixed the `wslpath_failed` failure seen on project paths such as `C:\Users\...` with no spaces.
- Automatically selects and displays the first initialized Ubuntu distribution, so `Ubuntu-24.04` is visible before setup starts.
- Persists the selected distribution earlier, making failed setup diagnostics accurate.
- Added regression tests proving that no Windows path is passed to the WSL shell and that the script payload is synchronized through stdin.

## 1.4.2 — 2026-08-07

- Added a real **Local vLLM CPU** profile for Windows through WSL2.
- Added the UI action **Установить, запустить и подключить vLLM CPU одной кнопкой**.
- Added protected background operations for WSL2 readiness, elevated WSL2 installation, stable vLLM CPU wheel installation, server start, log streaming and stop.
- Added AVX2 validation, TCMalloc setup, isolated WSL environment, `VLLM_TARGET_DEVICE=cpu`, bounded context/KV cache and explicit `gpu_used=false` status.
- Added default CPU model `Qwen/Qwen2.5-0.5B-Instruct` and editable model/port/context/cache fields.
- Added Local vLLM CPU as a first-class Gateway upstream and priority option.
- The one-click CPU flow waits for `/v1/models`, performs a real chat-completions probe, starts/reconfigures Gateway `:8080` and activates alias `sales-local`.
- Preserved Ollama, LM Studio and remote vLLM/TGI as failover upstreams.
- Added regression coverage for CPU-policy marking, Local vLLM upstream selection, model alias rewriting and UI contracts.

## 1.4.0 — 2026-08-07

- Added a loopback-only OpenAI-compatible Local AI Gateway on `127.0.0.1:8080/v1`.
- Gateway performs proxy-only routing and never hosts a model or runs CPU inference.
- Added ordered routing across Ollama, LM Studio and an operator-configured remote vLLM/TGI endpoint.
- Added failover on upstream connection, timeout and retryable HTTP failures.
- Added gateway model alias mapping so one public model ID can map to different upstream model names.
- Added aggregated `/v1/models`, Bearer authentication, routing counters and last-upstream diagnostics.
- Added One-click UI controls for remote vLLM/TGI test/direct activation and Local Gateway start/stop/activation.
- Added in-memory-only remote/gateway secrets; status responses expose only whether a secret is configured.
- Added gateway unit/E2E tests for authentication, model aggregation, alias rewriting and failover.

## 1.3.2 — 2026-08-07

- Added canonical section normalization for small local LLMs: `Цель:`, `Пилот:` and `KPI:` are rebuilt as `Цель`, `Предлагаемый пилот` and `Измеримые KPI`.
- Added Markdown/colon tolerant heading parsing, ordered section reconstruction and standalone Markdown-tail cleanup.
- Missing sections may be filled only from trusted workflow context; audit metadata lists every filled section.
- Output contract now rejects present-but-empty sections and still requires `finish_reason=stop`.
- Reworked Live Trace into one LM Studio-inspired conversation surface with a user turn, agent activity strip, assistant response and compact model/runtime metadata.
- Kept raw JSON collapsible for evidence, policy and debugging.
- Expanded output-contract and UI regression tests.

## 1.3.1 — 2026-08-07

- Added a readable chat-style result view in Live Trace; raw JSON is now a collapsible technical panel.
- Added safe rendering for escaped newlines, plain headings, Markdown headings, lists and inline emphasis.
- Increased the final Sales Manager generation ceiling from 520 to 750 tokens.
- Strengthened the prompt contract: exact ordered headings, plain-text headings, no invented numeric KPI targets and concise per-section limits.
- Format validation now tolerates harmless Markdown wrappers while requiring real standalone section boundaries.
- A response is structurally valid only when `finish_reason=stop`; truncated `finish_reason=length` responses remain visible but are marked invalid.
- Added UI chips and warnings for provider, model, fallback, finish reason and contract validity.
- Added regression tests for Markdown-normalized headings, strict finish-reason validation and the readable result UI.

## 1.3.0 — 2026-08-07

- Hardened real local LLM execution after LM Studio/Qwen E2E validation.
- Added compact per-agent prompt contracts instead of sending the full workflow context to the model.
- Added generation ceilings: `max_tokens`, character limits, stop markers, low temperature and repetition penalty.
- Added conservative duplicate-line/paragraph normalization without incorrectly marking a successful model answer as fallback.
- Added explicit `fallback_reason`, `finish_reason`, `normalized` and format metadata to generation audit records.
- Added run-level LLM metrics: call count, fallback count, provider/model list and aggregate `fallback_used`.
- Local keyless gateways such as LM Studio are now considered ready without a fake API key.
- Increased the One-click LLM timeout range to 900 seconds, defaulting to 300 seconds, and preserved active endpoint fields after refresh.
- Extended UI run polling for slower local inference.
- Added a full OpenAI-compatible workflow E2E regression test proving two real model calls complete with `fallback_used=false`.

## 1.2.0 — 2026-08-06

- Added tab `09 One-click Setup` so validation no longer requires manual commands.
- Added protected local Control API with process-lifetime token and hard-coded operation allowlist.
- Added background jobs, progress, live logs and structured results.
- Added UI buttons for tests, benchmark, load test and resilience drill.
- Added one-click LangGraph installation and real LangGraph E2E validation.
- Added one-click Docker Compose lifecycle and enterprise E2E checks.
- Moved Docker enterprise app to port 8244 to avoid conflict with local control UI on 8144.
- Added PostgreSQL/Kafka/RabbitMQ/gRPC protocol checks and service readiness grid.
- Added local LLM endpoint discovery, strict OpenAI-compatible test, runtime activation and safe reset.
- Corrected p95/p99 percentile calculation using linear interpolation.
- Expanded tests for Control API security and percentile correctness.

## 1.1.0 — 2026-08-05

- Added OpenAI-compatible LLM Provider Strategy with deterministic safe fallback.
- Upgraded LangGraph source to parallel StateGraph join and conditional Reflection.
- Added reliable disk outbox around event brokers.
- Added persistent Kafka publisher, command consumer, manual commit and DLQ.
- Added durable RabbitMQ worker with prefetch and dead-letter exchange.
- Added retry-enabled TaskIQ task adapter.
- Implemented async gRPC SubmitRun/GetRun/StreamRun service.
- Expanded Docker Compose enterprise profile, CI, release checks and tests.
- Renamed project and solution to repository number 47.

## 1.0.0 — 2026-08

Initial production-style multi-agent platform lab.
