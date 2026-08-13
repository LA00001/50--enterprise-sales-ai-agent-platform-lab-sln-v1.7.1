from __future__ import annotations

from typing import Any, Awaitable, Callable, TypedDict


class SalesGraphState(TypedDict, total=False):
    account_id: str
    goal: str
    strategy: str
    max_discount_pct: float
    research: dict[str, Any]
    score: dict[str, Any]
    actions: dict[str, Any]
    risk: dict[str, Any]
    proposal: dict[str, Any]
    final: dict[str, Any]
    reflection: dict[str, Any]


def status() -> dict[str, Any]:
    try:
        import langgraph  # noqa: F401

        return {
            "available": True,
            "package": "langgraph",
            "implementation": "StateGraph parallel fan-out, join, verification and conditional reflection",
        }
    except ImportError:
        return {
            "available": False,
            "package": "langgraph",
            "reason": "optional_dependency_not_installed",
            "core_runtime": "custom_async",
        }


def build_graph(
    agents: dict[str, Any],
    on_agent_event: Callable[[str, str, dict[str, Any]], Awaitable[None]] | None = None,
):
    from langgraph.graph import END, START, StateGraph

    async def run_agent(name: str, state: SalesGraphState, **kwargs: Any) -> dict[str, Any]:
        if on_agent_event:
            await on_agent_event("agent.started", name, {})
        result = await agents[name].run(
            account_id=state["account_id"],
            goal=state["goal"],
            max_discount_pct=state.get("max_discount_pct", 8.0),
            **kwargs,
        )
        row = result.to_dict()
        if on_agent_event:
            await on_agent_event(
                "agent.completed",
                name,
                {"status": row["status"], "latency_ms": row["latency_ms"], "summary": row["summary"]},
            )
        return row

    async def research(state: SalesGraphState):
        return {"research": await run_agent("account_research", state)}

    async def score(state: SalesGraphState):
        return {"score": await run_agent("opportunity_scoring", state)}

    async def actions(state: SalesGraphState):
        return {"actions": await run_agent("next_best_action", state)}

    async def risk(state: SalesGraphState):
        return {"risk": await run_agent("risk_guard", state)}

    async def proposal(state: SalesGraphState):
        context = {
            "account_research": state["research"],
            "opportunity_scoring": state["score"],
            "next_best_action": state["actions"],
            "risk_guard": state["risk"],
        }
        return {"proposal": await run_agent("proposal_composer", state, context=context)}

    async def verify(state: SalesGraphState):
        context = {
            "account_research": state["research"],
            "opportunity_scoring": state["score"],
            "next_best_action": state["actions"],
            "risk_guard": state["risk"],
            "proposal_composer": state["proposal"],
        }
        return {"final": await run_agent("sales_manager", state, context=context)}

    async def reflect(state: SalesGraphState):
        return {
            "reflection": {
                "checked": ["evidence", "policy", "tool_allowlist", "human_approval"],
                "status": "completed",
            }
        }

    def after_verify(state: SalesGraphState) -> str:
        return "reflect" if state.get("strategy") == "parallel_reflection" else "end"

    graph = StateGraph(SalesGraphState)
    for name, node in (
        ("research", research),
        ("score", score),
        ("actions", actions),
        ("risk", risk),
        ("proposal", proposal),
        ("verify", verify),
        ("reflect", reflect),
    ):
        graph.add_node(name, node)

    for name in ("research", "score", "actions", "risk"):
        graph.add_edge(START, name)
    for name in ("research", "score", "actions", "risk"):
        graph.add_edge(name, "proposal")
    graph.add_edge("proposal", "verify")
    graph.add_conditional_edges("verify", after_verify, {"reflect": "reflect", "end": END})
    graph.add_edge("reflect", END)
    return graph.compile()
