# Эволюция Enterprise Sales AI Agent Platform: v1.0.0 → v1.7.1

Живой реестр улучшений. Полная версия с фильтрами, датированной картой зрелости, C/D baseline, отдельной картой вакансии и источниками находится в `VERSION_EVOLUTION_v1.7.1.xlsx`.

| Версия | Дата | Стадия | Главное улучшение | Evidence |
|---|---|---|---|---|
| 1.0.0 | 2026-08-05 | Прототип платформы | Первый production-style multi-agent lab для корпоративных продаж. | Release note + лог |
| 1.1.0 | 2026-08-05 | Enterprise runtime | LLM Provider Strategy, parallel LangGraph StateGraph, reflection, outbox, Kafka/RabbitMQ/TaskIQ и async gRPC. | Release note + лог |
| 1.2.0 | 2026-08-06 | Управляемый стенд | Защищённый Control API, background jobs, one-click LangGraph/Docker/E2E, benchmark/load/resilience и LLM discovery. | Release note + лог |
| 1.3.0 | 2026-08-07 | Реальный local LLM | Компактные agent prompts, лимиты генерации, normalization, LLM-аудит и реальный OpenAI-compatible E2E. | Release note + лог |
| 1.3.1 | 2026-08-07 | Контракт результата | Читаемый trace, строгие ordered headings, finish_reason=stop и видимые chips provider/model/fallback/contract. | Release note + лог |
| 1.3.2 | 2026-08-07 | Нормализация с аудитом | Canonical section normalization и заполнение только из trusted workflow context с полным audit trail. | Release note + лог |
| 1.4.0 | 2026-08-07 | AI Gateway | Loopback OpenAI-compatible Gateway :8080, alias, auth, routing, failover, model aggregation и counters. | Release note + лог |
| 1.4.1 | 2026-08-07 | Gateway E2E | Реальный six-agent запуск через sales-local/:8080 завершён без fallback и с валидным контрактом. | Лог прогона |
| 1.4.2 | 2026-08-07 | Local vLLM CPU | WSL2 CPU profile, AVX2, TCMalloc, bounded KV/context, CPU-only policy и one-click probe/Gateway activation. | Release note + лог |
| 1.4.3 | 2026-08-08 | WSL доставка | Trusted vllm_cpu.sh передаётся в выбранную Ubuntu через stdin; Windows path не попадает в Linux shell. | Release note + лог |
| 1.4.4 | 2026-08-08 | WSL hardening | Убраны bash -lc, HOME и сложное quoting; отдельные tee/chmod операции. | Release note + лог |
| 1.4.5 | 2026-08-08 | vLLM dependencies | libnuma1/numactl verification, постоянный /usr/local/lib script и раннее обнаружение выхода server. | Release note + лог |
| 1.4.6 | 2026-08-08 | Диагностическая итерация | Продолжена реальная инициализация vLLM CPU; background job и длительный startup зафиксированы в каталоге логов. | Лог; delta ограничено |
| 1.4.7 | 2026-08-08 | Предрелизный hardening | Финальная диагностическая итерация vLLM перед объединением накопленных исправлений в full bootstrap v1.5.0. | Лог + история; delta ограничено |
| 1.5.0 | 2026-08-08 | Client Workspace | Одна кнопка zero-to-chat, resumable full_bootstrap, цветные статусы шагов, client chat и cache reuse. | Release note + лог |
| 1.5.1 | 2026-08-09 | Bootstrap stabilization | Промежуточные реальные WSL/background-job прогоны после v1.5.0; собраны таймауты и ограничения памяти. | Лог; delta ограничено |
| 1.5.3 | 2026-08-09 | Low-RAM lifecycle | Memory preflight, process-group cleanup, cold-start retries, optional vLLM backend и восстановленный client-first sidebar. | Release note + лог |
| 1.5.4 | 2026-08-09 | Trace history | Хронология, фильтры, stars, chat-to-trace и точный Gateway upstream. | Release note + лог |
| 1.5.5 | 2026-08-09 | Version integrity | Единый root VERSION и немедленная диагностика mismatch Launcher/Server/UI/Python. | Release note + лог |
| 1.5.6 | 2026-08-09 | Smart token budget | Контекст 2048, dynamic max_tokens, точные Gateway ошибки/счётчики и расширенный diagnostics collector. | Release note + лог |
| 1.5.7 | 2026-08-09 | Безопасный restart | Работающий vLLM повторно не стартует; старый процесс останавливается до RAM preflight; история jobs получила время/длительность. | История чата; лог папки отсутствует |
| 1.5.8 | 2026-08-09 | Strict AI selection | Strict direct modes блокируют запрос при ошибке; Gateway отделён как router; выбранный и фактический AI видны. | Release note + лог |
| 1.5.9 | 2026-08-10 | Context recovery | Same-provider retry после authoritative HTTP 400, запас 128 и сохранение token metadata. | Release note + лог |
| 1.6.0 | 2026-08-10 | Semantic experiments | A/B/C/D, task-aware routing, grounded direct path, semantic gate, invalid_output, raw attempts и полный export логов. | Release note + лог |
| 1.6.1 | 2026-08-11 | Low-RAM control | Immutable benchmark question, 135M capability gate, one-target isolation, graceful release, LM Studio emergency stop и lifecycle diagnostics. | Release note + diagnostics |
| 1.6.2 | 2026-08-11 | Grounded production answer | Evidence projection для unsupported claims, clean retry, reset stale 135M mode, safe socket write и UTF-8 diagnostics. | Release note + tests; Windows прогон |
| 1.6.3 | 2026-08-11 | Trace evidence packages | Один каталог на каждый trace, canonical trace.json + events.jsonl, legacy import, автоматический вывод A/B/C/D и однозначный benchmark-вопрос. | Release note + tests + Windows trace |
| 1.6.4 | 2026-08-11 | Leak-free evaluation + install receipt | C/D: одинаковые structured SOURCE_DATA и SHA-256 prompt, один вызов, без few-shot/revision/готового ответа/projection; UI/API/Engine boundary; central runtime; installation receipt и stage resource samples. | Release note + unit/release tests + direct raw screenshots |
| 1.6.5 | 2026-08-11 | Platform Maturity + C v2 | Добавлена девятислойная recruiter/demo-карта; A/B архивированы; C v2/D используют F01–F22, одинаковый prompt и один call без answer key/few-shot/revision/projection/fallback; создан 24-кейсный eval и multi-retry для lower-bound token overflow. | Release note + 106 tests + canonical 8 369-char SHA; Windows eval pending |
| 1.6.6 | 2026-08-11 | Structured Output + offline vLLM | C v3/D v3 получают один и тот же строгий JSON Schema; Ollama использует native format, vLLM/LM Studio — OpenAI response_format. Raw output не нормализуется. vLLM стартует из проверенного локального snapshot с offline env. | Release note + automated tests + schema/offline validators |
| 1.6.7 | 2026-08-11 | xgrammar compatibility hotfix | Provider-facing schema приведена к общему xgrammar-подмножеству: uniqueItems удалён из транспорта, но duplicate evidence IDs по-прежнему отклоняет post-validator. Добавлены preflight и schema_unsupported metadata/UI. | Trace run-3b9e24eeda36 + release tests |
| 1.6.8 | 2026-08-11 | Honest modes + C/D v4 + WSL evidence | Direct raw, Grounded, Agents и Eval разделены; C/D используют stable-shuffled F01–F22 и независимые Schema/Evidence/Grounding/Policy gates; invalid raw не становится client answer; WSL VHDX и lifecycle before/after фиксируются. | 11.08.2026 22:00 CEST checkpoint + automated tests; Windows 24×3 pending |
| 1.6.9 | 2026-08-12 | WSL VHDX self-heal | Healthcheck сохраняет stdout/stderr; ERROR_SHARING_VIOLATION запускает targeted elevated detach выбранного Ubuntu VHDX с перезапуском WslService и повторным healthcheck. | Diagnostic archive + manual recovery + automated tests; Windows auto-repair pending |
| 1.6.10 | 2026-08-12 | C/D grammar hardening | Убран generator-visible protocol label; evidence_ids ограничены 1–3 известными F01–F22; C/D используют bounded protocol v5. | Реальные v1.6.8 C/D traces + automated regression tests |
| 1.6.11 | 2026-08-13 | Persistent vLLM lifecycle | Работающий Local vLLM сохраняется между UI/release restart; готовые runtime/model этапы не устанавливаются повторно. | Реальный v1.6.10 cold warm-up log + automated lifecycle tests |
| 1.6.12 | 2026-08-13 | Human-readable grounded answers | JSON остаётся внутренним transport; UI показывает читаемый ответ; добавлен независимый Language gate. | Реальный multilingual D incident + automated tests |
| 1.6.13 | 2026-08-13 | Zero-thought startup auto-attach | При старте живые endpoint автоматически проверяются/подключаются; provider cards показывают timestamp и maintenance state. | v1.6.12 runtime evidence + startup/UI contracts |
| 1.6.14 | 2026-08-13 | Clean C/D sessions + Russian Grounded Answer | Чистые session-scoped C/D cards, Unicode-safe duplicate detection, failure classes, human F-ID confirmations и прозрачный product language retry. | Реальные v1.6.10/v1.6.12 traces + regression tests |
| 1.6.15 | 2026-08-13 | Inline Local vLLM start | OFFLINE Local vLLM можно запустить прямо из provider card с live percentage/stage/elapsed time. | Automated UI/release contracts; Windows inline-start smoke pending |
| 1.6.16 | 2026-08-13 | Product Modes + 3×3 Validation | Per-AI Direct history + context preflight; Grounded structured reasoning → plain-Russian presentation → revalidation; C/D moved to Model Evaluation Lab; one sequential 3×3 matrix button with shared matrix_run_id and detailed logs/export. | Real Windows v1.6.14 traces + automated matrix/product contracts; full Windows 3×3 pending |
| 1.6.17 | 2026-08-13 | Grounded + Agents + Matrix Hardening | Evidence-only structured selection, platform-owned provenance, platform-QA Agents router, truthful matrix telemetry and inline LM Studio Server start. | Real Windows v1.6.16 matrix + automated contracts |
| 1.7.0 | 2026-08-13 | GitHub-RC Grounded Validation Hardening | Platform-owned numbering/F-ID, deterministic presentation extraction, downstream NOT EVALUATED dependency, path-aware claim↔fact grounding and 4/4 Windows RC gate. | Real Windows v1.6.17 matrix + 140 tests; Windows v1.7.0 acceptance pending |
| 1.7.1 | 2026-08-13 | GitHub-RC one-call Grounded fix | Один LLM-вызов выбирает evidence IDs; trusted Russian claims, numbering и provenance рендерит платформа; второй generative paraphrase удалён. | Real Windows v1.7.0 matrix + 143 tests; Windows v1.7.1 4/4 acceptance pending |

## Как обновлять

При каждом новом релизе добавлять одну строку с фактическим delta, закрытой проблемой, Senior-сигналом, источником evidence и оставшимся риском. Неописанный промежуточный билд помечать как ограниченный, а не восстанавливать изменения по догадке.


---

## v1.6.17 — Grounded + Agents + Matrix Hardening (13.08.2026)

Основание изменений — реальный Windows matrix 3×3 из v1.6.16. Сам one-button runner завершил 9/9, но показал: Local 135M ожидаемо blocked в Grounded/Agents; обе Qwen давали presentation-format failures в Grounded из-за grouped F-ID; AI Agents обеих Qwen уходил в synthetic full-sales workflow и получал semantic failure; Direct `completed` был только RAW execution status.

Исправления:

- Product structured generation сведён к выбору трёх F-ID; capability prose под schema больше не генерируется.
- Presentation вызывается plain-chat тем же provider/model, без F-ID; provenance прикрепляет платформа.
- Введён строгий `line N ↔ selected fact N` grounding и отдельный `PRESENTATION FORMAT FAILURE`.
- AI Agents получил platform-QA task router без CRM/account injection; sales workflow сохранён для sales intent.
- Matrix statuses отделяют execution от validation; отчёт агрегирует calls/tokens/context/route/evidence.
- LM Studio Local Server запускается прямо из provider card через background control job; другой AI не подставляется.
- Context-window metadata для Ollama/LM Studio добывается из native provider metadata, если совместимый `/models` не даёт размер.

Честная граница: v1.6.17 ещё не объявляет уровни Grounded/Eval validated до нового реального Windows 3×3 acceptance. Успешный acceptance — финишная точка перед feature freeze и v1.7.0 GitHub RC.

---

## v1.7.0 — GitHub-RC Grounded Validation Hardening (13.08.2026)

Основание изменений — реальный Windows matrix 3×3 из v1.6.17 (`matrix-135b671cfc3e`). Matrix runner корректно обработал 9/9 ячеек, но получил 0 validated PASS: 3 RAW, 2 expected capability-blocked и 4 одинаковых `PRESENTATION FORMAT FAILURE` на Ollama/LM Studio в Grounded/AI Agents. Анализ trace показал, что четыре красные ячейки сходятся в одном product presentation-contract слое.

Исправления v1.7.0:

- Устранён прямой prompt/parser contradiction: модель больше не должна писать `N.` или вообще владеть нумерацией; три пользовательских пункта нумерует сама платформа.
- Presentation parser принимает harmless numeric/N/bullet markers и наблюдавшийся LM Studio one-paragraph/three-sentence формат, но не выполняет смысловой repair или переписывание ответа.
- Если presentation нельзя детерминированно выделить в ровно три claims, downstream `Grounding`, `Language` и `Policy` получают `NOT EVALUATED`, а не ложный PASS.
- Product grounding стал path-aware и проверяет каждый `claim N ↔ selected fact N` по AND-группам якорей; F10 больше нельзя подтвердить случайным словом `моделирование`.
- После evidence selection product presentation получает доверенное русское описание выбранных атомарных фактов; эти тексты не попадают в C/D benchmark, чтобы не превращаться в answer key.
- Platform provenance остаётся собственностью платформы: модель не пишет F-ID, UI прикрепляет подтверждение после успешного grounding.
- Legacy `d_provider` очищен из обычных product/matrix traces и остаётся только явным selector benchmark D.
- Matrix smoke для Local vLLM 135M Direct ограничен 160 output tokens: это ускоряет диагностику RAW DEGRADED без изменения обычного Direct Chat.
- Сохранены v1.6.17 task router `platform_qa_agents`, truthful matrix telemetry, provider isolation, native context metadata и inline LM Studio Server start.

### GitHub-RC acceptance

Релиз-кандидат **не объявляет** уровни Grounded/Eval validated до нового реального Windows-прогона. Целевой результат одной кнопки 3×3:

- Local 135M: `RAW DEGRADED`, `CAPABILITY BLOCKED`, `CAPABILITY BLOCKED`;
- Ollama Qwen 1.5B: Direct `RAW …`, Grounded **PASS**, AI Agents **PASS**;
- LM Studio Qwen 1.5B: Direct `RAW …`, Grounded **PASS**, AI Agents **PASS**.

Итоговый acceptance target: `Execution 9/9`, `Validated PASS 4/4 target`, `RAW 3`, `Expected blocked 2`, `Validation failures 0`. Только после реального Windows 4/4 — feature freeze и публичная публикация того же v1.7.0 GitHub RC без новой функциональности.


---

## v1.7.1 — GitHub-RC one-call Grounded renderer fix (13.08.2026)

Основание — реальный Windows v1.7.0 matrix `matrix-1ad6eb060732`: 9/9 processed, 3 RAW, 2 expected capability-blocked, 0/4 validated PASS и четыре одинаковых Grounding Failure в Ollama/LM Studio × Grounded/AI Agents. Upstream Schema/Evidence/Presentation/Language уже проходили; остаточный failure создавал второй generative presentation call, который искажал смысл выбранных атомарных фактов.

Изменения:

- Product Grounded и platform-QA Agents делают ровно один LLM-вызов: provider выбирает 3 evidence ID.
- После evidence selection платформа детерминированно рендерит `PRODUCT_EVIDENCE_CLAIMS_RU`, сама нумерует пункты и прикрепляет F-ID.
- Canonical claims проходят path-aware Grounding, Language и Policy против тех же selected atoms.
- Trace явно пишет `presentation_model_call_used=false`, `presentation_platform_render_used=true`, renderer `platform_trusted_claim_ru_v1`, call budget 1 и событие `presentation.rendered`.
- C/D v7 не получает trusted product claims и остаётся one-call evaluation без answer key/repair/translation/projection/fallback.
- RC acceptance: 4/4 PASS для Ollama/LM Studio × Grounded/AI Agents; после успеха — feature freeze и GitHub RC.
