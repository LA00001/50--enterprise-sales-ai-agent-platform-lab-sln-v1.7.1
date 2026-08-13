# Полный one-click build с нуля — v1.6.8

## Цель

Клиент распаковывает ZIP, запускает `INSTALL_AND_START.cmd`, открывает **00 Client Workspace** и нажимает **«Установить и запустить всё»**. Инженерные детали и полный лог остаются во вкладке **09 One-click Setup**.

## Что автоматизируется

1. Проверка Windows, Python, локального API и свободного места.
2. Установка enterprise Python-пакетов и настоящего LangGraph.
3. Проверка/установка WSL2 и Ubuntu 24.04 только для `auto`/`vllm_cpu`. При явно выбранном Ollama, LM Studio или remote этап помечается `skipped` и Windows не изменяется. Если WSL действительно нужен, перезагрузка/инициализация переводит операцию в `paused`.
4. Подготовка Local vLLM CPU: venv, официальный CPU wheel, NUMA/TCMalloc/OpenMP, `gcc/g++`, `build-essential`, `ninja-build`, `python3-dev`.
5. Скачивание/проверка модели в постоянном Hugging Face cache.
6. **Memory preflight до warm-up:** доступная RAM WSL сравнивается с оценкой weights + KV cache + runtime reserve.
7. При достаточной памяти запускается Local vLLM CPU; при недостаточной он помечается `skipped`, а мастер продолжает через готовый GPU/remote provider.
8. Поиск Ollama, LM Studio, Local vLLM CPU и remote vLLM/TGI.
9. Запуск Local AI Gateway `127.0.0.1:8080`, alias `sales-local`, автоматический порядок Ollama → LM Studio → Remote → Local vLLM CPU.
10. Реальный multi-agent E2E через выбранный AI, затем unit/integration, benchmark и resilience drill.
11. Docker enterprise-контур запускается только при явном включении и не блокирует клиентский чат.
12. На границах этапов снимаются CPU, RAM/pagefile, GPU, диск и сеть; создаётся versioned installation receipt с путями, временем, назначением и владельцем компонента.

## Где что находится

- `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab` — единый Windows-каталог проекта: управляемый Python venv, state, jobs, logs, traces, diagnostics и installation receipts.
- распакованная папка релиза — только исходники/public demo и launcher; новый релиз можно распаковать рядом без копирования моделей.
- `$HOME/.enterprise-sales-ai/vllm-cpu` внутри выбранной Ubuntu — vLLM venv, Hugging Face model cache, PID/PGID и server.log.
- `/usr/local/lib/enterprise-sales-ai/vllm_cpu.sh` внутри Ubuntu — доверенный lifecycle script.
- WSL2/Ubuntu, Ollama, LM Studio и Docker Desktop остаются системными или внешними продуктами. Проект не перемещает их каталоги и явно отмечает эту границу в receipt.

`logs\v1.6.8\installations\<job-id>\installation-receipt.json` отвечает на вопросы «что, когда, зачем и где». Рядом лежит `resource-samples.jsonl`: снимки по этапам, включая стандартные WSL `ext4.vhdx` с полным путём и размером. Сетевые и дисковые скорости являются общесистемными счётчиками — временная корреляция точна, но она не выдаётся за побайтовую атрибуцию одному процессу.

## Цветные индикаторы шагов

- `pending` — серый кружок;
- `running` — синий анимированный кружок;
- `completed` — зелёный кружок;
- `paused` — жёлтый анимированный кружок, требуется действие пользователя;
- `skipped` — жёлтый статичный кружок для безопасно пропущенного optional backend;
- `failed` — красный кружок и конкретная причина.

Клиентская страница использует структурированный список `steps`, а не пытается интерпретировать сырой terminal log.

## Выбор AI до и после установки

На Client Workspace доступны:

- **Ollama — строго**;
- **LM Studio — строго**;
- **Remote vLLM/TGI — строго**;
- **Local vLLM CPU 135M — Direct/benchmark C**;
- **Local Gateway 8080** — только при явном согласии на маршрутизацию.

Строгий режим не использует другой AI и не возвращает шаблон приложения. Gateway — отдельный router; в trace сохраняются фактический upstream и failover count. Для remote vLLM/TGI пользователь вводит Base URL, Model и API key.

## Защита от зависания vLLM

- vLLM не стартует, если `mem_available_gib < estimated_required_gib`;
- APIServer, EngineCore и Worker запускаются в одной process group;
- status показывает `main_running`, `group_running`, `process_count`, aggregate CPU/RSS и `orphaned`;
- при orphaned workers вся группа завершается;
- `server.log` сохраняется для диагностики;
- повторный запуск не скачивает заново WSL, vLLM environment и модель.
- удаление файлов внутри Ubuntu само по себе не уменьшает Windows `ext4.vhdx`; аудит и безопасная последовательность вынесены в `WSL_DISK_RUNBOOK.md`.

## Идемпотентность

- WSL2 повторно не устанавливается;
- Linux-пакеты проверяются через `apt`;
- vLLM environment находится в `~/.enterprise-sales-ai/vllm-cpu/venv`;
- Hugging Face cache переиспользуется;
- project Python packages устанавливаются в `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\runtime\python-venv`, а не разбрасываются по системному Python;
- Gateway перестраивается с актуальным приоритетом;
- E2E использует новый idempotency key.

## Критерии полного успеха

Полный bootstrap считается успешным, если:

- найден хотя бы один готовый OpenAI-compatible AI backend;
- Gateway `running=true`;
- активный provider `openai_compatible`, model `sales-local`;
- контрольный workflow `completed`;
- format contract valid и `finish_reason=stop`;
- клиентский чат разблокирован.

Local vLLM CPU не является обязательным критерием: на low-memory машине корректный результат — жёлтый `skipped` и успешный маршрут через GPU/remote backend.

## Ограничения

- WSL2 может потребовать UAC и перезагрузку Windows.
- Ollama/LM Studio должны быть запущены с нужной моделью, либо должен быть настроен remote vLLM/TGI.
- Docker Desktop не устанавливается автоматически и не нужен для основного чата.
- Реальный Windows/WSL/GPU запуск подтверждается только на целевой машине; сборочные тесты не заменяют hardware E2E.
- Если Python отсутствует полностью, `winget` устанавливает базовый Python как Windows prerequisite; после этого пакеты проекта всё равно живут в отдельном управляемом venv.
