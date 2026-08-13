# Release 1.5.4 — Human-readable Trace History

- История сортируется по `created_at`, новые сверху.
- Карточка показывает дату и время до секунд, текст запроса, фактический upstream, модель, status, fallback, finish reason и contract.
- Фильтры: provider, model, fallback, contract и только ⭐ эталоны.
- **Последний успешный** использует строгий критерий: `completed`, `error=null`, `fallback=false`, `finish_reason=stop`, `format_contract.valid=true`.
- **Последний запрос из чата** и **Открыть trace этого ответа** связывают Client Workspace с точным run.
- Новые run-записи сохраняют `gateway_upstream` из HTTP-заголовка `X-Gateway-Upstream`.
- Client Workspace, Low RAM vLLM CPU, Ollama, LM Studio и Gateway failover сохранены.
