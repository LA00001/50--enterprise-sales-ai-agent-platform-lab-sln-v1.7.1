# Release v1.7.0 — GitHub-RC Grounded Validation Hardening

Дата: 13.08.2026

## Цель релиза

v1.7.0 закрывает конкретные P0, обнаруженные реальной Windows matrix v1.6.17, и превращает текущую ветку в GitHub-RC candidate. Новые большие product-функции не добавляются: приоритет — доказуемый Grounded/Agents path, честные gates, воспроизводимый 3×3 smoke и публичная упаковка.

## Grounded Answer v10

1. Structured call по-прежнему возвращает только `{"evidence_ids":[...]}` и не генерирует natural-language capability под JSON Schema.
2. Provider-selected F-ID маппятся на атомарные project facts только после Schema/Evidence PASS.
3. Product-only presentation получает raw path/value и trusted Russian meaning соответствующих выбранных фактов. Это presentation aid после reasoning, не selector answer key.
4. Presentation provider/model возвращает ровно три русских предложения **без numbering, bullets и F-ID**. Нумерация и provenance принадлежат платформе.
5. Parser допускает безвредные `N.`, numeric/bullet markers и наблюдавшийся LM Studio one-paragraph/three-sentence формат. Parser только извлекает границы предложений и не переписывает смысл.
6. Каждый claim проверяется path-aware grounding правилами. Для F10 требуется одновременно trace/log context и model; случайное `моделирование` больше не достаточно.
7. Если Presentation FAIL, Grounding/Language/Policy = `NOT EVALUATED`. Policy выполняется только после Presentation + Grounding + Language PASS.
8. Client answer строится платформой из parsed claims и platform-owned F-ID; raw provider presentation остаётся в trace.

C/D benchmark v7 не получает trusted Russian product wording и остаётся one-call без presentation/repair/translation/revision/projection/fallback.

## AI Agents

`platform_qa_agents_v1` сохранён. Platform question проходит evidence selector → deterministic grounding verifier → answer presenter. CRM/account context не участвует. Agent trace различает `ok`, `invalid_output` и `not_evaluated` для зависимых gates.

## Matrix 3×3

- UI показывает `Validated PASS x/4 RC target` отдельно от execution 9/9.
- Local 135M Direct smoke в matrix получает `max_tokens=160`, чтобы повторяющийся деградированный raw output не занимал ~78 секунд только ради классификации.
- `d_provider` не присутствует как исторический Ollama-default в обычных product/matrix request; поле остаётся только для benchmark D.
- Context/token/provider/run telemetry предыдущего hardening сохранён.
- Matrix JSON/REPORT теперь сохраняют gate summary (`PASS/FAIL/NOT_EVALUATED`), presentation parser strategy и явный `validated_pass_target=4`; при точном acceptance появляется `GITHUB RC READY`.

## Реальный baseline

В пакет включён санитизированный `docs/REAL_WINDOWS_MATRIX_v1.6.17_BASELINE.md`, основанный на реальном `matrix-135b671cfc3e`: 9/9 processed, 0 validated PASS, 3 RAW, 2 expected blocked, 4 presentation failures. Он фиксирует и prompt/parser contradiction, и ложный grounding F10, и downstream-gate dependency defect.

## Provider lifecycle

Сохранены inline Local vLLM start, persistent runtime, startup auto-attach, LM Studio `lms server start`, context discovery Ollama/LM Studio и targeted WSL VHDX self-heal. Strict selected-provider semantics не меняются: скрытого fallback нет.

## GitHub-RC acceptance

Автоматические tests в Linux build environment не доказывают реальный Windows model behavior. Для подтверждения уровней Grounded/Eval требуется один повторный Windows 3×3 с целевым итогом:

- Ollama Grounded = PASS;
- Ollama platform AI Agents = PASS;
- LM Studio Grounded = PASS;
- LM Studio platform AI Agents = PASS;
- Local 135M Grounded/Agents = expected CAPABILITY BLOCKED;
- provider fallback = false во всех strict cells.

До этого v1.7.0 называется **GitHub-RC candidate**, а не production-proven release.
