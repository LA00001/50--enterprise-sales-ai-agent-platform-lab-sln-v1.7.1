# Release 1.5.9 — Exact Context Recovery in Strict AI Mode

## Fixed

- Strict direct mode still never substitutes another AI or deterministic template.
- When vLLM returns authoritative HTTP 400 token counts, the platform reduces only `max_tokens` and retries exactly once against the same selected AI.
- Default preflight safety margin increased from 64 to 128 tokens.
- Token metadata records provider-reported input tokens, original output budget, applied corrected budget, retry count and correction source.
- Failed strict runs preserve selected provider/model and no longer appear as `unknown · unknown` in Live Trace.
- Client errors are concise and explicitly state that no other AI was used.

## Reproduced case

For context 2048, prompt 1299 and requested output 750, v1.5.8 sent 2049 total tokens and was correctly blocked. v1.5.9 retries the same Local vLLM CPU with a safe output budget of 621 tokens (128-token margin), without Gateway or Ollama substitution.
