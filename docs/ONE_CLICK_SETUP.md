# One-click Setup & Validation

Open the Visual Studio solution, press `F5`, then select **09 One-click Setup**.

Client Workspace separates Direct AI Chat, Grounded Answer and AI Agents, while the active C v4/D optimization lab remains a separate evaluation surface. C uses the fixed Local vLLM 135M endpoint; D uses an explicitly selected Ollama or LM Studio Qwen endpoint. A/B remain visible as read-only historical evidence, but UI and API execution are blocked. A semantically invalid result stays visible in the experiment card and trace but is never marked successful.

The benchmark question is intentionally read-only and the API rejects a different question for active variants C/D. Both receive the same stable-shuffled F01–F22 evidence, prompt/schema hash and one-call budget without answer key, few-shot, revision, projection or fallback. Schema, Evidence, Grounding and Policy are reported separately. With **Low RAM isolation** enabled, the platform unloads non-target local runtimes before each variant. The 24-case decision protocol is documented in `data/platform_qa_eval_v2.json`; one green answer is not a model verdict.

## Stage 1 — current core

- **Проверить всё текущее**: unit/integration suite, A/B benchmark, failure drill and metrics snapshot.
- **Unit + integration tests**: test suite only.
- **Retry / circuit breaker drill**: deterministic resilience scenario.
- **Запустить load test**: configurable number of workflows and concurrency.

## Stage 2 — LangGraph

- **Установить LangGraph** installs only `langgraph` and `langchain-core` into the Python runtime used by the launcher.
- **Установить все enterprise-пакеты** installs `requirements-enterprise.txt`.
- **Запустить LangGraph E2E** must finish with `runtime=langgraph`.

Installation output is streamed to the job log. The UI refreshes runtime readiness after completion.

## Stage 3 — Docker enterprise profile

- **Проверить Docker** validates Docker Engine and Compose.
- **Запустить весь контур** builds and starts all services.
- **Enterprise E2E** validates the enterprise API, LangGraph, PostgreSQL, Kafka event publishing, Kafka/RabbitMQ command workers, gRPC and service ports.
- **Остановить контур** performs `compose down` without deleting named volumes.

The local control UI remains on `8144`; the containerized enterprise app uses `8244`.

## Stage 4 — real LLM adapter

- **Найти локальные LLM** probes Local vLLM CPU `:8000`, Ollama, LM Studio, Local Gateway `:8080` and an optional operator-supplied remote vLLM/TGI URL.
- **Только проверить** performs a strict OpenAI-compatible chat-completions call and does not activate the provider.
- **Проверить и активировать** tests and swaps the runtime provider without restarting the app.
- **Вернуть deterministic** restores the offline provider.
- **Проверить remote vLLM/TGI** performs a strict chat-completions call against an arbitrary remote OpenAI-compatible GPU endpoint.
- **Активировать remote напрямую** swaps the runtime directly to that endpoint.
- **Установить, запустить и подключить vLLM CPU одной кнопкой** prepares WSL2, installs the stable x86 CPU wheel, starts a real vLLM OpenAI-compatible server, waits for `/v1/models`, routes it through Gateway `:8080`, performs a strict chat-completions test and activates `sales-local`.
- **Установить WSL2 (Admin)** starts the standard elevated Windows installer. A restart and one-time Ubuntu initialization may be required.
- **Проверить WSL2 / vLLM CPU** reports the available distributions, endpoint status and CPU-only policy without changing the system.
- **Остановить vLLM CPU** stops the managed process group and terminates the selected Ubuntu distribution so `vmmemWSL` releases memory. Docker distributions are not globally shut down.
- **Настроить Gateway и активировать LLM одной кнопкой** discovers already-running Local vLLM CPU/Ollama/LM Studio servers, optionally validates the entered remote vLLM/TGI target, starts/reconfigures the proxy, runs a strict chat-completions test and activates the gateway provider in one operation.
- **Запустить Gateway 8080** starts a loopback-only proxy with ordered Local vLLM CPU/Ollama/LM Studio/remote routing and failover (advanced/manual mode).
- **Активировать через Gateway** uses `http://127.0.0.1:8080/v1` and the configured model alias (advanced/manual mode).

The API key is held in process memory only. It is not written to project files, logs or status responses. LM Studio may use an empty key. The default local-inference timeout is 300 seconds and can be raised to 900 seconds.

Client Workspace also provides **Снимок CPU/RAM/диска**, **Освободить память AI** and the confirmed emergency **Аварийно завершить LM Studio runtime** action. The snapshot includes exact standard WSL `ext4.vhdx` paths and sizes. Graceful release records before/after evidence, resets the active provider, stops Gateway, terminates managed vLLM/Ubuntu, unloads models from Ollama using `keep_alive=0`, and runs `lms unload --all`, `lms server stop`, `lms daemon down`. It does not close the LM Studio GUI. The emergency path targets only `lmstudio_service.exe`, `lmstudio-service.exe`, `llama-server.exe` and `llmster.exe`; no arbitrary process name is accepted.

The runtime sends compact agent-specific contexts and bounded generation settings (`max_tokens`, stop marker, output character ceiling). The final run metrics expose `llm_calls`, `llm_fallback_count` and aggregate `fallback_used`; a successful real-model workflow should finish with `fallback_used=false`.

## Background jobs

Long operations show status, progress, live output and a structured result. Use **Отменить** to terminate the active child process. Duplicate clicks for the same running operation return the existing job instead of starting a second package installation or Docker build.

## Complete diagnostics and logs

Use **Скачать все логи одним ZIP** in Client Workspace for a fast lossless export of `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\logs`. Every current chat and active C/D execution is stored as `v1.6.8\traces\<run-id>\trace.json`; the ZIP contains the complete response traces, not only launcher summaries. Historical A/B traces remain readable but their new execution is blocked. Use `COLLECT_DIAGNOSTICS.cmd` when Windows, WSL2/VHDX, vLLM process, port, OOM, loaded Ollama models or LM Studio server/daemon evidence is also required. The resulting archive is written under `logs\diagnostics\v1.6.8`.


## Local vLLM CPU boundary

The Local AI Gateway still performs proxying only. The managed Local vLLM process is a separate WSL2 service started with `VLLM_TARGET_DEVICE=cpu`; its status explicitly reports `execution_mode=cpu_only` and `gpu_used=false`. Ollama and LM Studio may remain GPU-backed fallback upstreams, while a remote vLLM/TGI endpoint remains optional.

The first installation downloads Linux packages, the vLLM wheel and model weights. It can take a long time and requires internet access. The Low RAM default is `HuggingFaceTB/SmolLM2-135M-Instruct`, `max_model_len=2048`, memory-safe `max_num_batched_tokens=512`, and integer `VLLM_CPU_KVCACHE_SPACE=1`. Qwen 0.5B remains an optional higher-memory profile.
