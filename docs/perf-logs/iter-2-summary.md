# Iter-2 Performance Summary

**Iteration:** iter-2  
**Configuration:** (see iteration wrapper script and decision log)  
**Generated:** 2026-04-26  
**Source:** baseline-runs.jsonl  
**Comparison reference:** baseline rows from same JSONL  
**Reasoning budget:** 4096 (per D-033 / D-034)

---

## Per-Task Speed and Memory — iter-2 vs baseline

Median values only (N = runs for that iteration × task).  Units: `runtime_ms` and `prefill_ms` in milliseconds; `decode_tps` in tokens/second; `peak_rss_mib` in MiB.  % change = (iter − baseline) / baseline × 100.

### Task T1

| Metric | Baseline median | iter-2 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 60016.0 | 59859.0 | -0.3% | (lower is better) |
| decode\_tps | 36.5 | 44.4 | +21.5% | (higher is better) |
| peak\_rss\_mib | 1545.0 | 1253.4 | -18.9% | (lower is better) |
| prefill\_ms | 348.5 | 268.9 | -22.8% | (lower is better) |

### Task T2

| Metric | Baseline median | iter-2 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 75586.0 | 83719.0 | +10.8% | (lower is better) |
| decode\_tps | 35.4 | 41.7 | +17.8% | (higher is better) |
| peak\_rss\_mib | 1592.0 | 1334.0 | -16.2% | (lower is better) |
| prefill\_ms | 699.6 | 1606.1 | +129.6% | (lower is better) |

### Task T3

| Metric | Baseline median | iter-2 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 169664.0 | 105046.0 | -38.1% | (lower is better) |
| decode\_tps | 33.4 | 42.5 | +27.4% | (higher is better) |
| peak\_rss\_mib | 1975.9 | 1364.4 | -30.9% | (lower is better) |
| prefill\_ms | 1602.7 | 3241.5 | +102.3% | (lower is better) |

---

## Per-Task Correctness — iter-2 vs baseline

**TC pass rate:** `sum(tests_passed) / sum(tests_total)` across all measurement runs (per D-027).  **Full-pass rate:** fraction of runs where `functional_score == 30.0`.  Δ in percentage points (pp), not relative percent.

| Task | Baseline TC pass rate | iter-2 TC pass rate | Δ (pp) | Baseline Full-pass | iter-2 Full-pass | Δ (pp) |
|---|---:|---:|---:|---:|---:|---:|
| T1 | 100.0% | 100.0% | 0.0 pp | 100.0% | 100.0% | 0.0 pp |
| T2 | 60.0% | 80.0% | +20.0 pp | 50.0% | 0.0% | -50.0 pp |
| T3 | 48.8% | 75.0% | +26.2 pp | 16.7% | 33.3% | +16.6 pp |

---

## Notes

- Per D-034, T3 percent-change values need to clear the recalibrated noise floor (~76% runtime, ~54% decode\_tps) to be confidently attributable; smaller values reported with explicit "within-noise" caveats.
- Per D-027, correctness reported per-task only; never aggregated across tasks.
