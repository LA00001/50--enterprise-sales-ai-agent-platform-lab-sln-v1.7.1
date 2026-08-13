from __future__ import annotations

import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from enterprise_sales_ai_lab.config import Settings
from enterprise_sales_ai_lab.experiments import create_log_catalog_zip
from enterprise_sales_ai_lab.models import RunRecord
from enterprise_sales_ai_lab.storage import JsonRunStore


def record(run_id: str, *, status: str = "queued") -> RunRecord:
    return RunRecord(
        run_id=run_id,
        status=status,
        request={"account_id": "acc-001", "goal": "trace layout test"},
        created_at="2026-08-11T10:00:00+00:00",
        updated_at="2026-08-11T10:00:00+00:00",
        correlation_id="corr-layout",
    )


class TestTraceStorageLayout(unittest.TestCase):
    def test_each_trace_has_its_own_versioned_log_directory(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, {"ENTERPRISE_SALES_AGENT_HOME": str(Path(tmp) / "home")}
        ):
            home = Path(tmp) / "home"
            settings = Settings.load(Path(__file__).resolve().parents[1])
            self.assertEqual(settings.runs_dir, home / "logs" / "v1.7.1" / "traces")
            self.assertEqual(settings.logs_dir, home / "logs" / "v1.7.1" / "sessions")

            store = JsonRunStore(
                settings.runs_dir,
                legacy_root=settings.legacy_runs_dir,
                idempotency_path=settings.idempotency_path,
            )
            store.create(record("run-layout"))
            store.append_event("run-layout", {
                "event_id": "evt-layout",
                "run_id": "run-layout",
                "event_type": "run.started",
                "source": "test",
                "timestamp": "2026-08-11T10:00:01+00:00",
                "payload": {"ok": True},
            })
            store.update("run-layout", status="completed", final={"brief": "done"})

            trace_dir = settings.runs_dir / "run-layout"
            self.assertEqual({item.name for item in trace_dir.iterdir()}, {"trace.json", "events.jsonl"})
            trace = json.loads((trace_dir / "trace.json").read_text(encoding="utf-8"))
            events = [json.loads(line) for line in (trace_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(trace["status"], "completed")
            self.assertEqual(trace["final"]["brief"], "done")
            self.assertEqual(trace["events"], events)
            self.assertEqual(events[0]["sequence"], 1)

    def test_legacy_run_json_is_copied_without_deleting_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            legacy = home / "runs" / "run-old"
            legacy.mkdir(parents=True)
            source = legacy / "run.json"
            source.write_text(json.dumps(record("run-old", status="completed").to_dict()), encoding="utf-8")

            target = home / "logs" / "v1.7.1" / "traces"
            store = JsonRunStore(target, legacy_root=home / "runs")
            self.assertEqual(store.get("run-old")["status"], "completed")
            self.assertTrue(source.exists())
            migrated = home / "logs" / "legacy" / "traces" / "run-old"
            self.assertTrue((migrated / "trace.json").exists())
            self.assertTrue((migrated / "events.jsonl").exists())
            self.assertFalse((target / "run-old").exists())

    def test_previous_version_trace_is_read_without_copying_to_current_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            previous = home / "logs" / "v1.6.2" / "traces" / "run-previous"
            previous.mkdir(parents=True)
            (previous / "trace.json").write_text(
                json.dumps(record("run-previous", status="completed").to_dict()),
                encoding="utf-8",
            )
            current = home / "logs" / "v1.7.1" / "traces"
            store = JsonRunStore(current)
            self.assertEqual(store.get("run-previous")["status"], "completed")
            self.assertEqual(store.list()[0]["run_id"], "run-previous")
            self.assertFalse((current / "run-previous").exists())

    def test_all_logs_zip_contains_complete_trace_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            traces = home / "logs" / "v1.7.1" / "traces"
            store = JsonRunStore(traces)
            store.create(record("run-export", status="completed"))
            archive, catalog = create_log_catalog_zip(home / "logs", home / "exports")
            self.assertEqual(catalog["file_count"], 2)
            self.assertEqual(catalog["trace_count"], 1)
            with zipfile.ZipFile(archive) as value:
                names = set(value.namelist())
            self.assertIn("logs/v1.7.1/traces/run-export/trace.json", names)
            self.assertIn("logs/v1.7.1/traces/run-export/events.jsonl", names)


if __name__ == "__main__":
    unittest.main()
