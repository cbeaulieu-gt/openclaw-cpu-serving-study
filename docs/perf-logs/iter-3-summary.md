# Iter-3 Performance Summary

**Iteration:** iter-3  
**Configuration:** (see iteration wrapper script and decision log)  
**Generated:** 2026-04-26  
**Source:** baseline-runs.jsonl  
**Comparison reference:** baseline rows from same JSONL  
**Reasoning budget:** 4096 (per D-033 / D-034)

---

## Per-Task Speed and Memory — iter-3 vs baseline

Median values only (N = runs for that iteration × task).  Units: `runtime_ms` and `prefill_ms` in milliseconds; `decode_tps` in tokens/second; `peak_rss_mib` in MiB.  % change = (iter − baseline) / baseline × 100.

### Task T1

| Metric | Baseline median | iter-3 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 60016.0 | 71914.0 | +19.8% | (lower is better) |
| decode\_tps | 36.5 | 46.2 | +26.4% | (higher is better) |
| peak\_rss\_mib | 1545.0 | 1485.0 | -3.9% | (lower is better) |
| prefill\_ms | 348.5 | 464.7 | +33.3% | (lower is better) |

### Task T2

| Metric | Baseline median | iter-3 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 75586.0 | 75109.5 | -0.6% | (lower is better) |
| decode\_tps | 35.4 | 47.9 | +35.2% | (higher is better) |
| peak\_rss\_mib | 1592.0 | 1700.8 | +6.8% | (lower is better) |
| prefill\_ms | 699.6 | 2461.6 | +251.9% | (lower is better) |

### Task T3

| Metric | Baseline median | iter-3 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 169664.0 | 177320.0 | +4.5% | (lower is better) |
| decode\_tps | 33.4 | 44.3 | +32.8% | (higher is better) |
| peak\_rss\_mib | 1975.9 | 1742.9 | -11.8% | (lower is better) |
| prefill\_ms | 1602.7 | 4858.2 | +203.1% | (lower is better) |

---

## Per-Task Correctness — iter-3 vs baseline

**TC pass rate:** `sum(tests_passed) / sum(tests_total)` across all measurement runs (per D-027).  **Full-pass rate:** fraction of runs where `functional_score == 30.0`.  Δ in percentage points (pp), not relative percent.

| Task | Baseline TC pass rate | iter-3 TC pass rate | Δ (pp) | Baseline Full-pass | iter-3 Full-pass | Δ (pp) |
|---|---:|---:|---:|---:|---:|---:|
| T1 | 100.0% | 83.3% | -16.7 pp | 100.0% | 83.3% | -16.7 pp |
| T2 | 60.0% | 43.3% | -16.7 pp | 50.0% | 16.7% | -33.3 pp |
| T3 | 48.8% | 82.4% | +33.6 pp | 16.7% | 50.0% | +33.3 pp |

---

## Notes

- Per D-034, T3 percent-change values need to clear the recalibrated noise floor (~76% runtime, ~54% decode\_tps) to be confidently attributable; smaller values reported with explicit "within-noise" caveats.
- Per D-027, correctness reported per-task only; never aggregated across tasks.
