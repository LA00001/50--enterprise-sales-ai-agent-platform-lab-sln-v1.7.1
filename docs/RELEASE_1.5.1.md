# Release v1.5.3 — memory-safe one-click AI selection

## Исправлена подтверждённая причина последнего запуска

Реальный Windows/WSL лог показал:

- model checkpoint загрузился на 100%;
- `setuptools==77.0.3`, `g++` и eager mode были корректны;
- доступно около 1.71 GiB RAM;
- после `Warming up model for the compilation...` основной vLLM process завершился, а EngineCore продолжил ожидание shared memory.

v1.5.3 не пытается повторять такой запуск вслепую. До старта выполняется memory preflight и рассчитывается безопасный объём для weights, KV cache и runtime reserve.

## Новое поведение

- unsafe RAM → Local vLLM CPU получает жёлтый `skipped`;
- WSL, vLLM environment и model cache сохраняются;
- full bootstrap продолжает через Ollama, LM Studio или remote vLLM/TGI;
- при отсутствии готового AI операция переходит в `paused` с понятным действием;
- Client Workspace показывает доступность backend и позволяет выбрать основной AI;
- остальные готовые backend остаются в failover;
- APIServer, EngineCore и Worker управляются одной process group;
- orphaned процессы полностью завершаются.

## Auto priority

1. Ollama
2. LM Studio
3. Remote vLLM/TGI
4. Local vLLM CPU

Local vLLM CPU можно выбрать первым вручную, но он стартует только после успешного memory preflight.

## Проверки сборки

- 51 test discovered;
- 50 passed;
- 1 optional LangGraph test skipped;
- 0 failed;
- Python compile: PASS;
- JavaScript syntax: PASS;
- Bash syntax: PASS;
- release validation: PASS;
- local HTTP smoke: PASS.

Windows/WSL/GPU hardware E2E необходимо подтвердить на целевой машине.
