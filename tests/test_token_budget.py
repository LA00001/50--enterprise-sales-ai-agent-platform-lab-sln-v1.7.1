from enterprise_sales_ai_lab.token_budget import (
    calculate_token_budget,
    estimate_chat_tokens,
    extract_context_window,
)


def test_context_window_is_read_from_exact_model_row() -> None:
    payload = {
        "object": "list",
        "data": [
            {"id": "sales-local", "max_model_len": 2048},
            {"id": "other", "max_model_len": 32768},
        ],
    }
    assert extract_context_window(payload, "sales-local") == 2048


def test_dynamic_budget_reduces_requested_output() -> None:
    budget = calculate_token_budget(
        requested_max_tokens=750,
        estimated_prompt_tokens=1300,
        context_window=2048,
        safety_margin=64,
    )
    assert budget.fits is True
    assert budget.applied_max_tokens == 684
    assert budget.adjusted is True
    assert budget.policy == "adjusted_to_context"


def test_gateway_overflow_is_left_for_failover() -> None:
    budget = calculate_token_budget(
        requested_max_tokens=750,
        estimated_prompt_tokens=600,
        context_window=512,
        safety_margin=64,
        allow_overflow_for_gateway_failover=True,
    )
    assert budget.fits is False
    assert budget.applied_max_tokens == 750
    assert budget.policy == "gateway_failover"


def test_chat_estimate_counts_system_and_user_content() -> None:
    short = estimate_chat_tokens([{"role": "user", "content": "Привет"}])
    long = estimate_chat_tokens([
        {"role": "system", "content": "Правила " * 100},
        {"role": "user", "content": "Контекст " * 200},
    ])
    assert short > 0
    assert long > short
