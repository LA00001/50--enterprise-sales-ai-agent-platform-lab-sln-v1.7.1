# GitHub RC acceptance — v1.7.1

v1.7.1 — RC-fix после реального Windows v1.7.0 matrix. Новые функции до acceptance не добавлять; исправлять только дефекты, мешающие целевому 4/4.

## Один обязательный прогон

Контрольный вопрос:

> Перечисли три подтверждённые технические возможности платформы Enterprise Sales AI Agent Platform, реализованной в этом проекте.

Запустить одну кнопку matrix 3×3.

| AI | Direct | Grounded | AI Agents |
|---|---|---|---|
| Local vLLM CPU · 135M | RAW DEGRADED допустимо | CAPABILITY BLOCKED | CAPABILITY BLOCKED |
| Ollama · Qwen 1.5B | RAW / UNVALIDATED | **PASS** | **PASS** |
| LM Studio · Qwen 1.5B | RAW / UNVALIDATED | **PASS** | **PASS** |

## Для каждой из четырёх PASS-ячеек

- `llm_calls = 1`;
- provider/model совпадает с выбранным, fallback=false;
- structured call возвращает 3 разных известных F-ID;
- `presentation_model_call_used=false`;
- `presentation_platform_render_used=true`;
- renderer=`platform_trusted_claim_ru_v1`;
- Schema/Evidence/Presentation/Grounding/Policy/Language = PASS;
- клиент видит 3 русских пункта с platform-owned подтверждениями F-ID;
- AI Agents platform question route=`platform_qa_agents_v1`, account context=false.

## Готовность

Только при `Execution 9/9`, `Validated PASS 4/4`, `RAW 3`, `Expected blocked 2`, `Validation failures 0` можно показать `GITHUB RC READY`, заморозить функциональность и готовить публичный release.
