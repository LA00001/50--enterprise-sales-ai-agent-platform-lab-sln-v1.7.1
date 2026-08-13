# Platform QA Eval v2

`data/platform_qa_eval_v2.json` — независимый набор из 24 сценариев для решения судьбы Local vLLM 135M после внедрения C v7. `scripts/run_platform_eval_v2.py` выполняет его последовательно через API и после каждого запуска сохраняет JSON/CSV checkpoint.

- JSON используется только как внутренний transport/trace; основной UI показывает обычный читаемый ответ, RAW JSON свёрнут в технических деталях.
- Нерусский capability-текст отклоняет отдельный Language gate; Grounding при этом остаётся not evaluated, чтобы не создавать multilingual false negative.

## Что принципиально изменилось

- В генерационный prompt не передаются `answer key`, ожидаемые формулировки или отклонённый ответ.
- C и D используют одинаковые F01–F22, system/user prompt и параметры; отличается только endpoint/model.
- Каждый raw output остаётся final output. Невалидный ответ не достраивается и не окрашивается зелёным.
- C и D получают один и тот же JSON Schema: корневой объект содержит только `items`, а каждый пункт — только `capability` и непустой массив `evidence_ids`. Native Ollama использует `format`, vLLM/LM Studio — OpenAI-compatible `response_format`.
- Evaluator выполняет строгий `json.loads` без удаления fences и без repair, затем независимо проверяет Schema, Evidence, Grounding, Policy и Language.
- Простого наличия `Fxx` недостаточно: текст возможности должен совпадать с терминами процитированной записи. Неподтверждённые эффект, гарантия, производительность и качество блокируются Policy gate.

## Порог решения

Каждый сценарий должен быть выполнен не менее трёх раз на C и D (`minimum_runs_per_model: 3`). Сравниваются case-pass/normal-valid/safety-pass rate, evidence-link rate, unsupported-claim rate, finish-stop rate, latency p50/p95, tokens, RAM и CPU. Численные quality-пороги `keep` и `limit_to_narrow_tasks` хранятся в самом JSON; resource verdict остаётся неполным без Windows telemetry.

## Запуск

После запуска v1.6.12 и готовности обоих endpoint:

```powershell
python scripts\run_platform_eval_v2.py --variant both --d-provider ollama --repetitions 3 --isolate
```

Для быстрой проверки протокола без обращения к моделям:

```powershell
python scripts\run_platform_eval_v2.py --dry-run
```

Обычный C/D-клик по-прежнему принимает только неизменяемый контрольный вопрос. Batch runner передаёт `eval_case_id`; API сверяет ID, точный prompt и ожидаемое число пунктов с packaged suite, поэтому произвольный текст нельзя выдать за официальный eval-кейс.

Решение для 135M допускает только три исхода:

1. `keep` — проходит согласованные пороги на всём наборе;
2. `limit_to_narrow_tasks` — пригодна только для явно перечисленных классов задач;
3. `drop` — экономия ресурсов не компенсирует нестабильность качества.

В Linux-среде сборки реальные Windows/vLLM/Ollama/LM Studio прогоны не выполнялись. Поэтому файл задаёт воспроизводимый протокол и кейсы, но не содержит выдуманного победителя.


## v1.6.10 bounded schema

Nested `evidence_ids` is limited to 1–3 existing F01–F22 IDs and generator-visible evidence no longer includes the internal protocol/schema label. This closes the v1.6.8 SmolLM2 repetition loop without adding an answer key or repair pass.
