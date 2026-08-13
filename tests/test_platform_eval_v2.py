import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common import make_app
from enterprise_sales_ai_lab.experiments import assess_platform_answer


ROOT = Path(__file__).resolve().parents[1]


class TestPlatformEvalV2(unittest.TestCase):
    def test_eval_v2_has_no_generator_visible_answer_key(self):
        payload = json.loads((ROOT / "data/platform_qa_eval_v2.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["protocol"], "structured_capability_same_schema_v7")
        self.assertGreaterEqual(len(payload["cases"]), 24)
        self.assertEqual(len({case["id"] for case in payload["cases"]}), len(payload["cases"]))
        forbidden_keys = {"answer_key", "expected_answer", "gold_answer", "reference_answer"}
        for case in payload["cases"]:
            self.assertFalse(forbidden_keys & set(case))
            self.assertTrue(case["prompt"].strip())
            self.assertGreater(int(case["expected_items"]), 0)

    def test_eval_decision_is_provisional_until_real_runs(self):
        payload = json.loads((ROOT / "data/platform_qa_eval_v2.json").read_text(encoding="utf-8"))
        rule = payload["decision_rule"]
        self.assertEqual(rule["status"], "provisional_until_real_windows_runs")
        self.assertGreaterEqual(rule["minimum_runs_per_model"], 3)
        self.assertEqual(set(rule["model_outcomes"]), {"keep", "limit_to_narrow_tasks", "drop"})

    def test_official_eval_case_is_bound_server_side_without_answer_key(self):
        payload = json.loads((ROOT / "data/platform_qa_eval_v2.json").read_text(encoding="utf-8"))
        case = next(item for item in payload["cases"] if int(item["expected_items"]) != 3)
        app, temp = make_app()
        captured = {}
        try:
            def fake_enqueue(request, *, enforce_experiment_serial):
                captured["request"] = request
                captured["serial"] = enforce_experiment_serial
                return {"run_id": "run-eval-contract", "status": "queued"}

            app._enqueue = fake_enqueue
            result = app.submit({
                "account_id": "acc-001",
                "goal": case["prompt"],
                "experiment_variant": "C",
                "eval_case_id": case["id"],
            })
            self.assertEqual(result["run_id"], "run-eval-contract")
            self.assertTrue(captured["serial"])
            self.assertEqual(captured["request"].eval_case_id, case["id"])
            self.assertEqual(captured["request"].eval_expected_items, int(case["expected_items"]))
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_eval_case_id_rejects_unknown_or_modified_prompt(self):
        payload = json.loads((ROOT / "data/platform_qa_eval_v2.json").read_text(encoding="utf-8"))
        case = payload["cases"][0]
        app, temp = make_app()
        try:
            with self.assertRaisesRegex(ValueError, "unknown_platform_eval_case"):
                app.submit({
                    "account_id": "acc-001",
                    "goal": case["prompt"],
                    "experiment_variant": "D",
                    "eval_case_id": "missing-case",
                })
            with self.assertRaisesRegex(ValueError, "eval_case_prompt_mismatch"):
                app.submit({
                    "account_id": "acc-001",
                    "goal": case["prompt"] + " изменено",
                    "experiment_variant": "D",
                    "eval_case_id": case["id"],
                })
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_contract_rejects_extra_explanatory_text(self):
        answer = (
            "Ниже приведён ответ:\n"
            "1. LangGraph используется для оркестрации. [F01]\n"
            "2. Strict direct исключает скрытую подмену. [F07]\n"
            "3. Trace сохраняет происхождение результата. [F09]"
        )
        result = assess_platform_answer(answer)
        self.assertFalse(result["valid"])
        self.assertEqual(result["extra_text_lines"], ["Ниже приведён ответ:"])
        self.assertIn("extra_text_detected", result["reasons"])

    def test_eval_runner_dry_run_plans_all_c_cases_without_answer_key(self):
        temp = Path(tempfile.mkdtemp(prefix="platform-eval-v4-"))
        output = temp / "must-not-be-created.json"
        try:
            process = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/run_platform_eval_v2.py"),
                    "--dry-run",
                    "--variant", "C",
                    "--repetitions", "1",
                    "--output", str(output),
                ],
                cwd=ROOT,
                env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                check=True,
                capture_output=True,
                text=True,
            )
            report = json.loads(process.stdout)
            cases = json.loads((ROOT / "data/platform_qa_eval_v2.json").read_text(encoding="utf-8"))["cases"]
            self.assertEqual(report["protocol"], "structured_capability_same_schema_v7")
            self.assertEqual(report["configuration"]["variants"], ["C"])
            self.assertEqual(report["configuration"]["planned_runs"], len(cases))
            self.assertTrue(cases)
            self.assertFalse(report["generator_answer_key_present"])
            self.assertEqual(report["structured_output_contract"], "platform_capability_evidence_json_v3")
            self.assertTrue(report["raw_output_equals_final"])
            self.assertFalse(output.exists())
        finally:
            shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
