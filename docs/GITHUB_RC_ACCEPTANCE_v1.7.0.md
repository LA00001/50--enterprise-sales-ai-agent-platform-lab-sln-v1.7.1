# GitHub RC acceptance — v1.7.0

## Freeze rule

v1.7.0 is a GitHub-RC candidate. Do not add new product features before the real Windows acceptance run. Fix only defects that prevent the acceptance criteria below.

## Required real Windows run

1. Start the current build with `INSTALL_AND_START.cmd`.
2. Keep strict provider selection; no hidden fallback.
3. Ensure Ollama and LM Studio Qwen 1.5B are READY; LM Studio Server may be started from the provider card.
4. Run the one-button 3×3 matrix with the immutable platform capability question.
5. Export the matrix ZIP and preserve all linked traces.

## Acceptance table

| AI | Direct AI Chat | Grounded Answer | AI Agents |
|---|---|---|---|
| Local vLLM CPU · 135M | RAW DEGRADED is acceptable | CAPABILITY BLOCKED | CAPABILITY BLOCKED |
| Ollama · Qwen 1.5B | RAW / UNVALIDATED is acceptable | **PASS required** | **PASS required** |
| LM Studio · Qwen 1.5B | RAW / UNVALIDATED is acceptable | **PASS required** | **PASS required** |

Required summary: `Execution 9/9`, `Validated PASS 4/4 target`, `RAW 3`, `Expected blocked 2`, `Validation failures 0`.

## Evidence checklist

For each of the four required PASS cells verify: same selected/factual provider in trace, no fallback, exactly three selected known F-IDs, exactly three extracted Russian claims, each claim grounded only to its corresponding fact, policy PASS, language PASS, platform-owned provenance, correct aggregate LLM token/call counts.

## GitHub publication gate

After the 4/4 Windows acceptance succeeds: freeze functionality, update screenshots/README with the real v1.7.0 matrix evidence, run the clean-install smoke once, then publish v1.7.0 as the public GitHub Release Candidate.
