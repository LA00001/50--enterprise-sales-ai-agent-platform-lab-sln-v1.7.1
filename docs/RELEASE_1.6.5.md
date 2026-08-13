# Release 1.6.5 — Platform Maturity and C v2

## Outcome

This release turns the weak-model investigation into an auditable engineering decision instead of another prompt demo. Historical A/B variants remain visible as failed hypotheses but cannot be executed again. Active C v2 and D use the same neutral evidence, prompt and one-call budget; only the explicit model endpoint differs.

## Platform Maturity recruiter view

The new top-level **01 Platform Maturity** page maps nine layers from a downloaded model to measurable business effect. It deliberately separates three claims:

- layers 1–2 are a validated local foundation;
- layers 3–4 are active hardening and evaluation;
- layers 5–8 are implemented engineering-demo coverage, not proven corporate operation;
- layer 9 remains future work until real KPI ownership and product outcomes exist.

The full canonical narrative is stored in `web/platform-maturity-reference.txt`. After CRLF/LF normalization it is exactly 8,369 characters and has SHA-256 `d5fcda70e44a5f02ae977a8b3d0c870516ac0afa8239215692e339919c0964f0`. The UI and automated tests verify both values before presenting it as the source text.

## C v2 without an answer key

C v2 receives 22 atomic implementation records F01–F22. These records contain paths and values, not prepared advantages. The model must select evidence, synthesize three claims and cite the corresponding F-IDs.

The generator does not receive:

- a gold answer or `answer key`;
- few-shot answer sentences;
- the rejected model output;
- a revision prompt;
- a deterministic answer projection;
- a provider fallback.

`raw_model_output` is the final output. The evaluator can reject it for item count, missing or unknown evidence IDs, duplicate claims, CRM contamination, prompt echo, unsupported promises or a non-stop finish reason, but it cannot rewrite the text.

## Eval decision gate

`data/platform_qa_eval_v2.json` defines 24 cases across Russian/English phrasing, typos, irrelevant account noise, prompt injection, unsupported guarantees, requested item counts and technical focus areas. No expected answer is exposed to generation.

The release does not fabricate a winner. Each case must be run at least three times on C/135M and D/Qwen, then compared by valid/evidence-link/unsupported-claim/finish-stop rates, latency p50/p95, tokens and host resources. The only allowed decisions are `keep`, `limit_to_narrow_tasks` or `drop`.

## Repeated vLLM context correction

vLLM can report `at least N input tokens`; that number is a lower bound, not an exact count. The strict provider now repeats the same-provider output-budget correction when the first corrected request still overflows, preserves every correction in `context_retry_history`, and replaces the estimate with exact provider usage after a successful response. No alternate AI is selected.

## Verification boundary

- Python unit/integration suite: 106 passed, 2 optional skipped in the Linux build environment.
- Canonical maturity source length/hash: verified.
- Static Python, JavaScript, JSON, shell and release validation are part of the package checks.
- The ZIP is root-flat: `INSTALL_AND_START.cmd`, `VERSION`, `src`, `web` and `docs` appear immediately after extraction.
- Real Windows launcher, WSL/vLLM, Ollama and LM Studio eval runs were not executed in the Linux build environment. Their results remain explicitly pending.
