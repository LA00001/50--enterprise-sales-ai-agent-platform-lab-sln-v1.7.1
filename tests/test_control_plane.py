import json
import os
import shutil
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from enterprise_sales_ai_lab.application import EnterpriseSalesApplication
from enterprise_sales_ai_lab.server import Handler, Server


class TestControlPlane(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.temp = Path(tempfile.mkdtemp(prefix="control-plane-test-"))
        os.environ["ENTERPRISE_SALES_AGENT_HOME"] = str(self.temp / "home")
        self.app = EnterpriseSalesApplication(self.root)
        self.server = Server(("127.0.0.1", 0), Handler, self.app)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.close()
        shutil.rmtree(self.temp, ignore_errors=True)
        os.environ.pop("ENTERPRISE_SALES_AGENT_HOME", None)

    def get_json(self, path, headers=None):
        request = urllib.request.Request(self.base + path, headers=headers or {})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def post_json(self, path, payload, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-Control-Token"] = token
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_session_summary_and_protected_job(self):
        session = self.get_json("/api/control/session")
        token = session["control_token"]
        self.assertGreater(len(token), 20)
        summary = self.get_json("/api/control/summary")
        self.assertEqual(summary["version"], "1.7.1")
        self.assertTrue(summary["local"]["api_ready"])

        with self.assertRaises(urllib.error.HTTPError):
            self.post_json("/api/control/jobs", {"operation": "failure_drill"})

        job = self.post_json("/api/control/jobs", {"operation": "failure_drill", "params": {}}, token)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            job = self.get_json(f"/api/control/jobs/{job['job_id']}", {"X-Control-Token": token})
            if job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.1)
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(job["result"]["returncode"], 0)


    def test_job_can_be_cancelled(self):
        def slow_operation(params, log):
            del params
            log("slow operation started")
            time.sleep(0.5)
            return {"ok": True}

        self.app.control._operations["slow_test"] = slow_operation
        job = self.app.control.start_job("slow_test")
        time.sleep(0.05)
        self.app.control.cancel_job(job["job_id"])
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            row = self.app.control.get_job(job["job_id"])
            if row["status"] in {"cancelled", "completed", "failed"}:
                break
            time.sleep(0.05)
        self.assertEqual(row["status"], "cancelled", row)


    def test_wsl_bootstrap_script_is_synced_to_persistent_root_owned_path(self):
        control = self.app.control
        linux_dir = "/usr/local/lib/enterprise-sales-ai"
        linux_path = f"{linux_dir}/vllm_cpu.sh"
        ok = SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        with patch.object(control, "_wsl_cli", return_value="wsl.exe"), patch(
            "enterprise_sales_ai_lab.control_plane.subprocess.run", side_effect=[ok, ok, ok, ok]
        ) as run:
            result = control._wsl_script_path("Ubuntu-24.04")
        self.assertEqual(result, linux_path)
        health_command = run.call_args_list[0].args[0]
        mkdir_command = run.call_args_list[1].args[0]
        copy_command = run.call_args_list[2].args[0]
        chmod_command = run.call_args_list[3].args[0]
        self.assertEqual(health_command, ["wsl.exe", "-d", "Ubuntu-24.04", "--", "/bin/true"])
        self.assertEqual(mkdir_command, ["wsl.exe", "-d", "Ubuntu-24.04", "-u", "root", "--", "mkdir", "-p", linux_dir])
        self.assertEqual(copy_command, ["wsl.exe", "-d", "Ubuntu-24.04", "-u", "root", "--", "tee", linux_path])
        self.assertEqual(chmod_command, ["wsl.exe", "-d", "Ubuntu-24.04", "-u", "root", "--", "chmod", "755", linux_path])
        self.assertNotIn("bash", copy_command)
        self.assertNotIn(str(control.root), " ".join(copy_command))
        self.assertEqual(run.call_args_list[2].kwargs["input"], (control.root / "scripts" / "wsl" / "vllm_cpu.sh").read_bytes())

    def test_vllm_cpu_bootstrap_repairs_dependencies_and_uses_reliable_startup(self):
        script = (self.root / "scripts" / "wsl" / "vllm_cpu.sh").read_text(encoding="utf-8")
        control = (self.root / "src" / "enterprise_sales_ai_lab" / "control_plane.py").read_text(encoding="utf-8")
        self.assertIn("libnuma1", script)
        self.assertIn("libnuma_runtime_not_found_after_install", script)
        self.assertIn("build-essential", script)
        self.assertIn("ninja-build", script)
        self.assertIn("cxx_compiler_not_found_after_install", script)
        self.assertIn("g++ -x c++", script)
        self.assertIn('setuptools==77.0.3', script)
        self.assertIn('prepare-model', script)
        self.assertIn('--enforce-eager', script)
        self.assertIn('--max-num-seqs 1', script)
        self.assertIn('libiomp5.so', script)
        self.assertIn('resources)', script)
        self.assertIn('memory_safe', script)
        self.assertIn('PGID_FILE', script)
        self.assertIn('nohup setsid', script)
        self.assertIn('orphaned', script)
        self.assertIn('vllm_cpu_state=initializing', control)
        self.assertIn('vllm_cpu_missing_or_broken_cxx_compiler', control)
        self.assertIn('vllm_cpu_insufficient_memory', control)
        self.assertIn('vllm_cpu_worker_hung_or_oom_during_warmup', control)
        self.assertNotIn('vllm_cpu_startup_wait', control)
        self.assertNotIn("/tmp/enterprise-sales-ai-vllm_cpu.sh", control)

    def test_vllm_low_memory_preflight_completes_as_skipped(self):
        control = self.app.control
        ok = {"returncode": 0, "output_tail": []}
        resources = {
            "memory_safe": False,
            "mem_available_gib": 3.26,
            "estimated_required_gib": 3.9,
            "kv_cache_gib": 1,
        }
        with patch("enterprise_sales_ai_lab.control_plane.os.name", "nt"), patch.object(
            control, "_wsl_cli", return_value="wsl.exe"
        ), patch.object(control, "_select_wsl_distro", return_value="Ubuntu-24.04"), patch.object(
            control, "_wsl_script_path", return_value="/usr/local/lib/enterprise-sales-ai/vllm_cpu.sh"
        ), patch.object(control, "_run_command", return_value=ok), patch.object(
            control, "_vllm_cpu_runtime_ready", return_value={"ready": False, "system_ready": False, "environment_ready": False, "model_ready": False}
        ), patch.object(control, "_vllm_cpu_resources", return_value=resources
        ), patch.object(control, "_vllm_cpu_process_status", return_value={"running": False}), patch.object(control, "_stop_vllm_cpu_group"), patch("enterprise_sales_ai_lab.control_plane.time.sleep"):
            result = control._vllm_cpu_setup({
                "model": "HuggingFaceTB/SmolLM2-135M-Instruct",
                "max_model_len": 512,
                "kv_cache_gb": 1,
                "port": 8000,
                "gateway_port": 8080,
            }, lambda _message: None)
        self.assertFalse(result["ok"])
        self.assertTrue(result["blocked"])
        self.assertTrue(result["skipped"])
        self.assertFalse(result["ready"])
        self.assertIn("insufficient_memory", result["reason"])

    def test_vllm_restart_guard_stops_before_memory_preflight(self):
        control_source = (self.root / "src" / "enterprise_sales_ai_lab" / "control_plane.py").read_text(encoding="utf-8")
        script = (self.root / "scripts" / "wsl" / "vllm_cpu.sh").read_text(encoding="utf-8")
        self.assertIn("stopping_before_memory_preflight", control_source)
        self.assertIn("vllm_cpu_resources_attempt", control_source)
        self.assertIn("already_ready", control_source)
        start_section = script.split('  start)', 1)[1].split('  stop)', 1)[0]
        self.assertLess(start_section.index("stop_server"), start_section.index("RESOURCE_JSON"))
        self.assertIn("system dependencies already installed; skipping apt network update", script)
        self.assertIn('"max_model_len":%s', script)
        self.assertIn("current_process.get(\"max_model_len\"", control_source)
        self.assertIn("vllm_cpu_fast_path=runtime_and_model_ready", control_source)
        self.assertIn("runtime-ready", script)
        self.assertIn("skipping pip/setuptools reinstall", script)
        self.assertIn("model snapshot already prepared; skipping Hugging Face network/cache verification", script)


    def test_ui_shutdown_can_preserve_persistent_ai_runtimes(self):
        with patch.object(self.app, "reset_llm", return_value={"provider": "deterministic"}) as reset, patch.object(
            self.app.control, "stop_gateway", return_value={"stopped": True}
        ) as gateway, patch.object(self.app.control, "_release_ai_memory") as release:
            result = self.app.prepare_shutdown(release_ai=False)
        self.assertEqual(result["status"], "ui_stopped_ai_preserved")
        self.assertFalse(result["release_ai"])
        self.assertEqual(result["preserved"], ["vllm_cpu", "ollama", "lmstudio"])
        reset.assert_called_once()
        gateway.assert_called_once()
        release.assert_not_called()

    def test_launcher_preserves_vllm_during_restart_and_releases_only_on_explicit_stop(self):
        launcher = (self.root / "launcher/EnterpriseSalesAIAgentLab.Launcher/Program.cs").read_text(encoding="utf-8")
        self.assertIn("releaseAiRuntimes: false", launcher)
        self.assertIn("releaseAiRuntimes: userRequested", launcher)
        self.assertIn('"{\\"release_ai\\":false}"', launcher)
        self.assertIn("legacy_release_handoff preserve_ai=true", launcher)
        self.assertIn("serverVersion >= new System.Version(1, 6, 11)", launcher)

    def test_vllm_persistent_runtime_fast_path_skips_install_commands(self):
        control = self.app.control
        ok = {"returncode": 0, "output_tail": []}
        resources = {
            "memory_safe": False,
            "mem_available_gib": 1.0,
            "estimated_required_gib": 2.33,
            "kv_cache_gib": 1,
        }
        commands = []
        def record(command, *_args, **_kwargs):
            commands.append(command)
            return ok
        with patch("enterprise_sales_ai_lab.control_plane.os.name", "nt"), patch.object(
            control, "_wsl_cli", return_value="wsl.exe"
        ), patch.object(control, "_select_wsl_distro", return_value="Ubuntu-24.04"), patch.object(
            control, "_wsl_script_path", return_value="/usr/local/lib/enterprise-sales-ai/vllm_cpu.sh"
        ), patch.object(control, "_run_command", side_effect=record), patch.object(
            control, "_vllm_cpu_runtime_ready", return_value={
                "ready": True, "system_ready": True, "environment_ready": True, "model_ready": True
            }
        ), patch.object(control, "_vllm_cpu_resources", return_value=resources), patch.object(
            control, "_vllm_cpu_process_status", return_value={"running": False}
        ), patch("enterprise_sales_ai_lab.control_plane.time.sleep"):
            result = control._vllm_cpu_setup({
                "model": "HuggingFaceTB/SmolLM2-135M-Instruct",
                "max_model_len": 2048,
                "kv_cache_gb": 1,
                "port": 8000,
                "gateway_port": 8080,
            }, lambda _message: None)
        flat = " ".join(" ".join(map(str, command)) for command in commands)
        self.assertNotIn("install-system", flat)
        self.assertNotIn("install-user", flat)
        self.assertNotIn("prepare-model", flat)
        self.assertTrue(result["blocked"])


    def test_startup_auto_attach_reuses_ready_endpoints_without_install_or_cold_start(self):
        control = self.app.control
        def probe(name, base_url, api_key, timeout_seconds=2.0):
            del api_key, timeout_seconds
            if name == "Ollama OpenAI API":
                return {"name": name, "base_url": base_url, "ready": True, "models": ["qwen2.5:1.5b"], "model_details": [], "max_model_len": 0, "latency_ms": 1.0, "detail": "HTTP 200"}
            if name == "Local vLLM CPU":
                return {"name": name, "base_url": base_url, "ready": True, "models": ["HuggingFaceTB/SmolLM2-135M-Instruct"], "model_details": [{"id":"HuggingFaceTB/SmolLM2-135M-Instruct","max_model_len":2048}], "max_model_len": 2048, "latency_ms": 1.0, "detail": "HTTP 200"}
            if name == "Local gateway 8080":
                ready = bool(self.app.gateway.status().get("running"))
                return {"name": name, "base_url": base_url, "ready": ready, "models": ["sales-local"] if ready else [], "model_details": [], "max_model_len": 0, "latency_ms": 1.0, "detail": "HTTP 200" if ready else "not_reachable"}
            return {"name": name, "base_url": base_url, "ready": False, "models": [], "model_details": [], "max_model_len": 0, "latency_ms": 1.0, "detail": "not_reachable"}
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            gateway_port = sock.getsockname()[1]
        with patch.object(control, "_probe_openai_models", side_effect=probe):
            result = control.auto_attach_existing_ai({
                "priority":"auto", "ollama_model":"qwen2.5:1.5b",
                "vllm_cpu_model":"HuggingFaceTB/SmolLM2-135M-Instruct",
                "vllm_cpu_base_url":"http://127.0.0.1:8000/v1",
                "vllm_cpu_api_key":"vllm-local", "gateway_api_key":"gateway-local",
                "gateway_model_alias":"sales-local", "port":gateway_port, "timeout_seconds":600,
            })
        self.assertTrue(result["ok"])
        self.assertFalse(result["installs_started"])
        self.assertFalse(result["cold_model_start_started"])
        self.assertEqual(result["gateway_action"], "started_from_existing_endpoints")
        self.assertEqual(result["vllm_cpu"]["state"], "ready_no_reinstall")
        self.assertTrue(self.app.gateway.status()["running"])
        self.assertTrue(Path(result["readiness_receipt"]).is_file())

    def test_startup_vllm_ready_requires_expected_context_before_auto_reuse(self):
        control = self.app.control
        probe = {
            "ready": True,
            "models": ["HuggingFaceTB/SmolLM2-135M-Instruct"],
            "max_model_len": 512,
            "detail": "HTTP 200",
        }
        stamp = {"checked_at":"2026-08-13T16:00:00+03:00", "checked_at_display":"13.08.2026 16:00:00"}
        state = control._inspect_vllm_persistent_state({
            "vllm_cpu_model":"HuggingFaceTB/SmolLM2-135M-Instruct",
            "vllm_cpu_max_model_len":2048,
        }, probe, stamp)
        self.assertEqual(state["state"], "configuration_mismatch")
        self.assertFalse(state["ready"])
        self.assertFalse(state["reinstall_required"])
        self.assertIn("context=512", state["message"])
        self.assertIn("2048", state["message"])

    def test_startup_vllm_inspection_distinguishes_installed_stopped_from_reinstall(self):
        control = self.app.control
        probe = {"ready": False, "models": [], "detail": "not_reachable"}
        stamp = {"checked_at":"2026-08-13T16:00:00+03:00", "checked_at_display":"13.08.2026 16:00:00"}
        with patch("enterprise_sales_ai_lab.control_plane.os.name", "nt"), patch.object(
            control, "_wsl_cli", return_value="wsl.exe"
        ), patch.object(control, "_wsl_distros", return_value=["Ubuntu-24.04"]), patch.object(
            control, "_select_wsl_distro", return_value="Ubuntu-24.04"
        ), patch.object(control, "_vllm_cpu_runtime_ready", return_value={
            "ready": True, "system_ready": True, "environment_ready": True, "model_ready": True,
            "model": "HuggingFaceTB/SmolLM2-135M-Instruct"
        }):
            state = control._inspect_vllm_persistent_state({"vllm_cpu_model":"HuggingFaceTB/SmolLM2-135M-Instruct"}, probe, stamp)
        self.assertEqual(state["state"], "installed_stopped")
        self.assertTrue(state["start_required"])
        self.assertFalse(state["reinstall_required"])
        self.assertIn("переустанавливать не нужно", state["message"])

    def test_gateway_auto_order_is_gpu_remote_first(self):
        control = (self.root / "src" / "enterprise_sales_ai_lab" / "control_plane.py").read_text(encoding="utf-8")
        self.assertIn('"auto": ["ollama", "lmstudio", "remote", "vllm_cpu"]', control)

    def test_memory_preflight_and_process_group_cleanup_contract(self):
        script = (self.root / "scripts" / "wsl" / "vllm_cpu.sh").read_text(encoding="utf-8")
        self.assertIn("estimated_required_gib", script)
        self.assertIn("insufficient_physical_memory_for_vllm_cpu_warmup", script)
        self.assertIn("HuggingFaceTB/SmolLM2-135M-Instruct", script)
        self.assertIn("--max-num-batched-tokens", script)
        self.assertIn("--no-enable-prefix-caching", script)
        self.assertIn('kill -TERM -- "-${pgid}"', script)
        self.assertIn('kill -KILL -- "-${pgid}"', script)

    def test_vllm_status_auto_selects_initialized_ubuntu(self):
        control = self.app.control
        probe = {"ready": False, "models": [], "detail": "not_reachable"}
        with patch.object(control, "_wsl_cli", return_value="wsl.exe"), patch.object(
            control, "_wsl_distros", return_value=["Ubuntu-24.04"]
        ), patch.object(control, "_probe_openai_models", return_value=probe):
            status = control.vllm_cpu_status()
        self.assertEqual(status["selected_distribution"], "Ubuntu-24.04")

    def test_llm_reset_is_safe(self):
        token = self.get_json("/api/control/session")["control_token"]
        status = self.post_json("/api/control/llm/reset", {}, token)
        self.assertEqual(status["provider"], "deterministic")
        self.assertNotIn("api_key", status)

    def test_lifecycle_operations_are_allowlisted_and_force_requires_confirmation(self):
        operations = self.app.control._operations
        for name in ("resource_snapshot", "low_ram_prepare", "release_ai_memory", "force_lmstudio_runtime_stop"):
            self.assertIn(name, operations)
        with self.assertRaisesRegex(ValueError, "explicit_force_confirmation_required"):
            self.app.control._force_lmstudio_runtime_stop({}, lambda _message: None)

    def test_full_bootstrap_always_writes_installation_receipt_and_resource_sample(self):
        control = self.app.control
        control._operations["full_bootstrap"] = lambda _params, _log: {"ready": True}
        job = control.start_job("full_bootstrap")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            job = control.get_job(job["job_id"])
            if job["status"] in {"completed", "failed", "paused"}:
                break
            time.sleep(0.05)
        self.assertEqual(job["status"], "completed", job)
        artifacts = job["result"]["installation_receipt"]
        receipt_path = Path(artifacts["installation_receipt"])
        samples_path = Path(artifacts["resource_samples"])
        self.assertTrue(receipt_path.is_file())
        self.assertTrue(samples_path.is_file())
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["schema_version"], "installation-receipt-v1")
        self.assertEqual(receipt["status"], "completed")
        self.assertIn("central_windows_root", receipt["storage_map"])
        sample = json.loads(samples_path.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(sample["stage_state"], "terminal")

    def test_low_ram_prepare_releases_only_non_target_runtimes(self):
        control = self.app.control
        with patch.object(control, "_release_vllm_for_memory", return_value={"stopped": True}) as vllm, patch.object(
            control, "_release_ollama_models", return_value={"released": ["qwen"]}
        ) as ollama, patch.object(
            control, "_release_lmstudio", return_value={"available": True}
        ) as lmstudio, patch.object(control, "_resource_snapshot", return_value={"ok": True}):
            result = control._low_ram_prepare({"target": "lmstudio"}, lambda _message: None)
        self.assertEqual(result["target_retained"], "lmstudio")
        vllm.assert_called_once()
        ollama.assert_called_once()
        lmstudio.assert_not_called()


    def test_wsl_healthcheck_reads_stdout_and_self_heals_vhdx_sharing_violation(self):
        control = self.app.control
        message = ('Не удалось подключить диск "C:\\Users\\AS\\AppData\\Local\\wsl\\{id}\\ext4.vhdx" к WSL2: '
                   'Процесс не может получить доступ к файлу, так как этот файл занят другим процессом. '
                   'Код ошибки: Wsl/Service/CreateInstance/MountDisk/HCS/ERROR_SHARING_VIOLATION')
        failed = SimpleNamespace(returncode=4294967295, stdout=message.encode("utf-16le"), stderr=b"")
        healthy = SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        logs = []
        with patch.object(control, "_run_wsl_command", side_effect=[failed, healthy]) as run, patch.object(
            control, "_repair_wsl_vhdx_sharing_violation", return_value={"ok": True, "vhd_path": "C:/wsl/ext4.vhdx"}
        ) as repair:
            control._ensure_wsl_responsive("Ubuntu-24.04", logs.append)
        self.assertEqual(run.call_count, 2)
        repair.assert_called_once_with("Ubuntu-24.04", logs.append)
        self.assertTrue(any("ERROR_SHARING_VIOLATION" in row for row in logs))
        self.assertIn("процесс не может получить доступ к файлу", control._wsl_result_detail(failed).casefold())

    def test_wsl_repair_scripts_are_targeted_and_do_not_unregister_or_delete_linux(self):
        root = Path(__file__).resolve().parents[1]
        repair = (root / "scripts/windows/repair_wsl_stale_vhdx.ps1").read_text(encoding="utf-8")
        invoke = (root / "scripts/windows/invoke_wsl_repair.ps1").read_text(encoding="utf-8")
        self.assertIn("Stop-Service -Name 'WslService' -Force", repair)
        self.assertIn("detach vdisk noerr", repair)
        self.assertIn("Start-Service -Name 'WslService'", repair)
        self.assertIn("wsl.exe --terminate $Distro", repair)
        self.assertNotIn("--unregister", repair)
        self.assertNotIn("Remove-Item -LiteralPath $vhd", repair)
        self.assertNotIn("wsl.exe --shutdown", repair)
        self.assertIn("-Verb RunAs", invoke)

    def test_vllm_setup_runs_wsl_self_heal_preflight_before_script_sync(self):
        source = (Path(__file__).resolve().parents[1] / "src/enterprise_sales_ai_lab/control_plane.py").read_text(encoding="utf-8")
        setup = source.split("def _vllm_cpu_setup", 1)[1].split("def _vllm_cpu_stop", 1)[0]
        self.assertIn("wsl_preflight", setup)
        self.assertIn("self_heal=enabled", setup)
        self.assertLess(setup.index("wsl_preflight"), setup.index("_wsl_script_path(distro, log)"))

    def test_vllm_stop_terminates_selected_wsl_distribution(self):
        control = self.app.control
        ok = {"returncode": 0, "output_tail": []}
        with patch("enterprise_sales_ai_lab.control_plane.os.name", "nt"), patch.object(
            control, "_wsl_cli", return_value="wsl.exe"
        ), patch.object(control, "_select_wsl_distro", return_value="Ubuntu-24.04"), patch.object(
            control, "_wsl_script_path", return_value="/usr/local/lib/enterprise-sales-ai/vllm_cpu.sh"
        ), patch.object(control, "_run_command", return_value=ok) as run:
            result = control._vllm_cpu_stop({"terminate_wsl": True}, lambda _message: None)
        self.assertTrue(result["wsl_terminated"])
        self.assertEqual(run.call_args_list[-1].args[0], ["wsl.exe", "--terminate", "Ubuntu-24.04"])
