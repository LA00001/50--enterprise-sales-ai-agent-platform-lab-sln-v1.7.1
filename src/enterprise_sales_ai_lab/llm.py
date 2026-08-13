from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from .token_budget import calculate_token_budget, estimate_chat_tokens, extract_context_window


XGRAMMAR_COMMON_SUBSET_PROFILE = "vllm_xgrammar_common_subset_v1"


class StructuredSchemaUnsupportedError(ValueError):
    """Raised before inference when a JSON Schema cannot be compiled by xgrammar."""

    def __init__(self, issues: list[str]):
        self.issues = list(issues)
        super().__init__("schema_unsupported:" + ",".join(self.issues))


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    usage: dict[str, int]
    fallback_used: bool = False
    fallback_reason: str = ""
    finish_reason: str = ""
    normalized: bool = False
    gateway_upstream: str = ""
    gateway_failover_count: int = 0
    selection_mode: str = ""
    selection_name: str = ""
    actual_ai: str = ""
    strict_mode: bool = False
    token_budget: dict[str, Any] | None = None
    structured_output: dict[str, Any] | None = None


class LLMProvider(Protocol):
    name: str

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        fallback_text: str,
        temperature: float = 0.2,
        max_tokens: int = 512,
        top_p: float = 0.9,
        frequency_penalty: float = 0.2,
        stop: list[str] | None = None,
        max_output_chars: int = 6000,
        response_format: dict[str, Any] | None = None,
        conversation_history: list[dict[str, str]] | None = None,
        preserve_raw: bool = False,
    ) -> LLMResponse: ...

    def status(self) -> dict[str, Any]: ...


def _completion_token_estimate(text: str) -> int:
    return max(1, len(text.split()) * 2)


def _read_http_error_detail(exc: urllib.error.HTTPError) -> str:
    cached = str(getattr(exc, "error_detail", "") or "").strip()
    if cached:
        return cached
    try:
        detail = exc.read().decode("utf-8", errors="replace").strip()
    except Exception:
        detail = str(exc)
    setattr(exc, "error_detail", detail)
    return detail


def _parse_context_overflow(detail: str) -> dict[str, Any]:
    """Extract provider-reported token counts without turning a lower bound into an exact count."""

    value = str(detail or "")
    try:
        payload = json.loads(value)
        message = str(((payload.get("error") or {}).get("message")) or value)
    except (TypeError, ValueError, json.JSONDecodeError):
        message = value

    patterns = {
        "context_window": [
            r"maximum context length is\s+(\d+)\s+tokens",
            r"max(?:imum)?[_ ](?:model[_ ]len|context(?: length| window)?)\D{0,24}(\d+)",
        ],
        "requested_output_tokens": [
            r"requested\s+(\d+)\s+output tokens",
            r"requested[_ ]max[_ ]tokens\D{0,16}(\d+)",
        ],
        "reported_prompt_tokens": [
            (r"prompt contains at least\s+(\d+)\s+input tokens", True),
            (r"prompt contains\s+(\d+)\s+input tokens", False),
            (r"input_tokens[^0-9]{0,16}(\d+)", False),
            (r"prompt tokens?[^0-9]{0,16}(\d+)", False),
        ],
    }
    result: dict[str, Any] = {}
    for name, candidates in patterns.items():
        normalized = [(item, False) if isinstance(item, str) else item for item in candidates]
        for pattern, lower_bound in normalized:
            match = re.search(pattern, message, flags=re.IGNORECASE)
            if match:
                result[name] = int(match.group(1))
                if name == "reported_prompt_tokens":
                    result["prompt_tokens_are_lower_bound"] = bool(lower_bound)
                break
    if not result.get("context_window") or not result.get("reported_prompt_tokens"):
        return {}
    return result


def xgrammar_schema_compatibility_issues(schema: dict[str, Any]) -> list[str]:
    """Return deterministic paths for JSON Schema features rejected by vLLM/xgrammar.

    The list mirrors the structural keyword checks documented by vLLM. Semantic
    constraints intentionally omitted from the provider schema (for example
    evidence-ID uniqueness) remain enforced by the application validator after
    generation.
    """

    issues: list[str] = []

    def walk(value: Any, path: str) -> None:
        if isinstance(value, dict):
            value_type = value.get("type")
            if value_type in {"integer", "number"} and "multipleOf" in value:
                issues.append(f"{path}.multipleOf")
            if value_type == "array":
                for key in ("uniqueItems", "contains", "minContains", "maxContains"):
                    if key in value:
                        issues.append(f"{path}.{key}")
            if value_type == "object":
                for key in ("patternProperties", "propertyNames"):
                    if key in value:
                        issues.append(f"{path}.{key}")
            for key, child in value.items():
                walk(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{path}[{index}]")

    walk(schema, "$")
    return sorted(set(issues))


def _schema_failure_details(detail: str) -> dict[str, Any]:
    """Classify provider grammar failures while keeping the raw response in logs."""

    value = str(detail or "")
    lowered = value.casefold()
    is_schema_unsupported = bool(
        "unimplemented keys" in lowered
        or "schema contains features not supported by xgrammar" in lowered
        or ("grammar error" in lowered and "schema" in lowered)
    )
    keywords: list[str] = []
    match = re.search(r"Unimplemented keys:\s*(\[[^\]]*\])", value, flags=re.IGNORECASE)
    if match:
        try:
            parsed = json.loads(match.group(1))
            keywords = [str(item) for item in parsed if str(item)] if isinstance(parsed, list) else []
        except (TypeError, ValueError, json.JSONDecodeError):
            keywords = re.findall(r"[A-Za-z][A-Za-z0-9_-]*", match.group(1))
    return {
        "failure_class": "schema_unsupported" if is_schema_unsupported else "provider_http_error",
        "unsupported_keywords": sorted(set(keywords)),
    }


def _normalize_generated_text(text: str, *, stop: list[str] | None, max_output_chars: int) -> tuple[str, bool]:
    """Remove common local-model repetition without replacing model content.

    Small local models can repeat headings or whole paragraphs. The normalizer is
    deliberately conservative: it removes only exact duplicate non-trivial lines
    and paragraphs, strips explicit stop markers, and enforces a hard character
    ceiling. A successful normalized answer is still a model answer, therefore it
    must not be reported as a deterministic fallback.
    """

    original = str(text or "").replace("\x00", "").strip()
    value = original
    for marker in stop or []:
        if marker and marker in value:
            value = value.split(marker, 1)[0].rstrip()

    # Remove accidental outer code fences while keeping the content.
    if value.startswith("```") and value.endswith("```"):
        lines = value.splitlines()
        if len(lines) >= 3:
            value = "\n".join(lines[1:-1]).strip()

    seen_lines: set[str] = set()
    kept_lines: list[str] = []
    for line in value.splitlines():
        compact = re.sub(r"\s+", " ", line).strip().casefold()
        # Repeated blank lines are collapsed later. Very short lines such as list
        # numbers are retained because they can legitimately repeat.
        if compact and len(compact) >= 18 and compact in seen_lines:
            continue
        if compact and len(compact) >= 18:
            seen_lines.add(compact)
        kept_lines.append(line.rstrip())
    value = "\n".join(kept_lines)

    seen_paragraphs: set[str] = set()
    paragraphs: list[str] = []
    for paragraph in re.split(r"\n\s*\n", value):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        compact = re.sub(r"\s+", " ", paragraph).casefold()
        if len(compact) >= 40 and compact in seen_paragraphs:
            continue
        if len(compact) >= 40:
            seen_paragraphs.add(compact)
        paragraphs.append(paragraph)
    value = "\n\n".join(paragraphs).strip()

    # Remove dangling Markdown punctuation often emitted by small local models.
    tail_lines = value.splitlines()
    while tail_lines and re.fullmatch(r"(?:[*_`#~\-]\s*){1,12}", tail_lines[-1].strip() or " "):
        tail_lines.pop()
    value = "\n".join(tail_lines).strip()

    if max_output_chars > 0 and len(value) > max_output_chars:
        clipped = value[:max_output_chars].rstrip()
        sentence_end = max(clipped.rfind("."), clipped.rfind("!"), clipped.rfind("?"), clipped.rfind("\n"))
        if sentence_end >= int(max_output_chars * 0.65):
            clipped = clipped[: sentence_end + 1].rstrip()
        value = clipped

    return value, value != original


class DeterministicLLMProvider:
    """Dependency-free provider used by tests and the offline demo."""

    name = "deterministic"

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        fallback_text: str,
        temperature: float = 0.2,
        max_tokens: int = 512,
        top_p: float = 0.9,
        frequency_penalty: float = 0.2,
        stop: list[str] | None = None,
        max_output_chars: int = 6000,
        response_format: dict[str, Any] | None = None,
        conversation_history: list[dict[str, str]] | None = None,
        preserve_raw: bool = False,
    ) -> LLMResponse:
        del system_prompt, user_prompt, temperature, max_tokens, top_p, frequency_penalty, stop, max_output_chars, response_format, conversation_history, preserve_raw
        await asyncio.sleep(0)
        return LLMResponse(
            fallback_text,
            self.name,
            "deterministic-template-v1",
            {"completion_tokens": _completion_token_estimate(fallback_text)},
            finish_reason="stop",
        )

    def status(self) -> dict[str, Any]:
        return {"provider": self.name, "ready": True, "mode": "offline", "model": "deterministic-template-v1"}


class OpenAICompatibleLLMProvider:
    """Dependency-free OpenAI-compatible client for local and remote gateways."""

    name = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 180.0,
        *,
        strict_errors: bool = False,
        selection_mode: str = "gateway",
        selection_name: str = "",
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.strict_errors = bool(strict_errors)
        self.selection_mode = str(selection_mode or ("strict_direct" if strict_errors else "gateway"))
        self.selection_name = str(selection_name or model)
        self._context_cache_lock = threading.Lock()
        self._context_cache_until = 0.0
        self._context_window = 0
        self._context_window_source = ""

    @property
    def _is_gateway(self) -> bool:
        return (not self.strict_errors) and (
            self.selection_mode == "gateway_router"
            or self.model.casefold() == "sales-local"
            or self.base_url.rstrip("/").endswith(":8080/v1")
        )

    @staticmethod
    def _recursive_context_window(payload: Any) -> int:
        best = 0
        if isinstance(payload, dict):
            for key, value in payload.items():
                normalized = str(key).casefold().replace("-", "_")
                if normalized.endswith("context_length") or normalized in {"max_context_length", "context_window", "max_model_len", "n_ctx"}:
                    try:
                        best = max(best, int(value or 0))
                    except (TypeError, ValueError):
                        pass
                best = max(best, OpenAICompatibleLLMProvider._recursive_context_window(value))
        elif isinstance(payload, list):
            for value in payload:
                best = max(best, OpenAICompatibleLLMProvider._recursive_context_window(value))
        return best

    def _discover_context_window(self) -> int:
        now = time.monotonic()
        with self._context_cache_lock:
            if now < self._context_cache_until:
                return self._context_window
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        discovered = 0
        source = ""
        try:
            request = urllib.request.Request(f"{self.base_url}/models", headers=headers, method="GET")
            with urllib.request.urlopen(request, timeout=min(self.timeout_seconds, 5.0)) as response:
                payload = json.loads(response.read().decode("utf-8"))
            discovered = extract_context_window(payload, self.model)
            if discovered > 0:
                source = "openai_models"
        except (OSError, ValueError, TypeError, json.JSONDecodeError, urllib.error.URLError, TimeoutError):
            discovered = 0

        # Ollama's OpenAI-compatible /v1/models endpoint does not always expose
        # context length. Its native /api/show metadata does, so use that only
        # for diagnostics/token budgeting; generation still stays on the chosen provider.
        if discovered <= 0 and self.base_url.endswith(":11434/v1"):
            try:
                native = self.base_url[:-3] + "/api/show"
                body = json.dumps({"model": self.model}).encode("utf-8")
                request = urllib.request.Request(native, data=body, headers={"Content-Type":"application/json"}, method="POST")
                with urllib.request.urlopen(request, timeout=min(self.timeout_seconds, 5.0)) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                discovered = self._recursive_context_window(payload.get("model_info", payload) if isinstance(payload, dict) else payload)
                if discovered > 0:
                    source = "ollama_show"
            except (OSError, ValueError, TypeError, json.JSONDecodeError, urllib.error.URLError, TimeoutError):
                discovered = 0

        # LM Studio exposes richer model metadata on its native API. This is a
        # read-only capability probe; no provider substitution occurs.
        if discovered <= 0 and self.base_url.endswith(":1234/v1"):
            # Prefer LM Studio native REST v1 (0.4.0+), then retain v0 as a
            # compatibility fallback for older installations. Both are read-only.
            for api_version in ("v1", "v0"):
                try:
                    native = self.base_url[:-3] + f"/api/{api_version}/models"
                    request = urllib.request.Request(native, headers={"Accept":"application/json"}, method="GET")
                    with urllib.request.urlopen(request, timeout=min(self.timeout_seconds, 5.0)) as response:
                        payload = json.loads(response.read().decode("utf-8"))
                    discovered = extract_context_window(payload, self.model) or self._recursive_context_window(payload)
                    if discovered > 0:
                        source = f"lmstudio_native_models_{api_version}"
                        break
                except (OSError, ValueError, TypeError, json.JSONDecodeError, urllib.error.URLError, TimeoutError):
                    discovered = 0

        try:
            configured = int(os.getenv("LLM_CONTEXT_WINDOW", "0") or 0)
        except ValueError:
            configured = 0
        if configured > 0:
            discovered = configured
            source = "environment"
        with self._context_cache_lock:
            self._context_window = max(0, discovered)
            self._context_window_source = source if discovered > 0 else "unknown"
            self._context_cache_until = now + 300.0
            return self._context_window

    def _token_budget(self, messages: list[dict[str, Any]], requested_max_tokens: int):
        try:
            safety_margin = int(os.getenv("LLM_TOKEN_SAFETY_MARGIN", "128") or 128)
        except ValueError:
            safety_margin = 128
        return calculate_token_budget(
            requested_max_tokens=requested_max_tokens,
            estimated_prompt_tokens=estimate_chat_tokens(messages),
            context_window=self._discover_context_window(),
            safety_margin=max(16, safety_margin),
            allow_overflow_for_gateway_failover=self._is_gateway,
        )

    def _request(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        *,
        max_tokens: int = 512,
        top_p: float = 0.9,
        frequency_penalty: float = 0.2,
        stop: list[str] | None = None,
        max_output_chars: int = 6000,
        response_format: dict[str, Any] | None = None,
        conversation_history: list[dict[str, str]] | None = None,
        preserve_raw: bool = False,
    ) -> LLMResponse:
        system_message = {"role": "system", "content": str(system_prompt).strip()} if str(system_prompt or '').strip() else None
        history_messages: list[dict[str, str]] = []
        for row in list(conversation_history or [])[-12:]:
            if not isinstance(row, dict):
                continue
            role = str(row.get("role", "")).strip().lower()
            content = str(row.get("content", "")).strip()
            if role in {"user", "assistant"} and content:
                history_messages.append({"role": role, "content": content[:4000]})
        history_input_count = len(history_messages)
        history_trimmed = 0
        context_window_preflight = self._discover_context_window()
        if history_messages and context_window_preflight > 0:
            try:
                safety_margin_preflight = max(16, int(os.getenv("LLM_TOKEN_SAFETY_MARGIN", "128") or 128))
            except ValueError:
                safety_margin_preflight = 128
            # Chat templates of tiny local models can use materially more tokens than
            # the generic estimator. Keep a conservative reserve and drop oldest
            # turns BEFORE sending HTTP rather than shrinking the answer after 400s.
            uncertainty_margin = max(96, int(context_window_preflight * 0.10))
            target_prompt = max(0, context_window_preflight - max_tokens - safety_margin_preflight - uncertainty_margin)
            def current_estimate() -> int:
                candidate = ([system_message] if system_message else []) + history_messages + [{"role": "user", "content": user_prompt}]
                return estimate_chat_tokens(candidate)
            while history_messages and current_estimate() > target_prompt:
                remove_count = 2 if len(history_messages) >= 2 else 1
                del history_messages[:remove_count]
                history_trimmed += remove_count
        messages: list[dict[str, str]] = ([] if system_message is None else [system_message]) + history_messages
        messages.append({"role": "user", "content": user_prompt})
        token_budget = self._token_budget(messages, max_tokens)
        if not token_budget.fits and not self._is_gateway:
            exc = ValueError(
                "context_window_exceeded:"
                f"estimated_prompt_tokens={token_budget.estimated_prompt_tokens};"
                f"context_window={token_budget.context_window};"
                f"safety_margin={token_budget.safety_margin}"
            )
            setattr(exc, "token_budget", token_budget.public())
            raise exc
        is_ollama_native = bool(
            response_format
            and (
                self.base_url.rstrip("/").endswith(":11434/v1")
                or self.selection_name.startswith("D · Ollama")
            )
        )
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": max(0.0, min(float(temperature), 2.0)),
            "top_p": max(0.01, min(float(top_p), 1.0)),
            "frequency_penalty": max(-2.0, min(float(frequency_penalty), 2.0)),
            "max_tokens": token_budget.applied_max_tokens,
            "messages": messages,
        }
        request_url = f"{self.base_url}/chat/completions"
        structured_transport = ""
        if response_format:
            schema = dict(((response_format.get("json_schema") or {}).get("schema")) or {})
            schema_issues = xgrammar_schema_compatibility_issues(schema)
            if schema_issues:
                exc = StructuredSchemaUnsupportedError(schema_issues)
                setattr(exc, "token_budget", token_budget.public())
                raise exc
            if is_ollama_native:
                request_url = f"{self.base_url[:-3]}/api/chat"
                payload = {
                    "model": self.model,
                    "messages": messages,
                    "stream": False,
                    "format": schema,
                    "options": {
                        "temperature": max(0.0, min(float(temperature), 2.0)),
                        "top_p": max(0.01, min(float(top_p), 1.0)),
                        "num_predict": token_budget.applied_max_tokens,
                    },
                }
                structured_transport = "ollama_native_format_json_schema"
            else:
                payload["response_format"] = response_format
                structured_transport = "openai_response_format_json_schema"
        if stop:
            stop_values = [str(item) for item in stop if str(item)]
            if is_ollama_native:
                payload["options"]["stop"] = stop_values
            else:
                payload["stop"] = stop_values

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        token_budget_public = token_budget.public()
        token_budget_public.update({
            "context_window_source": self._context_window_source,
            "history_messages_input": history_input_count,
            "history_messages_sent": len(history_messages),
            "history_messages_trimmed": history_trimmed,
            "history_trimmed_before_http": history_trimmed > 0,
            "history_trim_policy": "drop_oldest_turns_preserve_requested_output" if history_trimmed else "none",
        })

        def drop_oldest_history_from_payload() -> int:
            rows = payload.get("messages") or []
            if not isinstance(rows, list) or len(rows) <= 1:
                return 0
            start = 1 if rows and isinstance(rows[0], dict) and rows[0].get("role") == "system" else 0
            end = len(rows) - 1  # current user prompt is always last
            available = max(0, end - start)
            if not available:
                return 0
            remove_count = 2 if available >= 2 else 1
            del rows[start:start + remove_count]
            return remove_count

        def send_once() -> tuple[dict[str, Any], str, int]:
            request = urllib.request.Request(
                request_url,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                gateway_upstream_value = str(response.headers.get("X-Gateway-Upstream") or "").strip()
                try:
                    failover_count_value = max(0, int(response.headers.get("X-Gateway-Failover-Count") or 0))
                except (TypeError, ValueError):
                    failover_count_value = 0
                response_body = json.loads(response.read().decode("utf-8"))
            return response_body, gateway_upstream_value, failover_count_value

        context_retry_history: list[dict[str, Any]] = []
        max_context_retries = 4
        while True:
            try:
                body, gateway_upstream, gateway_failover_count = send_once()
                break
            except urllib.error.HTTPError as exc:
                detail = _read_http_error_detail(exc)
                overflow = _parse_context_overflow(detail) if exc.code == 400 else {}
                if not overflow:
                    setattr(exc, "token_budget", token_budget_public)
                    setattr(exc, "error_detail", detail)
                    raise

                context_window = int(overflow["context_window"])
                reported_prompt_tokens = int(overflow["reported_prompt_tokens"])
                original_applied = int(
                    payload.get("max_tokens")
                    or (payload.get("options") or {}).get("num_predict")
                    or token_budget.applied_max_tokens
                )
                removed_history = drop_oldest_history_from_payload()
                if removed_history:
                    history_trimmed += removed_history
                    history_row = {
                        "attempt": len(context_retry_history) + 1,
                        "strategy": "drop_oldest_history_keep_output_budget",
                        "provider_reported_prompt_tokens": reported_prompt_tokens,
                        "prompt_tokens_are_lower_bound": bool(overflow.get("prompt_tokens_are_lower_bound")),
                        "provider_reported_requested_output_tokens": int(overflow.get("requested_output_tokens", original_applied)),
                        "history_messages_removed": removed_history,
                        "applied_max_tokens_before": original_applied,
                        "applied_max_tokens_after": original_applied,
                    }
                    context_retry_history.append(history_row)
                    token_budget_public.update({
                        "context_window": context_window,
                        "provider_prompt_token_lower_bound": reported_prompt_tokens if overflow.get("prompt_tokens_are_lower_bound") else 0,
                        "provider_reported_prompt_tokens": reported_prompt_tokens,
                        "prompt_token_count_kind": "lower_bound" if overflow.get("prompt_tokens_are_lower_bound") else "provider_error_exact",
                        "provider_reported_requested_output_tokens": overflow.get("requested_output_tokens", original_applied),
                        "context_retry_history": list(context_retry_history),
                        "retry_count": len(context_retry_history),
                        "history_messages_trimmed": history_trimmed,
                        "history_messages_sent": max(0, history_input_count - history_trimmed),
                        "history_trimmed_after_provider_400": True,
                        "policy": "provider_context_history_trim",
                    })
                    if len(context_retry_history) <= max_context_retries:
                        continue
                corrected = min(
                    original_applied - 1,
                    context_window - reported_prompt_tokens - max(16, token_budget.safety_margin),
                )
                history_row = {
                    "attempt": len(context_retry_history) + 1,
                    "strategy": "shrink_output_after_history_exhausted",
                    "provider_reported_prompt_tokens": reported_prompt_tokens,
                    "prompt_tokens_are_lower_bound": bool(overflow.get("prompt_tokens_are_lower_bound")),
                    "provider_reported_requested_output_tokens": int(overflow.get("requested_output_tokens", original_applied)),
                    "applied_max_tokens_before": original_applied,
                    "applied_max_tokens_after": corrected if corrected >= 16 else 0,
                }
                context_retry_history.append(history_row)
                token_budget_public.update({
                    "context_window": context_window,
                    "provider_prompt_token_lower_bound": reported_prompt_tokens if overflow.get("prompt_tokens_are_lower_bound") else 0,
                    "provider_reported_prompt_tokens": reported_prompt_tokens,
                    "prompt_token_count_kind": "lower_bound" if overflow.get("prompt_tokens_are_lower_bound") else "provider_error_exact",
                    "provider_reported_requested_output_tokens": overflow.get("requested_output_tokens", original_applied),
                    "original_applied_max_tokens": token_budget_public.get("original_applied_max_tokens", original_applied),
                    "correction_source": "provider_http_400_context_window",
                    "context_retry_history": list(context_retry_history),
                    "retry_count": len(context_retry_history),
                })
                retry_allowed = len(context_retry_history) <= max_context_retries
                if retry_allowed and corrected >= 16 and corrected < original_applied:
                    if is_ollama_native:
                        payload["options"]["num_predict"] = corrected
                    else:
                        payload["max_tokens"] = corrected
                    token_budget_public.update({
                        "applied_max_tokens": corrected,
                        "adjusted": True,
                        "fits": True,
                        "policy": "provider_context_retry",
                    })
                    continue

                token_budget_public.update({
                    "fits": False,
                    "policy": "provider_context_retry_exhausted" if len(context_retry_history) > max_context_retries else "provider_context_overflow_blocked",
                })
                setattr(exc, "token_budget", token_budget_public)
                setattr(exc, "error_detail", detail)
                raise

        if is_ollama_native:
            raw_text = str(((body.get("message") or {}).get("content")) or "")
            finish_reason = str(body.get("done_reason") or ("stop" if body.get("done") else ""))
            prompt_tokens = int(body.get("prompt_eval_count", 0) or 0)
            completion_tokens = int(body.get("eval_count", 0) or 0)
            usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            }
        else:
            choice = body["choices"][0]
            raw_text = str(choice["message"]["content"] or "")
            finish_reason = str(choice.get("finish_reason") or "")
            usage = {str(k): int(v) for k, v in (body.get("usage") or {}).items() if isinstance(v, int)}
        if response_format or preserve_raw:
            text = raw_text.strip()
            normalized = False
        else:
            text, normalized = _normalize_generated_text(raw_text, stop=stop, max_output_chars=max_output_chars)
        if len(text.strip()) < 8:
            raise ValueError("empty_or_too_short_model_response")

        if int(usage.get("prompt_tokens", 0) or 0) > 0:
            token_budget_public["actual_prompt_tokens"] = int(usage["prompt_tokens"])
            token_budget_public["prompt_token_count_kind"] = "provider_usage_exact"
        return LLMResponse(
            text=text,
            provider=self.name,
            model=self.model,
            usage=usage,
            finish_reason=finish_reason,
            normalized=normalized,
            gateway_upstream=gateway_upstream,
            gateway_failover_count=gateway_failover_count,
            selection_mode=self.selection_mode,
            selection_name=self.selection_name,
            actual_ai=gateway_upstream or self.selection_name,
            strict_mode=self.strict_errors,
            token_budget=token_budget_public,
            structured_output={
                "requested": bool(response_format),
                "provider_schema_enforcement_requested": bool(response_format),
                "transport": structured_transport,
                "raw_output_preserved": bool(response_format or preserve_raw),
                "raw_chat_mode": bool(preserve_raw),
                "compatibility_profile": XGRAMMAR_COMMON_SUBSET_PROFILE if response_format else "",
                "schema_preflight_valid": True if response_format else None,
                "schema_preflight_issues": [],
            },
        )

    def _failure_generation(
        self,
        *,
        token_budget: dict[str, Any] | None = None,
        http_status: int = 0,
        detail: str = "",
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        classification = _schema_failure_details(detail) if response_format else {
            "failure_class": "provider_http_error",
            "unsupported_keywords": [],
        }
        failure_class = str(classification["failure_class"])
        unsupported_keywords = list(classification["unsupported_keywords"])
        return {
            "provider": self.name,
            "model": self.model,
            "usage": {},
            "fallback_used": False,
            "fallback_reason": "",
            "finish_reason": "",
            "gateway_upstream": "",
            "gateway_failover_count": 0,
            "selection_mode": self.selection_mode,
            "selection_name": self.selection_name,
            "actual_ai": self.selection_name,
            "strict_mode": self.strict_errors,
            "token_budget": token_budget or {},
            "http_status": http_status,
            "blocked": True,
            "blocked_reason": detail[:1200],
            "format_contract": {"valid": None},
            "structured_output": {
                "requested": bool(response_format),
                "provider_schema_enforcement_requested": bool(response_format),
                "capability_unsupported": bool(
                    response_format and (failure_class == "schema_unsupported" or http_status in {404, 415, 422})
                ),
                "failure_class": failure_class,
                "unsupported_keywords": unsupported_keywords,
                "compatibility_profile": XGRAMMAR_COMMON_SUBSET_PROFILE if response_format else "",
                "schema_preflight_valid": False if failure_class == "schema_unsupported" else None,
            },
        }

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        fallback_text: str,
        temperature: float = 0.2,
        max_tokens: int = 512,
        top_p: float = 0.9,
        frequency_penalty: float = 0.2,
        stop: list[str] | None = None,
        max_output_chars: int = 6000,
        response_format: dict[str, Any] | None = None,
        conversation_history: list[dict[str, str]] | None = None,
        preserve_raw: bool = False,
    ) -> LLMResponse:
        try:
            return await asyncio.to_thread(
                self._request,
                system_prompt,
                user_prompt,
                temperature,
                max_tokens=max_tokens,
                top_p=top_p,
                frequency_penalty=frequency_penalty,
                stop=stop,
                max_output_chars=max_output_chars,
                response_format=response_format,
                conversation_history=conversation_history,
                preserve_raw=preserve_raw,
            )
        except urllib.error.HTTPError as exc:
            detail = _read_http_error_detail(exc)[:1200] or str(exc)
            if self.strict_errors:
                generation = self._failure_generation(
                    token_budget=getattr(exc, "token_budget", None),
                    http_status=int(exc.code),
                    detail=detail,
                    response_format=response_format,
                )
                structured = generation.get("structured_output") or {}
                if structured.get("failure_class") == "schema_unsupported":
                    keywords = ",".join(structured.get("unsupported_keywords") or []) or "unknown_keyword"
                    error = RuntimeError(
                        f"strict_ai_request_blocked:{self.selection_name}:schema_unsupported:{keywords}"
                    )
                else:
                    error = RuntimeError(
                        f"strict_ai_request_blocked:{self.selection_name}:HTTP {exc.code}: {detail}"
                    )
                setattr(error, "generation", generation)
                raise error from exc
            return LLMResponse(
                text=fallback_text,
                provider=self.name,
                model=self.model,
                usage={"completion_tokens": _completion_token_estimate(fallback_text)},
                fallback_used=True,
                fallback_reason=f"HTTPError {exc.code}: {detail}",
                selection_mode=self.selection_mode,
                selection_name=self.selection_name,
                actual_ai=self.selection_name,
                strict_mode=False,
                token_budget=getattr(exc, "token_budget", None),
            )
        except StructuredSchemaUnsupportedError as exc:
            if self.strict_errors:
                detail = f"schema_unsupported:{','.join(exc.issues)}"
                error = RuntimeError(f"strict_ai_request_blocked:{self.selection_name}:{detail}")
                generation = self._failure_generation(
                    token_budget=getattr(exc, "token_budget", None),
                    detail=detail,
                    response_format=response_format,
                )
                structured = generation.get("structured_output") or {}
                structured.update({
                    "failure_class": "schema_unsupported",
                    "unsupported_keywords": list(exc.issues),
                    "schema_preflight_valid": False,
                    "schema_preflight_issues": list(exc.issues),
                })
                setattr(error, "generation", generation)
                raise error from exc
            raise
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError, urllib.error.URLError, TimeoutError) as exc:
            if self.strict_errors:
                error = RuntimeError(
                    f"strict_ai_request_blocked:{self.selection_name}:{type(exc).__name__}: {exc}"
                )
                setattr(error, "generation", self._failure_generation(
                    token_budget=getattr(exc, "token_budget", None),
                    detail=f"{type(exc).__name__}: {exc}",
                    response_format=response_format,
                ))
                raise error from exc
            return LLMResponse(
                text=fallback_text,
                provider=self.name,
                model=self.model,
                usage={"completion_tokens": _completion_token_estimate(fallback_text)},
                fallback_used=True,
                fallback_reason=f"{type(exc).__name__}: {exc}",
                selection_mode=self.selection_mode,
                selection_name=self.selection_name,
                actual_ai=self.selection_name,
                strict_mode=False,
            )

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "ready": bool(self.base_url and self.model),
            "mode": "strict_direct" if self.strict_errors else "gateway_or_compatible",
            "selection_mode": self.selection_mode,
            "selection_name": self.selection_name,
            "strict_errors": self.strict_errors,
            "base_url": self.base_url,
            "model": self.model,
            "timeout_seconds": self.timeout_seconds,
            "secret_source": "environment",
            "token_budgeting": "dynamic_context_aware_with_provider_retry",
            "provider_context_retry_enabled": True,
            "context_window_cached": self._context_window,
            "context_window_source": self._context_window_source,
        }


def build_llm_provider() -> LLMProvider:
    provider = os.getenv("LLM_PROVIDER", "deterministic").strip().lower()
    if provider in {"openai", "openai_compatible", "vllm", "tgi"}:
        base_url = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8000/v1").rstrip("/")
        model = os.getenv("LLM_MODEL", "local-model")
        is_gateway = model.casefold() == "sales-local" or base_url.endswith(":8080/v1")
        return OpenAICompatibleLLMProvider(
            base_url=base_url,
            api_key=os.getenv("LLM_API_KEY", ""),
            model=model,
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "300")),
            strict_errors=not is_gateway,
            selection_mode="gateway_router" if is_gateway else "strict_direct",
            selection_name="Local Gateway 8080" if is_gateway else model,
        )
    return DeterministicLLMProvider()


def probe_openai_compatible(*, base_url: str, api_key: str, model: str, timeout_seconds: float = 20.0) -> dict[str, Any]:
    """Strict protocol probe used by the local control UI.

    Unlike ``generate`` this function never falls back silently: connection,
    authentication and response-shape errors are returned to the operator.
    """
    import time

    provider = OpenAICompatibleLLMProvider(base_url, api_key, model, timeout_seconds)
    started = time.perf_counter()
    response = provider._request(
        "You are a connectivity probe. Reply with one short sentence.",
        "Return: LLM adapter is ready.",
        0.0,
        max_tokens=64,
        top_p=1.0,
        frequency_penalty=0.0,
        stop=["<END>"],
        max_output_chars=500,
    )
    return {
        "ok": True,
        "provider": response.provider,
        "model": response.model,
        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        "usage": response.usage,
        "finish_reason": response.finish_reason,
        "response_preview": response.text[:500],
        "gateway_upstream": response.gateway_upstream,
    }
