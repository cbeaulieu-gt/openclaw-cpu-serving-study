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
| runtime\_ms | 63922.0 | 60391.0 | 64750.0 | 59093.0 | 58985.0 | 59641.0 |
| decode\_tps | 35.5 | 31.7 | 37.5 | 39.3 | 35.6 | 39.6 |
| peak\_rss\_mib | 1529.8 | 1529.4 | 1551.8 | 1548.9 | 1541.1 | 1549.0 |
| prefill\_ms | 338.1 | 296.6 | 401.2 | 359.0 | 301.7 | 375.4 |

### Task T2

| Metric | S1 Median | S1 Min | S1 Max | S2 Median | S2 Min | S2 Max |
|---|---:|---:|---:|---:|---:|---:|
| runtime\_ms | 101250.0 | 72735.0 | 526469.0 | 75250.0 | 70344.0 | 75922.0 |
| decode\_tps | 34.7 | 22.0 | 36.1 | 36.8 | 33.7 | 37.4 |
| peak\_rss\_mib | 1669.1 | 1612.3 | 2078.3 | 1570.5 | 1570.3 | 1571.8 |
| prefill\_ms | 525.4 | 404.3 | 873.7 | 1340.6 | 406.2 | 1816.2 |

### Task T3

| Metric | S1 Median | S1 Min | S1 Max | S2 Median | S2 Min | S2 Max |
|---|---:|---:|---:|---:|---:|---:|
| runtime\_ms | 484250.0 | 194172.0 | 564797.0 | 114937.0 | 112344.0 | 145156.0 |
| decode\_tps | 22.5 | 22.1 | 34.2 | 34.6 | 32.5 | 34.8 |
| peak\_rss\_mib | 2082.0 | 2081.8 | 2083.6 | 1862.7 | 1617.6 | 1870.0 |
| prefill\_ms | 1495.3 | 442.9 | 1710.1 | 4782.9 | 1354.5 | 4901.1 |

---

## Per-Task Correctness

**TC Pass Rate** (primary, per D-027): `sum(tests_passed) / sum(tests_total)` across all measurement runs.  
**Full-Pass Rate** (secondary): fraction of runs where `functional_score == 30.0`.  
Both rates are per-task only — never aggregated across tasks.

| Task | TC Pass Rate (combined) | Full-Pass Rate (combined) | TC Pass S1 | TC Pass S2 | Full-Pass S1 | Full-Pass S2 |
|---|---:|---:|---:|---:|---:|---:|
| T1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| T2 | 60.0% | 50.0% | 100.0% | 33.3% | 66.7% | 33.3% |
| T3 | 48.8% | 16.7% | 58.8% | 41.7% | 33.3% | 0.0% |

---

## Determinism Deltas

Delta = `|S1_median − S2_median| / S1_median × 100`. Reported for reference only; interpretation is in the write-up, not here.

| Metric | T1 |S1−S2|/S1 % | T2 |S1−S2|/S1 % | T3 |S1−S2|/S1 % |
|---|---:|---:|---:|
| runtime\_ms | 7.6% | 25.7% | 76.3% |
| decode\_tps | 10.7% | 6.1% | 53.8% |
| peak\_rss\_mib | 1.2% | 5.9% | 10.5% |

---

## Observed Noise Floor

The largest session-to-session swing in **runtime\_ms** is **76.3%** (task T3). For **decode\_tps** it is **53.8%** (task T3). For **peak\_rss\_mib** it is **10.5%** (task T3). Phase 2 iteration deltas must exceed these values to be claimable as real improvements rather than measurement noise. All three metrics should be consulted together; a 2% runtime gain that falls below the runtime noise floor is not reportable without a second confirming session.
