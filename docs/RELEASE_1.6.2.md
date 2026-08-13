# Release 1.6.2 — production answer repair

## Fixed from the target-machine evidence

The v1.6.1 Windows diagnostics showed that Ollama Qwen 1.5B successfully completed variant D, but the same provider could still be rejected in the main chat. The first answer contained unsupported marketing claims; the revision prompt then embedded that rejected answer verbatim, so Qwen copied the same claims into attempt two. This was a repair-pipeline defect, not a provider failure.

v1.6.2 removes rejected text from the revision prompt and supplies only the approved claim boundaries. Temperature is zero for the grounded production route. If an AUTO_C answer has exactly three relevant, distinct categories and its only remaining defect is unsupported claims, the quality gate immediately replaces those claims with an evidence-only projection from F1–F3 instead of spending a second model call. The trace records `answer.projected`, preserves the raw model attempt and reports `answer_origin=model+evidence_projection`. No alternate model, Gateway failover or hidden provider substitution is used. A/B/C/D remain pure benchmark variants; D is not projected.

## Client and Gateway corrections

- The persisted client-mode key is versioned again, preventing an old Local vLLM CPU selection from silently carrying into the upgraded working chat.
- Local vLLM CPU 135M is explicitly labelled as an A/B/C benchmark mode; the working platform-QA choices are Gateway, Ollama Qwen 1.5B, LM Studio Qwen 1.5B or a configured remote model.
- Gateway response writes tolerate browser cancellation (`ConnectionAbortedError`, reset and broken pipe) without dumping a traceback. Actual upstream failures remain visible in stats and trace.
- The diagnostics redactor now uses .NET UTF-8/BOM detection instead of the Windows PowerShell 5.1 ANSI default, so copied Russian JSON/JSONL remains readable.

## Verification boundary

The Python suite, release validator, JavaScript syntax, shell syntax, HTTP routes, semantic projection and simulated client-disconnect path are verified in the Linux build environment. Windows launcher compilation and real local provider execution remain target-machine checks.

## Version evolution tracker

The release includes `docs/VERSION_EVOLUTION_v1.6.2.xlsx`, its CSV export and a GitHub-readable Markdown view. The workbook keeps 26 release points from v1.0.0 through v1.6.2, maps the implementation to the Senior AI-engineer vacancy, and marks intermediate builds without a dedicated release note as limited evidence instead of inventing a code delta.
