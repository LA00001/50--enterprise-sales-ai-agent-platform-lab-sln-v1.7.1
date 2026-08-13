# Release 1.6.3 — one trace, one directory

## Why this release exists

The browser presented each AI execution as one trace, but the local evidence was split between the legacy `runs` store, launcher `logs`, flat experiment reports and the diagnostics package. The button labelled “download all logs” therefore did not contain the canonical JSON for every normal chat response. That storage contract was confusing and incomplete.

The benchmark wording also used the ambiguous phrase “our Sales Agent Platform”. A 135M model even corrupted `Назови` into the non-word `Назви`, while the experiment card did not clearly distinguish the input question from raw model output. A fluent external answer additionally demonstrated that unsupported claims such as “24/7 sales”, “instant processing”, “personalization at scale” and “more deals” can sound plausible without evidence.

## New trace contract

Every local JSON-backed execution now has one versioned directory:

```text
%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\logs\v1.6.3\traces\<run-id>\
    trace.json
    events.jsonl
    experiment.json    # only for A/B/C/D runs
```

- `trace.json` is the canonical complete record used by the API and browser: request, ordered events, raw model attempts, final answer, provider/model, token budget, policy/semantic verdict, metrics and error.
- `events.jsonl` is an ordered line-oriented copy of exactly the same events for diagnostics and streaming analysis.
- `experiment.json` stays inside the same trace directory instead of a flat shared experiments directory.
- Launcher evidence is separated under `logs\v1.6.3\sessions\<session-id>` and is no longer named as an AI run.
- Legacy `%LOCALAPPDATA%\EnterpriseSalesAIAgentLab\runs\<run-id>\run.json` records are copied once into `logs\legacy\traces`; the originals are not deleted.
- Prior `logs\v*\traces` catalogs remain in their original versions and are read as history without being duplicated into the active version.
- “Скачать все логи одним ZIP” now includes the canonical trace directories because they live inside the versioned log catalog.

## Experiment conclusion instead of four unexplained cards

Client Workspace now builds a deterministic comparison table and conclusion from the measured A/B/C/D records:

- A identifies task-routing and CRM-context contamination.
- B quantifies the latency/token saving of a minimal prompt while showing that missing grounding remains invalid.
- C distinguishes content improvement from the remaining `finish_reason=length` defect.
- D identifies the smallest explicitly selected model that passes the semantic contract and shows token/latency deltas against C.

The conclusion is computed from stored metrics and semantic-contract fields; it is not another LLM opinion.

## Unambiguous benchmark input

The fixed question is now:

> Перечисли три подтверждённых технических преимущества платформы Enterprise Sales AI Agent Platform, реализованной в этом проекте.

The UI labels it as model input and labels the card body as AI output. The project name is explicitly described as portfolio terminology, not a quotation from the vacancy. “Северная Металлургия” is explicitly identified as a synthetic CRM fixture and remains forbidden in platform-QA output.

## Grounded quality gate

The semantic gate now rejects common fluent but unsupported marketing promises, including 24/7 sales, instant processing, personalization at scale and more deals. A polished answer is not accepted unless its claims are backed by the project facts.

## Packaging

The release ZIP is root-flat: after extraction, `INSTALL_AND_START.cmd`, `VERSION`, `src`, `web` and the other project files are immediately visible. There is no additional project directory inside the archive.

`scripts/package_release.py` makes that contract reproducible: it regenerates `MANIFEST.sha256`, excludes test caches, verifies ZIP integrity and checks that the cumulative progress workbook is present at `docs/VERSION_EVOLUTION_v1.6.3.xlsx`.
