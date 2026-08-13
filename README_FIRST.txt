Enterprise Sales AI Agent Platform v1.7.1 — быстрый старт / GitHub-RC candidate

ВАЖНО: скрытого fallback между AI нет. Client Workspace сначала проверяет endpoint. Local vLLM и LM Studio Server при необходимости можно запустить прямо из provider card.

1. Распакуйте ZIP в новую папку и запустите INSTALL_AND_START.cmd.
2. Выберите AI и нажмите «Применить выбор». Strict direct: ошибка выбранного AI блокирует запрос; другой provider не подставляется.
3. Provider lifecycle:
   - Local vLLM CPU: READY переиспользуется; если runtime/model сохранены, карточка запускает только server и показывает live progress.
   - LM Studio: при выключенном Local Server нажмите «Запустить LM Studio Server здесь» — control plane ищет lms и запускает :1234.
   - Ollama: внешний локальный runtime; readiness отображается в той же панели.
4. Три пользовательских режима:
   - Direct AI Chat — сырой unvalidated ответ; отдельная history на каждый AI; context preflight.
   - Grounded Answer v11 — provider одним structured-вызовом выбирает 3 F-ID; платформа сама рендерит trusted Russian claims, нумерует их, прикрепляет evidence и проверяет Grounding, Language и Policy. Второго LLM presentation call нет.
   - AI Agents — platform questions идут через platform_qa_agents_v1 без CRM; account/opportunity/proposal intent использует sales workflow.
5. Нажмите «Запустить матрицу 3×3». 9/9 = все ячейки обработаны, не 9 PASS. RC-цель: 4 validated PASS — Ollama/LM Studio × Grounded/AI Agents.
6. Local 135M ожидаемо: Direct RAW/DEGRADED допустим; Grounded и Agents = CAPABILITY BLOCKED. Matrix smoke ограничивает его Direct output до 160 tokens.
7. Matrix logs: logs\v1.7.1\matrices\<matrix_run_id>\matrix.json, events.jsonl, cell JSON, REPORT.md. Полные traces: logs\v1.7.1\traces\<run-id>.
8. C/D находится в Model Evaluation Lab и остаётся one-call benchmark v7 без trusted product wording, presentation/repair/translation/revision/hidden fallback.
9. COLLECT_DIAGNOSTICS.cmd собирает Windows/WSL/vLLM/Ollama/LM Studio evidence. Не удаляйте ext4.vhdx вручную; recovery описан в docs\WSL_DISK_RUNBOOK.md.

Acceptance честный: автоматические Linux tests не заменяют реальный Windows 3×3. Только после 4/4 validated PASS уровни Grounded/Eval можно считать закрытыми.
Все CRM-аккаунты synthetic. Production/SLO/KPI не заявляются без реальных доказательств.
