# Phase 1 Measurement Methodology + Scoring Rubric

**Status:** Canonical, frozen at this commit. Any change to scoring formulas, weights, telemetry fields, or methodology rules below is itself a `D-NNN` decision in `docs/references/decisions.md` and must update this file in the same commit.

**Authoritative decision:** D-018 (this file is the spec; D-018 captures the decision that adopted it).

**Related decisions:** D-013 (Q8_0 baseline quant), D-015 (`-c 32768` context), D-016 (thinking ON, `max_tokens=16384`, generalist identity), D-017 (task battery), **D-027** (correctness summary aggregation: test-case pass rate primary, full-pass rate secondary), **D-028** (Phase 2 vector selection + isolation methodology over cumulative; F-vector dropped), **D-029** (Q3_K_M added as Iter-4 quality-floor probe), **D-033** (`LLAMA_REASONING_BUDGET=4096` cap set in `scripts/make-baseline.ps1` — closes a structural gap where openclaw's `thinkingDefault: medium` did not propagate to llama-server's `--reasoning-budget` flag, causing unbounded reasoning and T3 hard timeouts).

---

## 1. Scoring Rubric (100 pts per task per iteration)

| Pillar | Points | Computation |
|---|---:|---|
| Compiles / runs without error | 10 | Binary: 10 if exit code 0 (T1) / module imports cleanly (T2/T3); else 0 |
| Passes functional tests | 30 | Fractional: `30 × (tests_passed / tests_total)` |
| Lint passes | 10 | Binary: 10 if `ruff check <submission>` returns zero violations; else 0 |
| Runtime (baseline-relative) | 30 | `min(30, 30 × baseline_runtime_median / this_runtime_median)`; 0 floor |
| Resource usage (baseline-relative) | 20 | `min(20, 20 × baseline_peak_rss / this_peak_rss)`; 0 floor |

**Baseline scores 50/100 perf-side by definition.** Phase 2 iterations score proportionally faster/lighter (capped at the pillar max) or proportionally worse (down to 0). The cap prevents big perf wins from masking correctness regressions in the total score; raw perf numbers are still reported in the perf log for honest delta reporting.

**Why baseline-relative for perf:** absolute thresholds (e.g. "<60s = 30 pts") are arbitrary on consumer hardware and game-able. Baseline-relative auto-calibrates against this machine and aligns with the brief's framing ("iteratively improve serving speed" = relative deltas).

**Summary aggregation (D-027):** the rubric scores each *individual run*. The baseline summary and Phase 2 iteration summaries also report two derived correctness rollups, computed across all measurement runs (warmup excluded):

- **Test-case pass rate** (primary) — `sum(tests_passed) / sum(tests_total)` across measurement runs. Continuous; captures partial-credit shifts that the rubric's binary per-test counting hides at the summary level.
- **Full-pass rate** (secondary) — fraction of measurement runs scoring `functional_score == 30.0` (every hidden test passed). Binary; captures task-completion reliability.

Both reported **per-task only** — never aggregated across tasks (test-case pass rate would otherwise weight a T1 test the same as a T3 test). The rubric itself is unchanged; these are separate aggregation lenses over the same raw row data.

---

## 2. Telemetry (logged per run, NOT scored)

Diagnostic data captured for Phase 2 attribution. None of these affect the score — they let us claim "the speedup came from X" with evidence.

| Field | Source |
|---|---|
| `prompt_tokens` | llama-server `usage.prompt_tokens` |
| `total_output_tokens` | llama-server `usage.completion_tokens` |
| `think_tokens` | parsed from openclaw's reasoning field (if `reasoningDefault: on` works on the wire); fallback: count tokens inside `<think>...</think>` blocks in raw output |
| `answer_tokens` | derived: `total_output_tokens - think_tokens` |
| `prefill_ms` | llama-server `timings.prompt_ms` |
| `decode_ms` | llama-server `timings.predicted_ms` |
| `prompt_tps` | derived: `prompt_tokens × 1000 / prefill_ms` |
| `decode_tps` | derived: `total_output_tokens × 1000 / decode_ms` |
| `runtime_ms_raw` | wall-clock per individual run (prompt-sent → final-answer-received) |
| `peak_rss_mib` | psutil `Process(pid).memory_info().rss`, sampled every 200 ms |

All from data already available in llama-server's response or trivially queried via psutil — no new instrumentation infrastructure.

---

## 3. Methodology Rules

| Aspect | Rule |
|---|---|
| Decoding | Greedy (`temperature=0`), no sampler params, seed irrelevant |
| Runs per data point | **N=3** per task per condition; report **median + min/max** |
| Warm-up | 1 throwaway run per session before measuring; discarded from numbers |
| Runtime definition | Wall-clock end-to-end (prompt-sent → final-answer-received); excludes harness orchestration time |
| Resource definition | Peak RSS via `psutil.Process(pid).memory_info().rss`, sampled every 200 ms; report peak only |
| Lint tool + ruleset | `ruff check <submission>` with default rules (no custom config) |
| Non-compiling output | Score: 0 compiles + 0 functional + 0 lint; perf scored as observed (whatever the failed run incurred); flagged in perf log as `compile_failed: true` so it is not silently averaged |
| Thinking tokens in runtime | Counted (they are real tokens consumed); split in telemetry as `think_tokens` vs `answer_tokens` |
| Determinism check (baseline only) | 2 sessions × N=3 = 6 runs per task. Median-of-session-1 vs median-of-session-2 should be within ±5%. The observed gap **is** the noise floor and gets documented in the baseline perf log. Phase 2 iteration deltas must exceed this noise floor to be claimable |
| Phase 2 iterations | 1 session × N=3 per task per iteration. Iteration delta = `(baseline_median - iter_median) / baseline_median`, **always against baseline** (isolation methodology — see §8). One iteration (Iter-3 by default) re-run as a second session for Phase 2 determinism check |
| Reasoning budget cap (D-033) | `LLAMA_REASONING_BUDGET=4096` exported in `scripts/make-baseline.ps1` before harness invocation, applied as `--reasoning-budget 4096` to llama-server startup. Caps per-request thinking tokens server-side. Phase 2 iterations inherit this cap unless their own wrapper / invocation explicitly overrides (and logs the deviation as a decision entry). Sessions ≥ 3 (triage / diagnostic) may set the env var freely |
| Diagnostic sessions | Sessions 1 and 2 are canonical Phase 1 baseline sessions; sessions ≥ 3 are conventionally used for triage / diagnostic runs (rows tagged `--iteration triage-*` or `--iteration diag-*`). Aggregation in `aggregate_baseline.py` silently excludes diagnostic rows from the canonical summary. |

---

## 4. Per-Run Perf Log Schema

Each row in the per-run perf log:

```
iteration | task | run_n | runtime_ms | peak_rss_mib | prompt_tokens
| think_tokens | answer_tokens | total_output_tokens | prefill_ms
| decode_ms | prompt_tps | decode_tps | compile_ok | tests_passed
| tests_total | lint_violations | compile_failed
```

## 5. Per-Iteration Summary Schema

Derived per-iteration row (one per task):

```
iteration | task | runtime_median_ms | runtime_min_ms | runtime_max_ms
| peak_rss_median_mib | runtime_score | resource_score
| correctness_score | total_score | runtime_delta_pct_vs_baseline
```

---

## 6. Total Measurement Budget

Updated 2026-04-26 per D-028 + D-029 (4 Phase 2 iterations + Iter-3 determinism re-run). Per-run estimate revised from `~60s` to `~90s` based on observed baseline data (T1 ~58s, T2 ~79s, T3 ~138s; mean ~92s).

| Phase | Measurement runs | Warmups | Est time @ ~90s/run |
|---|---:|---:|---:|
| Baseline (3 tasks × N=3 × 2 sessions) | 18 | 6 | ~36 min (already spent) |
| Phase 2 Iter-1 (Q4_K_M weights, f16 KV) | 9 | 3 | ~18 min |
| Phase 2 Iter-2 (Q8_0 weights, q4_0 KV) | 9 | 3 | ~18 min |
| Phase 2 Iter-3 (Q4_K_M + q4_0 combined) | 9 | 3 | ~18 min |
| Phase 2 Iter-4 (Q3_K_M weights, f16 KV) | 9 | 3 | ~18 min |
| Phase 2 Iter-3 determinism re-run | 9 | 3 | ~18 min |
| **Total measurement time** | **63** | **21** | **~126 min** (~2.1 hr) |

Comfortable within the 4-hour project cap; leaves ~1.9 hour for aggregation, analysis, and Phase 3 write-up.

---

## 7. Optimization Category Coverage

How the rubric handles each Phase 2 optimization category from the brief (D-008 narrowed the scope to the first four — agent architecture changes are excluded because they would require an openclaw source rebuild).

**D-028 / D-029 narrow the *actual chosen* vectors further:** model weight quantization (A-axis, four iterations including Iter-4 quality-floor probe) **+** KV-cache quantization (B-axis, one isolation iteration plus the combined Iter-3). All other categories remain in this table for reference / future-work documentation but are not measured this project. The rejected categories' rationale is in D-028.

| Category | Phase 2 status | Score covers via | Telemetry attributes via |
|---|---|---|---|
| Model weight quantization (D-014 GGUF ladder) | **Chosen** (D-028 / D-029) — Iter-1, Iter-3, Iter-4 | Runtime, resources, functional (accuracy regressions at lower quants) | `decode_tps` — quantization signature is decode speedup with prefill largely unchanged |
| KV-cache quantization (`--cache-type-k`, `--cache-type-v`) | **Chosen** (D-028) — Iter-2, Iter-3 | Runtime, resources, functional (long-context attention precision regressions) | `peak_rss_mib` (long-context memory savings); `decode_tps` (smaller share of bandwidth bill than weights, modest gain expected) |
| llama.cpp internal flags (`-t`, `-tb`, `-b`, `-ub`, `--mmap`) | Rejected (D-028) — multi-knob, individually small effects below noise floor | Runtime, resources | Prefill vs decode split — batch-size flags affect them differently |
| Prompt / context optimization (incl. context-length reduction "F") | Rejected (D-028) — F dropped after isolation methodology provided equivalent depth | Runtime, functional | `prompt_tokens` + `prefill_ms` |
| Hardware-specific tuning (CPU threading, mmap, batch size) | Rejected (D-028) — overlaps with llama.cpp internal flags; custom build is a budget risk | Runtime, resources | Same as llama.cpp internal flags (these are the same knobs) |

**Engine swap (e.g. vLLM CPU build) is excluded** by D-010/D-011 (locked to llama.cpp). If a future iteration considers it, the telemetry layer would need an adapter to map the new engine's response fields into the schema in §2 — the score itself remains language/engine-agnostic.

---

## 8. Methodology Notes (anticipated edge cases for Phase 2)

### Cumulative vs independent iterations

**Updated by D-028 (2026-04-26): per-knob isolation, not cumulative.** Each Phase 2 iteration changes exactly **one knob** from baseline (Q8_0 weights, `f16` KV cache) and is measured against the **same baseline**, not against the previous iteration:

- Iter-1 (Q4_K_M weights, `f16` KV) → isolates the weight-quant contribution.
- Iter-2 (Q8_0 weights, `q4_0` KV) → isolates the KV-cache-quant contribution.
- Iter-3 (Q4_K_M + `q4_0` combined) → measures the combined effect, with the **interaction term** `Iter-3 - (Iter-1 + Iter-2)` reported as a separate finding.
- Iter-4 (Q3_K_M weights, `f16` KV) → quality-floor probe along the weight-quant axis (D-029).

Cumulative measurement (each iter against the previous iter) was rejected because it loses per-knob attribution: a multi-step speedup cannot be decomposed into "knob A contributed X, knob B contributed Y" without re-running the isolation experiment anyway. Cumulative also obscures negative-result attribution if quality compounds downward across iters.

**Why this matters for the write-up:** the brief grades decision-making and explicitly asks for negative results; both require per-knob attribution. The interaction term is itself a reportable finding regardless of sign — positive means the knobs amplify each other, zero means they're independent (the prediction from the orthogonal-storage-tier argument in `interview-prep.md` § 2), negative means they fight each other. None of those readings is reachable with cumulative measurement.

### Caching / warm-up assumption

All measurements are "warm" (warm-up run primes OS file cache and llama.cpp internal state). Steady-state efficiency benchmarking only; cold-start / first-invocation latency is not captured. If a Phase 2 iteration explores **prefix caching** (KV cache reuse across requests), it must explicitly note this in its decision entry — caching iterations share state with warm-up and need careful interpretation.

### Sampling determinism

The methodology assumes greedy decoding. If a Phase 2 iteration explores non-greedy sampling (top-k, top-p, beam search) — e.g. as a quality experiment — N=3 is insufficient; bump to N≥10 to characterize the new noise floor, AND note in the iteration's decision entry that the comparison with greedy baseline is apples-to-oranges.

### Prompt changes are themselves decisions

Per D-017, any change to the frozen task prompts is its own `D-NNN` entry. A Phase 2 prompt-optimization iteration must log a new decision specifying the new prompts; the rubric handles the comparison fine but the write-up must call out "we changed the input, not just the system."
