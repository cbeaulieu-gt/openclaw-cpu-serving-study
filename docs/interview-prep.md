# Interview Prep — Methodology, Knobs, and the Core Assumption

> **Purpose:** personal-reference study material for the post-delivery interview review of this project. Captures the methodology framing, the optimization knobs being tweaked in Phase 2, and the load-bearing assumption that connects them — written so each claim chains to a verifiable property rather than appeals to "industry consensus."
>
> Not a Phase 3 deliverable. Not parser-friendly. Discursive on purpose.

---

## 1. Methodology in plain terms

**What we're doing.** Running the open-claw coding agent (a TypeScript orchestration layer) against a small language model (`Qwen/Qwen3.5-0.8B`, 800M parameters), CPU-only, on three coding tasks of escalating difficulty:

- **T1** — write a "hello, world" Python file.
- **T2** — implement `two_sum` against a fixed interface contract.
- **T3** — refactor a flawed multi-file parser/validator pair.

We do this once at "baseline" config to fix a reference point, then change *one optimization knob at a time*, re-run the same task battery, and compare.

**How we trust the numbers.** Per `methodology.md` § 3:

- N=3 measurement runs per task per session, plus a discarded warmup run at the start of each task.
- Two sessions back-to-back per configuration.
- Identical prompts, identical hidden pytest tests, identical hardware (8 CPU threads cap), identical pinned llama.cpp version (`b8922`).
- Reported numbers are **medians**, not single runs — protects against transient host noise (GC pauses, background load).
- Determinism check: |session-1 median − session-2 median| / session-1 median per task per metric. Anything ±5% or under is "within noise"; that's our floor for what Phase 2 deltas have to clear.

**What each row of `baseline-runs.jsonl` carries.**

| Field | Meaning |
|---|---|
| `runtime_ms` | Wall-clock for the whole task (agent + model + orchestration) |
| `prefill_ms` | Time the model spent ingesting the prompt (parallel, fast) |
| `decode_ms` | Time the model spent generating the answer one token at a time (sequential, the bottleneck) |
| `decode_tps` | Tokens-per-second during generation — the cleanest single number for "model speed" |
| `prompt_tps` | Tokens-per-second during prefill — useful as a sanity check, not a primary KPI |
| `peak_rss_mib` | Maximum resident-set-size of the inference process (in MiB) — RAM actually used |
| `tests_passed`, `tests_total` | Hidden pytest results for that run's submission |

**Correctness summary metric (D-027).** Two views:

- **Test-case pass rate** (primary) — `sum(tests_passed) / sum(tests_total)` across measurement runs. Continuous, captures partial credit.
- **Full-pass rate** (secondary) — fraction of measurement runs scoring `functional_score == 30.0` (every test passed). Binary, captures task-completion reliability.

We report both because the baseline saturates near zero on T3 full-pass; using only full-pass would render Phase 2 partial-credit regressions invisible.

---

## 2. The two knobs and the unifying mechanism

Both knobs reduce the **number of bytes the CPU has to fetch from RAM per generated token**. They live at different storage tiers, but ride the same lever.

### Knob A — Weight quantization

The model has ~800M *weights* — the learned parameters that define what the model "knows." Default storage is 16-bit floats (2 bytes each, ~1.6 GB total in RAM). **Quantization** replaces them with lower-precision approximations:

- `Q8_0` → 8-bit, ~1 byte per weight, ~0.8 GB total.
- `Q6_K` → 6-bit (K-quant scheme), ~0.6 GB total. Built but not measured.
- `Q5_K_M` → 5-bit (mixed K-quant), ~0.55 GB total. Built but not measured.
- `Q4_K_M` → 4-bit (mixed K-quant), ~0.5 GB total.
- `Q3_K_M` → 3-bit (mixed K-quant), ~0.4 GB total. Quality-floor probe.

**GGUF** is just the file-format container llama.cpp uses for these quantized weights — name comes from the project's author (Georgi Gerganov, "GG") plus "Unified Format." Not a separate technique.

We measure three weight precision points in Phase 2: **Q8_0** (baseline, also Iter-2), **Q4_K_M** (Iter-1 + Iter-3), and **Q3_K_M** (Iter-4 quality-floor probe). `Q6_K` and `Q5_K_M` rungs exist on disk but are not measured — see `docs/writeup-notes.md` "D-014 ladder over-build" + "Companion process learning" for the honest disclosure of why those rungs exist but never made it into the iteration plan, and `docs/decisions.md` D-030 for the canonical correction record.

### Knob B — KV-cache quantization

When the model generates each token, it has to "look back" at every previous token's attention representation. To avoid recomputing those each step, llama.cpp caches them — that's the **KV cache** (per-position key and value tensors, per layer).

The cache is **runtime-allocated**, not on-disk. It grows linearly with context length. At our 32k context cap, it can be hundreds of MiB on its own.

Same precision-reduction idea, applied to the cache instead of the weights:
- `--cache-type-k` / `--cache-type-v` flags
- Ladder: `f16` → `q8_0` → `q4_0`

### Why they're orthogonal

Weights and KV cache are *different storage tiers*:

- Weights are **fixed**: same 800M numbers no matter what task or context length. Read every layer, every token.
- KV cache is **dynamic**: grows with token count and layer count. Read by attention, every layer, every token.

Reducing one doesn't reduce the other. That's why this is a 2D grid (weight precision × KV precision) and why depth-first on this axis is one coherent story rather than two unrelated tries.

---

## 3. The core assumption — and where it comes from

**Assumption:** CPU LLM decode is *primarily memory-bandwidth-bound*. The bottleneck isn't arithmetic; it's how fast we can pull weights and KV-cache entries from RAM into CPU registers.

Three evidence lines, in increasing order of how directly we can produce the receipt:

### 3.1 Theoretical — arithmetic intensity (the roofline model)

The standard HPC tool for diagnosing bandwidth-vs-compute boundedness is **arithmetic intensity**: the ratio of *floating-point operations performed* to *bytes fetched from memory*.

For transformer decode at batch=1 (our setting):
- Each weight participates in roughly **2 ops per token** (one multiply + one accumulate in the matrix-vector products that dominate decode).
- Each weight is **read exactly once per token** from RAM (no batch reuse opportunity at batch=1).
- Arithmetic intensity ≈ `2 / (bytes per weight)`.
  - At f16 (2 B): 1 op/byte.
  - At Q8 (1 B): 2 ops/byte.
  - At Q4 (0.5 B): 4 ops/byte.

Modern CPUs break even between bandwidth-bound and compute-bound at roughly **5–50 ops per byte** (depends on SIMD width and cache behavior). Decode at every quant level we test is well below break-even — formally bandwidth-bound by the roofline definition.

This is the *theoretical* leg. Defensible because it's arithmetic, not opinion.

### 3.2 Back-of-envelope — hardware bandwidth math

You can sanity-check the assumption without any Phase 2 data:

- Dual-channel DDR4 sustained bandwidth ≈ 30 GB/s on a typical desktop. (Verifiable: `wmic memorychip get speed` or equivalent on your machine.)
- Qwen3.5-0.8B at Q8_0 weighs ~0.8 GB.
- Reading every weight once per token at 30 GB/s = **~27 ms per token** purely from weight bandwidth.
- 1000 ms / 27 ms ≈ **37 tokens per second** — the bandwidth-only ceiling.
- Observed `decode_tps` on T1 in session 1: ~40 tps.

Observed decode throughput sits *right at* the bandwidth ceiling. If we were compute-bound, observed would be much *lower* than the ceiling (because compute would dominate before bandwidth got fully consumed). The fact that it's not — that we're saturating bandwidth — is direct evidence that bandwidth is the bottleneck.

This is the leg defensible on a whiteboard during interview.

### 3.3 Empirical — our own Phase 2 data tests the assumption

The cleanest defense is making the assumption *falsifiable* by experiment:

> If decode is bandwidth-bound, halving weight precision (Q8 → Q4 = 2× byte reduction) should approximately halve decode time per token.

Our Iter-1 data either matches that prediction (assumption holds) or diverges (something else is dominating). Either result is interview-defensible — the methodology is what's being graded, not the outcome.

This is the leg that turns a load-bearing assumption into a *measured claim*.

---

## 4. Honest scope of the assumption

Things to surface preemptively so you're not blindsided:

### 4.1 Decode is bandwidth-bound; prefill is closer to compute-bound

Prefill processes many tokens *at once*. Weights can be reused across the batch — arithmetic intensity climbs sharply, and the bottleneck shifts. That's why `prompt_tps` is in the 200s while `decode_tps` is ~40. Same hardware, same model — different physics because of batch.

Implication: weight quantization helps decode a lot but prefill less. Don't expect prefill to scale 1:1 with weight precision.

### 4.2 Quantization isn't free at the arithmetic level

Q4 weights have to be **dequantized** into f16/f32 before the dot-product (CPU SIMD instructions don't natively multiply 4-bit numbers). That dequant step adds a fixed compute cost per byte. So aggressive quant doesn't always achieve a literal 4× speedup despite a 4× byte reduction — the speedup is **sub-linear** in byte savings.

If interview asks "why doesn't Q4 give exactly 4× speedup," this is the answer.

### 4.3 Fixed orchestration tax we can't quantize away

The full task runtime is:

```
runtime_ms ≈ openclaw_startup + docker_overhead + prompt_serialization
           + prefill_ms + decode_ms
           + response_serialization + agent_orchestration_loops
```

Phase 2 optimizations only move `prefill_ms` and `decode_ms`. The rest is fixed. So *runtime* deltas will always be smaller than *decode_tps* deltas. Report both; explain the gap with this decomposition.

### 4.4 KV-cache reads are a smaller share of bandwidth than weight reads

At our scale (~800M weights, 32k context, 24 layers):
- Weights per token: ~0.8 GB at Q8_0
- KV cache per token (full 32k context, f16): roughly hundreds of MiB total, but only a fraction is actually attended at any given token

Weight bandwidth dominates the bill. So **knob A** (weight quant) should produce bigger speedups than **knob B** (KV quant) — predicted. If we observe the reverse, something is wrong with our assumption (good empirical check).

---

## 5. Expected outcomes — predictions before Phase 2 lands

Use these as your "what I expected to see, and how the data compared" interview answers.

Predictions are framed around the **measured deltas** (Iter-1, Iter-2, Iter-3, Iter-4 against Q8_0/f16 baseline), not the full ladder — Q6_K and Q5_K_M are unmeasured.

| Iteration / direction | What should move | Why | Risk |
|---|---|---|---|
| **Iter-1 — Q8_0 → Q4_K_M (weights, f16 KV)** | `decode_tps` ↑ ~1.5–1.8× over baseline (Q8 → Q4 is 2× byte reduction; sub-linear due to dequant overhead); `peak_rss_mib` ↓ ~30% | Bandwidth-bound test: halving weight bytes should approximately halve decode time per token | Quality drop concentrated on T3 first; T1/T2 expected stable |
| **Iter-4 — Q4_K_M → Q3_K_M (weights, f16 KV) [vs baseline, isolation]** | `decode_tps` ↑ further with diminishing returns over Iter-1; quality regresses noticeably on T3, possibly T2 | Same mechanism, deeper precision cut; dequant arithmetic cost begins to compete with bandwidth savings | Quality floor probe — expected to be the breaking point on at least one task |
| **Iter-2 — f16 → q4_0 (KV cache, Q8_0 weights)** | `peak_rss_mib` ↓ meaningfully at 32k context; `decode_tps` modest ↑ (~5–15%); quality flat-to-small drop | KV-cache reads are a smaller share of the bandwidth bill than weight reads, so the speedup is smaller than Iter-1 | T3 reasoning quality (long-context attention precision) |
| **Iter-3 — Q4_K_M + q4_0 combined** | Best speed + lowest memory; quality floor set by whichever knob hits the wall first | Independent contributors stack; the **interaction term** `Iter-3 − (Iter-1 + Iter-2)` is itself a reportable finding regardless of sign | Compounded quality regression on T3 |

**The interesting finding shape isn't a single speedup number** — it's the **per-task asymmetry**: T1 will tolerate aggressive quant cleanly, T3 will break first. That gap tells us where the model's representational headroom actually lives.

---

## 6. Quick-fire interview questions and how to handle them

**Q: Why CPU and not GPU?**
A: The brief specified consumer-deployment framing. CPU is the worst-case for inference on the same model size; if we can characterize and optimize there, the techniques generalize. Also: GPUs have wildly different bottlenecks (HBM bandwidth, kernel launch overhead, batch effects) that would have made the methodology dramatically more complex for a 4-hour budget.

**Q: Why memory-bandwidth-bound? Are you sure?**
A: Three lines of evidence — the roofline model puts arithmetic intensity at ~1–4 ops/byte (well below CPU break-even of ~5–50), back-of-envelope hardware math gives a 30 GB/s × 0.8 GB = ~37 tps bandwidth ceiling that matches our observed ~40 tps decode rate, and Iter-1's Q8→Q4 sweep is itself a falsifiability test of the assumption.

**Q: Why didn't you try [vLLM, Ollama, custom build, …]?**
A: Depth-over-breadth was an explicit constraint in the brief and the project's own anti-over-engineering guardrails (D-003). We picked one engine (llama.cpp via openclaw's pre-built Docker) and went deep into two orthogonal optimization axes (weight + KV quantization) on the same engine. Switching engines would have been a tour, not a depth study.

**Q: Why two metrics for correctness?**
A: D-027. The baseline already saturates near zero on T3 full-pass rate, so using only full-pass would render Phase 2 partial-credit regressions invisible. Test-case pass rate (continuous) captures the axis along which precision-reduction optimizations are expected to move quality; full-pass rate (binary) is retained for visibility into clean-solve reliability.

**Q: How do you know your speedups aren't measurement artifacts?**
A: Three protections. (1) N=3 measurement runs per session × 2 sessions, medians reported. (2) Determinism check between sessions per `methodology.md` § 3 — Phase 2 deltas have to clear the observed S1-vs-S2 noise floor to count. (3) Llama-server `--cache-ram 0` and `-fit off` (D-021) prevent N=2/N=3 from cross-contaminating N=1 within a session.

**Q: What's the biggest hole in your methodology?**
A: Behavioral variance on T2 and T3 is bigger than we expected — a measurement run can score 0/30 functional next to a 30/30 run on the same task with the same config (see session 2 T2 r2). That's not bandwidth or model precision; that's the agent itself going off-rails stochastically. It limits how strongly we can attribute small Phase 2 deltas to optimization vs. baseline jitter. Honest answer: report ranges, not just medians, and treat single-run anomalies as data not error.

---

## 7. Where to look if challenged

- **Roofline model:** standard reference is Williams, Waterman, Patterson (CACM 2009, "Roofline: An Insightful Visual Performance Model"). Not project-specific but it's the textbook source for the arithmetic-intensity framing.
- **llama.cpp performance discussion:** `ggml-org/llama.cpp` README perf tables show empirical scaling of decode_tps with quant level, which matches the bandwidth-bound prediction.
- **Our own data:** `docs/perf-logs/baseline-runs.jsonl` is the source-of-truth for everything claimed about baseline numbers; `docs/perf-logs/baseline-summary.md` (forthcoming) is the human-readable rollup.
- **Decisions referenced here:** D-013/D-014 (GGUF ladder), D-018 (rubric and methodology), D-021 (cache and auto-fit disabled), D-022/D-024 (workspace template), D-027 (correctness metric).
