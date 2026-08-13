from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

from .guardrails import PolicyEngine
from .llm import LLMProvider, LLMResponse
from .models import AgentResult
from .resilience import Bulkhead, CircuitBreaker, retry_async
from .tools import ToolRegistry


def _clip(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    clipped = text[:limit].rstrip()
    boundary = max(clipped.rfind("."), clipped.rfind("!"), clipped.rfind("?"), clipped.rfind("\n"))
    return clipped[: boundary + 1].rstrip() if boundary >= int(limit * 0.65) else clipped


def _generation_meta(response: LLMResponse) -> dict[str, Any]:
    return {
        "provider": response.provider,
        "model": response.model,
        "usage": response.usage,
        "fallback_used": response.fallback_used,
        "fallback_reason": response.fallback_reason,
        "finish_reason": response.finish_reason,
        "normalized": response.normalized,
        "gateway_upstream": response.gateway_upstream,
        "gateway_failover_count": response.gateway_failover_count,
        "selection_mode": response.selection_mode,
        "selection_name": response.selection_name,
        "actual_ai": response.actual_ai,
        "strict_mode": response.strict_mode,
        "token_budget": response.token_budget or {},
        # Keep the provider's own words for audit. This is deliberately stored
        # before section normalization/default filling so a reviewer can see
        # whether the visible answer actually came from the selected model.
        "raw_model_output": response.text,
    }


SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "EXECUTIVE BRIEF": ("executive brief", "итоговый brief", "итоговый бриф"),
    "Цель": ("цель", "задача", "цель пилота"),
    "Подтверждённый контекст": (
        "подтверждённый контекст", "подтвержденный контекст", "контекст",
        "исходные данные", "подтверждённые факты", "подтвержденные факты",
    ),
    "Предлагаемый пилот": ("предлагаемый пилот", "предложенный пилот", "пилот", "ai-пилот", "аи-пилот"),
    "Измеримые KPI": ("измеримые kpi", "kpi", "метрики", "измеримые показатели", "критерии успеха"),
    "Риски и ограничения": ("риски и ограничения", "риски", "ограничения"),
    "Следующие шаги": ("следующие шаги", "приоритетные действия", "дальнейшие шаги", "план действий"),
    "Стоимость": ("стоимость", "бюджет", "цена"),
}


def _strip_markdown_wrappers(value: str) -> tuple[str, bool]:
    original = value
    value = re.sub(r"^\s{0,3}#{1,6}\s*", "", value)
    value = re.sub(r"^\s*(?:[-+•]|\d+[.)])\s+", "", value).strip()
    wrappers = (("**", "**"), ("__", "__"), ("*", "*"), ("_", "_"), ("`", "`"))
    changed = True
    while changed and value:
        changed = False
        for left, right in wrappers:
            if value.startswith(left) and value.endswith(right) and len(value) > len(left) + len(right):
                value = value[len(left) : -len(right)].strip()
                changed = True
                break
    return value, value != original


def _heading_key(value: str) -> str:
    value = re.sub(r"[：:]\s*$", "", value).strip()
    return re.sub(r"\s+", " ", value).casefold()


def _normalize_heading_line(raw_line: str) -> tuple[str, bool]:
    original = str(raw_line or "").strip()
    value, decorated = _strip_markdown_wrappers(original)
    return _heading_key(value), decorated or _heading_key(value) != _heading_key(original)


def _is_tail_noise(line: str) -> bool:
    compact = str(line or "").strip()
    return bool(compact) and bool(re.fullmatch(r"(?:[*_`#~\-]\s*){1,12}", compact))


def _parse_structured_text(
    text: str,
    required_sections: list[str],
    *,
    section_defaults: dict[str, str] | None = None,
) -> dict[str, Any]:
    original = str(text or "").replace("\x00", "").strip()
    lines = original.splitlines()
    while lines and (not lines[-1].strip() or _is_tail_noise(lines[-1])):
        lines.pop()
    cleaned = "\n".join(lines).strip()
    trailing_noise_removed = cleaned != original

    canonical_order = [
        "EXECUTIVE BRIEF", "Цель", "Подтверждённый контекст", "Предлагаемый пилот",
        "Измеримые KPI", "Стоимость", "Риски и ограничения", "Следующие шаги",
    ]
    recognized_sections = list(dict.fromkeys([*required_sections, *canonical_order]))
    alias_to_section: dict[str, str] = {}
    for section in recognized_sections:
        aliases = {section, *SECTION_ALIASES.get(section, ())}
        for alias in aliases:
            alias_to_section[_heading_key(alias)] = section

    counts = {section: 0 for section in recognized_sections}
    contents = {section: [] for section in recognized_sections}
    current: str | None = None
    markdown_normalized = False
    alias_normalized = False

    for raw_line in cleaned.splitlines():
        raw = raw_line.rstrip()
        stripped = raw.strip()
        if _is_tail_noise(stripped):
            trailing_noise_removed = True
            continue
        unwrapped, decorated = _strip_markdown_wrappers(stripped)
        label = unwrapped
        inline_content = ""
        colon_match = re.match(r"^(.{1,80}?)[：:]\s*(.*)$", unwrapped)
        if colon_match:
            candidate = _heading_key(colon_match.group(1))
            if candidate in alias_to_section:
                label = colon_match.group(1)
                inline_content = colon_match.group(2).strip()
        key = _heading_key(label)
        section = alias_to_section.get(key)
        if section:
            counts[section] += 1
            current = section
            markdown_normalized = markdown_normalized or decorated
            alias_normalized = alias_normalized or key != _heading_key(section) or bool(colon_match)
            if inline_content and not _is_tail_noise(inline_content):
                contents[section].append(inline_content)
            continue
        if current is not None:
            contents[current].append(raw)

    defaults = section_defaults or {}
    filled_sections: list[str] = []
    for section in recognized_sections:
        content = "\n".join(contents[section]).strip()
        content = re.sub(r"(?:\n\s*){3,}", "\n\n", content)
        contents[section] = [content] if content else []
        if not content and str(defaults.get(section, "")).strip():
            contents[section] = [str(defaults[section]).strip()]
            filled_sections.append(section)
            if counts[section] == 0:
                counts[section] = 1

    empty_sections = [s for s in required_sections if s != "EXECUTIVE BRIEF" and counts[s] > 0 and not "".join(contents[s]).strip()]
    missing_sections = [s for s in required_sections if counts[s] == 0]
    duplicate_sections = [s for s in required_sections if counts[s] > 1]

    rendered: list[str] = []
    render_order = [s for s in canonical_order if s in recognized_sections]
    render_order.extend(s for s in recognized_sections if s not in render_order)
    for section in render_order:
        if counts[section] == 0:
            continue
        rendered.append(section)
        content = "\n".join(contents[section]).strip()
        if content:
            rendered.append(content)
        rendered.append("")
    normalized_text = "\n".join(rendered).strip()
    return {
        "text": normalized_text, "counts": counts,
        "missing_sections": missing_sections, "duplicate_sections": duplicate_sections,
        "empty_sections": empty_sections, "filled_sections": filled_sections,
        "markdown_normalized": markdown_normalized, "alias_normalized": alias_normalized,
        "trailing_noise_removed": trailing_noise_removed, "normalized": normalized_text != original,
    }


def _canonicalize_structured_text(
    text: str,
    required_sections: list[str],
    *,
    section_defaults: dict[str, str] | None = None,
) -> tuple[str, dict[str, Any]]:
    parsed = _parse_structured_text(text, required_sections, section_defaults=section_defaults)
    return parsed["text"], parsed


def _format_contract(
    text: str,
    required_sections: list[str],
    *,
    finish_reason: str = "",
    require_stop: bool = True,
    section_defaults: dict[str, str] | None = None,
) -> dict[str, Any]:
    parsed = _parse_structured_text(text, required_sections, section_defaults=section_defaults)
    normalized_finish_reason = str(finish_reason or "").strip().casefold()
    finish_reason_valid = not require_stop or normalized_finish_reason == "stop"
    structure_valid = not parsed["missing_sections"] and not parsed["duplicate_sections"] and not parsed["empty_sections"]
    return {
        "valid": structure_valid and finish_reason_valid,
        "structure_valid": structure_valid,
        "finish_reason_valid": finish_reason_valid,
        "finish_reason": str(finish_reason or ""),
        "required_finish_reason": "stop" if require_stop else "any",
        "markdown_normalized": parsed["markdown_normalized"],
        "alias_normalized": parsed["alias_normalized"],
        "trailing_noise_removed": parsed["trailing_noise_removed"],
        "required_sections": required_sections,
        "missing_sections": parsed["missing_sections"],
        "duplicate_sections": parsed["duplicate_sections"],
        "empty_sections": parsed["empty_sections"],
        "filled_sections": parsed["filled_sections"],
    }


class BaseAgent:
    name = "base"

    def __init__(self, tools: ToolRegistry, policy: PolicyEngine, bulkhead: Bulkhead, llm: LLMProvider):
        self.tools = tools
        self.policy = policy
        self.bulkhead = bulkhead
        self.llm = llm
        self.breaker = CircuitBreaker()

    async def _tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if not self.breaker.allow():
            raise RuntimeError(f"circuit_open:{name}")
        try:
            value, retries = await retry_async(lambda: self.bulkhead.run(lambda: self.tools.call(name, args)))
            self.breaker.success()
            value["retries"] = retries
            return value
        except Exception:
            self.breaker.failure()
            raise


class AccountResearchAgent(BaseAgent):
    name = "account_research"

    async def run(self, account_id: str, goal: str, **_: Any) -> AgentResult:
        started = time.perf_counter()
        account, opportunities, knowledge = await asyncio.gather(
            self._tool("crm_get_account", {"account_id": account_id}),
            self._tool("crm_list_opportunities", {"account_id": account_id}),
            self._tool("knowledge_search", {"query": goal + " корпоративные продажи потребности клиента", "limit": 4}),
        )
        account_row = account["result"]
        opportunity_rows = opportunities["result"]
        evidence = [{"source": row["id"], "title": row["title"], "score": row["score"]} for row in knowledge["result"]]
        summary = (
            f"{account_row.get('name', 'Неизвестный клиент')}: отрасль {account_row.get('industry', '—')}, "
            f"выручка {account_row.get('revenue_bn_rub', '—')} млрд ₽; активных возможностей: {len(opportunity_rows)}."
        )
        return AgentResult(
            self.name,
            "ok",
            summary,
            {"account": account_row, "opportunities": opportunity_rows},
            evidence,
            [account, opportunities, knowledge],
            (time.perf_counter() - started) * 1000,
        )


class OpportunityScoringAgent(BaseAgent):
    name = "opportunity_scoring"

    async def run(self, account_id: str, **_: Any) -> AgentResult:
        started = time.perf_counter()
        opportunities = await self._tool("crm_list_opportunities", {"account_id": account_id})
        rows = opportunities["result"]
        scored = []
        stage_weight = {"discovery": 0.35, "proposal": 0.6, "negotiation": 0.8, "contract": 0.92}
        for row in rows:
            score = min(0.98, stage_weight.get(row["stage"], 0.25) + row["engagement"] / 200 - row["risk"] / 250)
            scored.append(
                {
                    **row,
                    "win_probability": round(score, 3),
                    "weighted_amount_mln": round(row["amount_mln"] * score, 2),
                }
            )
        scored.sort(key=lambda row: row["weighted_amount_mln"], reverse=True)
        return AgentResult(
            self.name,
            "ok",
            f"Оценено возможностей: {len(scored)}; приоритет — {scored[0]['opportunity_id'] if scored else 'нет'}.",
            {"scored": scored},
            tool_calls=[opportunities],
            latency_ms=(time.perf_counter() - started) * 1000,
        )


class NextBestActionAgent(BaseAgent):
    name = "next_best_action"

    async def run(self, account_id: str, goal: str, **_: Any) -> AgentResult:
        del account_id
        started = time.perf_counter()
        knowledge, slots = await asyncio.gather(
            self._tool("knowledge_search", {"query": goal + " next best action продажи возражения", "limit": 3}),
            self._tool("meeting_slot_demo", {}),
        )
        actions = [
            {"priority": 1, "action": "Подготовить executive brief с подтверждёнными потребностями", "owner": "sales_manager"},
            {"priority": 2, "action": "Провести discovery-встречу по двум основным болям", "owner": "account_executive"},
            {"priority": 3, "action": "Согласовать пилот и измеримые критерии эффекта", "owner": "solution_architect"},
        ]
        evidence = [{"source": row["id"], "title": row["title"], "score": row["score"]} for row in knowledge["result"]]
        return AgentResult(
            self.name,
            "ok",
            "Сформирован план следующих действий с владельцами и контрольными точками.",
            {"actions": actions, "meeting_slots": slots["result"]["slots"]},
            evidence,
            [knowledge, slots],
            (time.perf_counter() - started) * 1000,
        )


class ProposalAgent(BaseAgent):
    name = "proposal_composer"

    async def run(
        self,
        account_id: str,
        goal: str,
        max_discount_pct: float = 8,
        context: dict[str, Any] | None = None,
        **_: Any,
    ) -> AgentResult:
        started = time.perf_counter()
        context = context or {}
        scored = context.get("opportunity_scoring", {}).get("data", {}).get("scored", [])
        amount = scored[0]["amount_mln"] * 1_000_000 if scored else 25_000_000
        pricing = await self._tool("pricing_simulator", {"amount": amount, "discount_pct": max_discount_pct})

        research = context.get("account_research", {})
        actions = context.get("next_best_action", {}).get("data", {}).get("actions", [])
        risks = context.get("risk_guard", {}).get("data", {}).get("risk_flags", [])
        prompt_context = {
            "account_id": account_id,
            "goal": goal,
            "account_summary": research.get("summary", ""),
            "top_opportunities": [
                {
                    "opportunity_id": row.get("opportunity_id"),
                    "stage": row.get("stage"),
                    "amount_mln": row.get("amount_mln"),
                    "win_probability": row.get("win_probability"),
                    "weighted_amount_mln": row.get("weighted_amount_mln"),
                }
                for row in scored[:2]
            ],
            "next_actions": actions[:3],
            "risk_flags": risks,
            "pricing": pricing["result"],
            "max_discount_pct": max_discount_pct,
        }
        fallback = (
            f"ПРЕДЛОЖЕНИЕ ДЛЯ {account_id}\n\n"
            f"Цель\n{goal}\n\n"
            "Пилот\nУправляемая проверка гипотезы с evidence-based отчётом и контролем человека.\n\n"
            "KPI\nЗафиксировать baseline, срок измерения и целевое изменение до запуска пилота.\n\n"
            f"Стоимость\n{pricing['result']['net_amount']:,.0f} ₽ после скидки {max_discount_pct}%.\n\n"
            "Ограничения\nКоммерческие обязательства вступают в силу только после согласования человеком."
        )
        response = await self.llm.generate(
            system_prompt=(
                "Ты корпоративный AI-агент по подготовке коммерческого предложения. Используй только переданные факты. "
                "Не выдумывай цифры, сроки, клиентов, гарантии или KPI. Если числовой target не подтверждён, прямо укажи, "
                "что baseline и target требуется согласовать. Не принимай юридически значимых решений. "
                "Верни plain text на русском языке без Markdown-заголовков: не используй #, **, __ или обратные кавычки "
                "в заголовках. Каждый заголовок выведи ровно один раз отдельной строкой и строго в таком порядке: "
                "Цель; Пилот; KPI; Стоимость; Ограничения. После каждого заголовка дай 1–3 коротких предложения. "
                "Не повторяй разделы, предложения и списки. Максимум 240 слов. Заверши маркером <END>."
            ),
            user_prompt=json.dumps(prompt_context, ensure_ascii=False, separators=(",", ":")),
            fallback_text=fallback,
            temperature=0.1,
            max_tokens=360,
            top_p=0.85,
            frequency_penalty=0.35,
            stop=["<END>"],
            max_output_chars=3200,
        )
        proposal_sections = ["Цель", "Предлагаемый пилот", "Измеримые KPI", "Стоимость", "Риски и ограничения"]
        proposal_defaults = {
            "Цель": goal,
            "Предлагаемый пилот": "Провести ограниченный AI-пилот с evidence-based отчётом и контролем человека.",
            "Измеримые KPI": "До запуска согласовать baseline, target, источник данных и период измерения.",
            "Стоимость": f"{pricing['result']['net_amount']:,.0f} ₽ после скидки {max_discount_pct}%.",
            "Риски и ограничения": "Коммерческие обязательства вступают в силу только после согласования человеком.",
        }
        normalized_draft, normalization = _canonicalize_structured_text(response.text, proposal_sections, section_defaults=proposal_defaults)
        generation = _generation_meta(response)
        generation["normalized"] = bool(generation["normalized"] or normalization["normalized"])
        generation["normalization"] = {
            "filled_sections": normalization["filled_sections"],
            "alias_normalized": normalization["alias_normalized"],
            "trailing_noise_removed": normalization["trailing_noise_removed"],
        }
        generation["format_contract"] = _format_contract(normalized_draft, proposal_sections, finish_reason=response.finish_reason)
        return AgentResult(
            self.name,
            "ok",
            "Сформирован проверяемый черновик предложения.",
            {"draft": normalized_draft, "pricing": pricing["result"], "generation": generation},
            tool_calls=[pricing],
            latency_ms=(time.perf_counter() - started) * 1000,
        )


class RiskGuardAgent(BaseAgent):
    name = "risk_guard"

    async def run(self, goal: str, max_discount_pct: float = 8, context: dict[str, Any] | None = None, **_: Any) -> AgentResult:
        del context
        started = time.perf_counter()
        input_verdict = self.policy.inspect_input(goal)
        risks = []
        if not input_verdict["allowed"]:
            risks.append("prompt_injection")
        if max_discount_pct > 10:
            risks.append("discount_above_delegated_limit")
        rules = await self._tool("compliance_rules", {})
        return AgentResult(
            self.name,
            "ok" if not risks else "review",
            "Риски не обнаружены." if not risks else "Требуется ручная проверка: " + ", ".join(risks),
            {"risk_flags": risks, "input_guard": input_verdict, "rules": rules["result"]},
            tool_calls=[rules],
            latency_ms=(time.perf_counter() - started) * 1000,
        )


class ManagerAgent(BaseAgent):
    name = "sales_manager"

    async def run(
        self,
        goal: str,
        max_discount_pct: float = 8,
        context: dict[str, Any] | None = None,
        **_: Any,
    ) -> AgentResult:
        started = time.perf_counter()
        context = context or {}
        evidence: list[dict[str, Any]] = []
        tools: list[dict[str, Any]] = []
        for result in context.values():
            evidence.extend(result.get("evidence", []))
            tools.extend(result.get("tool_calls", []))

        research = context.get("account_research", {}).get("summary", "")
        proposal = context.get("proposal_composer", {}).get("data", {}).get("draft", "")
        risks = context.get("risk_guard", {}).get("data", {}).get("risk_flags", [])
        actions = context.get("next_best_action", {}).get("data", {}).get("actions", [])
        slots = context.get("next_best_action", {}).get("data", {}).get("meeting_slots", [])
        scored = context.get("opportunity_scoring", {}).get("data", {}).get("scored", [])
        unique_evidence = []
        seen_sources = set()
        for item in evidence:
            source = str(item.get("source", ""))
            if source and source not in seen_sources:
                seen_sources.add(source)
                unique_evidence.append({"source": source, "title": item.get("title", ""), "score": item.get("score")})

        manager_context = {
            "goal": goal,
            "account_summary": research,
            "proposal_draft": _clip(proposal, 2800),
            "top_opportunity": (
                {
                    "opportunity_id": scored[0].get("opportunity_id"),
                    "stage": scored[0].get("stage"),
                    "amount_mln": scored[0].get("amount_mln"),
                    "win_probability": scored[0].get("win_probability"),
                }
                if scored
                else None
            ),
            "risk_flags": risks,
            "next_actions": actions[:3],
            "meeting_slots": slots[:2],
            "evidence": unique_evidence[:8],
            "max_discount_pct": max_discount_pct,
        }
        fallback = (
            "EXECUTIVE BRIEF\n\n"
            f"Цель\n{goal}\n\n"
            f"Подтверждённый контекст\n{research}\n\n"
            "Предлагаемый пилот\nПровести ограниченный AI-пилот с evidence-based отчётом, контролем человека и измерением согласованных KPI.\n\n"
            "Измеримые KPI\nДо запуска согласовать baseline, целевое изменение, источник данных и период измерения.\n\n"
            f"Риски и ограничения\n{', '.join(risks) if risks else 'Критические риски не выявлены; юридически значимые решения остаются за человеком.'}\n\n"
            "Следующие шаги\nНазначить владельца пилота, подтвердить критерии успеха и согласовать контрольную встречу."
        )
        response = await self.llm.generate(
            system_prompt=(
                "Ты verifier корпоративной агентной системы. Подготовь один executive brief на русском языке. "
                "Используй только переданный контекст, evidence и риски; не добавляй неподтверждённые факты, цифры, "
                "сроки, гарантии или KPI. Если target не подтверждён, укажи, что baseline и target требуется согласовать. "
                "Верни только plain text по указанному шаблону. Не используй #, **, __, обратные кавычки, вводные фразы или заключение вне разделов. "
                "Скопируй заголовки буквально, каждый один раз, отдельной строкой и строго в этом порядке: "
                "EXECUTIVE BRIEF; Цель; Подтверждённый контекст; Предлагаемый пилот; Измеримые KPI; "
                "Риски и ограничения; Следующие шаги. После каждого заголовка дай 1–3 коротких предложения или не более "
                "трёх пунктов. Не повторяй предложения, встречи и списки. Максимум 320 слов. Заверши маркером <END>."
            ),
            user_prompt=json.dumps(manager_context, ensure_ascii=False, separators=(",", ":")),
            fallback_text=fallback,
            temperature=0.05,
            max_tokens=750,
            top_p=0.8,
            frequency_penalty=0.45,
            stop=["<END>"],
            max_output_chars=7000,
        )
        manager_sections = [
            "EXECUTIVE BRIEF", "Цель", "Подтверждённый контекст", "Предлагаемый пилот",
            "Измеримые KPI", "Риски и ограничения", "Следующие шаги",
        ]
        action_lines = [str(item.get("action") or item.get("title") or item) for item in actions[:3]]
        manager_defaults = {
            "Цель": goal,
            "Подтверждённый контекст": research or "Подтверждённых данных недостаточно; требуется уточнение у владельца процесса.",
            "Предлагаемый пилот": "Провести ограниченный AI-пилот с контролем человека и evidence-based отчётом.",
            "Измеримые KPI": "До запуска согласовать baseline, target, источник данных и период измерения.",
            "Риски и ограничения": ", ".join(risks) if risks else "Критические риски не выявлены; юридически значимые решения остаются за человеком.",
            "Следующие шаги": "\n".join(f"{index}. {item}" for index, item in enumerate(action_lines, 1)) if action_lines else "Назначить владельца пилота, подтвердить критерии успеха и согласовать контрольную встречу.",
        }
        normalized_brief, normalization = _canonicalize_structured_text(response.text, manager_sections, section_defaults=manager_defaults)
        verdict = self.policy.inspect_output(normalized_brief, evidence, max_discount_pct, risks)
        generation = _generation_meta(response)
        generation["normalized"] = bool(generation["normalized"] or normalization["normalized"])
        generation["normalization"] = {
            "filled_sections": normalization["filled_sections"],
            "alias_normalized": normalization["alias_normalized"],
            "markdown_normalized": normalization["markdown_normalized"],
            "trailing_noise_removed": normalization["trailing_noise_removed"],
            "section_order_rebuilt": normalization["normalized"],
        }
        generation["format_contract"] = _format_contract(normalized_brief, manager_sections, finish_reason=response.finish_reason)
        return AgentResult(
            self.name,
            "review" if verdict["requires_human_approval"] else "ok",
            "Итоговый brief сформирован и проверен политиками.",
            {"brief": normalized_brief, "policy_verdict": verdict, "generation": generation},
            evidence,
            tools,
            (time.perf_counter() - started) * 1000,
        )
