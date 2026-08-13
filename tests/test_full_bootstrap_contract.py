import unittest
from pathlib import Path
from enterprise_sales_ai_lab.application import EnterpriseSalesApplication
import os, tempfile, shutil

class TestFullBootstrapContract(unittest.TestCase):
    def test_client_workspace_and_animated_steps_exist(self):
        root=Path(__file__).resolve().parents[1]
        html=(root/'web/index.html').read_text(encoding='utf-8')
        js=(root/'web/app.js').read_text(encoding='utf-8')
        css=(root/'web/styles.css').read_text(encoding='utf-8')
        self.assertIn('00 Client Workspace', html)
        self.assertIn('fullBootstrap', html)
        self.assertIn('clientSetupSteps', html)
        self.assertIn('clientSend', html)
        self.assertIn('clientProviderChoice', html)
        self.assertIn('clientProviderInventory', html)
        self.assertIn('clientApplyProvider', html)
        self.assertIn("operation:'full_bootstrap'", js)
        self.assertIn('renderClientBootstrap', js)
        self.assertIn('refreshClientProviders', js)
        self.assertIn('applyClientProvider', js)
        self.assertIn('@keyframes setupPulse', css)
        self.assertIn('.client-step.running .step-dot', css)
        self.assertIn('vllmCpuProfile', html)
        self.assertIn('HuggingFaceTB/SmolLM2-135M-Instruct', html)
        self.assertIn('VLLM_CPU_PROFILES', js)
        self.assertIn('Number.isInteger(kv)', js)


    def test_engineer_console_is_collapsed_by_default(self):
        root=Path(__file__).resolve().parents[1]
        html=(root/'web/index.html').read_text(encoding='utf-8')
        js=(root/'web/app.js').read_text(encoding='utf-8')
        css=(root/'web/styles.css').read_text(encoding='utf-8')
        self.assertIn('id="engineerToggle"', html)
        self.assertIn('id="engineerNav" class="engineer-nav" hidden', html)
        self.assertIn("querySelectorAll('nav button[data-tab]')", js)
        self.assertIn('setEngineerConsole(false)', js)
        self.assertIn('.engineer-nav[hidden]', css)

    def test_wsl_cold_start_retry_contract_exists(self):
        root=Path(__file__).resolve().parents[1]
        control=(root/'src/enterprise_sales_ai_lab/control_plane.py').read_text(encoding='utf-8')
        self.assertIn('wsl_unresponsive_after_retries', control)
        self.assertIn('[30, 60, max(120, timeout)]', control)
        self.assertIn('[executable, "--terminate", distro]', control)

    def test_external_provider_bootstrap_skips_wsl_and_vllm_branch(self):
        root=Path(__file__).resolve().parents[1]
        control=(root/'src/enterprise_sales_ai_lab/control_plane.py').read_text(encoding='utf-8')
        self.assertIn('prepare_local_vllm = provider_priority in {"auto", "vllm_cpu"}', control)
        self.assertIn("Local vLLM не устанавливался: выбран внешний AI", control)
        self.assertIn('wsl_vhdx=$wslVhdx', control)
        self.assertIn('snapshot_before', control)
        self.assertIn('snapshot_after', control)

    def test_control_plane_exposes_structured_steps(self):
        root=Path(__file__).resolve().parents[1]
        temp=Path(tempfile.mkdtemp(prefix='full-bootstrap-contract-'))
        os.environ['ENTERPRISE_SALES_AGENT_HOME']=str(temp/'home')
        app=EnterpriseSalesApplication(root)
        try:
            steps=app.control._initial_steps('full_bootstrap')
            self.assertEqual(len(steps), 11)
            self.assertEqual(steps[0]['id'], 'preflight')
            self.assertEqual(steps[-2]['id'], 'inventory')
        finally:
            app.close(); shutil.rmtree(temp, ignore_errors=True); os.environ.pop('ENTERPRISE_SALES_AGENT_HOME',None)

    def test_zero_start_launcher_and_guide_exist(self):
        root=Path(__file__).resolve().parents[1]
        self.assertTrue((root/'INSTALL_AND_START.cmd').exists())
        self.assertTrue((root/'docs/FULL_ONE_CLICK_BUILD_GUIDE.md').exists())
