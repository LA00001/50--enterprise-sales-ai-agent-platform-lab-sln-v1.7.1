# Release 1.6.4 — leak-free comparison, no hidden answer

## Why v1.6.3 should not be used to judge C versus D

v1.6.3 improved trace storage, but its C/D comparison was methodologically contaminated. The second model call received three almost complete answer claims. A weak model copied and truncated them; Qwen copied and completed them. The working platform-QA route could also replace unsupported model claims with a prewritten evidence projection. The trace disclosed those mechanisms, but the cards still looked like a model-quality comparison.

v1.6.4 removes that ambiguity instead of tuning the result toward green.

## Leak-free C/D protocol

C and D now receive:

- the exact same fixed engineering question;
- the exact same system prompt;
- the exact same neutral JSON `SOURCE_DATA`;
- temperature, top-p, frequency penalty and output budget with identical values;
- exactly one LLM call;
- no few-shot example;
- no revision;
- no previous model output;
- no approved answer sentences;
- no deterministic or evidence answer projection.

The SHA-256 of the complete system/user prompt is recorded in `generation.prompt_audit.prompt_sha256` and metrics. C/D are comparable only when their hashes match, both call counts equal one and revision is false. The UI checks those conditions before drawing a conclusion.

## Production platform-QA

The automatic route still uses grounded structured data and may make one generic same-provider retry. That retry contains only validation reasons and format constraints. It does not contain the rejected output or any technical claims to copy. If the provider fails again, the result remains `invalid_output`.

`raw_model_output` and `final_output` are identical for C/D and no `answer.projected` event exists. A deterministic test provider returns a visible invalid message rather than a hidden gold answer.

## Synthetic demo boundary

“Северная Металлургия”, “ТрансЛогистика Групп”, “АгроСоюз Холдинг” and “Региональная Ритейл Сеть” are fictional local fixtures. They exist to exercise account research, opportunity scoring and proposal workflow. They are not territories, customers or vacancy data. The fixed platform benchmark never receives the selected account.

The repository is prepared as a public engineering demo. Company-specific configuration, real connectors and model training are roadmap items, not completed features. Fine-tuning is intentionally postponed until a wider evaluation set proves that prompt, grounding, routing and model selection are insufficient.

## Packaging and evidence

- Root-flat ZIP: project files appear immediately after extraction.
- One directory per trace remains under `logs\v1.6.4\traces\<run-id>`.
- Full bootstrap writes `logs\v1.6.4\installations\<job-id>\installation-receipt.json` plus stage-level CPU/RAM/GPU/disk/network samples.
- Project-managed Windows runtime/state/logs are consolidated under `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab`; WSL, Ollama and LM Studio are explicitly listed as external boundaries.
- The cumulative workbook `docs/VERSION_EVOLUTION_v1.6.4.xlsx` includes the methodological correction.
- See `docs/INSTALLATION_AND_RESOURCE_MAP.md`, `docs/DEMO_SCOPE_AND_ROADMAP.md`, `docs/PUBLIC_GITHUB_CHECKLIST.md` and `docs/RAW_MODEL_COMPARISON.md`.
