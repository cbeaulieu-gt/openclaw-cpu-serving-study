# Iter-1 Performance Summary

**Iteration:** iter-1  
**Configuration:** (see iteration wrapper script and decision log)  
**Generated:** 2026-04-26  
**Source:** baseline-runs.jsonl  
**Comparison reference:** baseline rows from same JSONL  
**Reasoning budget:** 4096 (per D-033 / D-034)

---

## Per-Task Speed and Memory — iter-1 vs baseline

Median values only (N = runs for that iteration × task).  Units: `runtime_ms` and `prefill_ms` in milliseconds; `decode_tps` in tokens/second; `peak_rss_mib` in MiB.  % change = (iter − baseline) / baseline × 100.

### Task T1

| Metric | Baseline median | iter-1 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 60016.0 | 523015.0 | +771.5% | (lower is better) |
| decode\_tps | 36.5 | 34.6 | -5.3% | (higher is better) |
| peak\_rss\_mib | 1545.0 | 2001.6 | +29.6% | (lower is better) |
| prefill\_ms | 348.5 | 778.2 | +123.3% | (lower is better) |

### Task T2

| Metric | Baseline median | iter-1 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 75586.0 | 75860.0 | +0.4% | (lower is better) |
| decode\_tps | 35.4 | 38.0 | +7.3% | (higher is better) |
| peak\_rss\_mib | 1592.0 | 1572.7 | -1.2% | (lower is better) |
| prefill\_ms | 699.6 | 908.2 | +29.8% | (lower is better) |

### Task T3

| Metric | Baseline median | iter-1 median | % change | Direction |
|---|---:|---:|---:|---|
| runtime\_ms | 169664.0 | 138422.0 | -18.4% | (lower is better) |
| decode\_tps | 33.4 | 35.2 | +5.5% | (higher is better) |
| peak\_rss\_mib | 1975.9 | 1860.1 | -5.9% | (lower is better) |
| prefill\_ms | 1602.7 | 3828.4 | +138.9% | (lower is better) |

---

## Per-Task Correctness — iter-1 vs baseline

**TC pass rate:** `sum(tests_passed) / sum(tests_total)` across all measurement runs (per D-027).  **Full-pass rate:** fraction of runs where `functional_score == 30.0`.  Δ in percentage points (pp), not relative percent.

| Task | Baseline TC pass rate | iter-1 TC pass rate | Δ (pp) | Baseline Full-pass | iter-1 Full-pass | Δ (pp) |
|---|---:|---:|---:|---:|---:|---:|
| T1 | 100.0% | 66.7% | -33.3 pp | 100.0% | 66.7% | -33.3 pp |
| T2 | 60.0% | 0.0% | -60.0 pp | 50.0% | 0.0% | -50.0 pp |
| T3 | 48.8% | 35.3% | -13.5 pp | 16.7% | 33.3% | +16.6 pp |

---

## Notes

- Per D-034, T3 percent-change values need to clear the recalibrated noise floor (~76% runtime, ~54% decode\_tps) to be confidently attributable; smaller values reported with explicit "within-noise" caveats.
- Per D-027, correctness reported per-task only; never aggregated across tasks.
