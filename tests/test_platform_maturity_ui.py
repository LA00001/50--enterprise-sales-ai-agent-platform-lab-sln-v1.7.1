import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_LENGTH = 8369
EXPECTED_SHA256 = "d5fcda70e44a5f02ae977a8b3d0c870516ac0afa8239215692e339919c0964f0"


def test_maturity_reference_is_word_for_word_canonical_text() -> None:
    raw = (ROOT / "web/platform-maturity-reference.txt").read_bytes()
    normalized = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    assert len(normalized) == EXPECTED_LENGTH
    assert hashlib.sha256(normalized.encode("utf-8")).hexdigest() == EXPECTED_SHA256
    assert "## Пирамида Senior AI Agent Engineering" in normalized
    assert "### 9. Измеримый бизнес-эффект и ownership" in normalized


def test_maturity_page_is_a_top_level_recruiter_view() -> None:
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    js = (ROOT / "web/app.js").read_text(encoding="utf-8")
    css = (ROOT / "web/styles.css").read_text(encoding="utf-8")
    assert 'data-tab="maturity">01 Platform Maturity' in html
    assert 'id="tab-maturity"' in html
    assert 'id="copyRecruiterAnswer"' in html
    assert 'id="copyMaturityReference"' in html
    assert 'id="maturityReferenceRendered"' in html
    assert "MATURITY_REFERENCE_LENGTH = 8369" in js
    assert EXPECTED_SHA256 in js
    assert "loadMaturityReference" in js
    assert ".maturity-pyramid" in css
    assert "Выполнено в v1.7.1" in html
    assert "Предстоит · зафиксировано 13.08.2026" in html
    assert "baseline v1.6.5" in html
    assert "11.08.2026 22:00 CEST" in html
    assert "11.08.2026 20:52:07 CEST" in html
    assert 'data-chat-mode="direct_chat"' in html
    assert 'data-chat-mode="grounded_qa"' in html
    assert 'data-chat-mode="sales_agents"' in html
    assert 'id="clientResourceDetails"' in html
    for level in range(1, 10):
        assert f"level-{level}" in html
