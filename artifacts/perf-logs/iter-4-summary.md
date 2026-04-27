# Iter-4 Performance Summary

**Iteration:** iter-4  
**Configuration:** (see iteration wrapper script and decision log)  
**Generated:** 2026-04-26  
**Source:** baseline-runs.jsonl  
**Comparison reference:** baseline rows from same JSONL  
**Reasoning budget:** 4096 (per D-033 / D-034)

---

## Per-Task Speed and Memory — iter-4 vs baseline

Median values only (N = runs for that iteration × task).  Units: `runtime_ms` and `prefill_ms` in milliseconds; `decode_tps` in tokens/second; `peak_rss_mib` in MiB.  % change = (iter − baseline) / baseline × 100.

### Task T1

| Metric | Baseline median | iter-4 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 60016.0 | 600016.0 | +899.8% | (lower is better) |
| decode\_tps | 36.5 | 23.5 | -35.7% | (higher is better) |
| peak\_rss\_mib | 1545.0 | 1874.7 | +21.3% | (lower is better) |
| prefill\_ms | 348.5 | 501.8 | +44.0% | (lower is better) |

### Task T2

| Metric | Baseline median | iter-4 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 75586.0 | 75906.0 | +0.4% | (lower is better) |
| decode\_tps | 35.4 | 44.5 | +25.7% | (higher is better) |
| peak\_rss\_mib | 1592.0 | 1503.4 | -5.6% | (lower is better) |
| prefill\_ms | 699.6 | 1037.0 | +48.2% | (lower is better) |

### Task T3

| Metric | Baseline median | iter-4 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 169664.0 | 464125.0 | +173.6% | (lower is better) |
| decode\_tps | 33.4 | 29.4 | -11.8% | (higher is better) |
| peak\_rss\_mib | 1975.9 | 1718.5 | -13.0% | (lower is better) |
| prefill\_ms | 1602.7 | 1431.6 | -10.7% | (lower is better) |

---

## Per-Task Correctness — iter-4 vs baseline

**TC pass rate:** `sum(tests_passed) / sum(tests_total)` across all measurement runs (per D-027).  **Full-pass rate:** fraction of runs where `functional_score == 30.0`.  Δ in percentage points (pp), not relative percent.

| Task | Baseline TC pass rate | iter-4 TC pass rate | Δ (pp) | Baseline Full-pass | iter-4 Full-pass | Δ (pp) |
|---|---:|---:|---:|---:|---:|---:|
| T1 | 100.0% | 33.3% | -66.7 pp | 100.0% | 33.3% | -66.7 pp |
| T2 | 60.0% | 33.3% | -26.7 pp | 50.0% | 33.3% | -16.7 pp |
| T3 | 48.8% | 40.0% | -8.8 pp | 16.7% | 0.0% | -16.7 pp |

---

## Notes

- Per D-034, T3 percent-change values need to clear the recalibrated noise floor (~76% runtime, ~54% decode\_tps) to be confidently attributable; smaller values reported with explicit "within-noise" caveats.
- Per D-027, correctness reported per-task only; never aggregated across tasks.
