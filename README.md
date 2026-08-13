# 50-enterprise-sales-ai-agent-platform-lab-sln — v1.7.1

Enterprise Sales AI Agent Platform · GitHub-RC fix after the real Windows v1.7.0 matrix.

## v1.7.1 — one-call grounded product rendering

- **Grounded Answer теперь делает только один LLM-вызов.** Выбранный provider/model возвращает ровно 3 evidence ID; никакого второго generative paraphrase/presentation call больше нет.
- После Schema/Evidence PASS платформа маппит выбранные F-ID на `PRODUCT_EVIDENCE_CLAIMS_RU`, детерминированно рендерит русский клиентский текст, сама нумерует пункты и прикрепляет provenance.
- Canonical claims всё равно проходят Presentation/Grounding/Language/Policy gates; `Grounding PASS` не берётся из доверия к модели, а проверяется против того же selected fact.
- Trace явно различает `presentation_model_call_used=false`, `presentation_platform_render_used=true`, `presentation_renderer=platform_trusted_claim_ru_v1`; `call_budget=1`.
- **C/D benchmark не изменён**: one-call v7, без trusted product wording, repair, translation, revision, projection или hidden fallback.
- **AI Agents / platform_qa_agents_v1** использует тот же one-call evidence core; CRM/account context по-прежнему не подмешивается в platform question.
- Реальный Windows v1.7.0 baseline `matrix-1ad6eb060732`: 9/9 processed, 3 RAW, 2 expected blocked, 4 Grounding Failure; во всех 4 RC-ячейках Schema/Evidence/Presentation/Language уже PASS.
- Цель нового Windows acceptance: Ollama + LM Studio × Grounded + AI Agents = **4/4 validated PASS**; Local 135M Grounded/Agents остаётся ожидаемо capability-blocked.
- Сохранены truthful matrix telemetry, 160-token Local 135M smoke, per-AI Direct history, context preflight, inline LM Studio Server start, persistent Local vLLM и WSL stale-VHDX self-heal.
- Текущие логи: `logs\v1.7.1`; ledger: `docs/VERSION_EVOLUTION_v1.7.1.xlsx`.

See `docs/RELEASE_1.7.1.md`, `docs/REAL_WINDOWS_MATRIX_v1.7.0_BASELINE.md` and `docs/GITHUB_RC_ACCEPTANCE_v1.7.1.md`.


## v1.6.15 — inline Local vLLM control in Client Workspace

- Если Local vLLM CPU остановлен, его теперь можно **запустить прямо из карточки «Выбор AI»** — без перехода в Engineer Console / One-click Setup.
- В этой же карточке во время запуска показываются **процент, текущий этап, прошедшее время и progress bar**; повторный старт блокируется, а после HTTP READY карточка сама обновляется.
- Если проверка действительно подтверждает повреждённый/неполный runtime, та же карточка меняет действие на диагностику/восстановление; обычный OFFLINE не объявляется переустановкой.
- Каждый новый запуск приложения начинает **чистую C/D-сессию**: старые C/D не подмешиваются в рабочие карточки и остаются только в Trace History/логах. Кнопка «Новая чистая C/D-сессия» очищает только текущий UI-state, не удаляя trace.
- C/D переведены на `structured_capability_same_schema_v7`: один вызов, одинаковые shuffled F01–F22, prompt/schema/settings; benchmark по-прежнему без translation/revision/repair/projection/fallback.
- Исправлен Unicode false-positive: duplicate detector теперь сохраняет китайские/японские/корейские символы, поэтому разные CJK capability больше не превращаются в одинаковые пустые строки.
- Добавлена явная классификация причин: **CONTENT / LANGUAGE / GROUNDING / EVIDENCE / SCHEMA / POLICY / TRANSPORT FAILURE**. `invalid_output` остаётся техническим статусом, но UI показывает реальную причину.
- Очевидно дегенеративный текст (`000000...`, почти один повторяющийся символ и т.п.) определяется как `CONTENT FAILURE`, а осмысленный нерусский ответ — как `LANGUAGE FAILURE`.
- **Grounded Answer** может выполнить один прозрачный same-provider language retry только если Schema/Evidence/Content/Policy уже чистые и единственный blocker — язык. `evidence_ids` обязаны остаться теми же; обе попытки сохраняются в trace. **Eval C/D остаётся строго one-call.**
- Пользовательский ответ больше не говорит «источники F19»: F01–F22 явно названы внутренними фактами проекта, например `F19 · интерфейс: REST`, и показываются как **подтверждение фактами проекта**.
- Direct AI Chat получает видимый русский system prompt по умолчанию, как обычный chat UX; prompt можно изменить или очистить, поэтому скрытой инструкции нет.
- Для LM Studio OFFLINE UI теперь прямо подсказывает `Developer → Local Server → Running` и сообщает, что переустановка не требуется.
- Zero-thought startup auto-attach, persistent Local vLLM lifecycle и WSL stale-VHDX self-heal из v1.6.9–v1.6.13 сохранены.
- Текущие логи: `logs\v1.6.15`; ledger: `docs/VERSION_EVOLUTION_v1.6.15.xlsx`.

See `docs/RELEASE_1.6.15.md`.


## v1.6.13 — zero-thought startup auto-attach and timestamped readiness

- При запуске нового ZIP UI автоматически вызывает лёгкий startup attach: проверяет уже работающие Local vLLM/Ollama/LM Studio/remote и переподключает READY endpoint к Local Gateway :8080 без установки и без cold-start модели.
- Local vLLM setup-кнопка стала status/action-кнопкой: **READY → «ПЕРЕУСТАНАВЛИВАТЬ НЕ НУЖНО»** и блокируется от случайного повторного запуска; сохранённый runtime/model при остановленном server показывает **«НУЖНО ТОЛЬКО ЗАПУСТИТЬ»**.
- Если startup integrity-check подтверждает отсутствующий WSL/runtime/model component, кнопка явно показывает **«НУЖНО ВОССТАНОВИТЬ / ПЕРЕУСТАНОВИТЬ»** вместо предложения вслепую запускать всё заново.
- Карточки AI показывают `Проверено: DD.MM.YYYY HH:MM:SS`, текущий READY/OFFLINE и maintenance-смысл. READY всегда сопровождается пометкой, что переустановка не нужна.
- Последнее состояние и `last_ready_at` пишутся в общий `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\runtime\ai-readiness.json`, поэтому данные не привязаны к папке ZIP.
- Auto-attach принципиально не устанавливает WSL/vLLM, не запускает остановленную модель и не вызывает repair/UAC: это только безопасное повторное использование уже живых endpoint.
- Все исправления v1.6.9–v1.6.12 сохранены: WSL stale-VHDX self-heal, bounded C/D, persistent vLLM lifecycle, human-readable grounded answer и Language gate.
- Текущие логи: `logs\v1.6.13`; ledger: `docs/VERSION_EVOLUTION_v1.6.13.xlsx`.

See `docs/RELEASE_1.6.13.md`.

## v1.6.12 — normal grounded answers, JSON only in technical details

- Основная карточка C/D больше не показывает JSON как пользовательский ответ: структурированный transport разбирается в обычный нумерованный список с F-ID источниками.
- RAW JSON не удалён и не скрыт от аудита: он свёрнут под **«Технический RAW JSON / trace transport»** и полностью сохраняется в trace.
- C/D переведены на `structured_capability_same_schema_v6`; JSON Schema остаётся одинаковой для C и D и используется только как внутренний bounded transport.
- Добавлен пятый независимый gate **Language**. Если модель отвечает не по-русски, запуск остаётся `invalid_output`, а Grounding показывает `not evaluated`, а не ложный multilingual mismatch.
- Prompt запрещает вставлять F-ID внутрь `capability`; ID должны находиться только в `evidence_ids`.
- Нет перевода, repair, revision, projection, answer key или второго LLM-вызова: human-readable слой — только детерминированное отображение исходного ответа модели.
- Persistent Local vLLM lifecycle из v1.6.11 и WSL stale-VHDX self-heal из v1.6.9 сохранены.
- Текущие логи: `logs\v1.6.12`; ledger: `docs/VERSION_EVOLUTION_v1.6.12.xlsx`.

See `docs/RELEASE_1.6.12.md`, `docs/PLATFORM_QA_EVAL_V2.md` and `docs/WSL_DISK_RUNBOOK.md`.

## v1.6.11 — persistent Local vLLM lifecycle

- Обычный restart UI и переход между ZIP больше не равен Stop-all: здоровые Local vLLM/Ollama/LM Studio сохраняются.
- READY Local vLLM переиспользуется без restart; при остановленном server, но готовом runtime/model пропускаются install-system/install-user/prepare-model.
- Explicit Stop-all по-прежнему освобождает AI memory.
- Реальный v1.6.10 лог показал, что повторная задержка была lifecycle-induced: runtime/model уже были cached, а cold HTTP-ready занял 87 секунд.

See `docs/RELEASE_1.6.11.md`.

## v1.6.10 — bounded C/D structured generation

- Исправлен реальный C/v1.6.8 failure: SmolLM2-135M копировал служебный label `platform_atomic_evidence_v3`, затем бесконечно повторял `evidence_ids` до `finish_reason=length`.
- Служебный schema label больше не передаётся модели в `SOURCE_EVIDENCE`; в prompt остаются только 22 атомарные записи F01–F22.
- Provider-facing JSON Schema теперь ограничивает каждый `evidence_ids` диапазоном 1–3 и разрешает только реальные F01–F22. `uniqueItems` по-прежнему не отправляется в xgrammar, а дубли остаются запрещены post-validator-ом.
- `capability` ограничен по длине, а evidence JSON передаётся компактно, чтобы уменьшить tokenizer pressure на 135M без изменения фактов.
- C и D переведены на новый честный protocol `structured_capability_same_schema_v5`: одинаковые prompt/schema/evidence/settings, один вызов, без answer key, revision, repair, projection или hidden fallback.
- Старые v1.6.8 C/D traces остаются историческим evidence; новый protocol требует отдельного Windows rerun и не объявляет 135M успешной заранее.
- WSL stale-VHDX self-heal из v1.6.9 сохранён без изменений.
- Текущие логи идут в `logs\v1.6.10`; накопительный ledger — `docs/VERSION_EVOLUTION_v1.6.10.xlsx`.

See `docs/RELEASE_1.6.10.md`, `docs/PLATFORM_QA_EVAL_V2.md` and `docs/WSL_DISK_RUNBOOK.md`.

## v1.6.9 — WSL VHDX self-heal

- Исправлен реальный Windows-инцидент `Wsl/Service/CreateInstance/MountDisk/HCS/ERROR_SHARING_VIOLATION`, который в v1.6.8 сворачивался до бесполезного `wsl_healthcheck_failed:4294967295`. Healthcheck теперь читает и stdout, и stderr WSL.
- При подтверждённом sharing violation one-click запускает точечное автоматическое восстановление: завершает только выбранную Ubuntu, запрашивает UAC, останавливает `WslService`, отсоединяет только соответствующий `ext4.vhdx`, снова запускает `WslService` и повторяет healthcheck.
- Recovery не удаляет VHDX, не выполняет `wsl --unregister` и не использует глобальный `wsl --shutdown`; Docker-дистрибутивы не выбираются целью восстановления.
- Обычные WSL-сбои не запускают privileged detach: опасная ветка разрешена только для сигнатуры `ERROR_SHARING_VIOLATION`.
- Завершение Local vLLM теперь подтверждает, что выбранная WSL-дистрибуция действительно перестала быть running, и делает один bounded retry при lifecycle race.
- Точный внешний триггер stale attachment по имеющимся логам не доказан; доказано состояние `ext4.vhdx: Присоединено, но не открыто` и успешное восстановление ручным detach без перезагрузки Windows.
- Текущие логи идут в `logs\v1.6.9`; накопительный ledger — `docs/VERSION_EVOLUTION_v1.6.9.xlsx`.

See `docs/RELEASE_1.6.9.md` and `docs/WSL_DISK_RUNBOOK.md`.

## v1.6.8 — honest modes, capability gates and WSL disk evidence

- UI теперь явно разделяет **Direct AI Chat**, **Grounded Answer**, **AI Agents** и отдельный **Eval C/D**. Сырой чат делает один вызов выбранного API с видимыми system prompt, history, temperature, `top_p` и `max_tokens`; его ответ помечается как непроверенный.
- Direct AI Chat не запускает CRM, RAG или semantic gate и не принимает резервный текст приложения за ответ модели. Grounded Answer показывает клиенту только прошедший контракт результат; invalid raw остаётся в trace/eval.
- A/B остаются архивными. C v4 на 135M и D v4 на Qwen 1.5B получают одинаковые stable shuffled evidence F01–F22, prompt, параметры и JSON Schema с полем `capability`. Готового `answer key`, few-shot, revision, repair, projection и fallback нет.
- Результат C/D проходит четыре независимых gate: **Schema**, **Evidence**, **Grounding**, **Policy**. Гладкая формулировка без доказуемой связи с F-ID или с неподтверждённым эффектом не становится зелёной.
- Страница **01 Platform Maturity** содержит датированную контрольную точку v1.6.8: реализованное, реальные неуспешные C/D baseline и будущие Windows/eval/production шаги не смешиваются.
- Resource snapshot фиксирует полный путь, размер и время изменения каждого стандартного WSL `ext4.vhdx`; lifecycle-операции сохраняют `snapshot_before`/`snapshot_after`. Runbook объясняет, почему удаление Linux-файлов не уменьшает VHDX автоматически.
- Если в one-click явно выбран Ollama, LM Studio или remote endpoint, ветка WSL/Local vLLM помечается `skipped` и не устанавливается. `auto` и `vllm_cpu` по-прежнему могут подготовить Local vLLM.
- Каждый run хранится в `logs\v1.6.8\traces\<run-id>`. Накопительный Excel `docs/VERSION_EVOLUTION_v1.6.8.xlsx` входит в корневой ZIP.
- Реальные результаты v1.6.7 сохранены честно: C повредил JSON/завершился по length; D сформировал JSON и F01–F06, но Policy отклонил неподтверждённые обещания. Победителя пока нет; решение по 135M остаётся provisional до 24×3 прогонов.

See `docs/RELEASE_1.6.8.md`, `docs/PLATFORM_QA_EVAL_V2.md` and `docs/WSL_DISK_RUNBOOK.md`.

## v1.6.4 — Leak-free evaluation and explicit demo scope

- C и D получают один и тот же system/user prompt, одинаковые параметры и ровно один LLM-вызов; в trace сохраняется одинаковый SHA-256 prompt.
- Из benchmark удалены few-shot, повторная ревизия и три почти готовые формулировки ответа.
- Из рабочего platform-QA удалена автоматическая замена текста модели «эталонным» ответом. `raw_model_output` и `final_output` теперь совпадают; невалидный ответ остаётся `invalid_output`.
- Grounding передаётся как нейтральные структурированные поля `SOURCE_DATA`, а не как готовый ответ.
- UI явно отделяет синтетический sales workflow от технического platform-QA и помечает demo-аккаунты.
- Один успешный вопрос больше не объявляется глобальной победой модели: вывод ограничен конкретным endpoint, prompt и запуском.
- Граница публичного demo, будущей настройки и возможного обучения описана в `docs/DEMO_SCOPE_AND_ROADMAP.md`.
- One-click bootstrap создаёт installation receipt и resource samples по этапам; project-managed runtime/state/logs собраны под `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab`, а WSL/Ollama/LM Studio обозначены как внешние компоненты.
- UI и ENGINE логически разделены API-контрактом, хотя локальный demo запускает их одним процессом.
- `docs/VERSION_EVOLUTION_v1.6.4.xlsx` — исторический снимок накопительного реестра до v1.6.4.

See `docs/RELEASE_1.6.4.md`.

## v1.6.3 — One trace, one directory

- Every response is stored under `logs\v1.6.3\traces\<run-id>` with canonical `trace.json` and ordered `events.jsonl`.
- A/B/C/D `experiment.json` is kept inside that same trace directory; launcher sessions live separately under `sessions`.
- Legacy `runs\<run-id>\run.json` files are copied once into `logs\legacy\traces`; prior versioned traces are read in place without duplication.
- The one-click full-log ZIP now contains the complete JSON trace for normal chat and experiments.
- The experiment screen stores historical A/B/C/D evidence. A/B are archived; C v4/D supersede the earlier protocols.
- The benchmark input is explicit about the project and distinguishes model input from raw AI output.
- The quality gate rejects fluent but ungrounded promises such as “24/7 sales”, instant processing, personalization at scale and more deals.
- The distribution ZIP is root-flat: no redundant project folder after extraction.
- `docs/RAW_MODEL_COMPARISON.md` separates a fair direct LM Studio/Ollama model test from the full platform test.
- Older workbooks remain historical snapshots; the current ledger is `docs/VERSION_EVOLUTION_v1.6.10.xlsx`.

See `docs/RELEASE_1.6.3.md`.

## v1.6.2 — Capability-aware routing and local AI lifecycle

- A task router no longer sends a simple product question through the six-agent CRM workflow.
- Four Client Workspace buttons compare A baseline, B direct prompt, C grounded generation on the same AI and D the identical prompt on explicit Qwen 1.5B.
- A semantic contract rejects irrelevant answers such as the metallurgy/pilot brief and stores them as `invalid_output`.
- Raw model output, all attempts, provider/fallback provenance and any semantic section insertion are auditable.
- The A/B/C/D question is immutable on both UI and API boundaries; arbitrary text such as `Привет` cannot be measured by the platform-advantages contract.
- `Привет` in the normal chat is answered by the local intent router with zero LLM calls and zero sales agents.
- The measured 135M capability floor blocks the known-bad grounded chat route before a 154-second retry; A/B/C retain the model for reproducible evidence.
- Low-RAM isolation unloads every non-target local runtime before an experiment. One button releases vLLM/WSL, Ollama and LM Studio memory; launcher shutdown runs the same graceful cleanup.
- A separate confirmed emergency action terminates only a fixed allowlist of LM Studio runtime processes and deliberately preserves the GUI.
- One UI button exports the complete `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\logs` catalog.
- `COLLECT_DIAGNOSTICS.cmd` packages the full catalog plus Windows/WSL/vLLM/Ollama/LM Studio lifecycle diagnostics into `logs\diagnostics\v1.6.2`.

For the control question, v1.6.2 records that prompt work did not make SmolLM2-135M reliable enough, then recommends Qwen 1.5B as an explicit operator choice rather than a hidden replacement. See `docs/RELEASE_1.6.2.md`.

## v1.5.9 — Exact context recovery in strict mode

- The selected strict AI is never substituted.
- Provider-reported context overflow is corrected by one retry to the same endpoint with a smaller output budget.
- Failed strict traces retain the selected provider/model and show a concise blocking reason.


## v1.5.8 — Explicit AI selection without silent substitution

- Direct Local vLLM CPU, Ollama, LM Studio and Remote modes are strict: unavailable AI blocks the request.
- Local Gateway 8080 is a separate explicit choice for routing and failover.
- The client response and Live Trace show the selected mode, actual AI and Gateway switch count.
- Deterministic fallback no longer masks strict-provider failures.
- Includes the safe vLLM restart, RAM recheck and timestamped Background Operations improvements from v1.5.7.

## v1.5.6 — Smart Token Budget and real HTTP failover

- Low RAM vLLM profile now starts SmolLM2 with a 2048-token context while keeping a memory-safe 512-token prefill batch and 1 GiB KV cache.
- Every OpenAI-compatible request reads model context metadata from `/v1/models`, estimates prompt size and reduces `max_tokens` only when needed. The applied budget is written to `generation.token_budget`.
- Local AI Gateway counts only HTTP 2xx as success. HTTP 400/500 responses are recorded as upstream failures and the request continues to the next configured provider.
- Upstream error bodies are preserved in diagnostics instead of the generic `HTTP Error 400: Bad Request`.
- The bundled diagnostics collector now works on Windows PowerShell 5.1 and shows visible substeps and timings.

A token is a small text unit used by the model. The context window contains the system prompt, user prompt, evidence and generated answer together.


## v1.5.3 — Low RAM profile for real vLLM CPU

The original v1.5.3 CPU profile used `HuggingFaceTB/SmolLM2-135M-Instruct`, context 512 and the minimum supported integer KV cache of 1 GiB. v1.5.6 raises the current default to 2048 while keeping prefill batches at 512. Qwen 0.5B remains selectable but is automatically skipped on low-memory machines. A skipped Local vLLM CPU is not treated as a broken installation: the Gateway continues through Ollama, LM Studio or remote vLLM/TGI.

Run `COLLECT_DIAGNOSTICS.cmd` to create a single support ZIP.

Production-style платформа корпоративных AI-агентов для продаж. Проект демонстрирует полный инженерный контур: специализированные агенты, async fan-out/fan-in, LangGraph, безопасные инструменты, RAG, LLM-provider abstraction, Kafka/RabbitMQ/TaskIQ, PostgreSQL, gRPC, observability, evaluation и Kubernetes/OpenShift assets.

> **Честные границы:** используются синтетические CRM-данные и локальная инфраструктура. Репозиторий не заявляет коммерческий production, банковский SLA, Hadoop-кластер или реальную multi-region эксплуатацию.


## Главное в v1.5.3 — клиентский режим «одна кнопка → чат»

Пункт **00 Client Workspace** выполняет resumable bootstrap с нуля: Python dependencies, WSL2/Ubuntu, подготовка Local vLLM CPU, поиск Ollama/LM Studio/remote vLLM/TGI, настройка Gateway, LangGraph E2E и проверки. Рядом с каждым шагом отображается цветной кружок: синий анимированный для текущего шага, зелёный для готового, жёлтый для паузы/optional и красный для конкретной ошибки.

После подготовки клиент выбирает либо конкретный AI в строгом режиме без подмены, либо **Local Gateway 8080** с явно разрешённой маршрутизацией. В строгом режиме недоступность выбранного AI блокирует запрос; другой провайдер не используется.

Запуск для клиента: `INSTALL_AND_START.cmd` → **Установить и запустить всё**. Подробная спецификация: `docs/FULL_ONE_CLICK_BUILD_GUIDE.md`.

## Главное в v1.5.3 — memory-safe Local vLLM CPU

Local vLLM CPU остаётся отдельным OpenAI-compatible backend на `http://127.0.0.1:8000/v1`, но теперь мастер **до warm-up** измеряет доступную физическую память WSL, размер checkpoint, KV cache и резерв runtime. Если памяти недостаточно, vLLM не запускается и не оставляет зависшие процессы: WSL, vLLM environment и модельный cache сохраняются, а полный bootstrap продолжает через готовый Ollama, LM Studio или remote vLLM/TGI.

APIServer, EngineCore и Worker запускаются как единая process group. При падении основного процесса мастер обнаруживает orphaned workers, сохраняет `server.log`, завершает всю группу и показывает конкретную причину вместо бесконечного ожидания.

Ручная кнопка **«Установить, запустить и подключить vLLM CPU одной кнопкой»** выполняет фиксированный сценарий:

- проверяет WSL2, AVX2, C++ toolchain, NUMA и TCMalloc;
- закрепляет `setuptools==77.0.3` и выполняет `pip check`;
- скачивает/проверяет `HuggingFaceTB/SmolLM2-135M-Instruct` в профиле Low RAM; `Qwen/Qwen2.5-0.5B-Instruct` остаётся дополнительным профилем;
- рассчитывает `mem_available_gib` и `estimated_required_gib` до запуска;
- запускает vLLM только при безопасном memory headroom;
- отслеживает всю process group и очищает orphaned процессы;
- после готовности подключает backend к Local Gateway.

CPU-профиль не использует GPU. В клиентском автоматическом режиме он является последним резервным вариантом, а не обязательным условием успеха.

## One-click проверки

После запуска откройте вкладку **`09 One-click Setup`**. Командную строку вводить не требуется.

### Этап 1 — доступно прямо сейчас

Кнопки UI запускают:

- полный unit/integration test suite;
- A/B benchmark `Sequential vs Parallel vs Parallel + Reflection`;
- synthetic concurrent load test;
- retry/circuit-breaker failure drill;
- обновление Integration Readiness и Observability.

### Этап 2 — настоящий LangGraph

- **Установить LangGraph** — установка выполняется в том же Python runtime, которым запущено приложение;
- **Установить все enterprise-пакеты** — ставит зависимости из `requirements-enterprise.txt`;
- **Запустить LangGraph E2E** — создаёт реальный `StateGraph` workflow, ждёт завершения и подтверждает `runtime=langgraph`.

### Этап 3 — полный enterprise-контур

Кнопка **«Запустить весь контур»** управляет Docker Compose и поднимает:

- отдельный enterprise API на `http://127.0.0.1:8244`;
- PostgreSQL Run Store;
- Redis;
- Redpanda/Kafka;
- RabbitMQ и management UI;
- Kafka, RabbitMQ и TaskIQ workers;
- gRPC AgentOrchestrator;
- Jaeger, Prometheus и Grafana.

Кнопка **Enterprise E2E** проверяет HTTP/LangGraph/PostgreSQL/Kafka event bus, gRPC, Kafka command worker, RabbitMQ command worker, состояние TaskIQ worker и доступность инфраструктурных портов.

Локальный control UI остаётся на порту `8144`, поэтому с Docker app на `8244` конфликта нет.

### Этап 4 — настоящий LLM-адаптер

UI умеет:

- находить локальные OpenAI-compatible endpoints: Local vLLM CPU, Ollama, LM Studio и Local Gateway;
- выполнять строгий `/chat/completions` test без скрытого fallback;
- активировать provider без перезапуска приложения;
- вернуть deterministic provider одной кнопкой;
- проверить и активировать удалённый vLLM/TGI endpoint напрямую;
- одной кнопкой установить/запустить Local vLLM CPU через WSL2, дождаться модели, подключить Gateway `:8080` и активировать приложение через единый alias;
- при необходимости раскрыть ручную диагностику и управлять каждым этапом отдельно.

API key хранится только в памяти текущего процесса, не записывается в Git/конфигурацию и не возвращается в status API. Для локального LM Studio ключ можно оставить пустым.

Real-LLM вызовы дополнительно защищены:

- `Proposal Composer` и `Sales Manager` получают компактный фактологический контекст вместо полного workflow JSON;
- установлены отдельные лимиты `max_tokens`, stop-marker и максимальная длина результата;
- низкая temperature и repetition penalty уменьшают циклические повторы малых локальных моделей;
- точные повторяющиеся строки/абзацы удаляются консервативным post-processing без подмены ответа deterministic-шаблоном;
- каждый запуск показывает `llm_calls`, `llm_fallback_count`, `fallback_used`, provider и model;
- локальный timeout по умолчанию — 300 секунд, UI допускает до 900 секунд;
- финальный ответ ограничен 750 токенами и 320 словами, чтобы малые модели успевали завершить все разделы;
- `llm_format_valid=true` возможен только при полном наборе разделов и `finish_reason=stop`;
- Live Trace дополнительно показывает готовый ответ в чат-формате, а сырой JSON оставляет для технического аудита.

## Запуск

Откройте:

```text
47-enterprise-sales-ai-agent-platform-lab.sln
```

и нажмите `F5`.

Также доступен `START_UI.cmd`. Dependency-free core откроется на:

```text
http://127.0.0.1:8144
```

Далее перейдите во вкладку **09 One-click Setup** и запускайте проверки по порядку.

## Agent workflow

Четыре агента выполняются параллельно:

```text
Account Research
Opportunity Scoring
Next Best Action
Risk Guard
        ↓ fan-in
Proposal Composer
        ↓ verification
Sales Manager
        ↓ optional
Reflection
```

Каждый запуск сохраняет correlation ID, ordered events, evidence, tool calls, policy verdict, human-approval decision и latency metrics.

## Архитектурные возможности

- шесть специализированных агентов и safe Tool Registry;
- custom long-lived asyncio runtime;
- настоящий LangGraph `StateGraph` с parallel fan-out, join, verification и conditional Reflection;
- hybrid BM25/vector-like RAG с evidence;
- Prompt Registry, Policy Registry и prompt-injection guard;
- human-in-the-loop при превышении delegated limits;
- retry with backoff, timeout, circuit breaker и bulkhead;
- idempotency, durable run state и disk outbox;
- JSON single-node и PostgreSQL cross-process Run Store;
- REST, SSE, WebSocket, gRPC, Kafka, RabbitMQ и TaskIQ;
- OpenAI-compatible LLM Provider Strategy с deterministic fallback;
- Local AI Gateway `:8080` с Local vLLM CPU/Ollama/LM Studio/remote vLLM-TGI routing, model alias и failover;
- Prometheus, structured JSON logs и OpenTelemetry/Jaeger assets;
- A/B evaluation, load testing и failure drills;
- Docker Compose, Kubernetes, HPA, PDB, NetworkPolicy и OpenShift Route;
- Visual Studio launcher с управлением процессами и портом.

## Подтверждённые build-результаты v1.5.3

- **45 тестов:** 44 passed, 1 optional LangGraph E2E skipped в изолированной build-среде без пакета LangGraph;
- Python compileall — успешно;
- JavaScript syntax check — успешно;
- dependency-free workflow — успешно;
- полный controlled OpenAI-compatible workflow: 2/2 LLM-вызова, `fallback_used=false`;
- Local Gateway E2E: alias rewrite, Bearer authentication, `/v1/models` aggregation и failover — успешно;
- Local vLLM CPU gateway contract E2E: endpoint discovery, model rewrite, CPU-policy marker и activation — успешно;
- regression-тест ограничений генерации и удаления точных повторов — успешно;
- benchmark: 100% task success / approval accuracy / tool accuracy на фиксированных synthetic cases;
- local load test: **60/60 completed**, 0 failed;
- p95/p99 рассчитываются линейной интерполяцией и корректны для малых выборок;
- background Control API защищён случайным process-lifetime token и не допускает arbitrary commands.

Актуальные артефакты находятся в `reports/` и `TEST_RESULTS.txt`. Реальная установка vLLM внутри Windows/WSL2 должна быть выполнена на целевой машине: build-среда Linux проверила код, UI, маршрутизацию и имитированный OpenAI-compatible endpoint, но не могла подтвердить конкретную Windows-конфигурацию пользователя.

## Порты enterprise-контура

| Компонент | Адрес |
|---|---|
| Enterprise UI/API | `http://127.0.0.1:8244` |
| gRPC | `127.0.0.1:50051` |
| PostgreSQL | `127.0.0.1:5444` |
| Redis | `127.0.0.1:6389` |
| Kafka/Redpanda | `127.0.0.1:9094` |
| RabbitMQ | `127.0.0.1:5672` |
| RabbitMQ UI | `http://127.0.0.1:15672` (`guest/guest`) |
| Jaeger | `http://127.0.0.1:16686` |
| Prometheus | `http://127.0.0.1:9090` |
| Grafana | `http://127.0.0.1:3000` |

## Репозиторий

- `src/enterprise_sales_ai_lab` — domain, orchestration, LLM, retrieval, resilience, storage, observability и one-click control plane;
- `web` — Command Center и One-click Setup UI;
- `services` — FastAPI/WebSocket, gRPC, Kafka, RabbitMQ и TaskIQ workers;
- `contracts` — OpenAPI, protobuf и AsyncAPI;
- `deploy` — PostgreSQL, Prometheus, Kubernetes и OpenShift;
- `tests` — core, security, LLM, percentile, control API и enterprise contracts;
- `reports` — воспроизводимые benchmark/load/failure artifacts;
- `docs/INTERVIEW_EVIDENCE.md` — соответствие вопросам технического интервью.
- `docs/ONE_CLICK_SETUP.md` — подробное описание всех UI-кнопок и проверок.
- `docs/VERSION_EVOLUTION_v1.6.10.xlsx` — обновляемая таблица эволюции v1.0.0→v1.6.10, C/D baseline, maturity и карта требований вакансии; рядом лежат CSV и Markdown-представления.
- `docs/DEMO_SCOPE_AND_ROADMAP.md` — честная граница текущего demo, будущей настройки и возможного обучения.
- `docs/PUBLIC_GITHUB_CHECKLIST.md` — проверка перед публикацией репозитория.

## Security notes

One-click API привязан к локальному серверу и использует случайный `X-Control-Token`, который UI получает same-origin запросом. Операции выбираются только из жёсткого allowlist: произвольную команду через API передать нельзя. Перед публикацией не добавляйте `.env`, реальные API keys, пароли или клиентские данные.

## GitHub description

Enterprise AI-agent platform for sales: one-click UI setup, asyncio/LangGraph orchestration, durable runs, RAG, LLM adapter, Kafka/RabbitMQ/TaskIQ, PostgreSQL, REST/WS/gRPC, A/B eval, load tests, OpenTelemetry and Kubernetes/OpenShift.



## ИСТОРИЯ
### 1 ai-operations-ui-demo.zip — простой Blazor UI
### 2 topic-knowledge-base-demo.zip — справочник тем 101–115
### 3 docx-generator-demo.zip — отдельная генерация DOCX
### 4 workflow-pipeline-demo.zip — конвейер в консольном варианте
### 5 generated-files-api-demo.zip — API для выдачи файлов
### 6 ai-document-workflow-demo.zip — главный полный MVP с UI + конвейером
### 7 ai-document-workflow-devops-lab.zip — расширенная версия MVP с DevOps-обвязкой: health-check endpoints, Docker, Jenkinsfile, GitHub Actions CI и примеры AI infrastructure lab
### 8 ai-infra-kafka-s3-vault-dropapp-lab.zip — отдельный инфраструктурный lab: ASP.NET Core API + Redpanda/Kafka-compatible broker + MinIO/S3-compatible storage + HashiCorp Vault + dropapp-style manifest
### 9 ai-document-workflow-kafka-s3-vault-lab.zip — связка логики AI Document Workflow из проекта 6 с инфраструктурой Kafka/S3/Vault
### 10 ai-document-workflow-devops-ops-lab.zip — DevOps/Ops версия под Jenkins, Ansible, Groovy, Kafka, S3, Vault, Istio, dropapp-style, ИФТ/ПСИ и production-сопровождение
### 11 ai-document-workflow-observability-support-lab.zip — observability/support версия под сопровождение ПО: Prometheus, Grafana, Alertmanager, /metrics, healthz/readyz, readiness-проверки Kafka/S3/Vault, dashboard panels, alert rules, incident snapshot и runbook для диагностики инцидентов
### 12 ai-document-workflow-postgresql-support-lab.zip — PostgreSQL/support версия под сопровождение БД: PostgreSQL 16, Adminer, SQL schema/seed scripts, диагностические SQL-запросы, JOIN/GROUP BY/CTE, индексы, VIEW, PL/pgSQL functions, document health, incident diagnostics, release health и API endpoints для проверки состояния данных
### 13 ai-document-workflow-mvp-postgresql-support-lab.zip — гибрид проекта 6 и 12: главный MVP с UI + document workflow pipeline, объединённый с PostgreSQL/support-слоем для сопровождения БД: Docker Compose, PostgreSQL 16, Adminer, SQL schema/seed scripts, индексы, VIEW, PL/pgSQL functions, diagnostic SQL queries, document health, incident diagnostics, release health, /healthz, /readyz, /metrics, Prometheus, Grafana и Alertmanager
### 14 ai-document-workflow-business-data-analytics-lab.zip — Аналитический Blazor UI lab под роль аналитика: Visual Studio solution, запуск сценария анализа городских обращений, KPI по SLA/категориям/районам, BPMN/UML, business requirements, ТЗ, API/OpenAPI, SQL, Python ETL, dashboard spec и ML data preparation.
### 15-mortgage-vba-excel-sql-dashboard-lab.v2-blazor-ui-sln.zip — Excel/VBA/SQL lab под автоматизацию ипотечной отчётности: Visual Studio solution, Blazor UI для запуска сценария, ипотечный калькулятор, импорт CSV/SQL-выгрузок, VBA-модули, расчёт платежей/PTI/LTV, dashboard, data quality checks и регулярные отчёты.
### 16-ai-document-workflow-itil-change-management-lab.v1-html-ui-sln — ITIL/ITSM Change Management lab под инженера внедрения: Visual Studio solution, HTML UI с кнопкой формирования календаря изменений, ЗНИ/RFC, оценка рисков, поиск конфликтов, CAB checklist, планы внедрения и отката, связь с incident/problem management, KPI и SQL-отчётность.
### 17-ai-document-workflow-itsm-incident-analytics-lab.v2-blazor-ui-sln — ITSM Incident Analytics lab под роль аналитика в ITSM-системе: Blazor UI для анализа технологических инцидентов, KPI по SLA/MTTR/impact/root cause, контроль качества данных ITSM, аудит мероприятий, SQL-отчётность, RCA, dashboard spec и management report.
### 18-ml-model-validation-classic-ml-llm-lab.v5-russian-ui-comments.zip — Classic ML / LLM validation DS lab: Python pandas/sklearn, baseline logistic regression, challenger gradient boosting, ROC-AUC/Gini/KS/F1, backtest по историческим периодам, PSI/drift monitoring, LLM evaluation, generated CSV reports и Blazor UI-витрина.
### 19-Inventor-external-tool-MVP — Внешнее WinForms-приложение на .NET Framework для Autodesk Inventor. Поддерживает выбор тел в IPT рамкой, поиск внутренних и скрытых тел через RangeBox, редактируемые списки тел и элементов, копирование списков в буфер обмена, а также группировку компонентов в IAM-сборках.
### 20-Inventor-ipt-organizer — Внешний WinForms-инструмент для Autodesk Inventor: выбор тел IPT рамкой, поиск внутренних/скрытых тел через RangeBox, редактируемые списки объектов и создание папок в дереве Inventor.
### 21-Inventor-ipt-tree-editor — Внешний WinForms-инструмент для Autodesk Inventor. Работает с IPT через COM: выбор тел рамкой, поиск внутренних/скрытых тел через RangeBox, создание папок в дереве Inventor, редактирование имени/XYZ, JSON-экспорт дерева модели и логирование производительности.
### 22-Inventor-ipt-spatial-cube-selector — Внешний WinForms-инструмент для Autodesk Inventor IPT: spatial-cube индекс тел, быстрое выделение рамкой через RealCamera aspect-corrected projection, фильтрация body-box, временная подсветка кубов/следа и hide/show текущего visible-list.
### 23-Inventor-ipt-rangebox-tracebox-selector — Внешний WinForms-инструмент для Autodesk Inventor IPT: быстрый выбор тел через spatial-cube индекс и RealCamera aspect-corrected projection, режимы Cube hit all/filtered, строгая фильтрация SurfaceBody.RangeBox внутри Selection Trace Box, цветная ClientGraphics-подсветка RangeBox и hide/show visible-list.
### 24-Canvas-step-viewer — WinForms-инструмент для локального просмотра STEP в .ipt canvas: StepLite-парсер, software Z-buffer, непрозрачный True Front renderer, POLY_LOOP-сетка, исторические режимы рендера и FPS, backbuffer и интерактивное вращение. В GitHub-режиме показывается только canvas.
### 25-Canvas-step-viewer-PRO-global-automation-api-virtualbox-ndepend — Локальный C#/.NET Framework orchestration API: JSON-профили проектов, VirtualBox Main API, headless Windows VM-agent, atomic JOB/RESULT/heartbeat, NDepend-анализ, checkpoints/resume, ResultVault, точный timeline, dashboard и тренды Debt/Rule ID. StepOrganizer и sample-проект подключаются без переписывания ядра.
### 30-agentic-rag-nlp-evaluation-lab — Agentic RAG/NLP lab без LangChain: обработка русского текста через Pymorphy3, BM25, опциональный dense retrieval на PyTorch/Transformers, hybrid search, reranking, агентные инструменты, grounded-ответы со ссылками, benchmark и метрики Recall@k, MRR, nDCG, FastAPI, pytest и Docker.
### 31-retail-credit-portfolio-risk-modeling-lab — Classic ML lab по портфельному риску розничного кредитования: синтетические данные, SQL-витрина, data quality, temporal holdout, Logistic Regression и Gradient Boosting, ROC-AUC/Gini/KS/F1/Brier, backtesting, PSI, Expected Loss/Profit, сегментация риск–доходность, model card, FastAPI, pytest и Docker.
### 32-evolutionary-pytorch-algorithm-lab — Учебная платформа эволюционного поиска архитектур на PyTorch: мультиагентный цикл генерации, обучения, проверки и отбора, динамические nn.Module, DataLoader и backpropagation, crossover и мутации, ROC-AUC/F1 fitness со штрафом за сложность, Pareto-front, champion checkpoint, Model Card, FastAPI, pytest и Docker.
### 33-UI-evolutionary-pytorch-algorithm-lab — Учебная платформа эволюционного поиска архитектур на PyTorch: генерация, обучение, отбор и мутации; динамические nn.Module и backpropagation; ROC-AUC/F1 fitness, Pareto-front и champion checkpoint; FastAPI и UI для запуска экспериментов, настройки параметров, просмотра логов и результатов; pytest, Docker.
### 33-UI-evolutionary-pytorch-algorithm-lab — Учебная платформа эволюционного поиска архитектур на PyTorch: генерация, обучение, отбор и мутации; динамические nn.Module и backpropagation; ROC-AUC/F1 fitness, Pareto-front и champion checkpoint; FastAPI и UI для запуска экспериментов, настройки параметров, просмотра логов и результатов; pytest, Docker.
### 34-genai-security-red-team-lab
### 35-agentic-ai-research-chat-lab — Локальный исследовательский стенд для разработки и сравнения автономных AI-агентов. Проект объединяет полноценный web-чат, кастомный agent runtime, планирование, инструменты, гибридную память, A/B-бенчмарк, анализ провалов, сбор данных предпочтений и создание локальных моделей маршрутизации.
### 36-agentic-ai-research-chat-lab-v2 — Локальная платформа для исследований Agentic AI: web-чат и runtime ReAct, Tree-of-Thoughts, Reflexion и Self-Discover; Planner/Tools/Memory/Verifier, vector/graph memory, internet retrieval, A/B benchmark и traces; PyTorch-роутеры, Dataset Studio, GPU-only LoRA для SmolLM2 через DirectML, логи, тесты, Docker и CI.
### 37-behavioral-nlp-mlops-lab-sln — Behavioral NLP & MLOps Lab: классификация поведенческих сегментов, sentiment и NER, baseline/challenger-обучение, BM25/vector/hybrid retrieval, knowledge graph, model registry, мониторинг latency/confidence/drift и воспроизводимый запуск через Visual Studio Solution.
### 38-geospatial-hd-map-data-platform-lab-sln — Local-first платформа обработки геоданных и логов автономного транспорта: Raw/Bronze/Silver/Gold pipeline, Data Quality, map matching, spatial grid/H3-ready, SQL с JOIN/CTE/оконными функциями, каталог и lineage, Prometheus-метрики, адаптеры Spark/Ray/Airflow/Dagster/PostGIS и UI.
### 39-mts-pay-distributed-payment-platform-lab — Распределённый fintech-стенд на C#/.NET 8: ASP.NET Core API, DDD-агрегат Payment, PostgreSQL/Npgsql, Redis-idempotency, Kafka Outbox/Inbox, Worker, refunds, OpenTelemetry, Prometheus, Grafana/Jaeger. Visual Studio solution с WinForms Control Center, быстрым F5-запуском, Docker Compose, NUnit, CI/CD, DLQ и сценариями troubleshooting. Метрики и логи.
### 40-credit-decisioning-system-lab-sln — Credit Decisioning System Lab: платформа автоматизации кредитных решений с rule-based и ML-скорингом, расчётом PD и affordability, проверкой лимитов и политик, explainability, audit trail, мониторингом, PostgreSQL, REST API, тестами, Docker и запуском через Visual Studio Solution.
### 41-alfa-money-data-engineering-platform-lab — Fintech Data Engineering Lab: PostgreSQL и ClickHouse → Raw/Staging → Data Vault 2.0 → витрины; ETL/ELT, incremental load, Airflow DAG, dbt, Soda Core и Greenplum-ready SQL. Data Quality, lineage, fault injection, RCA, recovery, Customer 360, Docker, CI и Visual Studio Solution.
### 42-prompt-engineering-agentic-ai-contract-control-lab-sln — AI-стенд для контроля платежей по контрактам: multi-agent workflow, Prompt Registry, Few-shot/ReAct/Self-Reflection, tool calling, RAG и case memory, eval harness, model experiments, prompt injection/jailbreak red team, audit traces и локальный deterministic runtime с Visual Studio Solution.
### 43-fashion-retail-ai-process-automation-lab-sln-v1.0.0 — поиск точек внедрения AI в PLM, закупках, маркетинге и логистике; multi-agent workflow, Prompt Registry, RAG и product similarity, адаптеры Bitrix24/1С, ROI-калькулятор, prompt-injection guardrails, human approval, audit trace и observability.
### 44-macro-distributed-forecasting-platform-lab-sln-v1.0.1 — Распределённая платформа макроэкономического прогнозирования на .NET 8: ASP.NET Core, PostgreSQL, Redis, Kafka/Redpanda, Outbox/Inbox, Worker, REST, gRPC и GraphQL. Включает OpenTelemetry, Prometheus, Grafana, Jaeger, Docker Compose и WinForms Control Center для запуска, контроля сервисов, подбора портов и централизованного сбора логов. DDD, CI/CD.
### 45-sber-lowcode-ai-agent-bpmn-lab-sln — LowCode/BPMN 2.0 lab для AI-поддержки: собственный parser/runtime, AI-agent workflow, Prompt Registry, ReAct/Self-Reflection, REST/JSON Schema, RAG и case memory, prompt-injection guardrails, functional/integration tests, Jenkins, Kafka-ready outbox и release gate.
### 46-sber-b2c-data-mart-quality-agent-lab-sln-v1.0.3 — B2C Data Mart & Data Quality Lab: локальный Raw → Staging → DWH → Mart pipeline, incremental load, SCD Type 2, Customer 360, автоматические DQ-проверки, lineage, Safe SQL, PostgreSQL/Greenplum-ready SQL и AI-агент поддержки пользователей данных. Visual Studio solution, Docker, тесты и воспроизводимый запуск.
### 47-enterprise-sales-ai-agent-platform-lab-sln-v1.0.0 — Production-style платформа корпоративных AI-агентов для продаж: async fan-out/fan-in orchestration, durable runs, idempotency, retries/circuit breaker, Prompt & Policy Registry, hybrid RAG, human-in-the-loop, REST/WS/gRPC, Kafka/RabbitMQ-адаптеры, observability, A/B eval, load tests, Docker, Kubernetes/OpenShift.
### 48-enterprise-system-analysis-integration-lab-sln-v1.0.2 — Enterprise System Analysis Lab на .NET 8: каталог и Quality Check требований, backlog, REST/SOAP/Kafka-интеграции, OpenAPI/WSDL/XSD, BPMN/UML, модели данных и SQL, матрица трассируемости, impact analysis, UAT, API Sandbox и исполняемые specification tests.
### 49-credit-machine-auto-qa-java-lab-sln-v1.0.1 — Java 17 Auto QA lab для кредитной машины: backend- и интеграционные тесты, JUnit 5, Cucumber, Spring Test, RestAssured, Maven, Allure и Jenkins. Проверка бизнес-правил PTI/LTV/BKI, timeout внешних систем, идемпотентности и age-policy; SQL-диагностика, smoke suite 8/8, RCA и AI-assisted failure triage.
### 50-enterprise-sales-ai-agent-platform-lab-sln-v1.7.1 — лабораторная AI-платформа для локального и внешнего inference через vLLM, Ollama и LM Studio. Включает Direct Chat, Grounded Answer, AI Agents, evidence/grounding/policy проверки, трассировку, матрицу 3×3 для сравнения runtime и моделей, WSL self-heal, контроль fallback, подробные логи и Windows-автоматизацию.


## License

Copyright (c) 2026 Андрей / LA00001

All rights reserved.

This repository is provided for portfolio and demonstration purposes only.
Copying, redistribution, modification, sublicensing, commercial use, or publication
of the source code is not permitted without prior written permission from the author.

---

Авторское право (c) 2026 Андрей / LA00001

Все права защищены.

Данный репозиторий предоставлен только для демонстрации в портфолио.
Копирование, распространение, изменение, сублицензирование, коммерческое использование
или публикация исходного кода не допускаются без предварительного письменного разрешения автора.
