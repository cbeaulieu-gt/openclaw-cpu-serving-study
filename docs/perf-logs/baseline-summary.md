# Baseline Performance Summary

**Generated:** 2026-04-26  
**Source data:** `baseline-runs.jsonl`  
**Methodology:** `docs/methodology.md`  
**Warmup rows excluded.** All stats are over measurement runs only (N=3 per task per session).

---

## Per-Task Speed and Memory

Median, min, and max per session. Units: `runtime_ms` and `prefill_ms` in milliseconds; `decode_tps` in tokens/second; `peak_rss_mib` in MiB.

### Task T1

| Metric | S1 Median | S1 Min | S1 Max | S2 Median | S2 Min | S2 Max |
|---|---:|---:|---:|---:|---:|---:|
| runtime\_ms | 58547.0 | 55437.0 | 61750.0 | 56454.0 | 55625.0 | 56703.0 |
| decode\_tps | 40.3 | 39.5 | 40.4 | 40.4 | 39.8 | 40.8 |
| peak\_rss\_mib | 1584.7 | 1546.8 | 1591.0 | 1549.7 | 1546.8 | 1550.4 |
| prefill\_ms | 245.0 | 241.7 | 318.2 | 293.9 | 280.1 | 328.0 |

### Task T2

| Metric | S1 Median | S1 Min | S1 Max | S2 Median | S2 Min | S2 Max |
|---|---:|---:|---:|---:|---:|---:|
| runtime\_ms | 79172.0 | 65109.0 | 99375.0 | 72266.0 | 71672.0 | 76797.0 |
| decode\_tps | 36.6 | 36.4 | 38.6 | 35.7 | 35.2 | 39.4 |
| peak\_rss\_mib | 1594.4 | 1575.4 | 1594.4 | 1613.7 | 1577.5 | 1725.8 |
| prefill\_ms | 449.5 | 360.6 | 1095.0 | 1082.2 | 833.4 | 1124.3 |

### Task T3

| Metric | S1 Median | S1 Min | S1 Max | S2 Median | S2 Min | S2 Max |
|---|---:|---:|---:|---:|---:|---:|
| runtime\_ms | 137562.0 | 125422.0 | 588109.0 | 125656.0 | 93047.0 | 600031.0 |
| decode\_tps | 34.4 | 27.4 | 34.8 | 34.6 | 32.9 | 35.3 |
| peak\_rss\_mib | 1640.0 | 1636.3 | 1906.1 | 1679.7 | 1672.3 | 1680.6 |
| prefill\_ms | 4740.8 | 436.1 | 7447.4 | 3850.6 | 2128.6 | 5964.6 |

---

## Per-Task Correctness

**TC Pass Rate** (primary, per D-027): `sum(tests_passed) / sum(tests_total)` across all measurement runs.  
**Full-Pass Rate** (secondary): fraction of runs where `functional_score == 30.0`.  
Both rates are per-task only — never aggregated across tasks.

| Task | TC Pass Rate (combined) | Full-Pass Rate (combined) | TC Pass S1 | TC Pass S2 | Full-Pass S1 | Full-Pass S2 |
|---|---:|---:|---:|---:|---:|---:|
| T1 | 83.3% | 83.3% | 66.7% | 100.0% | 66.7% | 100.0% |
| T2 | 76.7% | 50.0% | 93.3% | 60.0% | 66.7% | 33.3% |
| T3 | 63.4% | 0.0% | 66.7% | 58.8% | 0.0% | 0.0% |

---

## Determinism Deltas

Delta = `|S1_median − S2_median| / S1_median × 100`. Reported for reference only; interpretation is in the write-up, not here.

| Metric | T1 |S1−S2|/S1 % | T2 |S1−S2|/S1 % | T3 |S1−S2|/S1 % |
|---|---:|---:|---:|
| runtime\_ms | 3.6% | 8.7% | 8.7% |
| decode\_tps | 0.2% | 2.5% | 0.6% |
| peak\_rss\_mib | 2.2% | 1.2% | 2.4% |

---

## Observed Noise Floor

The largest session-to-session swing in **runtime\_ms** is **8.7%** (task T2). For **decode\_tps** it is **2.5%** (task T2). For **peak\_rss\_mib** it is **2.4%** (task T3). Phase 2 iteration deltas must exceed these values to be claimable as real improvements rather than measurement noise. All three metrics should be consulted together; a 2% runtime gain that falls below the runtime noise floor is not reportable without a second confirming session.
