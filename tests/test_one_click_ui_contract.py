import unittest
from pathlib import Path


class TestOneClickUIContract(unittest.TestCase):
    def test_ui_contains_all_four_interview_stages(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "web/index.html").read_text(encoding="utf-8")
        js = (root / "web/app.js").read_text(encoding="utf-8")
        for identifier in (
            "fullBootstrap",
            "runCurrentChecks",
            "installLangGraph",
            "startEnterprise",
            "runEnterpriseE2E",
            "discoverLLM",
            "activateLLM",
            "startGateway",
            "activateRemoteLLM",
            "autoGatewaySetup",
            "vllmCpuCheck",
            "vllmCpuInstallWsl",
            "vllmCpuSetup",
            "vllmCpuStop",
            "clientResourceSnapshot",
            "clientReleaseMemory",
            "clientForceLmStudio",
        ):
            self.assertIn(identifier, html)
        self.assertIn("X-Control-Token", js)
        self.assertIn("/api/control/jobs", js)
        self.assertIn("conversationView", html)
        self.assertIn("briefRendered", html)
        self.assertIn("Показать технический JSON", html)
        self.assertIn("renderMarkdown", js)
        self.assertIn("jobTimeMeta", html)
        self.assertIn("jobOptionLabel", js)
        self.assertIn("formatJobDuration", js)
        self.assertIn("agentRunSummary", html)
        self.assertIn("chatSessionTitle", html)
        self.assertIn("LM Studio-inspired single conversation surface", (root / "web/styles.css").read_text(encoding="utf-8"))
        self.assertIn("contract: ${contractValid ? 'valid' : 'invalid'}", js)
        self.assertIn("Remote vLLM/TGI Base URL", html)
        self.assertIn("gatewayUpstreams", js)
        self.assertIn("/api/control/gateway/auto", js)
        self.assertIn("Настроить Gateway и активировать LLM одной кнопкой", html)
        self.assertIn("vllmCpuSetupLabel", html)
        self.assertIn("vllmCpuSetupStamp", html)
        self.assertIn("ГОТОВО · ПЕРЕУСТАНАВЛИВАТЬ НЕ НУЖНО", js)
        self.assertIn("ОШИБКА · НУЖНО ВОССТАНОВИТЬ / ПЕРЕУСТАНОВИТЬ", js)
        self.assertIn("/api/control/startup/attach", js)
        self.assertIn("Проверено:", js)
        self.assertIn("Запустить LM Studio Server здесь", js)
        self.assertIn("lmstudio_server_start", js)
        self.assertIn("Всегда отвечай на русском языке", html)
        self.assertIn("proxy_only_no_local_inference", (root / "src/enterprise_sales_ai_lab/gateway.py").read_text(encoding="utf-8"))
        control = (root / "src/enterprise_sales_ai_lab/control_plane.py").read_text(encoding="utf-8")
        self.assertIn("vllm_cpu_setup", control)
        self.assertIn("lmstudio_server_start", control)
        self.assertIn('home / ".lmstudio" / "bin" / "lms.exe"', control)
        self.assertIn('[lms, "server", "status", "--json", "--quiet"]', control)
        self.assertIn('[lms, "server", "start", "--port", str(port)]', control)
        wsl_script = (root / "scripts/wsl/vllm_cpu.sh").read_text(encoding="utf-8")
        self.assertIn('serve "${MODEL_SNAPSHOT}"', wsl_script)
        self.assertIn('--served-model-name "${MODEL}"', wsl_script)
        self.assertIn('HF_HUB_OFFLINE="1"', wsl_script)
        self.assertIn('TRANSFORMERS_OFFLINE="1"', wsl_script)
        self.assertIn("VLLM_TARGET_DEVICE", wsl_script)
        self.assertIn("setuptools==77.0.3", wsl_script)
        self.assertIn("--enforce-eager", wsl_script)
        self.assertIn("prepare-model", wsl_script)
        self.assertIn("build-essential", wsl_script)
        self.assertIn("g++ -x c++", wsl_script)
        self.assertIn("gpu_used=false", (root / "src/enterprise_sales_ai_lab/control_plane.py").read_text(encoding="utf-8"))
        self.assertIn("force_lmstudio_runtime_stop", (root / "src/enterprise_sales_ai_lab/control_plane.py").read_text(encoding="utf-8"))
        collector = (root / "COLLECT_DIAGNOSTICS.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("[System.IO.File]::ReadAllText($Path)", collector)
        self.assertIn("UTF8Encoding($false)", collector)
        self.assertIn("KILL_LMSTUDIO_RUNTIME", (root / "web/app.js").read_text(encoding="utf-8"))

    def test_offline_local_vllm_can_start_inline_with_progress(self):
        root = Path(__file__).resolve().parents[1]
        js = (root / "web/app.js").read_text(encoding="utf-8")
        css = (root / "web/styles.css").read_text(encoding="utf-8")
        self.assertIn("startInlineVllmFromProviderCard", js)
        self.assertIn('data-provider-action="vllm-start"', js)
        self.assertIn("inlineVllmJobActive", js)
        self.assertIn("provider-inline-progress", js)
        self.assertIn("Запустить Local vLLM здесь", js)
        self.assertIn("вкладку One-click Setup открывать не нужно", js)
        self.assertIn("provider-inline-progress", css)
        self.assertIn("client-provider-card.starting", css)

    def test_enterprise_app_uses_separate_host_port(self):
        root = Path(__file__).resolve().parents[1]
        compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("${ENTERPRISE_APP_PORT:-8244}:8144", compose)
        self.assertIn('external://127.0.0.1:9094', compose)
