from __future__ import annotations

import asyncio
import importlib
import json
import os
import platform
import queue
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, TYPE_CHECKING

from .gateway import GatewayUpstream

if TYPE_CHECKING:
    from .application import EnterpriseSalesApplication


class ControlPlaneError(RuntimeError):
    pass


class ControlPlanePause(RuntimeError):
    """A resumable one-click operation that needs a reboot or one user action."""

    def __init__(self, message: str, result: dict[str, Any] | None = None):
        super().__init__(message)
        self.result = dict(result or {})


class ControlPlane:
    """Local-only one-click operations for the portfolio lab UI.

    No arbitrary command execution is exposed. Every operation is selected from a
    hard-coded allowlist and protected by a random per-process control token.
    """

    FULL_BOOTSTRAP_STEPS = [
        ("preflight", "Проверка Windows, Python, диска и локального API"),
        ("python", "Enterprise Python-пакеты и настоящий LangGraph"),
        ("wsl", "WSL2 и Ubuntu 24.04"),
        ("vllm", "Подготовка Local vLLM CPU и проверка доступной памяти"),
        ("providers", "Поиск Local vLLM CPU, Ollama, LM Studio и remote vLLM/TGI"),
        ("gateway", "Local AI Gateway :8080, выбор AI и failover"),
        ("agent_e2e", "Реальный запуск AI-агентов через выбранный AI"),
        ("validation", "Unit/integration, benchmark и resilience"),
        ("docker", "Docker enterprise-контур — опционально"),
        ("inventory", "Паспорт установки, путей и ресурсов"),
        ("ready", "Клиентский чат готов"),
    ]

    ENTERPRISE_PORTS = {
        "enterprise_app": 8244,
        "grpc": 50051,
        "postgresql": 5444,
        "redis": 6389,
        "kafka": 9094,
        "rabbitmq": 5672,
        "rabbitmq_ui": 15672,
        "jaeger": 16686,
        "prometheus": 9090,
        "grafana": 3000,
    }

    def __init__(self, app: "EnterpriseSalesApplication"):
        self.app = app
        self.root = app.settings.root
        self.token = secrets.token_urlsafe(32)
        self.jobs_dir = app.settings.home_dir / "control_jobs" / "v1.7.1"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.runtime_dir = app.settings.home_dir / "runtime"
        self.installations_dir = app.settings.version_logs_dir / "installations"
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.installations_dir.mkdir(parents=True, exist_ok=True)
        self.ai_readiness_path = self.runtime_dir / "ai-readiness.json"
        self._jobs: dict[str, dict[str, Any]] = {}
        self._active_processes: dict[str, subprocess.Popen] = {}
        self._cancelled: set[str] = set()
        self._job_context = threading.local()
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="enterprise-control")
        self._server_port = app.settings.port
        self._vllm_cpu_runtime = {
            "distro": "",
            "port": 8000,
            "api_key": "vllm-local",
            "model": "HuggingFaceTB/SmolLM2-135M-Instruct",
        }
        self._operations: dict[str, Callable[[dict[str, Any], Callable[[str], None]], Any]] = {
            "full_bootstrap": self._full_bootstrap,
            "current_checks": self._current_checks,
            "unit_tests": self._unit_tests,
            "load_test": self._load_test,
            "failure_drill": self._failure_drill,
            "install_langgraph": self._install_langgraph,
            "install_enterprise": self._install_enterprise,
            "langgraph_e2e": self._langgraph_e2e,
            "docker_check": self._docker_check,
            "docker_start": self._docker_start,
            "docker_stop": self._docker_stop,
            "enterprise_e2e": self._enterprise_e2e,
            "vllm_cpu_check": self._vllm_cpu_check,
            "vllm_cpu_install_wsl": self._vllm_cpu_install_wsl,
            "vllm_cpu_setup": self._vllm_cpu_setup,
            "vllm_cpu_stop": self._vllm_cpu_stop,
            "resource_snapshot": self._resource_snapshot,
            "low_ram_prepare": self._low_ram_prepare,
            "release_ai_memory": self._release_ai_memory,
            "lmstudio_server_start": self._lmstudio_server_start,
            "force_lmstudio_runtime_stop": self._force_lmstudio_runtime_stop,
        }

    def set_server_port(self, port: int) -> None:
        self._server_port = int(port)

    @property
    def local_base_url(self) -> str:
        return f"http://127.0.0.1:{self._server_port}"

    @property
    def enterprise_base_url(self) -> str:
        return f"http://127.0.0.1:{self.ENTERPRISE_PORTS['enterprise_app']}"

    def close(self) -> None:
        with self._lock:
            job_ids = list(self._jobs)
        for job_id in job_ids:
            self.cancel_job(job_id)
        self._executor.shutdown(wait=False, cancel_futures=True)

    def authorize(self, supplied: str | None) -> bool:
        return bool(supplied) and secrets.compare_digest(str(supplied), self.token)

    def start_job(self, operation: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if operation not in self._operations:
            raise ValueError("unsupported_control_operation")
        params = dict(params or {})
        with self._lock:
            for existing in self._jobs.values():
                if existing["operation"] == operation and existing["status"] in {"queued", "running"}:
                    return self._public_job(existing)
        job_id = f"job-{uuid.uuid4().hex[:12]}"
        log_path = self.jobs_dir / f"{job_id}.log"
        installation_dir = self.installations_dir / job_id
        if operation == "full_bootstrap":
            installation_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "job_id": job_id,
            "operation": operation,
            "status": "queued",
            "created_at": self._now(),
            "started_at": None,
            "finished_at": None,
            "progress": 0,
            "message": "Задание поставлено в очередь.",
            "result": None,
            "error": None,
            "log_path": str(log_path),
            "log_tail": [],
            "steps": self._initial_steps(operation),
            "artifacts": ({
                "installation_receipt": str(installation_dir / "installation-receipt.json"),
                "resource_samples": str(installation_dir / "resource-samples.jsonl"),
                "job_log": str(log_path),
            } if operation == "full_bootstrap" else {}),
        }
        with self._lock:
            self._jobs[job_id] = record
        self._executor.submit(self._run_job, job_id, params)
        return self.get_job(job_id)


    def _initial_steps(self, operation: str) -> list[dict[str, Any]]:
        if operation != "full_bootstrap":
            return []
        return [
            {"id": step_id, "label": label, "status": "pending", "message": "Ожидает запуска"}
            for step_id, label in self.FULL_BOOTSTRAP_STEPS
        ]

    def _set_job_step(self, step_id: str, status: str, message: str, detail: Any = None) -> None:
        job_id = getattr(self._job_context, "job_id", None)
        if not job_id:
            return
        timestamp = self._now()
        with self._lock:
            row = self._jobs.get(job_id)
            if not row:
                return
            for step in row.get("steps", []):
                if step.get("id") == step_id:
                    step.update(status=status, message=message)
                    if status == "running" and not step.get("started_at"):
                        step["started_at"] = timestamp
                    if status in {"completed", "failed", "paused", "skipped"}:
                        step["finished_at"] = timestamp
                    if detail is not None:
                        step["detail"] = detail
                    break
            row["message"] = message
        self._record_resource_sample(step_id, status)

    def _fail_running_step(self, message: str) -> None:
        job_id = getattr(self._job_context, "job_id", None)
        if not job_id:
            return
        with self._lock:
            row = self._jobs.get(job_id)
            if not row:
                return
            for step in row.get("steps", []):
                if step.get("status") == "running":
                    step.update(status="failed", message=message)
                    break

    def _skip_pending_steps(self, message: str) -> None:
        job_id = getattr(self._job_context, "job_id", None)
        if not job_id:
            return
        with self._lock:
            row = self._jobs.get(job_id)
            if not row:
                return
            for step in row.get("steps", []):
                if step.get("status") == "pending":
                    step.update(status="skipped", message=message)


    def cancel_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._jobs.get(job_id)
            if row is None:
                raise KeyError(job_id)
            if row["status"] in {"completed", "failed", "cancelled"}:
                return self._public_job(row)
            self._cancelled.add(job_id)
            process = self._active_processes.get(job_id)
            row.update(status="cancelling", message="Отмена операции…")
        if process is not None and process.poll() is None:
            try:
                process.kill()
            except OSError:
                pass
        return self.get_job(job_id)

    def list_jobs(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            jobs = list(self._jobs.values())
        jobs.sort(key=lambda row: row["created_at"], reverse=True)
        return [self._public_job(row) for row in jobs[: max(1, min(limit, 100))]]

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._jobs.get(job_id)
            if row is None:
                raise KeyError(job_id)
            return self._public_job(row)

    def summary(self) -> dict[str, Any]:
        from .integrations import status as integration_status
        from .langgraph_runtime import status as langgraph_status

        return {
            "version": "1.7.1",
            "local": {
                "base_url": self.local_base_url,
                "api_ready": self._http_ready(f"{self.local_base_url}/api/health"),
                "benchmark_available": True,
                "metrics_endpoint": f"{self.local_base_url}/metrics",
            },
            "langgraph": langgraph_status(),
            "enterprise": {
                "docker_cli": bool(shutil.which("docker")),
                "compose_file": str(self.root / "docker-compose.yml"),
                "base_url": self.enterprise_base_url,
                "services": self._probe_enterprise_services(),
                "links": self.links(),
            },
            "llm": self.app.llm.status(),
            "local_gateway": self.app.gateway.status(),
            "local_vllm_cpu": self.vllm_cpu_status(),
            "integrations": integration_status(),
            "installation_storage": self._installation_storage_map(),
            "installations_root": str(self.installations_dir),
            "jobs": self.list_jobs(12),
        }

    def links(self) -> dict[str, str]:
        return {
            "enterprise_ui": self.enterprise_base_url,
            "rabbitmq": f"http://127.0.0.1:{self.ENTERPRISE_PORTS['rabbitmq_ui']}",
            "jaeger": f"http://127.0.0.1:{self.ENTERPRISE_PORTS['jaeger']}",
            "prometheus": f"http://127.0.0.1:{self.ENTERPRISE_PORTS['prometheus']}",
            "grafana": f"http://127.0.0.1:{self.ENTERPRISE_PORTS['grafana']}",
        }

    @staticmethod
    def _decode_wsl_output(payload: bytes) -> str:
        if not payload:
            return ""
        encodings = ("utf-16le", "utf-8", "cp866", "cp1251") if b"\x00" in payload else ("utf-8", "utf-16le", "cp866", "cp1251")
        for encoding in encodings:
            try:
                text = payload.decode(encoding)
                if text:
                    return text.replace("\x00", "")
            except UnicodeDecodeError:
                continue
        return payload.decode("utf-8", errors="replace").replace("\x00", "")

    @staticmethod
    def _safe_local_model_id(value: Any) -> str:
        model = str(value or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}", model):
            raise ValueError("invalid_vllm_cpu_model_id")
        return model

    @staticmethod
    def _safe_local_api_key(value: Any) -> str:
        api_key = str(value or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{4,128}", api_key):
            raise ValueError("invalid_vllm_cpu_api_key")
        return api_key

    @staticmethod
    def _wsl_cli() -> str | None:
        return shutil.which("wsl.exe") or (shutil.which("wsl") if os.name == "nt" else None)

    def _wsl_distros(self) -> list[str]:
        executable = self._wsl_cli()
        if not executable:
            return []
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            result = subprocess.run(
                [executable, "--list", "--quiet"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=15,
                creationflags=creationflags,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        text = self._decode_wsl_output(result.stdout)
        rows = []
        for raw in text.splitlines():
            name = raw.strip().lstrip("*").strip()
            if not name or name.casefold().startswith("docker-desktop"):
                continue
            if name not in rows:
                rows.append(name)
        return rows

    def _wsl_running_distros(self) -> list[str]:
        executable = self._wsl_cli()
        if not executable:
            return []
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            result = subprocess.run(
                [executable, "--list", "--running", "--quiet"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15,
                creationflags=creationflags, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        text = self._decode_wsl_output(result.stdout)
        return [row.strip().lstrip("*").strip() for row in text.splitlines() if row.strip()]

    def _wait_wsl_distro_stopped(self, distro: str, timeout: float = 15.0) -> bool:
        deadline = time.monotonic() + max(1.0, timeout)
        while time.monotonic() < deadline:
            if distro not in self._wsl_running_distros():
                return True
            time.sleep(0.5)
        return distro not in self._wsl_running_distros()

    def _select_wsl_distro(self, requested: Any = "") -> str:
        distros = self._wsl_distros()
        requested_name = str(requested or "").strip()
        if requested_name:
            if requested_name not in distros:
                raise ValueError(f"wsl_distribution_not_found:{requested_name}")
            return requested_name
        if not distros:
            raise ValueError("wsl_linux_distribution_not_found")
        preferred = next((name for name in distros if "ubuntu" in name.casefold()), None)
        return preferred or distros[0]

    def _run_wsl_command(
        self,
        distro: str,
        args: list[str],
        *,
        as_root: bool = False,
        input_data: bytes | None = None,
        timeout: int = 120,
        attempts: int = 3,
        stdout: Any = subprocess.PIPE,
        stderr: Any = subprocess.PIPE,
    ) -> subprocess.CompletedProcess[bytes]:
        """Run a WSL command with cold-start retries and safe distro restart."""
        executable = self._wsl_cli()
        if not executable:
            raise ValueError("wsl_cli_not_found")
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        command = [executable, "-d", distro]
        if as_root:
            command += ["-u", "root"]
        command += ["--", *args]
        attempt_timeouts = [30, 60, max(120, timeout)]
        last_error: Exception | None = None
        for attempt in range(max(1, attempts)):
            current_timeout = attempt_timeouts[min(attempt, len(attempt_timeouts) - 1)]
            try:
                return subprocess.run(
                    command,
                    input=input_data,
                    stdout=stdout,
                    stderr=stderr,
                    timeout=current_timeout,
                    creationflags=creationflags,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                last_error = exc
                if attempt + 1 >= attempts:
                    break
                try:
                    subprocess.run(
                        [executable, "--terminate", distro],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=30,
                        creationflags=creationflags,
                        check=False,
                    )
                except (OSError, subprocess.SubprocessError):
                    pass
                time.sleep(2 + attempt)
        raise ControlPlaneError(
            f"wsl_unresponsive_after_retries:distro={distro}:attempts={attempts}:last={last_error}"
        )

    @classmethod
    def _wsl_result_detail(cls, result: subprocess.CompletedProcess[bytes]) -> str:
        # Newer WSL builds can emit mount/HCS failures to stdout instead of stderr.
        # v1.6.8 looked only at stderr and therefore reduced a useful
        # ERROR_SHARING_VIOLATION message to the opaque return code 4294967295.
        parts = []
        for payload in (result.stderr, result.stdout):
            text = cls._decode_wsl_output(payload).strip()
            if text and text not in parts:
                parts.append(text)
        return " | ".join(parts)

    @staticmethod
    def _is_wsl_vhdx_sharing_violation(detail: str) -> bool:
        normalized = str(detail or "").casefold()
        markers = (
            "error_sharing_violation",
            "mountdisk/hcs/error_sharing_violation",
            "the process cannot access the file because it is being used by another process",
            "процесс не может получить доступ к файлу",
            "файл занят другим процессом",
        )
        return any(marker in normalized for marker in markers)

    def _repair_wsl_vhdx_sharing_violation(self, distro: str, log: Callable[[str], None]) -> dict[str, Any]:
        if os.name != "nt":
            return {"ok": False, "detail": "windows_only"}
        invoke = (self.root / "scripts" / "windows" / "invoke_wsl_repair.ps1").resolve()
        repair = (self.root / "scripts" / "windows" / "repair_wsl_stale_vhdx.ps1").resolve()
        if not invoke.is_file() or not repair.is_file():
            return {"ok": False, "detail": "wsl_repair_script_missing"}
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            return {"ok": False, "detail": "powershell_not_found"}

        recovery_dir = self.jobs_dir / "wsl-recovery"
        recovery_dir.mkdir(parents=True, exist_ok=True)
        result_path = recovery_dir / f"recovery-{uuid.uuid4().hex[:12]}.json"
        log("wsl_self_heal=sharing_violation_detected action=selected_distro_vhdx_recovery")
        log("wsl_self_heal=admin_required reason=detach_stale_vhdx; Windows may show one UAC confirmation")
        self._set_progress("vllm_cpu_setup", 4, "WSL-диск завис после прошлого запуска. Восстанавливаю автоматически; подтвердите UAC Windows, если появится запрос…")
        try:
            command = [
                powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(invoke),
                "-RepairScript", str(repair),
                "-Distro", distro,
                "-ResultPath", str(result_path),
            ]
            run = self._run_command(
                command, log, timeout=120, check=False,
                display_args=[powershell, "-NoProfile", "-File", str(invoke), "-Distro", distro, "-ResultPath", str(result_path)],
            )
        except Exception as exc:
            return {"ok": False, "detail": f"repair_launcher_failed:{type(exc).__name__}:{exc}"}

        payload: dict[str, Any] = {}
        if result_path.is_file():
            try:
                payload = json.loads(result_path.read_text(encoding="utf-8-sig"))
            except (OSError, json.JSONDecodeError) as exc:
                payload = {"ok": False, "detail": f"repair_result_unreadable:{type(exc).__name__}:{exc}"}
        payload.setdefault("launcher_returncode", run.get("returncode"))
        payload.setdefault("result_path", str(result_path))
        self._vllm_cpu_runtime["last_wsl_recovery"] = payload
        if payload.get("ok"):
            log(f"wsl_self_heal=completed distro={distro} vhdx={payload.get('vhd_path', '')}")
        else:
            log(f"wsl_self_heal=failed detail={payload.get('error') or payload.get('detail') or payload.get('stage') or run.get('returncode')}")
        return payload

    def _ensure_wsl_responsive(self, distro: str, log: Callable[[str], None] | None = None) -> None:
        logger = log or (lambda _message: None)
        result = self._run_wsl_command(distro, ["/bin/true"], timeout=120, attempts=1)
        if result.returncode == 0:
            return
        detail = self._wsl_result_detail(result)
        logger(f"wsl_healthcheck_failed returncode={result.returncode} detail={detail or 'none'}")

        if self._is_wsl_vhdx_sharing_violation(detail):
            recovery = self._repair_wsl_vhdx_sharing_violation(distro, logger)
            if recovery.get("ok"):
                retry = self._run_wsl_command(distro, ["/bin/true"], timeout=120, attempts=2)
                if retry.returncode == 0:
                    logger("wsl_healthcheck_after_self_heal=ok")
                    return
                retry_detail = self._wsl_result_detail(retry)
                raise ControlPlaneError(f"wsl_healthcheck_failed_after_auto_repair:{retry_detail or retry.returncode}")
            raise ControlPlaneError(
                "wsl_vhdx_auto_repair_failed:"
                + str(recovery.get("error") or recovery.get("detail") or recovery.get("stage") or recovery.get("launcher_returncode"))
            )

        # Preserve the existing cold-start retry behavior for ordinary WSL problems,
        # but do not run destructive VHDX recovery unless the mount-sharing signature
        # is actually present.
        retry = self._run_wsl_command(distro, ["/bin/true"], timeout=120, attempts=3)
        if retry.returncode != 0:
            retry_detail = self._wsl_result_detail(retry)
            raise ControlPlaneError(f"wsl_healthcheck_failed:{retry_detail or detail or retry.returncode}")

    def _wsl_script_path(self, distro: str, log: Callable[[str], None] | None = None) -> str:
        """Synchronize the trusted bootstrap script to a persistent root-owned WSL path.

        The copy deliberately avoids ``bash -lc``, shell variables, ``wslpath`` and raw
        Windows paths. A persistent ``/usr/local/lib`` location is used instead of
        ``/tmp`` so readiness polling, log tailing, stop and repair remain available
        even after WSL temporary-file cleanup or process restarts.
        """
        script = (self.root / "scripts" / "wsl" / "vllm_cpu.sh").resolve()
        if not script.exists():
            raise FileNotFoundError(script)
        executable = self._wsl_cli()
        if not executable:
            raise ValueError("wsl_cli_not_found")
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        target_dir = "/usr/local/lib/enterprise-sales-ai"
        target = f"{target_dir}/vllm_cpu.sh"

        self._ensure_wsl_responsive(distro, log)
        mkdir_result = self._run_wsl_command(
            distro, ["mkdir", "-p", target_dir], as_root=True, timeout=120, attempts=3
        )
        if mkdir_result.returncode != 0:
            detail = self._decode_wsl_output(mkdir_result.stderr).strip()
            raise ControlPlaneError(f"wsl_script_sync_failed:mkdir:{detail or mkdir_result.returncode}")

        copy_result = self._run_wsl_command(
            distro, ["tee", target], as_root=True, input_data=script.read_bytes(),
            timeout=120, attempts=3, stdout=subprocess.DEVNULL
        )
        if copy_result.returncode != 0:
            detail = self._decode_wsl_output(copy_result.stderr).strip()
            raise ControlPlaneError(f"wsl_script_sync_failed:tee:{detail or copy_result.returncode}")

        chmod_result = self._run_wsl_command(
            distro, ["chmod", "755", target], as_root=True, timeout=120, attempts=3
        )
        if chmod_result.returncode != 0:
            detail = self._decode_wsl_output(chmod_result.stderr).strip()
            raise ControlPlaneError(f"wsl_script_sync_failed:chmod:{detail or chmod_result.returncode}")
        return target

    def vllm_cpu_status(self) -> dict[str, Any]:
        host_windows = os.name == "nt"
        wsl_cli = self._wsl_cli()
        distros = self._wsl_distros() if wsl_cli else []
        selected_distro = str(self._vllm_cpu_runtime.get("distro", "")).strip()
        if not selected_distro and distros:
            selected_distro = next((name for name in distros if "ubuntu" in name.casefold()), distros[0])
        port = int(self._vllm_cpu_runtime.get("port", 8000))
        api_key = str(self._vllm_cpu_runtime.get("api_key", "vllm-local"))
        model = str(self._vllm_cpu_runtime.get("model", "HuggingFaceTB/SmolLM2-135M-Instruct"))
        probe = self._probe_openai_models("Local vLLM CPU", f"http://127.0.0.1:{port}/v1", api_key, 0.6)
        return {
            "host_os": platform.system(),
            "supported_host": host_windows,
            "execution_mode": "cpu_only",
            "gpu_used": False,
            "wsl_cli": bool(wsl_cli),
            "distributions": distros,
            "selected_distribution": selected_distro,
            "port": port,
            "base_url": f"http://127.0.0.1:{port}/v1",
            "model": model,
            "api_key_configured": bool(api_key),
            "ready": probe["ready"],
            "models": probe["models"],
            "model_details": probe.get("model_details", []),
            "max_model_len": probe.get("max_model_len", 0),
            "detail": probe["detail"],
        }

    def _vllm_cpu_check(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        status = self.vllm_cpu_status()
        log(json.dumps(status, ensure_ascii=False))
        if not status["supported_host"]:
            return {**status, "next_action": "This one-click path is designed for Windows 10/11 with WSL2."}
        if not status["wsl_cli"]:
            return {**status, "next_action": "Run the WSL2 installation operation, restart Windows if requested, then initialize Ubuntu once."}
        if not status["distributions"]:
            return {**status, "next_action": "Install or initialize an Ubuntu WSL2 distribution."}
        distro = self._select_wsl_distro(params.get("distro", ""))
        script = self._wsl_script_path(distro)
        executable = self._wsl_cli()
        assert executable
        command = [executable, "-d", distro, "--", "bash", script, "status"]
        result = self._run_command(command, log, timeout=60, check=False)
        return {**status, "selected_distribution": distro, "wsl_process": result}

    def _vllm_cpu_install_wsl(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        if os.name != "nt":
            raise ValueError("wsl_install_is_windows_only")
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            raise ValueError("powershell_not_found")
        command_text = (
            "$p=Start-Process -FilePath wsl.exe -Verb RunAs -Wait -PassThru "
            "-ArgumentList @('--install','-d','Ubuntu-24.04','--no-launch'); "
            "Write-Output ('wsl_installer_exit_code=' + $p.ExitCode); exit $p.ExitCode"
        )
        result = self._run_command(
            [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command_text],
            log,
            timeout=2400,
        )
        return {
            "started": True,
            "command": result,
            "restart_may_be_required": True,
            "next_action": "Restart Windows if requested. Open Ubuntu once to finish first-run initialization, then return to the vLLM CPU one-click button.",
        }

    def _tail_vllm_cpu_log(self, distro: str, script: str, lines: int = 30) -> str:
        executable = self._wsl_cli()
        if not executable:
            return ""
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            result = subprocess.run(
                [executable, "-d", distro, "--", "bash", script, "tail", str(lines)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=30,
                creationflags=creationflags,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return ""
        return self._decode_wsl_output(result.stdout).strip()

    def _vllm_cpu_process_status(self, distro: str, script: str) -> dict[str, Any]:
        executable = self._wsl_cli()
        if not executable:
            return {}
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            result = subprocess.run(
                [executable, "-d", distro, "--", "bash", script, "status"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=30,
                creationflags=creationflags,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return {}
        status_text = self._decode_wsl_output(result.stdout).strip()
        try:
            return json.loads(status_text.splitlines()[-1]) if status_text else {}
        except (json.JSONDecodeError, IndexError):
            return {}

    def _vllm_cpu_runtime_ready(self, distro: str, script: str, model: str) -> dict[str, Any]:
        """Cheap offline validation for the persistent WSL runtime and model snapshot."""
        executable = self._wsl_cli()
        if not executable:
            return {}
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            result = subprocess.run(
                [executable, "-d", distro, "--", "bash", script, "runtime-ready", model],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=45,
                creationflags=creationflags,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return {}
        text = self._decode_wsl_output(result.stdout).strip()
        try:
            return json.loads(text.splitlines()[-1]) if text else {}
        except (json.JSONDecodeError, IndexError):
            return {}

    def _vllm_cpu_resources(self, distro: str, script: str, model: str, kv_cache_gb: int) -> dict[str, Any]:
        executable = self._wsl_cli()
        if not executable:
            return {}
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            result = subprocess.run(
                [executable, "-d", distro, "--", "bash", script, "resources", model, str(kv_cache_gb)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=60,
                creationflags=creationflags,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return {}
        text = self._decode_wsl_output(result.stdout).strip()
        try:
            return json.loads(text.splitlines()[-1]) if text else {}
        except (json.JSONDecodeError, IndexError):
            return {}

    def _stop_vllm_cpu_group(self, distro: str, script: str, log: Callable[[str], None] | None = None) -> None:
        executable = self._wsl_cli()
        if not executable:
            return
        try:
            result = self._run_command(
                [executable, "-d", distro, "--", "bash", script, "stop"],
                log or (lambda _message: None),
                timeout=120,
                check=False,
            )
            del result
        except Exception:
            return

    def _prepare_vllm_cpu_memory(self, distro: str, script: str, model: str, kv_cache_gb: int, log: Callable[[str], None]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Stop an old vLLM process before the memory preflight and wait for RAM release.

        This is intentionally duplicated with the shell-level guard. The Control Plane
        gives the user visible progress, while the WSL script remains safe when invoked
        directly or by a future caller.
        """
        before = self._vllm_cpu_process_status(distro, script)
        was_running = bool(before.get("group_running", before.get("running")) or before.get("main_running") or before.get("orphaned"))
        cleanup = {"old_process_detected": was_running, "before": before, "stopped": False, "wait_seconds": 0}

        if was_running:
            self._set_progress("vllm_cpu_setup", 54, "Останавливаю предыдущий vLLM и освобождаю память…")
            log("vllm_cpu_guard=old_process_detected; stopping_before_memory_preflight")
            self._stop_vllm_cpu_group(distro, script, log)
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                current = self._vllm_cpu_process_status(distro, script)
                if not bool(current.get("group_running", current.get("running")) or current.get("main_running")):
                    cleanup["stopped"] = True
                    break
                time.sleep(1)
            cleanup["wait_seconds"] = int(max(0, 45 - max(0, deadline - time.monotonic())))
            if not cleanup["stopped"]:
                raise ControlPlaneError("vllm_cpu_old_process_could_not_be_stopped")
        else:
            log("vllm_cpu_guard=no_old_process_detected")

        last: dict[str, Any] = {}
        # Windows/WSL does not always return committed pages immediately. Retry the
        # physical-memory check instead of producing a false low-memory result.
        for attempt in range(1, 9):
            last = self._vllm_cpu_resources(distro, script, model, kv_cache_gb)
            log(f"vllm_cpu_resources_attempt={attempt}/8 " + json.dumps(last, ensure_ascii=False))
            if last.get("memory_safe"):
                return last, cleanup
            if attempt < 8:
                self._set_progress("vllm_cpu_setup", 58, f"Жду освобождения памяти WSL: проверка {attempt}/8…")
                time.sleep(3)
        return last, cleanup

    def _vllm_cpu_setup(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        if os.name != "nt":
            raise ValueError("local_vllm_cpu_one_click_requires_windows_wsl2")
        executable = self._wsl_cli()
        if not executable:
            raise ValueError("wsl_cli_not_found_run_vllm_cpu_install_wsl_first")
        distro = self._select_wsl_distro(params.get("distro", ""))
        self._vllm_cpu_runtime["distro"] = distro
        self._set_progress("vllm_cpu_setup", 3, "Проверяю WSL2 и при необходимости автоматически восстанавливаю зависший VHDX…")
        log(f"wsl_preflight distro={distro} self_heal=enabled")
        script = self._wsl_script_path(distro, log)
        model = self._safe_local_model_id(params.get("model", "HuggingFaceTB/SmolLM2-135M-Instruct"))
        api_key = self._safe_local_api_key(params.get("api_key", "vllm-local"))
        port = int(params.get("port", 8000))
        gateway_port = int(params.get("gateway_port", 8080))
        max_model_len = int(params.get("max_model_len", 2048))
        kv_cache_gb = int(params.get("kv_cache_gb", 1))
        startup_timeout = int(params.get("startup_timeout_seconds", 600))
        if not 1024 <= port <= 65535 or port == gateway_port:
            raise ValueError("invalid_or_conflicting_vllm_cpu_port")
        if not 1024 <= gateway_port <= 65535:
            raise ValueError("invalid_gateway_port")
        if not 256 <= max_model_len <= 32768:
            raise ValueError("vllm_cpu_max_model_len_must_be_256_to_32768")
        if not 1 <= kv_cache_gb <= 64:
            raise ValueError("vllm_cpu_kv_cache_gb_must_be_integer_1_to_64")
        startup_timeout = max(120, min(startup_timeout, 900))

        self._set_progress("vllm_cpu_setup", 5, "Проверяю WSL2, текущий vLLM и Linux-дистрибутив…")
        log(f"mode=cpu_only gpu_used=false distro={distro} model={model}")
        current_probe = self._probe_openai_models("Local vLLM CPU", f"http://127.0.0.1:{port}/v1", api_key, 1.5)
        current_process = self._vllm_cpu_process_status(distro, script)
        current_models = {str(item) for item in current_probe.get("models", [])}
        current_model = str(current_process.get("model", "") or "")
        current_context = max(
            int(current_probe.get("max_model_len", 0) or 0),
            int(current_process.get("max_model_len", 0) or 0),
        )
        model_matches = model in current_models or current_model == model
        if current_probe.get("ready") and model_matches and current_context >= max_model_len:
            log(f"vllm_cpu_guard=already_ready model={model} context={current_context}; restart_skipped")
            self._vllm_cpu_runtime.update({"distro": distro, "port": port, "api_key": api_key, "model": model})
            gateway_result = None
            if bool(params.get("activate_gateway", True)):
                gateway_result = self.auto_configure_gateway({
                    "port": gateway_port,
                    "gateway_api_key": str(params.get("gateway_api_key", "gateway-local")),
                    "gateway_model_alias": str(params.get("gateway_model_alias", "sales-local")),
                    "priority": "vllm_cpu",
                    "vllm_cpu_base_url": f"http://127.0.0.1:{port}/v1",
                    "vllm_cpu_model": model,
                    "vllm_cpu_api_key": api_key,
                    "ollama_model": str(params.get("ollama_model", "qwen2.5:1.5b")),
                    "lmstudio_model": str(params.get("lmstudio_model", "qwen2.5-1.5b-instruct")),
                    "remote_base_url": str(params.get("remote_base_url", "")),
                    "remote_model": str(params.get("remote_model", "")),
                    "remote_api_key": str(params.get("remote_api_key", "")),
                    "timeout_seconds": float(params.get("timeout_seconds", 600)),
                    "probe_timeout_seconds": 5,
                })
            self._set_progress("vllm_cpu_setup", 100, "vLLM уже запущен с нужным контекстом; повторный запуск не требуется.")
            return {
                "ok": True, "ready": True, "reused_existing_server": True,
                "runtime": "vllm", "execution_mode": "cpu_only", "gpu_used": False,
                "wsl_distribution": distro, "vllm": current_probe, "gateway_setup": gateway_result,
            }
        if current_probe.get("ready"):
            log(f"vllm_cpu_guard=restart_required current_context={current_context} requested_context={max_model_len}")

        self._set_progress("vllm_cpu_setup", 10, "Проверяю уже установленный runtime и локальный snapshot модели…")
        runtime_ready = self._vllm_cpu_runtime_ready(distro, script, model)
        log("vllm_cpu_persistent_runtime=" + json.dumps(runtime_ready, ensure_ascii=False))
        if runtime_ready.get("ready"):
            log("vllm_cpu_fast_path=runtime_and_model_ready; install_system=skipped install_user=skipped prepare_model=skipped")
            self._set_progress("vllm_cpu_setup", 48, "Runtime и модель уже готовы — установку и проверку Hugging Face пропускаю.")
        else:
            if runtime_ready.get("system_ready"):
                log("vllm_cpu_fast_path=system_dependencies_ready; install_system=skipped")
            else:
                self._set_progress("vllm_cpu_setup", 12, "Доустанавливаю системные зависимости внутри WSL2…")
                self._run_command(
                    [executable, "-d", distro, "-u", "root", "--", "bash", script, "install-system"],
                    log,
                    timeout=1800,
                )
            if runtime_ready.get("environment_ready"):
                log("vllm_cpu_fast_path=python_environment_ready; install_user=skipped")
            else:
                self._set_progress("vllm_cpu_setup", 32, "Доустанавливаю/чиню стабильный vLLM CPU runtime…")
                self._run_command(
                    [executable, "-d", distro, "--", "bash", script, "install-user"],
                    log,
                    timeout=3600,
                )
            if runtime_ready.get("model_ready"):
                log("vllm_cpu_fast_path=model_snapshot_ready; prepare_model=skipped")
            else:
                self._set_progress("vllm_cpu_setup", 48, "Подготавливаю модель в постоянном Hugging Face cache…")
                self._run_command(
                    [executable, "-d", distro, "--", "bash", script, "prepare-model", model],
                    log,
                    timeout=3600,
                )
        self._set_progress("vllm_cpu_setup", 52, "Проверяю старый процесс и освобождаю память перед запуском…")
        resources, cleanup = self._prepare_vllm_cpu_memory(distro, script, model, kv_cache_gb, log)
        if not resources.get("memory_safe"):
            available = resources.get("mem_available_gib", "unknown")
            required = resources.get("estimated_required_gib", "unknown")
            message = (
                f"vllm_cpu_blocked_insufficient_memory_after_cleanup:available={available}GiB;"
                f"estimated_required={required}GiB;use_low_ram_profile_or_close_memory_heavy_apps"
            )
            log(message)
            self._set_progress("vllm_cpu_setup", 100, "Запуск приостановлен: после очистки памяти всё ещё недостаточно ОЗУ.")
            return {
                "ok": False,
                "ready": False,
                "blocked": True,
                "skipped": True,
                "runtime": "vllm",
                "execution_mode": "cpu_only",
                "gpu_used": False,
                "wsl_distribution": distro,
                "model": model,
                "resources": resources,
                "cleanup": cleanup,
                "reason": message,
                "message": "Недостаточно свободной памяти даже после остановки старого vLLM.",
                "next_action": "Close memory-heavy applications or select Ollama, LM Studio, or remote vLLM/TGI.",
                "gateway_setup": None,
            }
        self._set_progress("vllm_cpu_setup", 65, "Запускаю vLLM CPU в надёжном eager-режиме…")
        self._run_command(
            [executable, "-d", distro, "--", "bash", script, "start", model, str(port), api_key, str(max_model_len), str(kv_cache_gb)],
            log,
            timeout=180,
            display_args=[executable, "-d", distro, "--", "bash", script, "start", model, str(port), "***", str(max_model_len), str(kv_cache_gb)],
        )

        self._vllm_cpu_runtime.update({"distro": distro, "port": port, "api_key": api_key, "model": model})
        self._set_progress("vllm_cpu_setup", 75, "Инициализирую модель; HTTP откроется только после полной готовности…")
        deadline = time.monotonic() + startup_timeout
        started_wait = time.monotonic()
        last_probe: dict[str, Any] = {}
        last_log = ""
        next_state_at = 0.0
        while time.monotonic() < deadline:
            last_probe = self._probe_openai_models("Local vLLM CPU", f"http://127.0.0.1:{port}/v1", api_key, 2.5)
            if last_probe.get("ready"):
                break
            now = time.monotonic()
            if now >= next_state_at:
                elapsed = int(now - started_wait)
                process_status = self._vllm_cpu_process_status(distro, script)
                if elapsed >= 10 and process_status.get("installed") and process_status.get("orphaned"):
                    failure_tail = self._tail_vllm_cpu_log(distro, script, 180)
                    if failure_tail:
                        log(failure_tail)
                    self._stop_vllm_cpu_group(distro, script, log)
                    if "InvalidCxxCompiler" in failure_tail or "No working C++ compiler" in failure_tail:
                        raise ControlPlaneError("vllm_cpu_missing_or_broken_cxx_compiler")
                    if "Cannot allocate memory" in failure_tail or "Out of memory" in failure_tail or "No available shared memory broadcast block" in failure_tail:
                        raise ControlPlaneError("vllm_cpu_worker_hung_or_oom_during_warmup")
                    raise ControlPlaneError("vllm_cpu_api_process_exited_with_orphaned_workers")
                if elapsed >= 10 and process_status.get("installed") and not process_status.get("group_running", process_status.get("running")):
                    failure_tail = self._tail_vllm_cpu_log(distro, script, 180)
                    if failure_tail:
                        log(failure_tail)
                    self._stop_vllm_cpu_group(distro, script, log)
                    if "InvalidCxxCompiler" in failure_tail or "No working C++ compiler" in failure_tail:
                        raise ControlPlaneError("vllm_cpu_missing_or_broken_cxx_compiler")
                    if "Cannot allocate memory" in failure_tail or "Out of memory" in failure_tail:
                        raise ControlPlaneError("vllm_cpu_insufficient_memory")
                    raise ControlPlaneError("vllm_cpu_server_exited_during_initialization")
                log(
                    "vllm_cpu_state=initializing "
                    f"elapsed={elapsed}s process_group_running={bool(process_status.get('group_running', process_status.get('running')))} "
                    f"main_running={bool(process_status.get('main_running', process_status.get('running')))} "
                    f"process_count={process_status.get('process_count', 0)} "
                    f"cpu_percent={process_status.get('cpu_percent', '0')} "
                    f"rss_mb={process_status.get('rss_mb', '0')} http_ready=false"
                )
                tail = self._tail_vllm_cpu_log(distro, script, 12)
                if tail and tail != last_log:
                    log(tail)
                    last_log = tail
                next_state_at = now + 30
            time.sleep(3)
        if not last_probe.get("ready"):
            tail = self._tail_vllm_cpu_log(distro, script, 180)
            if tail:
                log(tail)
            self._stop_vllm_cpu_group(distro, script, log)
            raise TimeoutError(f"vllm_cpu_server_not_ready_after_{startup_timeout}s")
        log(f"vllm_cpu_state=ready elapsed={int(time.monotonic() - started_wait)}s models={last_probe.get('models', [])}")

        gateway_result = None
        if bool(params.get("activate_gateway", True)):
            self._set_progress("vllm_cpu_setup", 86, "Подключаю vLLM CPU к Local Gateway :8080…")
            gateway_result = self.auto_configure_gateway({
                "port": gateway_port,
                "gateway_api_key": str(params.get("gateway_api_key", "gateway-local")),
                "gateway_model_alias": str(params.get("gateway_model_alias", "sales-local")),
                "priority": "vllm_cpu",
                "vllm_cpu_base_url": f"http://127.0.0.1:{port}/v1",
                "vllm_cpu_model": model,
                "vllm_cpu_api_key": api_key,
                "ollama_model": str(params.get("ollama_model", "qwen2.5:1.5b")),
                "lmstudio_model": str(params.get("lmstudio_model", "qwen2.5-1.5b-instruct")),
                "remote_base_url": str(params.get("remote_base_url", "")),
                "remote_model": str(params.get("remote_model", "")),
                "remote_api_key": str(params.get("remote_api_key", "")),
                "timeout_seconds": float(params.get("timeout_seconds", 600)),
                "probe_timeout_seconds": 5,
            })
            self._set_progress("vllm_cpu_setup", 100, "vLLM CPU запущен, проверен и активирован через Gateway.")
        else:
            self._set_progress("vllm_cpu_setup", 100, "vLLM CPU запущен и проверен; Gateway будет настроен общим мастером.")
        return {
            "ok": True,
            "runtime": "vllm",
            "execution_mode": "cpu_only",
            "gpu_used": False,
            "wsl_distribution": distro,
            "vllm": last_probe,
            "cleanup": cleanup,
            "resources": resources,
            "gateway_setup": gateway_result,
        }

    def _vllm_cpu_stop(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        if os.name != "nt":
            raise ValueError("local_vllm_cpu_stop_requires_windows_wsl2")
        executable = self._wsl_cli()
        if not executable:
            raise ValueError("wsl_cli_not_found")
        distro = self._select_wsl_distro(params.get("distro", self._vllm_cpu_runtime.get("distro", "")))
        result: dict[str, Any] = {}
        stop_error = ""
        try:
            # Stop must remain available even when WSL is under memory pressure.
            # The installer always persists this trusted script at the fixed path;
            # cleanup never accepts an operator-supplied shell path and never tries
            # to re-synchronize the project before terminating the distribution.
            script = "/usr/local/lib/enterprise-sales-ai/vllm_cpu.sh"
            result = self._run_command(
                [executable, "-d", distro, "--", "bash", script, "stop"],
                log, timeout=45, check=False,
            )
        except Exception as exc:
            stop_error = f"{type(exc).__name__}: {exc}"
            log(f"vllm_graceful_stop_failed={stop_error}")
        terminate_wsl = bool(params.get("terminate_wsl", True))
        termination: dict[str, Any] = {"requested": terminate_wsl, "returncode": None}
        terminated_cleanly = False
        if terminate_wsl:
            termination = self._run_command(
                [executable, "--terminate", distro], log, timeout=45, check=False
            )
            termination["requested"] = True
            if termination.get("returncode") == 0:
                terminated_cleanly = self._wait_wsl_distro_stopped(distro, timeout=15)
                termination["confirmed_stopped"] = terminated_cleanly
                log(f"wsl_terminate_confirmed distro={distro} stopped={str(terminated_cleanly).lower()}")
                if not terminated_cleanly:
                    # One bounded retry closes a common lifecycle race without touching
                    # unrelated WSL distributions or invoking global wsl --shutdown.
                    retry_termination = self._run_command(
                        [executable, "--terminate", distro], log, timeout=45, check=False
                    )
                    termination["retry"] = retry_termination
                    terminated_cleanly = retry_termination.get("returncode") == 0 and self._wait_wsl_distro_stopped(distro, timeout=15)
                    termination["confirmed_stopped"] = terminated_cleanly
        return {
            "stopped": not stop_error and int(result.get("returncode", 0) or 0) == 0,
            "execution_mode": "cpu_only",
            "wsl_distribution": distro,
            "command": result,
            "stop_error": stop_error,
            "wsl_terminated": terminate_wsl and terminated_cleanly,
            "termination": termination,
            "resource_effect": "vLLM stopped and the selected Ubuntu VM terminated" if terminate_wsl else "vLLM process stopped",
        }

    @staticmethod
    def _cli_command(executable: str, *arguments: str) -> list[str]:
        suffix = Path(executable).suffix.casefold()
        if os.name == "nt" and suffix in {".cmd", ".bat"}:
            command_processor = os.environ.get("COMSPEC") or shutil.which("cmd.exe") or "cmd.exe"
            return [command_processor, "/d", "/s", "/c", executable, *arguments]
        return [executable, *arguments]

    @staticmethod
    def _find_lms_cli() -> str | None:
        for name in ("lms", "lms.exe", "lms.cmd"):
            executable = shutil.which(name)
            if executable:
                return executable
        home = Path(os.environ.get("USERPROFILE") or Path.home())
        for candidate in (
            home / ".lmstudio" / "bin" / "lms.exe",
            home / ".lmstudio" / "bin" / "lms.cmd",
            home / ".lmstudio" / "bin" / "lms",
        ):
            if candidate.is_file():
                return str(candidate)
        return None

    def _release_ollama_models(self, log: Callable[[str], None]) -> dict[str, Any]:
        try:
            payload = self._http_json("http://127.0.0.1:11434/api/ps", timeout=2.0)
        except Exception as exc:
            return {"available": False, "released": [], "detail": f"{type(exc).__name__}: {exc}"}
        names: list[str] = []
        for row in payload.get("models", []) if isinstance(payload, dict) else []:
            if not isinstance(row, dict):
                continue
            name = str(row.get("name") or row.get("model") or "").strip()
            if name and name not in names:
                names.append(name)
        released: list[str] = []
        errors: list[str] = []
        for name in names:
            try:
                self._http_json(
                    "http://127.0.0.1:11434/api/generate",
                    {"model": name, "prompt": "", "stream": False, "keep_alive": 0},
                    timeout=20.0,
                )
                released.append(name)
                log(f"ollama_unloaded model={name}")
            except Exception as exc:
                errors.append(f"{name}:{type(exc).__name__}:{exc}")
                log(f"ollama_unload_failed model={name} error={type(exc).__name__}:{exc}")
        return {"available": True, "loaded_before": names, "released": released, "errors": errors}

    def _release_lmstudio(self, log: Callable[[str], None], *, stop_daemon: bool) -> dict[str, Any]:
        executable = self._find_lms_cli()
        if not executable:
            return {"available": False, "detail": "lms_cli_not_found", "commands": []}
        commands = [("unload", "--all"), ("server", "stop")]
        if stop_daemon:
            commands.append(("daemon", "down"))
        results: list[dict[str, Any]] = []
        for arguments in commands:
            command = self._cli_command(executable, *arguments)
            result = self._run_command(command, log, timeout=30, check=False)
            results.append({"arguments": list(arguments), **result})
        return {
            "available": True,
            "cli": executable,
            "stop_daemon": stop_daemon,
            "commands": results,
            "note": "LM Studio GUI is intentionally not terminated",
        }

    def _release_vllm_for_memory(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        if os.name != "nt":
            return {"supported": False, "detail": "windows_wsl_only"}
        if not self._wsl_cli():
            return {"supported": False, "detail": "wsl_cli_not_found"}
        try:
            return self._vllm_cpu_stop({
                "distro": params.get("distro", ""),
                "terminate_wsl": bool(params.get("terminate_wsl", True)),
            }, log)
        except Exception as exc:
            log(f"vllm_release_skipped error={type(exc).__name__}:{exc}")
            return {"supported": True, "stopped": False, "detail": f"{type(exc).__name__}: {exc}"}

    def _installation_storage_map(self) -> dict[str, Any]:
        """Describe project-managed paths separately from Windows/external products."""
        python_path = Path(sys.executable).resolve()
        managed_runtime = self.runtime_dir.resolve()
        try:
            python_managed = python_path.is_relative_to(managed_runtime)
        except AttributeError:  # pragma: no cover - Python 3.8 compatibility guard
            python_managed = str(python_path).casefold().startswith(str(managed_runtime).casefold() + os.sep)
        return {
            "central_windows_root": str(self.app.settings.home_dir),
            "project_managed": [
                {"component": "release_source", "path": str(self.root), "purpose": "public demo source and static assets", "lifecycle": "replace with a new extracted release"},
                {"component": "runtime", "path": str(self.runtime_dir), "purpose": "project-managed Python environment and runtime assets", "lifecycle": "persistent across release folders"},
                {"component": "state", "path": str(self.app.settings.state_dir), "purpose": "idempotency and local process state", "lifecycle": "project-managed"},
                {"component": "version_logs", "path": str(self.app.settings.version_logs_dir), "purpose": "sessions, traces, experiments and installation receipts", "lifecycle": "append-only evidence"},
                {"component": "traces", "path": str(self.app.settings.runs_dir), "purpose": "one folder per run", "lifecycle": "append-only evidence"},
                {"component": "control_jobs", "path": str(self.jobs_dir), "purpose": "one-click operation logs", "lifecycle": "project-managed"},
                {"component": "python_executable", "path": str(python_path), "purpose": "UI/API/engine process and project packages", "lifecycle": "managed venv" if python_managed else "pre-existing external Python"},
            ],
            "wsl_managed": [
                {"component": "vllm_runtime", "path": "$HOME/.enterprise-sales-ai/vllm-cpu", "purpose": "vLLM virtualenv, model cache, PID metadata and server log", "lifecycle": "inside selected Ubuntu distribution"},
                {"component": "bootstrap_script", "path": "/usr/local/lib/enterprise-sales-ai/vllm_cpu.sh", "purpose": "root-owned trusted lifecycle script", "lifecycle": "inside selected Ubuntu distribution"},
                {"component": "wsl_dynamic_disk", "path": r"%LOCALAPPDATA%\wsl\*\ext4.vhdx (or %LOCALAPPDATA%\Packages\CanonicalGroupLimited*\LocalState\ext4.vhdx)", "purpose": "dynamic Ubuntu filesystem containing apt/pip/model/runtime data", "lifecycle": "Windows-managed VHDX grows on writes and does not automatically shrink after deleting Linux files"},
            ],
            "external_or_windows_managed": [
                {"component": "Windows_WSL2", "path": "Windows optional feature and WSL distribution storage", "reason": "cannot safely live inside the release ZIP"},
                {"component": "Ollama", "path": "installation/model location selected by Ollama", "reason": "existing external provider; the project only calls its local API"},
                {"component": "LM_Studio", "path": "installation/model location selected by LM Studio", "reason": "existing external provider; the project only calls its local API"},
                {"component": "Docker_Desktop", "path": "installation/storage selected by Docker Desktop", "reason": "optional external enterprise contour"},
            ],
        }

    def _capture_host_resources(self) -> dict[str, Any]:
        """Collect a lightweight structured host sample without installing an agent."""
        usage = shutil.disk_usage(self.root)
        snapshot: dict[str, Any] = {
            "captured_at": self._now(),
            "host_os": platform.system(),
            "project_process_id": os.getpid(),
            "project_root": str(self.root),
            "managed_home": str(self.app.settings.home_dir),
            "disk": {
                "project_volume_total_bytes": int(usage.total),
                "project_volume_used_bytes": int(usage.used),
                "project_volume_free_bytes": int(usage.free),
            },
        }
        if hasattr(os, "getloadavg"):
            try:
                snapshot["cpu_load_average"] = [round(float(value), 3) for value in os.getloadavg()]
            except OSError:
                pass
        if os.name != "nt":
            snapshot["scope_note"] = "Linux build sample; Windows CPU/RAM/GPU/network counters are collected on the target machine."
            return snapshot

        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            snapshot["windows_counters_error"] = "powershell_not_found"
            return snapshot
        script = r'''
$ErrorActionPreference='SilentlyContinue'
$os=Get-CimInstance Win32_OperatingSystem
$cpu=[math]::Round((Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average,1)
$disks=@(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {[pscustomobject]@{drive=$_.DeviceID;size_bytes=[long]$_.Size;free_bytes=[long]$_.FreeSpace}})
$net=@(Get-NetAdapterStatistics | ForEach-Object {[pscustomobject]@{name=$_.Name;received_bytes=[long]$_.ReceivedBytes;sent_bytes=[long]$_.SentBytes}})
$netPerf=@(Get-CimInstance Win32_PerfFormattedData_Tcpip_NetworkInterface | ForEach-Object {[pscustomobject]@{name=$_.Name;bytes_per_sec=[long]$_.BytesTotalPersec;received_per_sec=[long]$_.BytesReceivedPersec;sent_per_sec=[long]$_.BytesSentPersec}})
$diskPerf=Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk | Where-Object {$_.Name -eq '_Total'} | Select-Object -First 1
$gpuControllers=@(Get-CimInstance Win32_VideoController | ForEach-Object {[pscustomobject]@{name=$_.Name;adapter_ram_bytes=[long]$_.AdapterRAM;driver=$_.DriverVersion;status=$_.Status}})
$wslVhdx=@(
  @(Get-Item "$env:LOCALAPPDATA\wsl\*\ext4.vhdx" -ErrorAction SilentlyContinue)
  @(Get-Item "$env:LOCALAPPDATA\Packages\CanonicalGroupLimited*\LocalState\ext4.vhdx" -ErrorAction SilentlyContinue)
) | Sort-Object FullName -Unique | ForEach-Object {[pscustomobject]@{path=$_.FullName;size_bytes=[long]$_.Length;last_write_utc=$_.LastWriteTimeUtc.ToString('o')}}
$gpuUtil=0.0
try {$gpuUtil=[math]::Round(((Get-Counter '\GPU Engine(*)\Utilization Percentage' -SampleInterval 1 -MaxSamples 1).CounterSamples | Measure-Object CookedValue -Maximum).Maximum,1)} catch {}
$processes=@(Get-CimInstance Win32_Process | Where-Object {$_.Name -match 'python|vmmem|wsl|vllm|ollama|lmstudio|llama|llmster'} | Select-Object Name,ProcessId,ParentProcessId,ExecutablePath,CreationDate)
[pscustomobject]@{
  cpu_percent=$cpu
  memory=[pscustomobject]@{total_bytes=[long]$os.TotalVisibleMemorySize*1024;free_bytes=[long]$os.FreePhysicalMemory*1024;pagefile_total_bytes=[long]$os.SizeStoredInPagingFiles*1024;pagefile_free_bytes=[long]$os.FreeSpaceInPagingFiles*1024}
  disks=$disks
  disk_io=[pscustomobject]@{bytes_per_sec=[long]$diskPerf.DiskBytesPersec;read_bytes_per_sec=[long]$diskPerf.DiskReadBytesPersec;write_bytes_per_sec=[long]$diskPerf.DiskWriteBytesPersec}
  network_adapters=$net
  network_rate=$netPerf
  gpu=[pscustomobject]@{max_engine_percent=$gpuUtil;controllers=$gpuControllers}
  wsl_vhdx=$wslVhdx
  related_processes=$processes
} | ConvertTo-Json -Depth 7 -Compress
'''
        creationflags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            completed = subprocess.run(
                [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                creationflags=creationflags,
                check=False,
            )
            if completed.returncode == 0 and completed.stdout.strip():
                snapshot["windows"] = json.loads(completed.stdout.strip())
            else:
                snapshot["windows_counters_error"] = (completed.stderr.strip() or f"exit_{completed.returncode}")[-1000:]
        except Exception as exc:
            snapshot["windows_counters_error"] = f"{type(exc).__name__}: {exc}"
        snapshot["scope_note"] = "CPU/RAM/GPU/disk-rate/network-rate are host counters. WSL VHDX sizes are exact file sizes at capture time; deletion inside Linux does not by itself compact a dynamic VHDX."
        return snapshot

    def _record_resource_sample(self, stage: str, state: str) -> None:
        job_id = getattr(self._job_context, "job_id", None)
        if not job_id:
            return
        with self._lock:
            row = self._jobs.get(job_id)
            if not row or row.get("operation") != "full_bootstrap":
                return
            path_value = (row.get("artifacts") or {}).get("resource_samples")
        if not path_value:
            return
        sample = self._capture_host_resources()
        sample.update({"job_id": job_id, "stage": stage, "stage_state": state})
        path = Path(path_value)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(sample, ensure_ascii=False) + "\n")

    def _finalize_installation_receipt(self, job_id: str) -> None:
        with self._lock:
            row = self._jobs.get(job_id)
            if not row or row.get("operation") != "full_bootstrap":
                return
            artifacts = dict(row.get("artifacts") or {})
        receipt_path = artifacts.get("installation_receipt")
        if not receipt_path:
            return
        self._record_resource_sample("bootstrap", "terminal")
        with self._lock:
            row = self._jobs[job_id]
            receipt = {
                "schema_version": "installation-receipt-v1",
                "application_version": "1.7.1",
                "job_id": job_id,
                "status": row.get("status"),
                "created_at": row.get("created_at"),
                "started_at": row.get("started_at"),
                "finished_at": row.get("finished_at"),
                "purpose": "Auditable zero-to-working-demo bootstrap on a Windows workstation",
                "storage_map": self._installation_storage_map(),
                "steps": list(row.get("steps") or []),
                "artifacts": artifacts,
                "error": row.get("error"),
                "measurement_notes": [
                    "Resource samples are captured at stage transitions and at terminal state.",
                    "Network and disk throughput are whole-host counters; correlate them with stage timestamps rather than treating them as exact per-process billing.",
                    "Local vLLM CPU declares gpu_used=false; Ollama and LM Studio may use GPU according to their own runtime settings.",
                    "Windows/WSL, Ollama, LM Studio and Docker remain externally managed platform components and are listed separately from project-managed files.",
                ],
            }
        target = Path(receipt_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        with self._lock:
            result = self._jobs[job_id].get("result")
            if isinstance(result, dict):
                result["installation_receipt"] = artifacts

    def _resource_snapshot(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        snapshot: dict[str, Any] = {
            **self._capture_host_resources(),
            "storage_map": self._installation_storage_map(),
            "endpoints": {
                "vllm_cpu": self._http_ready("http://127.0.0.1:8000/v1/models", 0.5),
                "ollama": self._http_ready("http://127.0.0.1:11434/api/ps", 0.5),
                "lmstudio": self._http_ready("http://127.0.0.1:1234/v1/models", 0.5),
            },
            "provider_processes": [],
        }
        if os.name == "nt":
            powershell = shutil.which("powershell.exe") or shutil.which("powershell")
            if powershell:
                script = (
                    "Get-Process -ErrorAction SilentlyContinue | "
                    "Where-Object {$_.ProcessName -match 'vmmem|wsl|vllm|ollama|lmstudio|llama|llmster'} | "
                    "Select-Object ProcessName,Id,CPU,WorkingSet64,PrivateMemorySize64 | ConvertTo-Json -Compress"
                )
                result = self._run_command(
                    [powershell, "-NoProfile", "-Command", script], log, timeout=30, check=False
                )
                raw="\n".join(result.get("output_tail", []))
                try:snapshot["provider_processes"]=json.loads(raw) if raw.strip() else []
                except (TypeError,ValueError,json.JSONDecodeError):snapshot["provider_processes"]=result.get("output_tail", [])
        log(json.dumps(snapshot, ensure_ascii=False))
        return snapshot

    def _low_ram_prepare(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        target = str(params.get("target", "")).strip().lower()
        if target not in {"vllm_cpu", "ollama", "lmstudio", "remote", "gateway"}:
            raise ValueError("unsupported_low_ram_target")
        snapshot_before=self._resource_snapshot({}, log)
        actions: dict[str, Any] = {}
        if target == "gateway":
            actions["gateway"] = {"skipped": True, "reason": "gateway_upstream_is_selected_at_request_time"}
        else:
            if target != "vllm_cpu":
                actions["vllm_cpu"] = self._release_vllm_for_memory({**params, "terminate_wsl": True}, log)
            if target != "ollama":
                actions["ollama"] = self._release_ollama_models(log)
            if target != "lmstudio":
                actions["lmstudio"] = self._release_lmstudio(log, stop_daemon=True)
        snapshot_after=self._resource_snapshot({}, log)
        return {
            "ok": True,
            "mode": "one_target_low_ram_isolation",
            "target_retained": target,
            "actions": actions,
            "snapshot_before": snapshot_before,
            "snapshot_after": snapshot_after,
        }

    def _release_ai_memory(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        force = bool(params.get("force_lmstudio_runtime", False))
        snapshot_before=self._resource_snapshot({}, log)
        self.app.reset_llm()
        gateway = self.stop_gateway()
        actions = {
            "gateway": gateway,
            "vllm_cpu": self._release_vllm_for_memory(params, log),
            "ollama": self._release_ollama_models(log),
            "lmstudio": self._release_lmstudio(
                log, stop_daemon=bool(params.get("stop_lmstudio_daemon", True))
            ),
        }
        if force:
            actions["lmstudio_force"] = self._force_lmstudio_runtime_stop(params, log)
        return {
            "ok": True,
            "active_llm_reset": True,
            "actions": actions,
            "snapshot_before": snapshot_before,
            "snapshot_after": self._resource_snapshot({}, log),
            "next_action": "Apply an AI selection again before the next request.",
        }

    def _lmstudio_server_start(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        """Start LM Studio's local API server from our UI without provider fallback."""
        port = int(params.get("port", 1234) or 1234)
        if not 1024 <= port <= 65535:
            raise ValueError("invalid_lmstudio_port")
        target_model = str(params.get("model") or "qwen2.5-1.5b-instruct").strip()
        endpoint = f"http://127.0.0.1:{port}/v1"
        self._set_progress("lmstudio_server_start", 4, "Проверяю LM Studio Local Server…")
        before = self._probe_openai_models("LM Studio", endpoint, "", timeout_seconds=2.0)
        if before.get("ready"):
            self._set_progress("lmstudio_server_start", 100, "LM Studio Server уже работает; повторный запуск не нужен.")
            return {
                "ready": True, "already_running": True, "endpoint": endpoint,
                "target_model": target_model, "models": before.get("models", []),
                "model_listed": target_model in (before.get("models") or []),
                "fallback_used": False, "checked_at": self._readiness_timestamp(),
            }

        lms = shutil.which("lms") or shutil.which("lms.exe") or shutil.which("lms.cmd")
        if not lms:
            # LM Studio documents this Windows location for the bundled CLI.
            # Calling the executable directly avoids forcing the user to bootstrap PATH.
            home = Path(os.environ.get("USERPROFILE") or str(Path.home()))
            candidates = [
                home / ".lmstudio" / "bin" / "lms.exe",
                home / ".lmstudio" / "bin" / "lms.cmd",
                home / ".lmstudio" / "bin" / "lms",
            ]
            lms = next((str(candidate) for candidate in candidates if candidate.is_file()), None)
        if not lms:
            raise ControlPlaneError(
                "lmstudio_cli_not_found: не найден lms ни в PATH, ни в %USERPROFILE%\\.lmstudio\\bin. "
                "Другой AI не подставлен. LM Studio должен быть установлен и хотя бы один раз инициализирован на этом Windows-профиле."
            )
        log(f"lmstudio_cli={lms}")
        self._set_progress("lmstudio_server_start", 15, "LM Studio найден. Проверяю состояние сервера…")
        status = self._run_command([lms, "server", "status", "--json", "--quiet"], log, timeout=30, check=False)
        self._set_progress("lmstudio_server_start", 28, f"Запускаю LM Studio Server на порту {port}…")
        start = self._run_command([lms, "server", "start", "--port", str(port)], log, timeout=90, check=False)
        # 'already running' can be a non-zero CLI result on some versions, so readiness
        # is the source of truth; never switch to Ollama/vLLM as a hidden fallback.
        self._set_progress("lmstudio_server_start", 45, "Жду HTTP endpoint LM Studio…")
        deadline = time.monotonic() + 90.0
        probe = before
        attempt = 0
        while time.monotonic() < deadline:
            attempt += 1
            probe = self._probe_openai_models("LM Studio", endpoint, "", timeout_seconds=2.0)
            if probe.get("ready"):
                break
            percent = min(92, 45 + attempt * 4)
            self._set_progress("lmstudio_server_start", percent, f"LM Studio запускается: проверка endpoint {attempt}…")
            time.sleep(1.2)
        if not probe.get("ready"):
            raise ControlPlaneError(
                "lmstudio_server_start_timeout: endpoint 127.0.0.1 не стал READY; "
                f"start_returncode={start.get('returncode')} detail={probe.get('detail')}"
            )
        models = list(probe.get("models") or [])
        model_listed = bool(target_model and target_model in models)
        message = "LM Studio Server READY." if model_listed or not target_model else "LM Studio Server READY; проверьте выбранную модель перед запросом."
        self._set_progress("lmstudio_server_start", 100, message)
        return {
            "ready": True, "already_running": False, "endpoint": endpoint,
            "target_model": target_model, "models": models, "model_listed": model_listed,
            "fallback_used": False, "lms_path": lms, "status_command": status,
            "start_command": start, "checked_at": self._readiness_timestamp(),
        }

    def _force_lmstudio_runtime_stop(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        if str(params.get("confirm", "")) != "KILL_LMSTUDIO_RUNTIME":
            raise ValueError("explicit_force_confirmation_required")
        if os.name != "nt":
            return {"supported": False, "detail": "windows_only", "targets": []}
        taskkill = shutil.which("taskkill.exe") or shutil.which("taskkill")
        if not taskkill:
            raise ValueError("taskkill_not_found")
        targets = ("lmstudio_service.exe", "lmstudio-service.exe", "llama-server.exe", "llmster.exe")
        results=[]
        for image_name in targets:
            result=self._run_command(
                [taskkill, "/IM", image_name, "/T", "/F"], log, timeout=30, check=False
            )
            results.append({"image_name":image_name, **result})
        return {
            "supported": True,
            "forced": True,
            "targets": list(targets),
            "results": results,
            "gui_preserved": True,
        }

    def _probe_openai_models(self, name: str, base_url: str, api_key: str = "", timeout_seconds: float = 2.5) -> dict[str, Any]:
        normalized_url = str(base_url or "").strip().rstrip("/")
        started = time.perf_counter()
        ready = False
        models: list[str] = []
        model_details: list[dict[str, Any]] = []
        max_model_len = 0
        detail = "not_reachable"
        if not normalized_url.startswith(("http://", "https://")):
            return {
                "name": name,
                "base_url": normalized_url,
                "ready": False,
                "models": [],
                "model_details": [],
                "max_model_len": 0,
                "latency_ms": 0.0,
                "detail": "invalid_or_missing_url",
            }
        try:
            headers = {"Authorization": f"Bearer {api_key or 'local'}"}
            request = urllib.request.Request(f"{normalized_url}/models", headers=headers)
            with urllib.request.urlopen(request, timeout=max(0.2, min(float(timeout_seconds), 15.0))) as response:
                body = json.loads(response.read().decode("utf-8"))
                status_code = response.status
            ready = 200 <= int(status_code) < 300
            detail = f"HTTP {status_code}"
            for item in body.get("data", []) if isinstance(body, dict) else []:
                if isinstance(item, dict) and item.get("id"):
                    models.append(str(item["id"]))
                    row = {"id": str(item["id"])}
                    for field in ("max_model_len", "context_length", "max_context_length", "n_ctx", "context_window"):
                        try:
                            value = int(item.get(field, 0) or 0)
                        except (TypeError, ValueError):
                            value = 0
                        if value > 0:
                            row["max_model_len"] = value
                            max_model_len = max(max_model_len, value)
                            break
                    model_details.append(row)
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
        return {
            "name": name,
            "base_url": normalized_url,
            "ready": ready,
            "models": models[:20],
            "model_details": model_details[:20],
            "max_model_len": max_model_len,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "detail": detail,
        }

    def _readiness_timestamp(self) -> dict[str, str]:
        now = datetime.now().astimezone()
        return {
            "checked_at": now.isoformat(timespec="seconds"),
            "checked_at_display": now.strftime("%d.%m.%Y %H:%M:%S"),
        }

    def _load_ai_readiness_receipt(self) -> dict[str, Any]:
        try:
            payload = json.loads(self.ai_readiness_path.read_text(encoding="utf-8"))
            return payload if isinstance(payload, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _persist_ai_readiness(self, rows: list[dict[str, Any]], stamp: dict[str, str]) -> dict[str, Any]:
        previous = self._load_ai_readiness_receipt()
        previous_rows = previous.get("providers", {}) if isinstance(previous.get("providers"), dict) else {}
        providers: dict[str, Any] = {}
        for row in rows:
            name = str(row.get("name", ""))
            old = previous_rows.get(name, {}) if isinstance(previous_rows.get(name), dict) else {}
            last_ready_at = stamp["checked_at"] if row.get("ready") else str(old.get("last_ready_at", ""))
            last_ready_at_display = stamp["checked_at_display"] if row.get("ready") else str(old.get("last_ready_at_display", ""))
            providers[name] = {
                "ready": bool(row.get("ready")),
                "detail": str(row.get("detail", "")),
                "models": list(row.get("models") or [])[:20],
                "checked_at": stamp["checked_at"],
                "checked_at_display": stamp["checked_at_display"],
                "last_ready_at": last_ready_at,
                "last_ready_at_display": last_ready_at_display,
            }
            row["checked_at"] = stamp["checked_at"]
            row["checked_at_display"] = stamp["checked_at_display"]
            row["last_ready_at"] = last_ready_at
            row["last_ready_at_display"] = last_ready_at_display
            if row.get("ready"):
                row["maintenance_state"] = "ready_no_reinstall"
                row["maintenance_message"] = "Работает; переустанавливать не нужно."
            elif "model_not_found:" in str(row.get("detail", "")):
                row["maintenance_state"] = "model_missing"
                row["maintenance_message"] = "Нужна модель/исправление конфигурации; переустановка приложения не обязательна."
            elif "10061" in str(row.get("detail", "")) or "not_reachable" in str(row.get("detail", "")):
                row["maintenance_state"] = "stopped_or_offline"
                row["maintenance_message"] = "Endpoint не запущен; сама установка может быть исправна."
            else:
                row["maintenance_state"] = "needs_attention"
                row["maintenance_message"] = "Нужна диагностика перед переустановкой."
        receipt = {
            "schema_version": "ai-readiness-v1",
            "checked_at": stamp["checked_at"],
            "checked_at_display": stamp["checked_at_display"],
            "providers": providers,
        }
        try:
            temp = self.ai_readiness_path.with_suffix(".json.tmp")
            temp.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(self.ai_readiness_path)
        except OSError:
            pass
        return receipt

    def _inspect_vllm_persistent_state(self, payload: dict[str, Any], probe: dict[str, Any], stamp: dict[str, str]) -> dict[str, Any]:
        model = str(payload.get("vllm_cpu_model", self._vllm_cpu_runtime.get("model", "HuggingFaceTB/SmolLM2-135M-Instruct"))).strip()
        result: dict[str, Any] = {
            "checked_at": stamp["checked_at"],
            "checked_at_display": stamp["checked_at_display"],
            "ready": bool(probe.get("ready")),
            "model": model,
            "reinstall_required": False,
            "start_required": False,
            "state": "unknown",
            "message": "Состояние ещё не определено.",
            "runtime": {},
        }
        if probe.get("ready"):
            models = list(probe.get("models") or [])
            requested_context = int(payload.get("vllm_cpu_max_model_len", payload.get("max_model_len", 2048)) or 2048)
            actual_context = int(probe.get("max_model_len", 0) or 0)
            result["requested_max_model_len"] = requested_context
            result["actual_max_model_len"] = actual_context
            if models and model and model not in models:
                result.update({
                    "state": "configuration_mismatch",
                    "ready": False,
                    "start_required": True,
                    "message": f"Endpoint отвечает, но модель {model} не опубликована. Нужен перезапуск/переключение, не полная переустановка.",
                })
            elif actual_context > 0 and actual_context != requested_context:
                result.update({
                    "state": "configuration_mismatch",
                    "ready": False,
                    "start_required": True,
                    "message": f"Endpoint отвечает, но context={actual_context}, ожидается {requested_context}. Нужен перезапуск с правильным контекстом, не переустановка runtime/model.",
                })
            else:
                result.update({
                    "state": "ready_no_reinstall",
                    "message": f"vLLM уже READY: модель и context={requested_context} подтверждены. Переустанавливать и повторно запускать не нужно.",
                })
            return result
        if os.name != "nt":
            result.update({"state": "unsupported_host", "message": "Local vLLM CPU one-click предназначен для Windows + WSL2."})
            return result
        if not self._wsl_cli():
            result.update({
                "state": "install_required", "reinstall_required": True,
                "message": "WSL2 не найден. Нужно установить/восстановить WSL2.",
            })
            return result
        distros = self._wsl_distros()
        if not distros:
            result.update({
                "state": "install_required", "reinstall_required": True,
                "message": "Ubuntu WSL2 не найдена. Нужно установить/инициализировать Ubuntu.",
            })
            return result
        try:
            distro = self._select_wsl_distro(str(payload.get("distro", "")))
        except Exception:
            distro = next((name for name in distros if "ubuntu" in name.casefold()), distros[0])
        result["distro"] = distro
        script = "/usr/local/lib/enterprise-sales-ai/vllm_cpu.sh"
        runtime = self._vllm_cpu_runtime_ready(distro, script, model)
        result["runtime"] = runtime
        if runtime.get("ready"):
            result.update({
                "state": "installed_stopped",
                "start_required": True,
                "message": "Runtime и модель уже установлены. Нужен только холодный запуск; переустанавливать не нужно.",
            })
            return result
        if runtime:
            missing = [name for name, key in (("Linux dependencies", "system_ready"), ("vLLM environment", "environment_ready"), ("model snapshot", "model_ready")) if not runtime.get(key)]
            result.update({
                "state": "repair_or_reinstall_required",
                "reinstall_required": True,
                "start_required": True,
                "message": "Обнаружена неполная установка: " + ", ".join(missing or ["runtime integrity"]) + ". Нужно восстановить/переустановить отсутствующие части.",
            })
            return result
        result.update({
            "state": "repair_or_reinstall_required",
            "reinstall_required": True,
            "start_required": True,
            "message": "Не удалось подтвердить целостность сохранённого runtime/model. Нужен запуск восстановления; полная переустановка выполняется только если fast-check подтвердит повреждение.",
        })
        return result

    def auto_attach_existing_ai(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Lightweight startup handoff: reuse healthy endpoints, never install or cold-start a model."""
        payload = dict(payload or {})
        stamp = self._readiness_timestamp()
        discovery = self.discover_llm(payload)
        rows = list(discovery.get("candidates") or [])
        local_probe = next((row for row in rows if row.get("name") == "Local vLLM CPU"), {
            "name": "Local vLLM CPU", "ready": False, "models": [], "detail": "not_reachable"
        })
        vllm_state = self._inspect_vllm_persistent_state(payload, local_probe, stamp)

        requested_port = int(payload.get("port", 8080) or 8080)
        gateway_api_key = str(payload.get("gateway_api_key", "gateway-local"))
        gateway_model_alias = str(payload.get("gateway_model_alias", "sales-local")).strip() or "sales-local"
        timeout = max(1.0, min(float(payload.get("timeout_seconds", 600) or 600), 900.0))
        priority = str(payload.get("priority", "auto")).strip().lower()
        if priority not in {"auto", "ollama", "lmstudio", "vllm_cpu", "remote"}:
            priority = "auto"
        specs = {
            "ollama": ("Ollama OpenAI API", "Ollama", "http://127.0.0.1:11434/v1", "ollama", str(payload.get("ollama_model", "qwen2.5:1.5b")).strip()),
            "lmstudio": ("LM Studio", "LM Studio", "http://127.0.0.1:1234/v1", "", str(payload.get("lmstudio_model", "qwen2.5-1.5b-instruct")).strip()),
            "vllm_cpu": ("Local vLLM CPU", "Local vLLM CPU", str(payload.get("vllm_cpu_base_url", "http://127.0.0.1:8000/v1")).strip().rstrip("/"), str(payload.get("vllm_cpu_api_key", "vllm-local")), str(payload.get("vllm_cpu_model", "HuggingFaceTB/SmolLM2-135M-Instruct")).strip()),
            "remote": ("Remote vLLM/TGI", "Remote vLLM/TGI", str(payload.get("remote_base_url", "")).strip().rstrip("/"), str(payload.get("remote_api_key", "")), str(payload.get("remote_model", "")).strip()),
        }
        orders = {
            "auto": ["ollama", "lmstudio", "remote", "vllm_cpu"],
            "ollama": ["ollama", "lmstudio", "remote", "vllm_cpu"],
            "lmstudio": ["lmstudio", "ollama", "remote", "vllm_cpu"],
            "vllm_cpu": ["vllm_cpu", "ollama", "lmstudio", "remote"],
            "remote": ["remote", "ollama", "lmstudio", "vllm_cpu"],
        }
        by_name = {str(row.get("name")): row for row in rows}
        upstreams: list[GatewayUpstream] = []
        skipped: list[dict[str, str]] = []
        for key in orders[priority]:
            probe_name, public_name, base_url, api_key, model = specs[key]
            if not base_url or not model:
                skipped.append({"name": public_name, "reason": "not_configured"})
                continue
            probe = by_name.get(probe_name, {})
            models = list(probe.get("models") or [])
            if not probe.get("ready"):
                skipped.append({"name": public_name, "reason": str(probe.get("detail", "not_reachable"))})
                continue
            if key == "vllm_cpu" and vllm_state.get("state") != "ready_no_reinstall":
                skipped.append({"name": public_name, "reason": f"vllm_not_reused:{vllm_state.get('state', 'unknown')}"})
                continue
            if models and model not in models:
                skipped.append({"name": public_name, "reason": f"model_not_found:{model}"})
                continue
            upstreams.append(GatewayUpstream(
                name=public_name, base_url=base_url, api_key=api_key, enabled=True,
                timeout_seconds=timeout, model=model,
            ))

        gateway_action = "not_started_no_ready_upstream"
        if upstreams:
            current = self.app.gateway.status()
            if current.get("running") and int(current.get("port", requested_port)) != requested_port:
                self.app.gateway.stop()
                current = self.app.gateway.status()
            if not current.get("running"):
                self.app.gateway.port = requested_port
                self.app.gateway.configure(
                    upstreams=upstreams,
                    gateway_api_key=gateway_api_key,
                    gateway_model_alias=gateway_model_alias,
                )
                self.app.gateway.start()
                gateway_action = "started_from_existing_endpoints"
            else:
                self.app.gateway.configure(
                    upstreams=upstreams,
                    gateway_api_key=gateway_api_key,
                    gateway_model_alias=gateway_model_alias,
                )
                gateway_action = "reused_running_gateway"
            discovery = self.discover_llm(payload)
            rows = list(discovery.get("candidates") or [])
        receipt = self._persist_ai_readiness(rows, stamp)
        return {
            "ok": True,
            "mode": "startup_auto_attach_existing_only",
            "checked_at": stamp["checked_at"],
            "checked_at_display": stamp["checked_at_display"],
            "installs_started": False,
            "cold_model_start_started": False,
            "gateway_action": gateway_action,
            "selected_upstreams": [item.public() for item in upstreams],
            "skipped": skipped,
            "vllm_cpu": vllm_state,
            "discovery": {"candidates": rows, "local_gateway": self.app.gateway.status()},
            "readiness_receipt": str(self.ai_readiness_path),
            "receipt": receipt,
        }

    def discover_llm(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = dict(payload or {})
        candidates: list[tuple[str, str, str]] = [
            ("Ollama OpenAI API", "http://127.0.0.1:11434/v1", "ollama"),
            ("LM Studio", "http://127.0.0.1:1234/v1", ""),
            ("Local vLLM CPU", str(payload.get("vllm_cpu_base_url", "http://127.0.0.1:8000/v1")).strip().rstrip("/"), str(payload.get("vllm_cpu_api_key", "vllm-local"))),
            ("Local gateway 8080", self.app.gateway.base_url, str(payload.get("gateway_api_key", "gateway-local"))),
        ]
        remote_url = str(payload.get("remote_base_url", "")).strip().rstrip("/")
        if remote_url and remote_url not in {item[1] for item in candidates}:
            candidates.append(("Remote vLLM/TGI", remote_url, str(payload.get("remote_api_key", ""))))
        rows = [self._probe_openai_models(name, base_url, api_key) for name, base_url, api_key in candidates]
        stamp = self._readiness_timestamp()
        for row in rows:
            models = " ".join(str(item).casefold() for item in row.get("models", []))
            measured_135m = "smollm2-135m" in models or "smollm-135m" in models
            row["readiness_semantics"] = "transport_and_model_listing_only"
            row["task_capabilities"] = {
                "platform_qa": "blocked_by_measured_capability_gate" if measured_135m else "not_blocked",
                "abcd_benchmark": "available",
            }
        receipt = self._persist_ai_readiness(rows, stamp)
        return {
            "candidates": rows,
            "local_gateway": self.app.gateway.status(),
            "checked_at": stamp["checked_at"],
            "checked_at_display": stamp["checked_at_display"],
            "readiness_receipt": receipt,
        }

    def gateway_status(self) -> dict[str, Any]:
        return self.app.gateway.status()

    def start_gateway(self, payload: dict[str, Any]) -> dict[str, Any]:
        requested_port = int(payload.get("port", 8080))
        if not 1024 <= requested_port <= 65535:
            raise ValueError("gateway_port_must_be_between_1024_and_65535")
        current = self.app.gateway.status()
        if current.get("running") and int(current.get("port", requested_port)) != requested_port:
            raise ValueError("stop_gateway_before_changing_port")
        if not current.get("running"):
            self.app.gateway.port = requested_port
        upstream_rows = payload.get("upstreams")
        if not isinstance(upstream_rows, list):
            raise ValueError("gateway_upstreams_must_be_a_list")
        upstreams: list[GatewayUpstream] = []
        for row in upstream_rows:
            if not isinstance(row, dict):
                continue
            upstreams.append(GatewayUpstream(
                name=str(row.get("name", "upstream")),
                base_url=str(row.get("base_url", "")),
                api_key=str(row.get("api_key", "")),
                enabled=bool(row.get("enabled", True)),
                timeout_seconds=float(row.get("timeout_seconds", 300)),
                model=str(row.get("model", "")),
            ))
        self.app.gateway.configure(
            upstreams=upstreams,
            gateway_api_key=str(payload.get("gateway_api_key", "gateway-local")),
            gateway_model_alias=str(payload.get("gateway_model_alias", "sales-local")),
        )
        status = self.app.gateway.start()
        # Verify the actual public OpenAI-compatible endpoint after the listener starts.
        discovery = self.discover_llm({"gateway_api_key": str(payload.get("gateway_api_key", "gateway-local"))})
        gateway_row = next((row for row in discovery["candidates"] if row["name"] == "Local gateway 8080"), None)
        return {"status": status, "probe": gateway_row}

    def stop_gateway(self) -> dict[str, Any]:
        return self.app.gateway.stop()

    def auto_configure_gateway(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Detect ready OpenAI-compatible servers, start the proxy and activate it.

        The gateway itself never performs inference. Upstreams may be GPU-backed
        Ollama/LM Studio/remote vLLM/TGI or the explicitly selected local vLLM CPU
        server managed through WSL2.
        """
        requested_port = int(payload.get("port", 8080))
        if not 1024 <= requested_port <= 65535:
            raise ValueError("gateway_port_must_be_between_1024_and_65535")
        timeout = float(payload.get("timeout_seconds", 300))
        if not 1 <= timeout <= 900:
            raise ValueError("llm_timeout_must_be_between_1_and_900_seconds")
        probe_timeout = float(payload.get("probe_timeout_seconds", 3.0))
        priority = str(payload.get("priority", "auto")).strip().lower()
        if priority not in {"auto", "ollama", "lmstudio", "vllm_cpu", "remote"}:
            raise ValueError("unsupported_gateway_priority")

        candidates = {
            "ollama": {
                "name": "Ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "api_key": "ollama",
                "model": str(payload.get("ollama_model", "qwen2.5:1.5b")).strip(),
            },
            "lmstudio": {
                "name": "LM Studio",
                "base_url": "http://127.0.0.1:1234/v1",
                "api_key": "",
                "model": str(payload.get("lmstudio_model", "qwen2.5-1.5b-instruct")).strip(),
            },
            "vllm_cpu": {
                "name": "Local vLLM CPU",
                "base_url": str(payload.get("vllm_cpu_base_url", "http://127.0.0.1:8000/v1")).strip().rstrip("/"),
                "api_key": str(payload.get("vllm_cpu_api_key", "vllm-local")),
                "model": str(payload.get("vllm_cpu_model", "")).strip(),
            },
            "remote": {
                "name": "Remote vLLM/TGI",
                "base_url": str(payload.get("remote_base_url", "")).strip().rstrip("/"),
                "api_key": str(payload.get("remote_api_key", "")),
                "model": str(payload.get("remote_model", "")).strip(),
            },
        }
        orders = {
            "auto": ["ollama", "lmstudio", "remote", "vllm_cpu"],
            "ollama": ["ollama", "lmstudio", "remote", "vllm_cpu"],
            "lmstudio": ["lmstudio", "ollama", "remote", "vllm_cpu"],
            "vllm_cpu": ["vllm_cpu", "ollama", "lmstudio", "remote"],
            "remote": ["remote", "ollama", "lmstudio", "vllm_cpu"],
        }
        probes: list[dict[str, Any]] = []
        upstreams: list[GatewayUpstream] = []
        skipped: list[dict[str, str]] = []
        for key in orders[priority]:
            row = candidates[key]
            if not row["base_url"] or not row["model"]:
                skipped.append({"name": row["name"], "reason": "not_configured"})
                continue
            probe = self._probe_openai_models(row["name"], row["base_url"], row["api_key"], probe_timeout)
            requested_model = row["model"]
            if probe["ready"] and probe["models"] and requested_model not in probe["models"]:
                probe["ready"] = False
                probe["detail"] = f"model_not_found:{requested_model}"
            probes.append(probe)
            if not probe["ready"]:
                skipped.append({"name": row["name"], "reason": probe["detail"]})
                continue
            upstreams.append(GatewayUpstream(
                name=row["name"],
                base_url=row["base_url"],
                api_key=row["api_key"],
                enabled=True,
                timeout_seconds=timeout,
                model=requested_model,
            ))

        if not upstreams:
            raise ValueError("no_ready_openai_compatible_llm_upstreams")

        current = self.app.gateway.status()
        if current.get("running"):
            self.app.gateway.stop()
        self.app.gateway.port = requested_port
        gateway_api_key = str(payload.get("gateway_api_key", "gateway-local"))
        gateway_model_alias = str(payload.get("gateway_model_alias", "sales-local")).strip() or "sales-local"
        self.app.gateway.configure(
            upstreams=upstreams,
            gateway_api_key=gateway_api_key,
            gateway_model_alias=gateway_model_alias,
        )
        gateway_status = self.app.gateway.start()
        activation = self.test_llm({
            "base_url": self.app.gateway.base_url,
            "api_key": gateway_api_key,
            "model": gateway_model_alias,
            "timeout_seconds": timeout,
            "strict_errors": False,
            "selection_mode": "gateway_router",
            "selection_name": "Local Gateway 8080",
        }, activate=True)
        selected_names = [item.name for item in upstreams]
        inference_policy = "proxy_routes_to_local_vllm_cpu" if "Local vLLM CPU" in selected_names else "proxy_only_no_cpu_model_process"
        return {
            "ok": True,
            "mode": "one_click_gateway_setup",
            "inference_policy": inference_policy,
            "priority": priority,
            "detected": probes,
            "selected_upstreams": [item.public() for item in upstreams],
            "skipped": skipped,
            "gateway": gateway_status,
            "activation": activation,
            "provider_status": self.app.llm.status(),
        }

    def test_llm(self, payload: dict[str, Any], activate: bool = False) -> dict[str, Any]:
        base_url = str(payload.get("base_url", "")).strip().rstrip("/")
        api_key = str(payload.get("api_key", "")).strip()
        model = str(payload.get("model", "")).strip()
        timeout = float(payload.get("timeout_seconds", 300))
        if not 1 <= timeout <= 900:
            raise ValueError("llm_timeout_must_be_between_1_and_900_seconds")
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("llm_base_url_must_be_http_or_https")
        if not model:
            raise ValueError("llm_model_is_required")
        result = self.app.probe_llm(base_url=base_url, api_key=api_key, model=model, timeout_seconds=timeout)
        if activate:
            strict_errors = bool(payload.get("strict_errors", False))
            selection_mode = str(payload.get("selection_mode", "strict_direct" if strict_errors else "gateway_router")).strip()
            selection_name = str(payload.get("selection_name", model)).strip() or model
            self.app.activate_llm(
                base_url=base_url, api_key=api_key, model=model, timeout_seconds=timeout,
                strict_errors=strict_errors, selection_mode=selection_mode, selection_name=selection_name,
            )
            result["activated"] = True
            result["strict_errors"] = strict_errors
            result["selection_mode"] = selection_mode
            result["selection_name"] = selection_name
            result["provider_status"] = self.app.llm.status()
        else:
            result["activated"] = False
        return result

    def reset_llm(self) -> dict[str, Any]:
        self.app.reset_llm()
        return self.app.llm.status()

    def _run_job(self, job_id: str, params: dict[str, Any]) -> None:
        self._job_context.job_id = job_id
        with self._lock:
            row = self._jobs[job_id]
            row.update(status="running", started_at=self._now(), progress=2, message="Запуск операции…")
        log_path = Path(row["log_path"])

        def log(message: str) -> None:
            text = str(message).rstrip()
            if not text:
                return
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write(text + "\n")
            with self._lock:
                target = self._jobs[job_id]
                tail = target.setdefault("log_tail", [])
                tail.extend(text.splitlines())
                target["log_tail"] = tail[-240:]
                target["message"] = text.splitlines()[-1][:300]

        try:
            log(f"operation={row['operation']} started_at={row['started_at']}")
            result = self._operations[row["operation"]](params, log)
            if job_id in self._cancelled:
                raise ControlPlaneError("operation_cancelled")
            with self._lock:
                row = self._jobs[job_id]
                if isinstance(result, dict) and result.get("blocked"):
                    row.update(status="paused", finished_at=self._now(), progress=100, message=str(result.get("message") or "Операция приостановлена."), result=result)
                else:
                    row.update(status="completed", finished_at=self._now(), progress=100, message="Операция завершена.", result=result)
            log("status=paused" if isinstance(result, dict) and result.get("blocked") else "status=completed")
        except ControlPlanePause as exc:
            log(f"PAUSED ControlPlanePause: {exc}")
            with self._lock:
                row = self._jobs[job_id]
                row.update(status="paused", finished_at=self._now(), message=str(exc), result=exc.result, error=None)
        except Exception as exc:
            cancelled = job_id in self._cancelled
            log(f"{'CANCELLED' if cancelled else 'ERROR'} {type(exc).__name__}: {exc}")
            self._fail_running_step(str(exc))
            with self._lock:
                row = self._jobs[job_id]
                if cancelled:
                    row.update(status="cancelled", finished_at=self._now(), progress=100, message="Операция отменена.", error=None)
                else:
                    row.update(status="failed", finished_at=self._now(), progress=100, message="Операция завершилась ошибкой.", error=f"{type(exc).__name__}: {exc}")
        finally:
            try:
                self._finalize_installation_receipt(job_id)
            except Exception as exc:
                log(f"installation_receipt_failed {type(exc).__name__}: {exc}")
            with self._lock:
                self._active_processes.pop(job_id, None)
            self._job_context.job_id = None

    def _set_progress(self, operation: str, value: int, message: str) -> None:
        with self._lock:
            for row in self._jobs.values():
                if row["operation"] == operation and row["status"] == "running":
                    row["progress"] = max(0, min(int(value), 100))
                    row["message"] = message

    def _bootstrap_local_vllm(self, params: dict[str, Any], model: str, log: Callable[[str], None]) -> dict[str, Any]:
        """Prepare the optional WSL/vLLM branch only when it was selected."""
        self._set_progress("full_bootstrap", 24, "Проверяю WSL2 и Ubuntu 24.04…")
        self._set_job_step("wsl", "running", "Проверка WSL2 и Ubuntu 24.04")
        if not self._wsl_cli() or not self._wsl_distros():
            install = self._vllm_cpu_install_wsl({}, log)
            time.sleep(3)
            distros = self._wsl_distros()
            if not distros:
                self._set_job_step("wsl", "paused", "Нужна перезагрузка Windows; затем нажмите ту же кнопку")
                self._skip_pending_steps("Продолжится после перезагрузки")
                raise ControlPlanePause(
                    "WSL2 установлен. Перезагрузите Windows и снова нажмите «Установить и запустить всё».",
                    {"ready": False, "resume_required": True, "reason": "windows_restart_required", "installer": install},
                )
        distro = self._select_wsl_distro(params.get("distro", ""))
        executable = self._wsl_cli()
        assert executable
        try:
            self._ensure_wsl_responsive(distro, log)
        except ControlPlaneError as exc:
            detail = str(exc)
            if "wsl_vhdx_auto_repair" in detail or "sharing_violation" in detail.casefold():
                self._set_job_step("wsl", "failed", "WSL VHDX не удалось автоматически восстановить", detail)
                raise
            self._set_job_step("wsl", "paused", "Ubuntu требует завершить первичную инициализацию")
            self._skip_pending_steps("Продолжится после инициализации Ubuntu")
            raise ControlPlanePause(
                "Откройте Ubuntu 24.04 один раз, завершите первичную инициализацию и снова нажмите кнопку.",
                {"ready": False, "resume_required": True, "reason": "ubuntu_first_run_required", "detail": detail},
            ) from exc
        self._set_job_step("wsl", "completed", f"WSL2 готов: {distro}; VHDX self-heal включён")

        self._set_progress("full_bootstrap", 34, "Подготавливаю Local vLLM CPU и проверяю память…")
        self._set_job_step("vllm", "running", "vLLM CPU, C++ toolchain, модель и memory preflight")
        vllm_result: dict[str, Any] | None = None
        vllm_issue = ""
        try:
            vllm_result = self._vllm_cpu_setup({
                "distro": distro,"model": model,"port": int(params.get("vllm_port", 8000)),
                "api_key": str(params.get("vllm_api_key", "vllm-local")),
                "max_model_len": int(params.get("max_model_len", 2048)),"kv_cache_gb": int(params.get("kv_cache_gb", 1)),
                "startup_timeout_seconds": int(params.get("startup_timeout_seconds", 900)),
                "gateway_port": int(params.get("gateway_port", 8080)),"gateway_api_key": str(params.get("gateway_api_key", "gateway-local")),
                "gateway_model_alias": str(params.get("gateway_model_alias", "sales-local")),
                "ollama_model": str(params.get("ollama_model", "qwen2.5:1.5b")),
                "lmstudio_model": str(params.get("lmstudio_model", "qwen2.5-1.5b-instruct")),
                "remote_base_url": str(params.get("remote_base_url", "")),"remote_model": str(params.get("remote_model", "")),
                "remote_api_key": str(params.get("remote_api_key", "")),"timeout_seconds": float(params.get("timeout_seconds", 900)),
                "activate_gateway": False,
            }, log)
            if vllm_result.get("ready", bool(vllm_result.get("vllm"))):
                self._set_job_step("vllm", "completed", "Local vLLM CPU готов", vllm_result.get("vllm"))
            else:
                vllm_issue = str(vllm_result.get("reason", "local_vllm_cpu_skipped"))
                self._set_job_step("vllm", "skipped", "Local vLLM CPU пропущен; выбираю внешний AI", {"reason": vllm_issue})
        except (ControlPlaneError, TimeoutError) as exc:
            vllm_issue = str(exc)
            recoverable = any(marker in vllm_issue for marker in (
                "insufficient_memory", "worker_hung_or_oom", "server_exited_during_initialization",
                "api_process_exited_with_orphaned_workers", "server_not_ready_after",
            ))
            if not recoverable:raise
            log(f"vllm_cpu_optional_unavailable={vllm_issue}")
            self._set_job_step("vllm", "skipped", "Local vLLM CPU не запущен: недостаточно ресурса", {"reason": vllm_issue})
        return {
            "wsl": {"distribution": distro, "initialized": True},
            "local_vllm_cpu": {
                "ready": bool(vllm_result and vllm_result.get("ready", vllm_result.get("vllm"))),
                "skipped": bool(vllm_result and vllm_result.get("skipped")),"issue": vllm_issue,"result": vllm_result,
            },
        }

    def _full_bootstrap(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        """Idempotent, resumable zero-to-chat setup for a Windows client.

        Heavy assets live outside the release folder. Local vLLM CPU is prepared when
        possible, but low-memory machines continue through a ready GPU/remote provider
        instead of failing the whole client installation.
        """
        if os.name != "nt":
            raise ControlPlaneError("full_bootstrap_requires_windows_10_or_11")

        result: dict[str, Any] = {
            "version": "1.7.1",
            "ready": False,
            "resumable": True,
            "storage_map": self._installation_storage_map(),
        }
        model = self._safe_local_model_id(params.get("model", "HuggingFaceTB/SmolLM2-135M-Instruct"))
        include_docker = bool(params.get("include_docker", False))
        run_validation = bool(params.get("run_validation", True))
        provider_priority = str(params.get("provider_priority", "auto")).strip().lower() or "auto"

        self._set_progress("full_bootstrap", 4, "Проверяю Windows, Python, API и свободное место…")
        self._set_job_step("preflight", "running", "Проверка компьютера и локального API")
        free_gb = shutil.disk_usage(self.root).free / (1024 ** 3)
        preflight = {
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "api_ready": self._http_ready(f"{self.local_base_url}/api/health"),
            "free_disk_gb": round(free_gb, 1),
            "model": model,
            "provider_priority": provider_priority,
        }
        if free_gb < 8:
            raise ControlPlaneError(f"insufficient_free_disk_space:{free_gb:.1f}GiB_available;8GiB_required")
        self._set_job_step("preflight", "completed", "Компьютер и локальный API готовы", preflight)
        result["preflight"] = preflight

        self._set_progress("full_bootstrap", 12, "Устанавливаю enterprise Python-пакеты и LangGraph…")
        self._set_job_step("python", "running", "Установка/проверка enterprise Python-пакетов")
        enterprise = self._install_enterprise({}, log)
        langgraph = self._install_langgraph({}, log)
        self._set_job_step("python", "completed", "Enterprise Python и LangGraph готовы")
        result["python"] = {"enterprise": enterprise, "langgraph": langgraph}

        prepare_local_vllm = provider_priority in {"auto", "vllm_cpu"}
        if prepare_local_vllm:
            result.update(self._bootstrap_local_vllm(params, model, log))
        else:
            reason = f"provider_priority={provider_priority}; WSL/vLLM installation was not requested"
            self._set_job_step("wsl", "skipped", "WSL2 не изменялся: выбран внешний AI", {"reason": reason})
            self._set_job_step("vllm", "skipped", "Local vLLM не устанавливался: выбран внешний AI", {"reason": reason})
            result["wsl"] = {"skipped": True, "reason": reason}
            result["local_vllm_cpu"] = {"ready": False, "skipped": True, "issue": reason, "result": None}
            log(f"vllm_cpu_install_skipped {reason}")

        self._set_progress("full_bootstrap", 67, "Ищу доступные AI и настраиваю Gateway…")
        self._set_job_step("providers", "running", "Проверка Local vLLM CPU, Ollama, LM Studio и remote vLLM/TGI")
        provider_payload = {
            "vllm_cpu_base_url": f"http://127.0.0.1:{int(params.get('vllm_port', 8000))}/v1",
            "vllm_cpu_api_key": str(params.get("vllm_api_key", "vllm-local")),
            "remote_base_url": str(params.get("remote_base_url", "")),
            "remote_api_key": str(params.get("remote_api_key", "")),
            "gateway_api_key": str(params.get("gateway_api_key", "gateway-local")),
        }
        provider_inventory = self.discover_llm(provider_payload)
        ready_names = [row.get("name") for row in provider_inventory.get("candidates", []) if row.get("ready") and "gateway" not in str(row.get("name", "")).lower()]
        self._set_job_step(
            "providers", "completed" if ready_names else "paused",
            "Доступные AI: " + (", ".join(ready_names) if ready_names else "не найдено; запустите Ollama/LM Studio или настройте remote"),
            provider_inventory,
        )

        self._set_job_step("gateway", "running", "Настройка Gateway и failover")
        try:
            gateway_result = self.auto_configure_gateway({
                "port": int(params.get("gateway_port", 8080)),
                "gateway_api_key": str(params.get("gateway_api_key", "gateway-local")),
                "gateway_model_alias": str(params.get("gateway_model_alias", "sales-local")),
                "priority": provider_priority,
                "vllm_cpu_base_url": f"http://127.0.0.1:{int(params.get('vllm_port', 8000))}/v1",
                "vllm_cpu_model": model,
                "vllm_cpu_api_key": str(params.get("vllm_api_key", "vllm-local")),
                "ollama_model": str(params.get("ollama_model", "qwen2.5:1.5b")),
                "lmstudio_model": str(params.get("lmstudio_model", "qwen2.5-1.5b-instruct")),
                "remote_base_url": str(params.get("remote_base_url", "")),
                "remote_model": str(params.get("remote_model", "")),
                "remote_api_key": str(params.get("remote_api_key", "")),
                "timeout_seconds": float(params.get("timeout_seconds", 900)),
                "probe_timeout_seconds": 5,
            })
        except ValueError as exc:
            if "no_ready_openai_compatible_llm_upstreams" not in str(exc):
                raise
            self._set_job_step("gateway", "paused", "Нужен хотя бы один запущенный AI: Ollama, LM Studio или remote vLLM/TGI")
            self._skip_pending_steps("Продолжится после запуска AI-провайдера")
            raise ControlPlanePause(
                "Запустите Ollama или LM Studio с моделью, либо заполните remote vLLM/TGI, затем нажмите ту же кнопку.",
                {"ready": False, "resume_required": True, "reason": "no_ready_ai_provider", "providers": provider_inventory},
            )
        self._set_job_step("gateway", "completed", "Gateway :8080 активирован; основной AI и failover выбраны", gateway_result)
        result["provider_inventory"] = provider_inventory
        result["gateway_setup"] = gateway_result

        self._set_progress("full_bootstrap", 76, "Запускаю настоящий AI-agent E2E через выбранный AI…")
        self._set_job_step("agent_e2e", "running", "6 агентов выполняют контрольный workflow")
        payload = {
            "account_id": "acc-001",
            "goal": "One-click bootstrap E2E: подготовить краткий executive brief и подтвердить маршрут через выбранный AI",
            "strategy": "parallel_reflection",
            "runtime": "langgraph",
            "experience_mode": "sales_agents",
            "workflow_mode": "full_sales_workflow",
            "idempotency_key": f"full-bootstrap-{uuid.uuid4().hex}",
            "max_discount_pct": 8,
        }
        accepted = self.app.submit(payload)
        row = self._wait_local_run(accepted["run_id"], 900, log)
        generation = (row.get("final") or {}).get("generation") or {}
        if row.get("status") != "completed" or not (generation.get("format_contract") or {}).get("valid", True):
            raise ControlPlaneError(f"full_bootstrap_agent_e2e_failed:{row.get('error') or row.get('status')}")
        self._set_job_step("agent_e2e", "completed", f"AI-agent E2E завершён: {row['run_id']}", {
            "run_id": row["run_id"], "metrics": row.get("metrics"), "generation": generation,
        })
        result["agent_e2e"] = {"run_id": row["run_id"], "metrics": row.get("metrics"), "generation": generation}

        self._set_progress("full_bootstrap", 86, "Выполняю финальные проверки…")
        if run_validation:
            self._set_job_step("validation", "running", "Unit/integration, benchmark и resilience")
            validation = self._current_checks({}, log)
            self._set_job_step("validation", "completed", "Проверки завершены", {
                "benchmark_id": (validation.get("benchmark") or {}).get("benchmark_id"),
                "tests_returncode": (validation.get("tests") or {}).get("returncode"),
                "failure_drill_returncode": (validation.get("failure_drill") or {}).get("returncode"),
            })
            result["validation"] = validation
        else:
            self._set_job_step("validation", "skipped", "Расширенные проверки отключены в параметрах")

        if include_docker:
            self._set_job_step("docker", "running", "Запуск Docker enterprise-контура")
            if not shutil.which("docker"):
                self._set_job_step("docker", "skipped", "Docker Desktop не найден; основной локальный продукт готов")
            else:
                docker_result = self._docker_start({}, log)
                self._set_job_step("docker", "completed", "Docker enterprise-контур запущен", docker_result.get("services"))
                result["docker"] = docker_result
        else:
            self._set_job_step("docker", "skipped", "Опциональный Docker-контур не запрашивался")

        self._set_job_step("inventory", "running", "Формирую паспорт установки, путей и нагрузки по этапам")
        job_id = getattr(self._job_context, "job_id", "")
        with self._lock:
            artifacts = dict((self._jobs.get(job_id, {}).get("artifacts") or {}))
        self._set_job_step(
            "inventory",
            "completed",
            "Паспорт установки и resource samples сохранены в versioned logs",
            {"artifacts": artifacts, "storage_map": result["storage_map"]},
        )
        result["installation_receipt"] = artifacts

        self._set_progress("full_bootstrap", 98, "Проверяю готовность клиентского чата…")
        self._set_job_step("ready", "running", "Финальная проверка active provider и Gateway")
        llm_status = self.app.llm.status()
        gateway_status = self.app.gateway.status()
        if not llm_status.get("ready") or not gateway_status.get("running"):
            raise ControlPlaneError("client_workspace_not_ready_after_bootstrap")
        self._set_job_step("ready", "completed", "Система готова — можно выбрать AI и писать в чат")
        result.update({"ready": True, "llm": llm_status, "gateway": gateway_status, "client_workspace": "/"})
        self._set_progress("full_bootstrap", 100, "Система полностью готова. Клиентский чат активирован.")
        return result

    def _current_checks(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        self._set_progress("current_checks", 10, "Запускаю unit/integration tests…")
        tests = self._run_command([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], log)
        self._set_progress("current_checks", 55, "Запускаю A/B benchmark…")
        benchmark = self.app.benchmark()
        log(json.dumps({"benchmark_id": benchmark.get("benchmark_id"), "parallelism_gain": benchmark.get("parallelism_gain")}, ensure_ascii=False))
        self._set_progress("current_checks", 82, "Запускаю resilience drill…")
        drill = self._run_command([sys.executable, "scripts/run_failure_drill.py"], log)
        self._set_progress("current_checks", 95, "Собираю observability snapshot…")
        return {
            "tests": tests,
            "benchmark": benchmark,
            "failure_drill": drill,
            "metrics": self.app.metrics.snapshot(),
            "integrations": self.app.status()["integrations"],
        }

    def _unit_tests(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        return self._run_command([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], log)

    def _load_test(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        requests_count = max(1, min(int(params.get("requests", 60)), 500))
        concurrency = max(1, min(int(params.get("concurrency", 12)), 100))
        output = self.root / "reports" / "latest_load_completion_v1.7.1.json"
        return self._run_command([
            sys.executable,
            "scripts/run_load_test.py",
            "--url",
            self.local_base_url,
            "--requests",
            str(requests_count),
            "--concurrency",
            str(concurrency),
            "--output",
            str(output),
        ], log)

    def _failure_drill(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        return self._run_command([sys.executable, "scripts/run_failure_drill.py"], log)

    def _install_langgraph(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        result = self._run_command([sys.executable, "-m", "pip", "install", "langgraph>=0.6", "langchain-core>=0.3"], log, timeout=1800)
        importlib.invalidate_caches()
        from .langgraph_runtime import status
        return {"command": result, "langgraph": status()}

    def _install_enterprise(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        result = self._run_command([sys.executable, "-m", "pip", "install", "-r", "requirements-enterprise.txt"], log, timeout=2400)
        importlib.invalidate_caches()
        return {"command": result, "integrations": self.app.status()["integrations"]}

    def _langgraph_e2e(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        from .langgraph_runtime import status
        importlib.invalidate_caches()
        state = status()
        if not state.get("available"):
            raise ControlPlaneError("LangGraph не установлен. Сначала нажмите «Установить LangGraph».")
        payload = {
            "account_id": "acc-001",
            "goal": "Проверить настоящий LangGraph StateGraph и сформировать executive brief",
            "strategy": "parallel_reflection",
            "runtime": "langgraph",
            "idempotency_key": f"ui-langgraph-{uuid.uuid4().hex}",
            "max_discount_pct": 8,
        }
        log("Submitting LangGraph workflow…")
        accepted = self.app.submit(payload)
        row = self._wait_local_run(accepted["run_id"], 180, log)
        if row.get("status") != "completed" or row.get("metrics", {}).get("runtime") != "langgraph":
            raise ControlPlaneError(f"LangGraph E2E failed: {row.get('error') or row.get('status')}")
        return {
            "run_id": row["run_id"],
            "status": row["status"],
            "runtime": row.get("metrics", {}).get("runtime"),
            "agent_count": row.get("metrics", {}).get("agent_count"),
            "tool_calls": row.get("metrics", {}).get("tool_calls"),
            "evidence_count": row.get("metrics", {}).get("evidence_count"),
            "duration_ms": row.get("metrics", {}).get("duration_ms"),
        }

    def _docker_check(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        if not shutil.which("docker"):
            raise ControlPlaneError("Docker CLI не найден. Установите/запустите Docker Desktop.")
        version = self._run_command(["docker", "version", "--format", "{{json .}}"], log, timeout=60)
        compose = self._run_command(["docker", "compose", "version"], log, timeout=60)
        return {"docker": version, "compose": compose, "services": self._probe_enterprise_services()}

    def _docker_start(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        self._docker_check({}, log)
        self._set_progress("docker_start", 10, "Собираю и запускаю enterprise-контур…")
        result = self._run_command(["docker", "compose", "--profile", "enterprise", "up", "-d", "--build"], log, timeout=3600)
        self._set_progress("docker_start", 82, "Ожидаю готовность enterprise API…")
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            if self._http_ready(f"{self.enterprise_base_url}/api/health", timeout=2.0):
                break
            time.sleep(2)
            log("waiting enterprise API on 127.0.0.1:8244…")
        if not self._http_ready(f"{self.enterprise_base_url}/api/health", timeout=4.0):
            ps = self._run_command(["docker", "compose", "--profile", "enterprise", "ps"], log, timeout=60, check=False)
            raise ControlPlaneError(f"Enterprise API did not become ready. compose_ps={ps.get('returncode')}")
        return {"compose": result, "services": self._probe_enterprise_services(), "links": self.links(), "enterprise_status": self._http_json(f"{self.enterprise_base_url}/api/status")}

    def _docker_stop(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        if not shutil.which("docker"):
            return {"status": "docker_not_found"}
        result = self._run_command(["docker", "compose", "--profile", "enterprise", "down", "--remove-orphans"], log, timeout=600, check=False)
        return {"compose": result, "services": self._probe_enterprise_services()}

    def _enterprise_e2e(self, params: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
        del params
        if not self._http_ready(f"{self.enterprise_base_url}/api/health", timeout=4.0):
            raise ControlPlaneError("Enterprise API недоступен. Сначала нажмите «Запустить весь контур».")
        status = self._http_json(f"{self.enterprise_base_url}/api/status")
        log(f"enterprise store={status.get('run_store', {}).get('backend')} event_bus={status.get('event_bus', {}).get('backend')}")
        payload = {
            "account_id": "acc-001",
            "goal": "Enterprise E2E: проверить PostgreSQL, Kafka event bus и LangGraph orchestration",
            "strategy": "parallel_reflection",
            "runtime": "langgraph",
            "idempotency_key": f"enterprise-http-{uuid.uuid4().hex}",
            "max_discount_pct": 15,
        }
        accepted = self._http_json(f"{self.enterprise_base_url}/api/runs", payload)
        run = self._wait_remote_run(self.enterprise_base_url, accepted["run_id"], 240, log)
        protocols: dict[str, Any] = {}
        protocols["http_langgraph_postgres_kafka"] = {
            "ok": run.get("status") == "completed" and run.get("metrics", {}).get("runtime") == "langgraph",
            "run_id": run.get("run_id"),
            "status": run.get("status"),
            "metrics": run.get("metrics"),
            "error": run.get("error"),
        }
        protocols["grpc"] = self._grpc_smoke(log)
        protocols["kafka_command_worker"] = self._kafka_command_smoke(log)
        protocols["rabbitmq_command_worker"] = self._rabbit_command_smoke(log)
        protocols["taskiq_worker"] = self._container_running("taskiq-worker")
        protocols["service_ports"] = self._probe_enterprise_services()
        core_ok = protocols["http_langgraph_postgres_kafka"]["ok"]
        if not core_ok:
            raise ControlPlaneError(f"Enterprise core workflow failed: {protocols['http_langgraph_postgres_kafka']}")
        return {"enterprise_status": status, "protocols": protocols, "links": self.links()}

    def _grpc_smoke(self, log: Callable[[str], None]) -> dict[str, Any]:
        try:
            import grpc
            from services.generated import agent_orchestrator_pb2 as pb2
            from services.generated import agent_orchestrator_pb2_grpc as pb2_grpc
            channel = grpc.insecure_channel(f"127.0.0.1:{self.ENTERPRISE_PORTS['grpc']}")
            grpc.channel_ready_future(channel).result(timeout=20)
            stub = pb2_grpc.AgentOrchestratorStub(channel)
            key = f"grpc-ui-{uuid.uuid4().hex}"
            accepted = stub.SubmitRun(pb2.SubmitRunRequest(account_id="acc-001", goal="gRPC E2E workflow", strategy="parallel", runtime="custom_async", idempotency_key=key, max_discount_pct=8), timeout=30)
            deadline = time.monotonic() + 180
            row = None
            while time.monotonic() < deadline:
                response = stub.GetRun(pb2.GetRunRequest(run_id=accepted.run_id), timeout=10)
                row = json.loads(response.json_payload)
                if row.get("status") in {"completed", "failed"}:
                    break
                time.sleep(0.3)
            channel.close()
            log(f"gRPC run={accepted.run_id} status={row.get('status') if row else 'unknown'}")
            return {"ok": bool(row and row.get("status") == "completed"), "run_id": accepted.run_id, "status": row.get("status") if row else "timeout"}
        except Exception as exc:
            log(f"gRPC smoke skipped/failed: {type(exc).__name__}: {exc}")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _kafka_command_smoke(self, log: Callable[[str], None]) -> dict[str, Any]:
        key = f"kafka-ui-{uuid.uuid4().hex}"
        payload = {"account_id": "acc-001", "goal": "Kafka command worker E2E", "strategy": "parallel", "runtime": "custom_async", "idempotency_key": key, "max_discount_pct": 8}
        try:
            async def send():
                from aiokafka import AIOKafkaProducer
                producer = AIOKafkaProducer(bootstrap_servers="127.0.0.1:9094", acks="all", value_serializer=lambda row: json.dumps(row, ensure_ascii=False).encode("utf-8"))
                await producer.start()
                try:
                    await producer.send_and_wait("sales-agent-commands", payload)
                finally:
                    await producer.stop()
            asyncio.run(send())
            run = self._wait_remote_by_key(self.enterprise_base_url, key, 180, log)
            return {"ok": bool(run and run.get("status") == "completed"), "run_id": run.get("run_id") if run else None, "status": run.get("status") if run else "timeout"}
        except Exception as exc:
            log(f"Kafka smoke skipped/failed: {type(exc).__name__}: {exc}")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _rabbit_command_smoke(self, log: Callable[[str], None]) -> dict[str, Any]:
        key = f"rabbit-ui-{uuid.uuid4().hex}"
        payload = {"account_id": "acc-001", "goal": "RabbitMQ command worker E2E", "strategy": "parallel", "runtime": "custom_async", "idempotency_key": key, "max_discount_pct": 8}
        try:
            async def send():
                import aio_pika
                connection = await aio_pika.connect_robust("amqp://guest:guest@127.0.0.1/")
                try:
                    channel = await connection.channel(publisher_confirms=True)
                    exchange = await channel.declare_exchange("sales.agent.commands", aio_pika.ExchangeType.TOPIC, durable=True)
                    message = aio_pika.Message(json.dumps(payload, ensure_ascii=False).encode("utf-8"), content_type="application/json", delivery_mode=aio_pika.DeliveryMode.PERSISTENT, correlation_id=key)
                    await exchange.publish(message, routing_key="run.submit")
                finally:
                    await connection.close()
            asyncio.run(send())
            run = self._wait_remote_by_key(self.enterprise_base_url, key, 180, log)
            return {"ok": bool(run and run.get("status") == "completed"), "run_id": run.get("run_id") if run else None, "status": run.get("status") if run else "timeout"}
        except Exception as exc:
            log(f"RabbitMQ smoke skipped/failed: {type(exc).__name__}: {exc}")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _container_running(self, service: str) -> dict[str, Any]:
        if not shutil.which("docker"):
            return {"ok": False, "error": "docker_not_found"}
        try:
            result = subprocess.run(["docker", "compose", "--profile", "enterprise", "ps", "--status", "running", "--services"], cwd=self.root, capture_output=True, text=True, timeout=30, check=False)
            services = set(result.stdout.split())
            return {"ok": service in services, "running_services": sorted(services)}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _wait_local_run(self, run_id: str, timeout: float, log: Callable[[str], None]) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            last = self.app.store.get(run_id)
            if last and last.get("status") in {"completed", "failed"}:
                log(f"run={run_id} status={last['status']}")
                return last
            time.sleep(0.25)
        raise TimeoutError(f"run_timeout: {run_id}; last={last and last.get('status')}")

    def _wait_remote_run(self, base_url: str, run_id: str, timeout: float, log: Callable[[str], None]) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            last = self._http_json(f"{base_url}/api/runs/{run_id}")
            if last.get("status") in {"completed", "failed"}:
                log(f"remote_run={run_id} status={last['status']}")
                return last
            time.sleep(0.35)
        raise TimeoutError(f"remote_run_timeout: {run_id}; last={last and last.get('status')}")

    def _wait_remote_by_key(self, base_url: str, key: str, timeout: float, log: Callable[[str], None]) -> dict[str, Any] | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rows = self._http_json(f"{base_url}/api/runs?limit=100")
            for row in rows:
                if row.get("request", {}).get("idempotency_key") == key:
                    if row.get("status") in {"completed", "failed"}:
                        log(f"broker_run={row.get('run_id')} status={row.get('status')}")
                        return row
            time.sleep(0.5)
        return None

    def _run_command(self, args: list[str], log: Callable[[str], None], timeout: int = 900, check: bool = True, display_args: list[str] | None = None) -> dict[str, Any]:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.root / "src")
        env["PYTHONUNBUFFERED"] = "1"
        display = " ".join(display_args or args)
        log(f"$ {display}")
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        process = subprocess.Popen(args, cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, creationflags=creationflags)
        job_id = getattr(self._job_context, "job_id", None)
        if job_id:
            with self._lock:
                self._active_processes[job_id] = process
        started = time.monotonic()
        lines: list[str] = []
        output_queue: queue.Queue[str | None] = queue.Queue()
        assert process.stdout is not None

        def reader() -> None:
            try:
                for line in iter(process.stdout.readline, ""):
                    output_queue.put(line.rstrip())
            finally:
                output_queue.put(None)

        reader_thread = threading.Thread(target=reader, name=f"command-reader-{process.pid}", daemon=True)
        reader_thread.start()
        stream_done = False
        while True:
            if job_id and job_id in self._cancelled:
                process.kill()
                process.wait(timeout=10)
                raise ControlPlaneError("operation_cancelled")
            if time.monotonic() - started > timeout:
                process.kill()
                process.wait(timeout=10)
                raise TimeoutError(f"command_timeout_after_{timeout}s: {display}")
            try:
                item = output_queue.get(timeout=0.1)
                if item is None:
                    stream_done = True
                elif item:
                    lines.append(item)
                    log(item)
            except queue.Empty:
                pass
            if process.poll() is not None and stream_done and output_queue.empty():
                break
        reader_thread.join(timeout=2)
        process.stdout.close()
        result = {"returncode": process.returncode, "duration_seconds": round(time.monotonic() - started, 3), "output_tail": lines[-80:]}
        if check and process.returncode != 0:
            detail = " | ".join(lines[-12:])
            suffix = f"; detail={detail}" if detail else ""
            raise ControlPlaneError(f"command_failed returncode={process.returncode}: {display}{suffix}")
        return result

    def _probe_enterprise_services(self) -> list[dict[str, Any]]:
        rows = []
        for name, port in self.ENTERPRISE_PORTS.items():
            rows.append({"name": name, "host": "127.0.0.1", "port": port, "ready": self._tcp_ready("127.0.0.1", port)})
        return rows

    @staticmethod
    def _tcp_ready(host: str, port: int, timeout: float = 0.35) -> bool:
        try:
            with socket.create_connection((host, int(port)), timeout=timeout):
                return True
        except OSError:
            return False

    @staticmethod
    def _http_ready(url: str, timeout: float = 1.5) -> bool:
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                return 200 <= response.status < 300
        except Exception:
            return False

    @staticmethod
    def _http_json(url: str, payload: dict[str, Any] | None = None, timeout: float = 30.0) -> Any:
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="GET" if payload is None else "POST")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    @staticmethod
    def _public_job(row: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in row.items() if key != "internal"}

    @staticmethod
    def _now() -> str:
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()
