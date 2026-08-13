# Real Windows matrix baseline — v1.6.17

Дата прогона: 13.08.2026  
Источник: пользовательский diagnostics ZIP `v1.6.17.zip`  
Matrix run: `matrix-135b671cfc3e`  
Question SHA-256: `ad4a05f469fd71c94d7375aedb649b54e6091781d70f9a90c2b2c9adf7a9eb89`

Контрольный вопрос:

> Перечисли три подтверждённые технические возможности платформы Enterprise Sales AI Agent Platform, реализованной в этом проекте.

## Результат 3×3

| AI | Direct AI Chat | Grounded Answer | AI Agents |
|---|---|---|---|
| Local vLLM CPU · SmolLM2-135M | RAW DEGRADED · 78.2 s | CAPABILITY BLOCKED | CAPABILITY BLOCKED |
| Ollama · Qwen 1.5B | RAW COMPLETED · UNVALIDATED · 24.8 s | PRESENTATION FORMAT FAILURE · 29.5 s | PRESENTATION FORMAT FAILURE · 8.4 s |
| LM Studio · Qwen 1.5B | RAW COMPLETED · UNVALIDATED · 15.1 s | PRESENTATION FORMAT FAILURE · 15.2 s | PRESENTATION FORMAT FAILURE · 5.0 s |

Итого: execution `9/9`, validated PASS `0`, RAW `3`, expected blocked `2`, validation failures `4`.

## Что baseline подтвердил

- Sequential matrix runner, общий `matrix_run_id`, per-cell run/trace и export отработали полностью.
- Local 135M корректно остаётся capability-blocked для Grounded/Agents и не вызывает скрытый fallback.
- Ollama context metadata: `32768`, source `ollama_show`.
- LM Studio context metadata: `32768`, source `lmstudio_native_models_v1`.
- Platform question в AI Agents уже маршрутизируется через `platform_qa_agents_v1`, а не в synthetic account/opportunity workflow.
- Structured product reasoning у обеих Qwen прошёл Schema/Evidence и выбрал существующие F-ID:
  - Ollama: `F10`, `F16`, `F21`;
  - LM Studio: `F10`, `F16`, `F20`.

## Реальный P0, обнаруженный trace

v1.6.17 presentation prompt требовал формат `N. короткое предложение`, а parser принимал только numeric `1./2./3.`. Обе Qwen следовали prompt, поэтому корректно завершённый plain-chat transport был ошибочно классифицирован как `PRESENTATION FORMAT FAILURE`.

Дополнительно trace показал две независимые проблемы, которые нельзя скрывать исправлением parser:

1. Ollama Grounded написал `Язык моделирования: gRPC` для `F10 = trace.field:model`. Старый grounding принимал это по слабому substring `модел`, что давало ложный PASS.
2. LM Studio свернул три предложения в один paragraph. Format gate падал, но Grounding/Language в v1.6.17 всё равно отображались PASS, хотя после format failure они не должны были вычисляться.

## Как v1.7.0 адресует baseline

- model output больше не владеет numbering/provenance;
- parser принимает harmless list markers и conservative three-sentence split без semantic repair;
- F10 и другие product facts используют path-aware AND-anchor grounding;
- при Presentation FAIL downstream Grounding/Language/Policy = NOT EVALUATED;
- product presentation получает trusted Russian meaning только после provider-selected evidence IDs; C/D benchmark его не получает;
- Local 135M Direct matrix smoke ограничен 160 output tokens, чтобы repetition-loop не тратил ~78 s при той же диагностической роли;
- `d_provider` очищается из product/matrix request telemetry и остаётся benchmark-D полем.

## Acceptance v1.7.0

Целевой реальный Windows результат перед подтверждённым GitHub RC:

| AI | Direct | Grounded | AI Agents |
|---|---|---|---|
| Local 135M | RAW/DEGRADED допустимо | CAPABILITY BLOCKED | CAPABILITY BLOCKED |
| Ollama Qwen 1.5B | RAW/UNVALIDATED | **PASS** | **PASS** |
| LM Studio Qwen 1.5B | RAW/UNVALIDATED | **PASS** | **PASS** |

То есть `Validated PASS = 4`, `Expected blocked = 2`, без скрытого provider fallback. До реального повторного Windows-прогона это остаётся acceptance target, а не заявленным результатом.
