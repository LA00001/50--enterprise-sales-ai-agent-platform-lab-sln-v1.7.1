# Release 1.6.7 — xgrammar schema compatibility hotfix

## Outcome

The supplied v1.6.6 trace proves that C did not test SmolLM2-135M quality. The request stopped before inference with HTTP 400 `Grammar error: Unimplemented keys: ["uniqueItems"]`; usage was empty and no model answer existed. This hotfix removes that transport blocker without adding an answer key, repair, fallback or alternate model.

## Exact fix

- `uniqueItems` is removed from the JSON Schema sent to vLLM, LM Studio and Ollama.
- Duplicate evidence IDs remain invalid: the application post-validator still rejects them after generation.
- A recursive schema preflight detects xgrammar-incompatible array, object and numeric keywords before the HTTP request.
- A provider-side grammar rejection is classified as `schema_unsupported`; unsupported keywords and the raw provider response are retained in trace metadata.
- Client Workspace and the experiment card explain that the model did not run, tokens were not spent and no substitute AI or template was used.

This is a compatibility-layer change, not prompt tuning and not semantic answer repair. C and D still receive the same prompt, atomic evidence F01–F22 and the same provider-facing schema. They still perform one call with raw output equal to final output.

## Evidence and maturity

The v1.6.6 incident is recorded as `failed_before_inference`, not `invalid model answer`. Therefore it cannot be used to keep, limit or drop the 135M model.

Completed in v1.6.7:

- xgrammar-compatible provider schema;
- application-level evidence-ID uniqueness enforcement;
- preflight and explicit failure taxonomy;
- regression coverage for the exact failure class;
- Platform Maturity and cumulative workbook update.

Still pending on the user's Windows machine:

- run C v3 again against Local vLLM and verify that inference starts;
- run D v3 with the same prompt/schema;
- execute the 24-case suite at least three times per model;
- collect pass rate, latency, tokens and CPU/RAM/disk telemetry;
- decide `keep`, `limit_to_narrow_tasks` or `drop` for 135M only from that evidence.

## Preserved invariants

- A/B remain archived and blocked in UI and API.
- No answer key, few-shot answer, revision, projection, normalization or provider fallback is used.
- Strict mode never substitutes another AI.
- Every run remains under `logs/v1.6.7/traces/<run-id>/` with canonical JSON evidence.
- The release archive remains root-flat and contains the cumulative Excel ledger.

## Verification boundary

Automated Python, JavaScript, shell, release-validator, HTTP smoke and archive-integrity results are recorded in `TEST_RESULTS.txt`. A real Windows launcher/WSL/vLLM/Ollama/LM Studio run is not claimed from the Linux build environment.
