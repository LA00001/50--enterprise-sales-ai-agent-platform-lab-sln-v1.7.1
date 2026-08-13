# Release v1.7.1 — GitHub-RC one-call Grounded renderer fix

Дата: 13.08.2026

## Основание

Реальный Windows matrix v1.7.0 `matrix-1ad6eb060732` корректно обработал 9/9 ячеек, но RC-target остался 0/4: Ollama/LM Studio × Grounded/AI Agents завершились `GROUNDING FAILURE`. При этом во всех четырёх ячейках уже проходили Schema, Evidence, Presentation и Language. Trace показал общий остаточный дефект: второй generative presentation call перефразировал уже выбранные атомарные факты и менял их смысл.

## Grounded Answer v11

1. Выбранный provider/model делает **ровно один** generative вызов и возвращает только `{"evidence_ids":[...]}`.
2. Schema и Evidence gates проверяют структуру, число, уникальность и существование F-ID.
3. После успешного evidence selection платформа берёт доверенное русское описание каждого выбранного atom из `PRODUCT_EVIDENCE_CLAIMS_RU`.
4. Клиентский текст рендерится детерминированно приложением. Модель больше не получает второй запрос «перефразировать/перевести» факт.
5. Нумерация и provenance полностью принадлежат платформе; F-ID не генерируются моделью.
6. Canonical claims всё равно проходят Presentation, path-aware Grounding, Language и Policy gates против тех же selected evidence atoms.
7. Trace пишет `presentation_model_call_used=false`, `presentation_platform_render_used=true`, `presentation_renderer=platform_trusted_claim_ru_v1`, `call_budget=1`.
8. Событие `presentation.rendered` явно отмечает application renderer; `llm.presentation.completed` в product path больше не создаётся.

Это не hidden fallback и не answer substitution: provider/model по-прежнему принимает содержательное решение, **какие три атомарных факта отвечают на вопрос**. Платформа только отображает уже выбранные и проверенные факты без дополнительного генеративного искажения.

## AI Agents

`platform_qa_agents_v1` использует тот же one-call evidence-selection core. Для platform question сохраняются три роли orchestration trace, но генеративный answer presenter больше не вызывает LLM повторно. CRM/account context не участвует. Sales workflow для account/opportunity задач не меняется.

## C/D evaluation boundary

C/D v7 не получает `PRODUCT_EVIDENCE_CLAIMS_RU` и остаётся отдельным one-call benchmark без product renderer, translation, revision, repair, projection или скрытого fallback.

## Matrix 3×3

Сохранены truthful execution/validation statuses, aggregate calls/tokens/context metadata, 160-token Local 135M Direct smoke и `Validated PASS x/4 RC target`. Для Grounded/Platform Agents ожидаемое число LLM calls в успешной ячейке теперь **1**, а не 2.

## Реальный baseline v1.7.0

Санитизированный отчёт `docs/REAL_WINDOWS_MATRIX_v1.7.0_BASELINE.md` фиксирует:

- execution 9/9;
- RAW = 3;
- expected capability-blocked = 2;
- validated PASS = 0/4;
- validation failures = 4;
- все четыре RC failure = Grounding Failure после успешных Schema/Evidence/Presentation/Language;
- Ollama selected F10/F16/F21; LM Studio selected F10/F16/F20;
- provider fallback не использовался.

## GitHub-RC acceptance

v1.7.1 остаётся RC-fix candidate до реального Windows 3×3. Цель:

- Local 135M: RAW DEGRADED / CAPABILITY BLOCKED / CAPABILITY BLOCKED;
- Ollama Qwen 1.5B: Direct RAW / Grounded PASS / AI Agents PASS;
- LM Studio Qwen 1.5B: Direct RAW / Grounded PASS / AI Agents PASS;
- итог `Validated PASS 4/4`, `validation failures 0`;
- strict provider fallback = false.

После этого — feature freeze, обновление screenshot/README реальным v1.7.1 matrix evidence и публикация GitHub RC без новых product-функций.
