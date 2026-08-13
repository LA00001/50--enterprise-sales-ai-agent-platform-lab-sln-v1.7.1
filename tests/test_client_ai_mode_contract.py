from pathlib import Path


def test_client_ai_selector_has_only_explicit_modes() -> None:
    root = Path(__file__).resolve().parents[1]
    html = (root / "web/index.html").read_text(encoding="utf-8")
    js = (root / "web/app.js").read_text(encoding="utf-8")

    assert "Local Gateway 8080 — маршрутизация по настроенной политике" in html
    assert "Local vLLM CPU 135M — только benchmark C" in html
    assert "Ollama — строго, без подмены" in html
    assert "LM Studio — строго, без подмены" in html
    assert "Remote vLLM/TGI — строго, без подмены" in html

    assert "первым, остальные — failover" not in html
    assert "Автоматически: Ollama" not in html
    assert "strict_errors: spec.strict" in js
    assert "ЗАПРОС ЗАБЛОКИРОВАН" in js
    assert "Резервный AI не использовался" in js
    assert "фактический AI" in js
    assert "gateway_failover_count" in js


def test_strict_provider_errors_are_not_converted_to_fallback() -> None:
    root = Path(__file__).resolve().parents[1]
    llm = (root / "src/enterprise_sales_ai_lab/llm.py").read_text(encoding="utf-8")
    agents = (root / "src/enterprise_sales_ai_lab/agents.py").read_text(encoding="utf-8")

    assert "strict_ai_request_blocked" in llm
    assert "if self.strict_errors" in llm
    assert '"strict_mode": response.strict_mode' in agents
    assert '"selection_name": response.selection_name' in agents
    assert '"actual_ai": response.actual_ai' in agents
