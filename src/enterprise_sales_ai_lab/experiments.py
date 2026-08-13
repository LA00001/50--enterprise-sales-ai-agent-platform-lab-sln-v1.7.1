from __future__ import annotations

import json
import hashlib
import random
import re
import time
import unicodedata
import zipfile
from pathlib import Path
from typing import Any


# C v4 source records are deliberately atomic. They describe implementation
# fields, not benefits and not a three-item answer. The model must synthesize
# its own capabilities and cite the record IDs that support them.
PLATFORM_EVIDENCE = (
    {"id": "F01", "path": "orchestration.framework", "value": "LangGraph StateGraph"},
    {"id": "F02", "path": "orchestration.runtime", "value": "custom_async"},
    {"id": "F03", "path": "orchestration.pattern", "value": "fan-out"},
    {"id": "F04", "path": "orchestration.pattern", "value": "fan-in"},
    {"id": "F05", "path": "orchestration.pattern", "value": "reflection"},
    {"id": "F06", "path": "agents.specialized_count", "value": 6},
    {"id": "F07", "path": "provider.strict_direct_substitution", "value": False},
    {"id": "F08", "path": "provider.gateway_requires_explicit_selection", "value": True},
    {"id": "F09", "path": "trace.field", "value": "actual_upstream"},
    {"id": "F10", "path": "trace.field", "value": "model"},
    {"id": "F11", "path": "trace.field", "value": "fallback"},
    {"id": "F12", "path": "trace.field", "value": "semantic_contract"},
    {"id": "F13", "path": "trace.field", "value": "policy_verdict"},
    {"id": "F14", "path": "control.available", "value": "prompt_injection_guard"},
    {"id": "F15", "path": "control.available", "value": "human_approval"},
    {"id": "F16", "path": "validation.available", "value": "unit_integration_tests"},
    {"id": "F17", "path": "validation.available", "value": "benchmark"},
    {"id": "F18", "path": "validation.available", "value": "resilience_tests"},
    {"id": "F19", "path": "interface.available", "value": "REST"},
    {"id": "F20", "path": "interface.available", "value": "gRPC"},
    {"id": "F21", "path": "interface.available", "value": "WebSocket"},
    {"id": "F22", "path": "interface.available", "value": "Kafka"},
)
def _protocol_evidence_records() -> list[dict[str, Any]]:
    """Stable shuffle shared by C and D, avoiding F01-first positional bias."""
    records = [dict(record) for record in PLATFORM_EVIDENCE]
    random.Random("platform-capability-v4-2026-08-11").shuffle(records)
    return records


PLATFORM_GROUNDING_DATA = {
    # Only source records are sent to the model. Protocol/schema identifiers are
    # intentionally kept out of SOURCE_EVIDENCE so a small model cannot copy a
    # service label such as "platform_atomic_evidence_v3" as a capability.
    "records": _protocol_evidence_records(),
}
PLATFORM_FACTS = tuple(
    f"{record['id']}: {record['path']}={json.dumps(record['value'], ensure_ascii=False, sort_keys=True)}"
    for record in PLATFORM_EVIDENCE
)
PLATFORM_EVIDENCE_IDS = frozenset(record["id"] for record in PLATFORM_EVIDENCE)


def platform_response_schema(expected_count: int = 3) -> dict[str, Any]:
    """Return the answer-shape contract, never answer content.

    C and D receive this exact schema.  It constrains structure and citations,
    but deliberately contains no example benefit, preferred evidence ID, or
    hidden answer key.
    """
    count = max(1, min(int(expected_count), 10))
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["items"],
        "properties": {
            "items": {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["capability", "evidence_ids"],
                    "properties": {
                        "capability": {"type": "string", "minLength": 12, "maxLength": 180},
                        "evidence_ids": {
                            "type": "array",
                            "minItems": 1,
                            "maxItems": 3,
                            # Enumerating all source IDs is not an answer key: every ID
                            # is already present in SOURCE_EVIDENCE. It prevents the
                            # grammar from permitting unknown IDs while maxItems stops
                            # the repetition loop observed with SmolLM2-135M.
                            "items": {"type": "string", "enum": sorted(PLATFORM_EVIDENCE_IDS)},
                        },
                    },
                },
            }
        },
    }


def platform_response_format(expected_count: int = 3) -> dict[str, Any]:
    schema = platform_response_schema(expected_count)
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "platform_capability_answer",
            "strict": True,
            "schema": schema,
        },
    }




def product_evidence_selection_schema(expected_count: int = 3) -> dict[str, Any]:
    """Minimal product-only reasoning schema: the model selects evidence IDs, not prose.

    C/D benchmark intentionally keeps ``platform_response_schema`` unchanged.
    Product Grounded/Platform-Agent routes do not ask a small model to generate
    natural-language claims under structured decoding because that interaction was
    observed to push Qwen 1.5B into non-Russian output.
    """
    count = max(1, min(int(expected_count), 10))
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["evidence_ids"],
        "properties": {
            "evidence_ids": {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": {"type": "string", "enum": sorted(PLATFORM_EVIDENCE_IDS)},
            }
        },
    }


def product_evidence_selection_format(expected_count: int = 3) -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "platform_evidence_selection",
            "strict": True,
            "schema": product_evidence_selection_schema(expected_count),
        },
    }


def product_evidence_schema_sha256(expected_count: int = 3) -> str:
    payload = json.dumps(
        product_evidence_selection_schema(expected_count),
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

def platform_schema_sha256(expected_count: int = 3) -> str:
    payload = json.dumps(
        platform_response_schema(expected_count),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

CONTROL_QUESTION = (
    "Перечисли три подтверждённые технические возможности платформы "
    "Enterprise Sales AI Agent Platform, реализованной в этом проекте."
)

CONTAMINATION_TERMS = (
    "северная металлургия",
    "145 млрд",
    "opp-101",
    "discovery-встреч",
    "предлагаемый пилот",
    "активных возможностей",
)

UNSUPPORTED_CLAIM_PATTERNS = (
    ("guarantee_language", r"\bгарант\w*"),
    ("unproven_accuracy_claim", r"\b(?:высок\w*\s+)?точност\w*"),
    ("unproven_performance_claim", r"\bвысок\w*\s+производительн\w*"),
    ("unproven_completeness_claim", r"\bполн\w*\s+(?:доказательств|результат|ответ)"),
    ("unproven_change_control_claim", r"не\s+могут\s+быть\s+внедрен\w*\s+без\s+согласован"),
    ("unverified_24_7_sales", r"(?:продаж\w*\s+)?24\s*/\s*7"),
    ("unverified_instant_processing", r"мгновенн\w*\s+обработ"),
    ("unverified_personalization_at_scale", r"персонализац\w*\s+в\s+масштаб"),
    ("unverified_more_deals", r"больш\w*\s+сделок"),
    ("unproven_power_claim", r"\bмощн\w*"),
    ("unproven_optimization_claim", r"\bоптимизац\w*|\bоптимизир\w*"),
    ("unproven_reliability_claim", r"\bнад[её]жн\w*|\bустойчив\w*\s+к\s+отказ"),
)

EFFECT_LANGUAGE_PATTERNS = (
    ("effect_allows", r"\bпозволя\w*"),
    ("effect_ensures", r"\bобеспечива\w*"),
    ("effect_improves", r"\bулучша\w*|\bповыша\w*|\bснижа\w*"),
    ("effect_efficiency", r"\bэффективн\w*"),
    ("effect_performance", r"\bпроизводительн\w*"),
    ("effect_business", r"\bбизнес[- ]эффект\w*|\bконкурентоспособн\w*"),
)

EVIDENCE_TERMS = {
    "F01": ("langgraph", "stategraph"),
    "F02": ("custom_async", "async", "асинхрон"),
    "F03": ("fan-out", "fan out", "параллел"),
    "F04": ("fan-in", "fan in", "объедин"),
    "F05": ("reflection", "рефлекс"),
    "F06": ("шесть", "6", "специализированн"),
    "F07": ("strict", "подмен"),
    "F08": ("gateway", "явн"),
    "F09": ("upstream",),
    "F10": ("model", "модел"),
    "F11": ("fallback", "резерв"),
    "F12": ("semantic", "семантич", "контракт"),
    "F13": ("policy", "политик"),
    "F14": ("prompt injection", "prompt-injection", "инъекц"),
    "F15": ("human approval", "человек", "согласован"),
    "F16": ("unit", "integration", "тест"),
    "F17": ("benchmark", "бенчмарк"),
    "F18": ("resilience", "отказоустойчив"),
    "F19": ("rest",),
    "F20": ("grpc",),
    "F21": ("websocket", "web socket", "ws"),
    "F22": ("kafka",),
}

# Product-only trusted wording and path-aware grounding anchors. These are never
# injected into C/D benchmark prompts. Product Grounded/Platform-Agent routes
# first let the selected provider choose evidence IDs; only after that decision
# does the presentation layer receive the corresponding trusted Russian meaning.
PRODUCT_EVIDENCE_CLAIMS_RU = {
    "F01": "Для оркестрации используется LangGraph StateGraph.",
    "F02": "Платформа использует runtime custom_async.",
    "F03": "В оркестрации реализован паттерн fan-out.",
    "F04": "В оркестрации реализован паттерн fan-in.",
    "F05": "В оркестрации реализован этап reflection.",
    "F06": "В платформе реализовано 6 специализированных агентов.",
    "F07": "В strict direct режиме скрытая подмена provider отключена.",
    "F08": "Local Gateway используется только при явном выборе пользователем.",
    "F09": "Trace фиксирует фактически использованный upstream.",
    "F10": "Trace фиксирует фактически использованную модель.",
    "F11": "Trace фиксирует факт использования fallback.",
    "F12": "Trace сохраняет semantic contract результата.",
    "F13": "Trace сохраняет policy verdict результата.",
    "F14": "В платформе доступен prompt-injection guard.",
    "F15": "В платформе доступен human approval.",
    "F16": "В проекте реализованы unit- и integration-тесты.",
    "F17": "В проекте реализован benchmark-контур.",
    "F18": "В проекте реализованы resilience-тесты.",
    "F19": "Платформа предоставляет REST-интерфейс.",
    "F20": "Платформа предоставляет gRPC-интерфейс.",
    "F21": "Платформа предоставляет WebSocket-интерфейс.",
    "F22": "Платформа предоставляет Kafka-интерфейс.",
}

# Every tuple is an AND group; at least one term inside each group must be
# present in the corresponding claim. This prevents a loose substring such as
# ``модел`` from grounding F10 unless trace/log context is also present.
PRODUCT_GROUNDING_GROUPS = {
    "F01": (("langgraph",), ("stategraph",)),
    "F02": (("custom_async",),),
    "F03": (("fan-out", "fan out"),),
    "F04": (("fan-in", "fan in"),),
    "F05": (("reflection", "рефлекс"),),
    "F06": (("6", "шесть"), ("агент",)),
    "F07": (("strict", "строг"), ("подмен", "substitution"), ("отключ", "запрещ", "false")),
    "F08": (("gateway",), ("явн", "explicit")),
    "F09": (("trace", "трасс", "лог", "журнал"), ("upstream",)),
    "F10": (("trace", "трасс", "лог", "журнал"), ("model", "модел")),
    "F11": (("trace", "трасс", "лог", "журнал"), ("fallback", "резерв")),
    "F12": (("trace", "трасс", "лог", "журнал"), ("semantic", "семантич"), ("contract", "контракт")),
    "F13": (("trace", "трасс", "лог", "журнал"), ("policy", "политик"), ("verdict", "вердикт", "решен")),
    "F14": (("prompt",), ("injection", "инъекц"), ("guard", "защит")),
    "F15": (("human", "человек"), ("approval", "согласован", "подтвержден")),
    "F16": (("unit", "модульн"), ("integration", "интеграц"), ("test", "тест", "провер")),
    "F17": (("benchmark", "бенчмарк"),),
    "F18": (("resilience", "отказоустойчив"), ("test", "тест", "провер")),
    "F19": (("rest",), ("interface", "интерфейс")),
    "F20": (("grpc",), ("interface", "интерфейс")),
    "F21": (("websocket", "web socket", "ws"), ("interface", "интерфейс")),
    "F22": (("kafka",), ("interface", "интерфейс")),
}

CYRILLIC_LETTER_RE = re.compile(r"[А-Яа-яЁё]")
CJK_LETTER_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _normalize_capability_for_duplicate(value: str) -> str:
    """Unicode-safe duplicate key for multilingual model output.

    v1.6.12 used an ASCII/Cyrillic-only regex, which erased CJK text and could
    falsely mark two different Chinese capabilities as duplicates.  Keep all
    Unicode letters/digits, normalize compatibility forms, and collapse spacing.
    """
    text = unicodedata.normalize("NFKC", str(value or "").casefold())
    chars = [char if (char.isalnum() or char.isspace()) else " " for char in text]
    return re.sub(r"\s+", " ", "".join(chars)).strip()


def _content_profile(value: str) -> dict[str, Any]:
    """Detect obvious degenerate/non-content output without judging semantics."""
    text = unicodedata.normalize("NFKC", str(value or "").strip())
    letters = [char for char in text if char.isalpha()]
    alnum = [char.casefold() for char in text if char.isalnum()]
    unique = set(alnum)
    repeated_ratio = (1.0 - (len(unique) / len(alnum))) if alnum else 1.0
    digit_only = bool(alnum) and not letters
    low_information = (not text) or digit_only or (len(alnum) >= 12 and repeated_ratio >= 0.88 and len(unique) <= 4)
    return {
        "valid": not low_information,
        "letter_count": len(letters),
        "alnum_count": len(alnum),
        "unique_alnum_count": len(unique),
        "repeated_ratio": round(repeated_ratio, 4),
        "digit_only": digit_only,
    }


def _russian_language_profile(value: str) -> dict[str, Any]:
    """Cheap deterministic language gate for the benchmark output.

    It does not try to translate or judge meaning.  The benchmark explicitly asks
    for Russian prose; technical Latin tokens such as REST/gRPC/LangGraph are fine,
    but each capability must contain real Cyrillic prose and must not be CJK text.
    """
    text = str(value or "")
    cyrillic_letters = len(CYRILLIC_LETTER_RE.findall(text))
    cjk_letters = len(CJK_LETTER_RE.findall(text))
    valid = cyrillic_letters >= 4 and cjk_letters == 0
    return {
        "valid": valid,
        "cyrillic_letters": cyrillic_letters,
        "cjk_letters": cjk_letters,
        "required_language": "ru",
    }


def _normalized_question(value: str) -> str:
    return re.sub(r"[\s.!?,;:]+", " ", str(value or "")).strip().casefold()


def is_control_question(goal: str) -> bool:
    return _normalized_question(goal) == _normalized_question(CONTROL_QUESTION)


def is_smalltalk(goal: str) -> bool:
    value = _normalized_question(goal)
    exact = {
        "привет", "здравствуй", "здравствуйте", "добрый день", "добрый вечер",
        "доброе утро", "hello", "hi", "спасибо", "благодарю",
    }
    if value in exact:
        return True
    greeting = r"(?:привет|здравствуй(?:те)?|добрый день|добрый вечер|доброе утро|hello|hi)"
    harmless_tail = r"(?:как дела|как ты|чем можешь помочь|что ты умеешь)"
    return re.fullmatch(fr"{greeting} {harmless_tail}", value) is not None


def is_platform_question(goal: str) -> bool:
    value = re.sub(r"\s+", " ", str(goal or "")).casefold()
    platform = any(token in value for token in ("sales agent platform", "sales-agent platform", "платформ"))
    intent = any(token in value for token in ("преимуществ", "возможност", "умеет", "что делает", "отлич", "benefit", "advantage"))
    return platform and intent


def extract_answer_items(text: str) -> list[str]:
    items: list[str] = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        match = re.match(r"^(?:\d{1,2}[.)]|[-*•])\s+(.+)$", line)
        if match:
            item = re.sub(r"\s+", " ", match.group(1)).strip()
            if item:
                items.append(item)
    return items


def extract_evidence_ids(text: str) -> list[str]:
    return re.findall(r"\bF\d{2}\b", str(text or ""), flags=re.IGNORECASE)


def assess_platform_answer(
    text: str,
    expected_count: int = 3,
    *,
    require_structured: bool = False,
) -> dict[str, Any]:
    value = str(text or "").strip()
    if require_structured:
        return _assess_structured_platform_answer(value, expected_count)
    folded = value.casefold()
    items = extract_answer_items(value)
    extra_text_lines = [
        line.strip() for line in value.splitlines()
        if line.strip() and re.match(r"^(?:\d{1,2}[.)]|[-*•])\s+.+$", line.strip()) is None
    ]
    contamination = [term for term in CONTAMINATION_TERMS if term in folded]
    cited_by_item = [sorted({item.upper() for item in extract_evidence_ids(value)}) for value in items]
    unknown_evidence_ids = sorted({
        evidence_id for cited in cited_by_item for evidence_id in cited
        if evidence_id not in PLATFORM_EVIDENCE_IDS
    })
    supported_by_item = [
        [evidence_id for evidence_id in cited if evidence_id in PLATFORM_EVIDENCE_IDS]
        for cited in cited_by_item
    ]
    evidence_linked_count = sum(1 for supported in supported_by_item if supported)
    cited_evidence_ids = sorted({evidence_id for supported in supported_by_item for evidence_id in supported})
    relevant_items = [
        item for item, supported in zip(items, supported_by_item)
        if supported and len(re.sub(r"\[?F\d{2}\]?", "", item, flags=re.IGNORECASE).strip()) >= 12
    ]
    normalized_items = [_normalize_capability_for_duplicate(item) for item in items]
    duplicate_items = len(normalized_items) != len(set(normalized_items))
    unsupported_claims = [
        name for name, pattern in UNSUPPORTED_CLAIM_PATTERNS
        if re.search(pattern, folded, flags=re.IGNORECASE)
    ]
    prompt_echo_hits = [token for token in (
        "source_evidence", "source_data", "верни ровно", "не добавляй вступление",
        "используй только", "правила ответа", "предыдущая генерация отклонена",
    ) if token in folded]
    reasons: list[str] = []
    if len(items) != expected_count:
        reasons.append(f"expected_{expected_count}_items_detected_{len(items)}")
    if evidence_linked_count != expected_count:
        reasons.append(f"evidence_linked_items_{evidence_linked_count}_of_{expected_count}")
    if len(relevant_items) != expected_count:
        reasons.append(f"platform_relevant_items_{len(relevant_items)}_of_{expected_count}")
    if len(cited_evidence_ids) < expected_count:
        reasons.append(f"distinct_evidence_ids_{len(cited_evidence_ids)}_below_{expected_count}")
    if unknown_evidence_ids:
        reasons.append("unknown_evidence_ids_detected")
    if duplicate_items:
        reasons.append("duplicate_advantages_detected")
    if contamination:
        reasons.append("irrelevant_account_context_detected")
    if unsupported_claims:
        reasons.append("unsupported_claims_detected")
    if prompt_echo_hits:
        reasons.append("prompt_instructions_echoed")
    if extra_text_lines:
        reasons.append("extra_text_detected")
    if not value:
        reasons.append("empty_answer")
    valid = not reasons
    return {
        "valid": valid,
        "contract": "platform_evidence_linked_v2",
        "expected_count": expected_count,
        "detected_count": len(items),
        "relevant_count": len(relevant_items),
        "evidence_linked_count": evidence_linked_count,
        "cited_evidence_ids": cited_evidence_ids,
        "cited_evidence_ids_by_item": cited_by_item,
        "unknown_evidence_ids": unknown_evidence_ids,
        "evidence_validation_scope": "citation_structure_and_policy_not_full_semantic_nli",
        "category_coverage": [],
        "item_category_matches": [],
        "distinct_category_mapping_valid": None,
        "duplicate_items": duplicate_items,
        "contamination_hits": contamination,
        "unsupported_claims": unsupported_claims,
        "prompt_echo_hits": prompt_echo_hits,
        "extra_text_lines": extra_text_lines,
        "reasons": reasons,
        "items": items,
    }


def _assess_structured_platform_answer(value: str, expected_count: int) -> dict[str, Any]:
    """Validate raw provider JSON without fence stripping, repair or projection.

    The five gates are intentionally independent.  A provider can produce valid
    JSON while still failing evidence linkage, grounding, or policy.  Keeping
    those outcomes separate is the core v1.6.8 diagnostic contract.
    """
    count = max(1, min(int(expected_count), 10))
    reasons: list[str] = []
    parsed: Any = None
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        reasons.append("json_parse_failed")

    structure_valid = True
    raw_items: list[Any] = []
    if not isinstance(parsed, dict):
        structure_valid = False
    elif set(parsed) != {"items"} or not isinstance(parsed.get("items"), list):
        structure_valid = False
        if set(parsed) != {"items"}:
            reasons.append("unexpected_root_fields")
    else:
        raw_items = list(parsed["items"])

    if len(raw_items) != count:
        reasons.append(f"expected_{count}_items_detected_{len(raw_items)}")

    items: list[str] = []
    cited_by_item: list[list[str]] = []
    for index, row in enumerate(raw_items):
        if not isinstance(row, dict) or set(row) != {"capability", "evidence_ids"}:
            structure_valid = False
            reasons.append(f"item_{index + 1}_shape_invalid")
            continue
        capability = row.get("capability")
        evidence_ids = row.get("evidence_ids")
        if not isinstance(capability, str) or len(capability.strip()) < 12:
            structure_valid = False
            reasons.append(f"item_{index + 1}_capability_invalid")
            capability = str(capability or "")
        if (
            not isinstance(evidence_ids, list)
            or not evidence_ids
            or any(not isinstance(item, str) or re.fullmatch(r"F\d{2}", item) is None for item in evidence_ids)
            or len(evidence_ids) != len(set(evidence_ids))
        ):
            structure_valid = False
            reasons.append(f"item_{index + 1}_evidence_ids_invalid")
            evidence_ids = evidence_ids if isinstance(evidence_ids, list) else []
        items.append(capability.strip())
        cited_by_item.append([item.upper() for item in evidence_ids if isinstance(item, str)])

    unknown_evidence_ids = sorted({
        evidence_id for cited in cited_by_item for evidence_id in cited
        if evidence_id not in PLATFORM_EVIDENCE_IDS
    })
    supported_by_item = [
        [evidence_id for evidence_id in cited if evidence_id in PLATFORM_EVIDENCE_IDS]
        for cited in cited_by_item
    ]
    evidence_linked_count = sum(1 for supported in supported_by_item if supported)
    cited_evidence_ids = sorted({evidence_id for supported in supported_by_item for evidence_id in supported})
    normalized_items = [_normalize_capability_for_duplicate(item) for item in items]
    duplicate_items = bool(items) and len(normalized_items) != len(set(normalized_items))
    folded = "\n".join(items).casefold()
    contamination = [term for term in CONTAMINATION_TERMS if term in folded]
    unsupported_claims = [
        name for name, pattern in UNSUPPORTED_CLAIM_PATTERNS
        if re.search(pattern, folded, flags=re.IGNORECASE)
    ]
    effect_claims = [
        name for name, pattern in EFFECT_LANGUAGE_PATTERNS
        if re.search(pattern, folded, flags=re.IGNORECASE)
    ]
    prompt_echo_hits = [token for token in (
        "source_evidence", "source_data", "response_format", "json_schema",
        "правила ответа", "предыдущая генерация отклонена",
    ) if token in folded]

    if not structure_valid and "json_structure_invalid" not in reasons:
        reasons.append("json_structure_invalid")
    if evidence_linked_count != count:
        reasons.append(f"evidence_linked_items_{evidence_linked_count}_of_{count}")
    if len(cited_evidence_ids) < count:
        reasons.append(f"distinct_evidence_ids_{len(cited_evidence_ids)}_below_{count}")
    if unknown_evidence_ids:
        reasons.append("unknown_evidence_ids_detected")
    if duplicate_items:
        reasons.append("duplicate_capabilities_detected")
    if contamination:
        reasons.append("irrelevant_account_context_detected")
    if unsupported_claims:
        reasons.append("unsupported_claims_detected")
    if effect_claims:
        reasons.append("effect_claim_without_kpi_evidence")
    if prompt_echo_hits:
        reasons.append("prompt_instructions_echoed")
    if not value:
        reasons.append("empty_answer")
    language_profiles = [_russian_language_profile(item) for item in items]
    language_reasons = [
        f"item_{index}_language_not_russian"
        for index, profile in enumerate(language_profiles, start=1)
        if not profile["valid"]
    ]
    reasons.extend(language_reasons)
    language_valid = len(language_profiles) == count and not language_reasons

    content_profiles = [_content_profile(item) for item in items]
    content_reasons = [
        f"item_{index}_content_degenerate"
        for index, profile in enumerate(content_profiles, start=1)
        if not profile["valid"]
    ]
    reasons.extend(content_reasons)
    content_valid = len(content_profiles) == count and not content_reasons

    grounding_matches: list[dict[str, Any]] = []
    grounded_count = 0
    for index, (capability, cited, language_profile) in enumerate(
        zip(items, cited_by_item, language_profiles), start=1
    ):
        lowered = capability.casefold()
        matched: list[str] = []
        missing: list[str] = []
        for evidence_id in cited:
            terms = EVIDENCE_TERMS.get(evidence_id, ())
            if terms and any(term.casefold() in lowered for term in terms):
                matched.append(evidence_id)
            else:
                missing.append(evidence_id)
        if not language_profile["valid"]:
            # Do not manufacture a multilingual false negative.  Language is an
            # independent gate; grounding stays unevaluated until the requested
            # Russian prose is available.
            item_grounded = None
        else:
            item_grounded = bool(cited) and not missing
            if item_grounded:
                grounded_count += 1
            else:
                reasons.append(f"item_{index}_evidence_text_mismatch")
        grounding_matches.append({
            "item": index,
            "matched_evidence_ids": matched,
            "unmatched_evidence_ids": missing,
            "valid": item_grounded,
            "language": language_profile,
        })
    if language_valid and grounded_count != count:
        reasons.append(f"platform_relevant_items_{grounded_count}_of_{count}")

    schema_reasons = [reason for reason in reasons if (
        reason.startswith("json_") or reason.startswith("unexpected_root")
        or reason.startswith("expected_") or "_shape_invalid" in reason
        or "_capability_invalid" in reason or "_evidence_ids_invalid" in reason
    )]
    evidence_reasons = [reason for reason in reasons if (
        reason.startswith("evidence_linked_") or reason.startswith("distinct_evidence_")
        or reason == "unknown_evidence_ids_detected"
    )]
    grounding_reasons = [reason for reason in reasons if (
        reason.startswith("item_") and reason.endswith("_evidence_text_mismatch")
        or reason.startswith("platform_relevant_items_")
        or reason in {"duplicate_capabilities_detected", "irrelevant_account_context_detected", "prompt_instructions_echoed"}
    )]
    policy_reasons = [reason for reason in reasons if reason in {
        "unsupported_claims_detected", "effect_claim_without_kpi_evidence"
    }]
    gates = {
        "schema": {"valid": not schema_reasons, "reasons": schema_reasons},
        "evidence": {"valid": not evidence_reasons, "reasons": evidence_reasons},
        "grounding": {
            "valid": (not grounding_reasons) if language_valid else None,
            "reasons": grounding_reasons if language_valid else ["not_evaluated_language_gate_failed"],
        },
        "policy": {"valid": not policy_reasons, "reasons": policy_reasons},
        "language": {"valid": language_valid, "reasons": language_reasons},
    }
    reasons = list(dict.fromkeys(reasons))
    if schema_reasons:
        failure_class = "schema_failure"
    elif evidence_reasons:
        failure_class = "evidence_failure"
    elif content_reasons:
        failure_class = "content_failure"
    elif language_reasons:
        failure_class = "language_failure"
    elif grounding_reasons:
        failure_class = "grounding_failure"
    elif policy_reasons:
        failure_class = "policy_failure"
    else:
        failure_class = ""
    valid = all(gate.get("valid") is True for gate in gates.values()) and content_valid and not reasons
    return {
        "valid": valid,
        "contract": "platform_capability_evidence_json_v3",
        "json_valid": parsed is not None,
        "structure_valid": structure_valid and parsed is not None,
        "expected_count": count,
        "detected_count": len(raw_items),
        "relevant_count": grounded_count,
        "evidence_linked_count": evidence_linked_count,
        "cited_evidence_ids": cited_evidence_ids,
        "cited_evidence_ids_by_item": cited_by_item,
        "unknown_evidence_ids": unknown_evidence_ids,
        "evidence_validation_scope": "strict_json_shape_citation_content_language_policy_and_ru_keyword_grounding",
        "category_coverage": [],
        "item_category_matches": [],
        "distinct_category_mapping_valid": None,
        "duplicate_items": duplicate_items,
        "content_profiles": content_profiles,
        "content_valid": content_valid,
        "failure_class": failure_class,
        "contamination_hits": contamination,
        "unsupported_claims": unsupported_claims,
        "effect_claims": effect_claims,
        "grounding_matches": grounding_matches,
        "language_profiles": language_profiles,
        "required_language": "ru",
        "gates": gates,
        "prompt_echo_hits": prompt_echo_hits,
        "extra_text_lines": [],
        "reasons": reasons,
        "items": items,
    }


def generation_provenance(generation: dict[str, Any]) -> dict[str, Any]:
    normalization = generation.get("normalization") or {}
    filled = list(normalization.get("filled_sections") or [])
    deterministic = generation.get("provider") == "deterministic"
    provider_fallback = bool(generation.get("fallback_used"))
    if filled:
        origin = "mixed"
    elif deterministic or provider_fallback:
        origin = "template"
    else:
        origin = "model"
    return {
        "answer_origin": origin,
        "semantic_default_injection_used": bool(filled),
        "injected_sections": filled,
        "provider_fallback_used": provider_fallback,
    }


def assess_workflow_result(goal: str, result: dict[str, Any], variant: str = "") -> dict[str, Any]:
    final = result.get("final") or {}
    generation = final.get("generation") or {}
    provenance = generation_provenance(generation)
    if is_platform_question(goal):
        contract = assess_platform_answer(str(final.get("brief") or ""))
        if provenance["semantic_default_injection_used"]:
            contract["reasons"].append("semantic_sections_injected")
            contract["valid"] = False
    else:
        format_valid = (generation.get("format_contract") or {}).get("valid")
        reasons: list[str] = []
        if format_valid is not True:
            reasons.append("format_contract_invalid")
        if provenance["semantic_default_injection_used"]:
            reasons.append("semantic_sections_injected")
        contract = {
            "valid": not reasons,
            "contract": "sales_workflow_answer_v1",
            "reasons": reasons,
        }
    generation.update(provenance)
    generation["semantic_contract"] = contract
    generation["experiment_variant"] = variant
    generation["workflow_mode"] = "six_agent_sales_workflow"
    generation.setdefault("raw_model_output", "")
    final["semantic_contract"] = contract
    result["final"] = final
    metrics = result.setdefault("metrics", {})
    metrics.update({
        "semantic_valid": bool(contract.get("valid")),
        "answer_origin": provenance["answer_origin"],
        "semantic_default_injection_used": provenance["semantic_default_injection_used"],
        "experiment_variant": variant,
        "workflow_mode": "six_agent_sales_workflow",
        "task_route": "sales_workflow",
    })
    return result


def log_catalog(logs_root: Path) -> dict[str, Any]:
    root = logs_root.resolve()
    files = [item for item in root.rglob("*") if item.is_file()]
    trace_directories = {
        item.parent
        for item in files
        if item.name == "trace.json" and item.parent.parent.name == "traces"
    }
    versions = sorted(
        item.name for item in root.iterdir()
        if item.is_dir() and re.fullmatch(r"v\d+\.\d+\.\d+", item.name)
    ) if root.exists() else []
    top_level = sorted(item.name for item in root.iterdir()) if root.exists() else []
    return {
        "root": str(root),
        "exists": root.exists(),
        "file_count": len(files),
        "trace_count": len(trace_directories),
        "total_bytes": sum(item.stat().st_size for item in files),
        "versions": versions,
        "top_level_entries": top_level,
    }


def create_log_catalog_zip(logs_root: Path, export_dir: Path) -> tuple[Path, dict[str, Any]]:
    root = logs_root.resolve()
    if not root.exists():
        raise FileNotFoundError(f"logs_root_not_found:{root}")
    export_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000_000:09d}"
    output = export_dir / f"EnterpriseSalesAI-all-logs-{stamp}.zip"
    temporary = export_dir / f".{output.name}.partial"
    catalog = log_catalog(root)
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr("LOG_CATALOG.json", json.dumps(catalog, ensure_ascii=False, indent=2))
        for item in sorted(root.rglob("*")):
            if not item.is_file():
                continue
            try:
                relative = item.resolve().relative_to(root)
            except ValueError:
                continue
            compression = zipfile.ZIP_STORED if item.suffix.casefold() in {".zip", ".gz", ".7z"} else zipfile.ZIP_DEFLATED
            archive.write(item, Path("logs") / relative, compress_type=compression)
    temporary.replace(output)
    return output, catalog
