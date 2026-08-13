from __future__ import annotations
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
import uuid

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"

@dataclass
class AgentEvent:
    event_id: str
    run_id: str
    event_type: str
    source: str
    timestamp: str
    payload: dict[str, Any]
    sequence: int = 0
    def to_dict(self) -> dict[str, Any]: return asdict(self)

@dataclass
class AgentResult:
    agent: str
    status: str
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: float = 0.0
    retries: int = 0
    def to_dict(self) -> dict[str, Any]: return asdict(self)

@dataclass
class RunRequest:
    account_id: str
    goal: str
    strategy: str = "parallel_reflection"
    runtime: str = "custom_async"
    idempotency_key: str = ""
    max_discount_pct: float = 8.0
    simulate_failure: str = ""
    workflow_mode: str = "auto"
    experiment_variant: str = ""
    d_provider: str = ""
    eval_case_id: str = ""
    eval_expected_items: int = 0
    experience_mode: str = "auto"
    chat_history: list[dict[str, str]] = field(default_factory=list)
    system_prompt: str = ""
    temperature: float = 0.2
    top_p: float = 0.9
    max_tokens: int = 512
    matrix_provider: str = ""
    matrix_run_id: str = ""
    matrix_cell_id: str = ""

@dataclass
class RunRecord:
    run_id: str
    status: str
    request: dict[str, Any]
    created_at: str
    updated_at: str
    correlation_id: str
    plan: list[dict[str, Any]] = field(default_factory=list)
    agent_results: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    final: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    def to_dict(self) -> dict[str, Any]: return asdict(self)
