from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from typing import Any, Iterable


_CONTEXT_FIELDS = (
    "max_model_len",
    "context_length",
    "max_context_length",
    "n_ctx",
    "context_window",
)


@dataclass(frozen=True)
class TokenBudget:
    context_window: int
    estimated_prompt_tokens: int
    requested_max_tokens: int
    applied_max_tokens: int
    safety_margin: int
    adjusted: bool
    fits: bool
    policy: str

    def public(self) -> dict[str, Any]:
        return asdict(self)


def estimate_text_tokens(value: Any) -> int:
    """Dependency-free, deliberately conservative token estimate.

    It is not a tokenizer. The estimate is used only to avoid obviously invalid
    requests before they reach small local runtimes. Cyrillic and punctuation are
    weighted more conservatively than a plain word count.
    """

    text = str(value or "")
    if not text:
        return 0
    characters = len(text)
    words = len(re.findall(r"\w+", text, flags=re.UNICODE))
    punctuation = len(re.findall(r"[^\w\s]", text, flags=re.UNICODE))
    return max(1, math.ceil(max(characters / 3.0, words * 1.45 + punctuation * 0.35)))


def estimate_chat_tokens(messages: Iterable[dict[str, Any]]) -> int:
    total = 3  # assistant priming / chat envelope
    count = 0
    for message in messages:
        count += 1
        total += 5
        total += estimate_text_tokens(message.get("role", ""))
        content = message.get("content", "")
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict):
                    total += estimate_text_tokens(item.get("text", item))
                else:
                    total += estimate_text_tokens(item)
        else:
            total += estimate_text_tokens(content)
        if message.get("name"):
            total += estimate_text_tokens(message["name"]) + 1
    return total + min(count, 8)


def _positive_int(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


def extract_context_window(models_payload: Any, requested_model: str = "") -> int:
    """Read a context window from an OpenAI-compatible ``/models`` response.

    Exact model metadata is preferred. For a gateway alias, metadata attached to
    the alias row is used. We intentionally do not guess from unrelated models.
    """

    if not isinstance(models_payload, dict):
        return 0
    rows = models_payload.get("data")
    if not isinstance(rows, list):
        return 0
    requested = str(requested_model or "").casefold()
    exact_rows: list[dict[str, Any]] = []
    other_rows: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if requested and str(row.get("id", "")).casefold() == requested:
            exact_rows.append(row)
        else:
            other_rows.append(row)
    candidates = exact_rows if requested else other_rows
    for row in candidates:
        for field in _CONTEXT_FIELDS:
            value = _positive_int(row.get(field))
            if value:
                return value
    return 0


def calculate_token_budget(
    *,
    requested_max_tokens: int,
    estimated_prompt_tokens: int,
    context_window: int,
    safety_margin: int = 64,
    minimum_output_tokens: int = 16,
    allow_overflow_for_gateway_failover: bool = False,
) -> TokenBudget:
    requested = max(minimum_output_tokens, min(int(requested_max_tokens), 4096))
    prompt = max(0, int(estimated_prompt_tokens))
    context = max(0, int(context_window))
    margin = max(0, int(safety_margin))

    if context <= 0:
        return TokenBudget(
            context_window=0,
            estimated_prompt_tokens=prompt,
            requested_max_tokens=requested,
            applied_max_tokens=requested,
            safety_margin=margin,
            adjusted=False,
            fits=True,
            policy="context_unknown_passthrough",
        )

    available = context - prompt - margin
    if available < minimum_output_tokens:
        return TokenBudget(
            context_window=context,
            estimated_prompt_tokens=prompt,
            requested_max_tokens=requested,
            applied_max_tokens=requested if allow_overflow_for_gateway_failover else minimum_output_tokens,
            safety_margin=margin,
            adjusted=not allow_overflow_for_gateway_failover and requested != minimum_output_tokens,
            fits=False,
            policy="gateway_failover" if allow_overflow_for_gateway_failover else "context_overflow_blocked",
        )

    applied = min(requested, available)
    return TokenBudget(
        context_window=context,
        estimated_prompt_tokens=prompt,
        requested_max_tokens=requested,
        applied_max_tokens=applied,
        safety_margin=margin,
        adjusted=applied != requested,
        fits=True,
        policy="adjusted_to_context" if applied != requested else "requested_budget_fits",
    )
