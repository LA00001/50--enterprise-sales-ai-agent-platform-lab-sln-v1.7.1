# Public GitHub checklist

## v1.7.1 GitHub-RC gate

- [ ] Real Windows 3×3: execution 9/9.
- [ ] Validated PASS 4/4 target: Ollama/LM Studio × Grounded/AI Agents.
- [ ] Validation failures = 0; Local 135M Grounded/Agents remain expected capability-blocked.
- [ ] Export and retain matrix ZIP + linked per-cell traces.
- [ ] Clean-install Windows smoke after acceptance.
- [ ] README screenshots and Known Limitations reflect the real v1.7.1 run, not synthetic claims.
- [ ] No secrets, machine-local absolute paths, or user-specific diagnostics in public evidence.

Detailed gate: `docs/GITHUB_RC_ACCEPTANCE_v1.7.1.md`.

## Before push

- Confirm the repository contains only synthetic data from `data/`.
- Run `git status` and inspect every new binary/archive deliberately.
- Do not commit `.env`, API keys, passwords, `%LOCALAPPDATA%` logs, diagnostics ZIPs, model caches or real client data.
- Run `python scripts/validate_release.py` and the full test suite.
- Verify `MANIFEST.sha256` and root-flat release ZIP integrity.
- Open `docs/VERSION_EVOLUTION_v1.7.1.xlsx` and confirm the current row, dated maturity map, C/D baseline and vacancy map.
- Confirm `docs/INSTALLATION_AND_RESOURCE_MAP.md` matches the current receipt paths and does not imply ownership of external WSL/Ollama/LM Studio installations.
- Keep the README status line “public engineering demo”.

## Suggested repository presentation

- Pin the architecture, one trace screenshot and one honest invalid/valid benchmark comparison.
- Explain the v1.6.3 prompt-leakage finding, v1.6.4 correction, v1.6.7 structured-output evidence and v1.6.8 mode/gate separation.
- Show Direct, Grounded, Agents and Eval as different capabilities; do not use a raw chat screenshot as proof of grounded agent quality.
- Link `docs/DEMO_SCOPE_AND_ROADMAP.md` instead of claiming that training or production integration is complete.
- Publish release artifacts separately from source; do not commit user-generated logs.

## Future company fork

Create a private fork or deployment repository for real schemas, secrets, connector configuration and policies. Keep public demo fixtures and future production configuration separated so portfolio evidence can remain shareable.
