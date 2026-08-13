from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

@dataclass(frozen=True)
class Settings:
    root: Path
    data_dir: Path
    web_dir: Path
    home_dir: Path
    version_logs_dir: Path
    runs_dir: Path
    logs_dir: Path
    legacy_runs_dir: Path
    idempotency_path: Path
    eval_dir: Path
    state_dir: Path
    port: int = 8144

    @classmethod
    def load(cls, root: Path | None = None) -> "Settings":
        project_root = (root or PROJECT_ROOT).resolve()
        configured = os.getenv("ENTERPRISE_SALES_AGENT_HOME", "").strip()
        if configured:
            home = Path(configured).expanduser().resolve()
        elif os.name == "nt" and os.getenv("LOCALAPPDATA"):
            home = Path(os.environ["LOCALAPPDATA"]) / "EnterpriseSalesAIAgentLab"
        else:
            home = Path.home() / ".enterprise-sales-ai-agent-lab"
        version_logs = home / "logs" / "v1.7.1"
        settings = cls(
            root=project_root,
            data_dir=project_root / "data",
            web_dir=project_root / "web",
            home_dir=home,
            version_logs_dir=version_logs,
            runs_dir=version_logs / "traces",
            logs_dir=version_logs / "sessions",
            legacy_runs_dir=home / "runs",
            idempotency_path=home / "state" / "idempotency.json",
            eval_dir=home / "evaluations",
            state_dir=home / "state",
            port=int(os.getenv("ENTERPRISE_SALES_AGENT_PORT", "8144")),
        )
        for path in (settings.home_dir, settings.version_logs_dir, settings.runs_dir, settings.logs_dir, settings.eval_dir, settings.state_dir):
            path.mkdir(parents=True, exist_ok=True)
        return settings
