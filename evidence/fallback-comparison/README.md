# Fallback experiment evidence

## New 5-attempt measurement and restored working policy

- A new learner-run measurement finished at `2026-12-11T17:53:18+0700`.
- Full generated evidence copied unchanged to `../../results/fallback-attempts5/`; all copied files verified by SHA-256 equality.
- Snapshot: `policy-attempts5.py`; its hash matches the result metadata: `63caa9c19dfd5ea041f471e3caed2f015afcd9d97321327ca16607c6592dabd4`.
- This is a new measurement, distinct from the older terminal-only run below.
- During verification, working `submission/policy.py` was already back at the exact saved 3-attempt snapshot and was left unchanged. The 5-attempt snapshot was reconstructed by changing only max_attempts in a copy; its SHA-256 matches the new measurement metadata exactly. The two snapshots differ only in max_attempts (5 versus 3).
- `results/fallback/` still contains the new 5-attempt run; use the explicitly named directories for comparison.

## max_attempts = 3

- Full generated results and request/span logs: `../../results/fallback-attempts3/`.
- Copied without content changes from `results/fallback/`; all 7 files verified by SHA-256 equality.
- Policy snapshot: `policy-attempts3.py`. Its CONFIG contains max_attempts = 3.
- Generated results identify policy SHA-256: `e9106e5b0f3e389d301a6b5a4f8a68a06cfb836d25851179bc3e0b7c935ac5ef`.
- Original output directory `results/fallback/` was retained.

## max_attempts = 5: terminal transcript only

Source: learner-pasted terminal output in this conversation; the learner subsequently stated they reduced max_attempts to 3. The original 5-attempt JSON and request/span logs were overwritten by reuse of `--out results/fallback`. They were not recovered. No original policy snapshot or hash is available for that run. These figures are a transcription, not reconstructed lab output or a new measurement.

```text
py lab.py chaos --out results/fallback
[B] chaos/errors: provider answers 503 to 20% of calls · shop 8 req/s, 10 s
     success 1.0 · good 0.9565 · p95 TTFT 650.5 · x1.29 calls
[B] chaos/outage: main-large fully down · shop 8 req/s, 10 s
     success 1.0 · good 0.8551 · p95 TTFT 3939.3 · x1.725 calls
[B] chaos/ratelimit: provider ITPM cut to 15k per key (429 + retry-after) · shop 8 req/s, 10 s
     success 1.0 · good 0.8025 · p95 TTFT 4722.0 · x1.494 calls
```

For a fresh 5-attempt measurement, the learner must select that configuration and run the harness into a separate, unused output directory. A rerun is new evidence and may differ from this transcript.
