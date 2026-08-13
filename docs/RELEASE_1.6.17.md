# Release v1.6.17 — Grounded + Agents + Matrix Hardening

Дата: 13.08.2026

## Зачем этот билд

Реальный Windows-прогон v1.6.16 одной кнопкой 3×3 подтвердил, что matrix-runner работает, но вскрыл три P0-дефекта продукта: Grounded presentation ошибочно зависел от модельного размещения F-ID; AI Agents отправлял platform-QA в hardcoded `full_sales_workflow` с demo CRM; `completed` в Direct выглядел как validated success. v1.6.17 исправляет именно эти границы.

## Grounded Answer v9

1. Structured call возвращает только `{"evidence_ids":[...3...]}` по bounded JSON Schema.
2. Платформа проверяет count/uniqueness/existence F01–F22 и сама восстанавливает атомарные факты.
3. Same-provider/model plain-chat presentation получает только выбранные факты и пишет ровно три русские строки без F-ID.
4. Платформа сама прикрепляет provenance к строке N и проверяет `line N ↔ fact N`.
5. Финальный ответ показывается только после Presentation + Grounding + Policy + Language PASS.

C/D лаборатория не меняет правила: остаётся one-call structured benchmark без presentation/repair/translation/fallback.

## AI Agents task routing

`experience_mode=sales_agents + workflow_mode=auto` теперь сначала классифицирует platform question. Такой запрос идёт через `platform_qa_agents_v1`: evidence selector → deterministic grounding verifier → answer presenter. CRM account_id и synthetic opportunity context не используются. Настоящие account/opportunity/proposal запросы продолжают использовать существующий sales workflow.

## Матрица 3×3

Matrix execution и validation разделены. Итоговые статусы: `raw_completed_unvalidated`, `raw_degraded`, `pass`, `capability_blocked`, `presentation_format_failure`, `schema_failure`, `evidence_failure`, `grounding_failure`, `policy_failure`, `language_failure`, `content_failure`, `semantic_failure`, `transport_failure`.

`REPORT.md` содержит для каждой ячейки provider/model, run status, result/failure, task route/workflow, selected evidence IDs, LLM calls, aggregate prompt/completion/total tokens, context window/source, duration и trace path. Matrix ZIP продолжает включать общие matrix logs и полные traces всех выполненных ячеек.

## LM Studio из одной панели

При OFFLINE LM Studio provider card предлагает `Запустить LM Studio Server здесь`. Control plane использует установленный `lms` CLI, запускает server на 1234, ждёт HTTP readiness и затем обновляет provider inventory. Если `lms` не найден или endpoint не поднялся, операция завершается конкретной ошибкой. Ни Ollama, ни Local vLLM автоматически не подставляются.

## Context/token telemetry

Direct context preflight сохранён. Для Ollama и LM Studio добавлена native metadata discovery как read-only дополнение к OpenAI-compatible `/models`; matrix report пишет источник context window. AI Agents агрегирует token usage всех LLM-вызовов ячейки.

## Проверки сборки

Автоматические Python/UI/release contracts проходят в Linux build environment. Реальный Windows запуск LM Studio CLI, WSL и полный v1.6.17 3×3 в build environment не выполняется и остаётся acceptance-тестом на целевой машине.

## Acceptance для перехода к v1.7.0 GitHub RC

- Local 135M: Direct RAW допустим; Grounded/Agents = CAPABILITY BLOCKED.
- Ollama Qwen 1.5B: Grounded = PASS; platform AI Agents = PASS.
- LM Studio Qwen 1.5B: Grounded = PASS; platform AI Agents = PASS.
- Ни одна ячейка не использует скрытый provider fallback.
- После успешного Windows acceptance функциональность замораживается и готовится v1.7.0 GitHub RC.
