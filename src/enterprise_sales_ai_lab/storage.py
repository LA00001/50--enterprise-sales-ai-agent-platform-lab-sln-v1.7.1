from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Protocol

from .models import RunRecord, utc_now


class RunStore(Protocol):
    def create(self, record: RunRecord) -> dict[str, Any]: ...
    def idempotent_run(self, key: str) -> str | None: ...
    def get(self, run_id: str) -> dict[str, Any] | None: ...
    def update(self, run_id: str, **changes: Any) -> dict[str, Any]: ...
    def append_event(self, run_id: str, event: dict[str, Any]) -> dict[str, Any]: ...
    def list(self, limit: int = 50) -> list[dict[str, Any]]: ...
    def status(self) -> dict[str, Any]: ...
    def close(self) -> None: ...


class JsonRunStore:
    """Dependency-free store: one self-contained directory per execution trace."""

    def __init__(self, root: Path, *, legacy_root: Path | None = None, idempotency_path: Path | None = None):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._idempotency_path = idempotency_path or self.root.parent / "trace-index" / "idempotency.json"
        self._idempotency_path.parent.mkdir(parents=True, exist_ok=True)
        self._history_roots: list[Path] = []
        version_catalog = self.root.parent.parent
        if version_catalog.name == "logs" and version_catalog.exists():
            migrated = version_catalog / "legacy" / "traces"
            if legacy_root:
                self._import_legacy(legacy_root, migrated)
            candidates = [migrated, *sorted(version_catalog.glob("v*/traces"))]
            self._history_roots = [
                candidate for candidate in candidates
                if candidate.exists() and candidate.resolve() != self.root.resolve()
            ]
        elif legacy_root:
            self._import_legacy(legacy_root, self.root)

    def _path(self, run_id: str) -> Path:
        return self.root / run_id / "trace.json"

    def _events_path(self, run_id: str) -> Path:
        return self.root / run_id / "events.jsonl"

    @staticmethod
    def _atomic(path: Path, payload: dict[str, Any]):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)

    @staticmethod
    def _atomic_text(path: Path, text: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)

    def _sync_events(self, run_id: str, payload: dict[str, Any]):
        lines = [json.dumps(item, ensure_ascii=False) for item in payload.get("events", [])]
        self._atomic_text(self._events_path(run_id), "\n".join(lines) + ("\n" if lines else ""))

    def _import_legacy(self, legacy_root: Path, target_root: Path):
        """Copy only the pre-versioned ``home/runs`` store into ``logs/legacy``."""
        if not legacy_root.exists():
            return
        sources = list(legacy_root.glob("*/trace.json")) + list(legacy_root.glob("*/run.json"))
        for source in sources:
            run_id = source.parent.name
            target = target_root / run_id / "trace.json"
            if target.exists():
                continue
            payload = self._read_json(source, None)
            if not isinstance(payload, dict):
                continue
            self._atomic(target, payload)
            lines = [json.dumps(item, ensure_ascii=False) for item in payload.get("events", [])]
            self._atomic_text(
                target.parent / "events.jsonl",
                "\n".join(lines) + ("\n" if lines else ""),
            )
        legacy_index = legacy_root / "idempotency.json"
        if legacy_index.exists():
            merged = self._read_json(legacy_index, {})
            merged.update(self._read_json(self._idempotency_path, {}))
            self._atomic(self._idempotency_path, merged)

    def create(self, record: RunRecord) -> dict[str, Any]:
        with self._lock:
            payload = record.to_dict()
            self._atomic(self._path(record.run_id), payload)
            self._sync_events(record.run_id, payload)
            key = str(record.request.get("idempotency_key") or "")
            if key:
                mapping = self._read_json(self._idempotency_path, {})
                mapping[key] = record.run_id
                self._atomic(self._idempotency_path, mapping)
            return payload

    def idempotent_run(self, key: str) -> str | None:
        if not key:
            return None
        with self._lock:
            return self._read_json(self._idempotency_path, {}).get(key)

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            for root in [self.root, *self._history_roots]:
                for name in ("trace.json", "run.json"):
                    path = root / run_id / name
                    if path.exists():
                        return self._read_json(path, None)
            return None

    def update(self, run_id: str, **changes: Any) -> dict[str, Any]:
        with self._lock:
            path = self._path(run_id)
            payload = self._read_json(path, None) if path.exists() else None
            if payload is None:
                raise KeyError(run_id)
            payload.update(changes)
            payload["updated_at"] = utc_now()
            self._atomic(self._path(run_id), payload)
            self._sync_events(run_id, payload)
            return payload

    def append_event(self, run_id: str, event: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            path = self._path(run_id)
            payload = self._read_json(path, None) if path.exists() else None
            if payload is None:
                raise KeyError(run_id)
            event = dict(event)
            event["sequence"] = len(payload.get("events", [])) + 1
            payload.setdefault("events", []).append(event)
            payload["updated_at"] = utc_now()
            self._atomic(self._path(run_id), payload)
            self._sync_events(run_id, payload)
            return event

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        items: dict[str, dict[str, Any]] = {}
        with self._lock:
            for root in [self.root, *self._history_roots]:
                for name in ("trace.json", "run.json"):
                    for path in root.glob(f"*/{name}"):
                        data = self._read_json(path, None)
                        run_id = str((data or {}).get("run_id") or path.parent.name)
                        if data and run_id not in items:
                            items[run_id] = data
        ordered = sorted(
            items.values(),
            key=lambda item: str(item.get("created_at") or item.get("updated_at") or ""),
            reverse=True,
        )
        return ordered[:limit]

    def status(self) -> dict[str, Any]:
        return {
            "backend": "json", "ready": True, "mode": "single_node",
            "path": str(self.root), "layout": "one_trace_per_directory_v2",
            "trace_file": "trace.json", "events_file": "events.jsonl",
            "history_roots": [str(path) for path in self._history_roots],
        }

    def close(self) -> None:
        return None

    @staticmethod
    def _read_json(path: Path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return default


class PostgresRunStore:
    """Cross-process durable store for horizontally scaled API/orchestrator pods."""

    def __init__(self, dsn: str, min_size: int = 1, max_size: int = 8):
        try:
            from psycopg_pool import ConnectionPool
        except ImportError as exc:
            raise RuntimeError("Install psycopg-pool from requirements-enterprise.txt") from exc
        self.dsn = dsn
        self.pool = ConnectionPool(conninfo=dsn, min_size=min_size, max_size=max_size, open=True)

    @staticmethod
    def _payload(value: Any) -> dict[str, Any]:
        if isinstance(value, str):
            return json.loads(value)
        return dict(value)

    def create(self, record: RunRecord) -> dict[str, Any]:
        payload = record.to_dict()
        request = payload["request"]
        with self.pool.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO agent_runs(run_id,status,account_id,correlation_id,idempotency_key,payload,created_at,updated_at)
                    VALUES (%s,%s,%s,%s,NULLIF(%s,''),%s::jsonb,%s,%s)
                    """,
                    (
                        record.run_id,
                        record.status,
                        request["account_id"],
                        record.correlation_id,
                        request.get("idempotency_key", ""),
                        json.dumps(payload, ensure_ascii=False),
                        record.created_at,
                        record.updated_at,
                    ),
                )
            connection.commit()
        return payload

    def idempotent_run(self, key: str) -> str | None:
        if not key:
            return None
        with self.pool.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT run_id FROM agent_runs WHERE idempotency_key=%s", (key,))
                row = cursor.fetchone()
                return str(row[0]) if row else None

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self.pool.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT payload FROM agent_runs WHERE run_id=%s", (run_id,))
                row = cursor.fetchone()
                return self._payload(row[0]) if row else None

    def update(self, run_id: str, **changes: Any) -> dict[str, Any]:
        with self.pool.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT payload FROM agent_runs WHERE run_id=%s FOR UPDATE", (run_id,))
                row = cursor.fetchone()
                if not row:
                    raise KeyError(run_id)
                payload = self._payload(row[0])
                payload.update(changes)
                payload["updated_at"] = utc_now()
                cursor.execute(
                    "UPDATE agent_runs SET status=%s,payload=%s::jsonb,updated_at=%s WHERE run_id=%s",
                    (payload["status"], json.dumps(payload, ensure_ascii=False), payload["updated_at"], run_id),
                )
            connection.commit()
        return payload

    def append_event(self, run_id: str, event: dict[str, Any]) -> dict[str, Any]:
        with self.pool.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT payload FROM agent_runs WHERE run_id=%s FOR UPDATE", (run_id,))
                row = cursor.fetchone()
                if not row:
                    raise KeyError(run_id)
                payload = self._payload(row[0])
                event = dict(event)
                event["sequence"] = len(payload.get("events", [])) + 1
                payload.setdefault("events", []).append(event)
                payload["updated_at"] = utc_now()
                cursor.execute(
                    """
                    INSERT INTO agent_events(event_id,run_id,sequence_no,event_type,source,payload,created_at)
                    VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s)
                    """,
                    (
                        event["event_id"],
                        run_id,
                        event["sequence"],
                        event["event_type"],
                        event["source"],
                        json.dumps(event, ensure_ascii=False),
                        event["timestamp"],
                    ),
                )
                cursor.execute(
                    "UPDATE agent_runs SET payload=%s::jsonb,updated_at=%s WHERE run_id=%s",
                    (json.dumps(payload, ensure_ascii=False), payload["updated_at"], run_id),
                )
            connection.commit()
        return event

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.pool.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT payload FROM agent_runs ORDER BY created_at DESC LIMIT %s", (limit,))
                return [self._payload(row[0]) for row in cursor.fetchall()]

    def status(self) -> dict[str, Any]:
        try:
            with self.pool.connection() as connection:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    cursor.fetchone()
            return {"backend": "postgresql", "ready": True, "mode": "cross_process"}
        except Exception as exc:
            return {"backend": "postgresql", "ready": False, "mode": "cross_process", "error": f"{type(exc).__name__}: {exc}"}

    def close(self) -> None:
        self.pool.close()


def build_run_store(
    runs_dir: Path,
    *,
    legacy_runs_dir: Path | None = None,
    idempotency_path: Path | None = None,
) -> RunStore:
    backend = os.getenv("RUN_STORE_BACKEND", "json").strip().lower()
    if backend in {"postgres", "postgresql"}:
        dsn = os.getenv("POSTGRES_DSN", "postgresql://agent:agent@127.0.0.1:5444/agentlab")
        return PostgresRunStore(dsn)
    return JsonRunStore(runs_dir, legacy_root=legacy_runs_dir, idempotency_path=idempotency_path)
