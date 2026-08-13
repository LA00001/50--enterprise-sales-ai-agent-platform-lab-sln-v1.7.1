# Real Windows matrix baseline — v1.7.0

Источник: пользовательский matrix ZIP, `matrix_run_id=matrix-1ad6eb060732`, 13.08.2026. Документ санитизирован: локальные абсолютные пути и machine-specific session details не публикуются.

## Итог

- Execution: 9 / 9 processed.
- Validated PASS: 0 / 4 RC target.
- RAW: 3.
- Expected capability blocked: 2.
- Validation failures: 4.

| AI | Direct AI Chat | Grounded Answer | AI Agents |
|---|---|---|---|
| Local vLLM CPU · SmolLM2-135M | RAW DEGRADED | CAPABILITY BLOCKED | CAPABILITY BLOCKED |
| Ollama · Qwen 1.5B | RAW COMPLETED · UNVALIDATED | GROUNDING FAILURE | GROUNDING FAILURE |
| LM Studio · Qwen 1.5B | RAW COMPLETED · UNVALIDATED | GROUNDING FAILURE | GROUNDING FAILURE |

## Что уже было исправно

В четырёх RC-target ячейках v1.7.0 initial structured stage прошёл Schema/Evidence; presentation parser прошёл; Language прошёл; provider selection остался strict. Ollama context был 32768 (`ollama_show`), LM Studio context 32768 (`lmstudio_native_models_v1`). Platform AI Agents route оставался `platform_qa_agents_v1` без CRM/account context.

## Остаточный общий failure

Ollama выбрала F10/F16/F21, LM Studio — F10/F16/F20. Второй plain-chat presentation call перефразировал canonical meaning: например F10 `trace.field=model` превращался в общее «модель используется для задач», а interface facts получали добавленный business-effect смысл. Path-aware validator правильно отклонил эти paraphrases как `GROUNDING FAILURE`.

## Вывод для v1.7.1

Не расширять бесконечно synonym-словарь и не дрессировать 1.5B на точный paraphrase. Product path оставляет model reasoning на этапе evidence selection, а клиентский текст детерминированно строит из trusted Russian claim выбранного atom. C/D benchmark не получает эти trusted claims.
