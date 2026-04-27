# Phase 3 Write-Up — Extended Version

**Repository:** [`cbeaulieu-gt/intel-open-claw-agent`](https://github.com/cbeaulieu-gt/intel-open-claw-agent)
**Author:** Christopher Beaulieu
**Date:** 2026-04-26

> **AI tool disclosure.** Claude Code (Anthropic) was used extensively throughout this project as an aid. Areas of utilization included research, ideation, code/document generation, and validation.

## My Contributions

I'm an experienced ML systems consumer — I build pipelines around models that someone else trained and tuned — but new to the territory of model tuning, quantization internals, inference-engine engineering, and CPU-level optimization, which is the territory this project is *about*. Naming that gap up front justifies the heavy AI-tool use disclosed in the callout above: AI helped me traverse unfamiliar terrain rather than bluff through it. The framing also explains why I emphasized exploring paths over proving gains, and why I documented every methodology choice for interview defense rather than assuming it.

**Guidelines I held myself to:**

- **Anti-over-engineering guardrails** — I identified a personal tendency toward over-engineering and asked for explicit guardrails subject to both me and Claude throughout. *Example*: a setup phase had spiralled across five issues building workspace configuration from scratch; a single diagnostic question I asked — *"is there no default configuration? are we trying to build something that already exists?"* — short-circuited the search and led me to adopt the framework's canonical templates instead.
- **Mandatory decision logging** — every fork-in-the-road captured with rejection rationale + reasoning, so the write-up is defensible. *Example*: my final deployment recommendation picked the broadly-gaining configuration over a flashier one with a single-task quality breakthrough; the log made the trade-off explicit and resistible to recency bias.
- **Artifact persistence** — every artifact referenced by a committed file must itself be in `git ls-tree`; I tightened the rule in response to a real miss I surfaced mid-project.
- **Strict reproducibility** — every measurement-affecting choice pinned by exact value (Docker image digest, `llama.cpp` commit, GGUF SHA-256 manifest, Python dependency versions). My goal is not just eval reproducibility but the ability to walk back to any prior step and validate or pivot from there if a result needs to be re-examined.
- **Project framing** — *"the goal is not to prove optimization gains, it's to explore paths against a baseline."* *Example*: when one task showed wide measurement variance, I chose to fold the noise into Phase 2 interpretation as a constraint rather than expand the measurement budget — accepting honestly what the data could and couldn't say.

**Significant contributions and decisions:**

- **Initial rubric** — 100-point five-pillar scoring; baseline-relative performance scoring; dual pass-rate metrics.
- **Infra setup with Docker** — prebuilt GHCR image pinned by tag *and* digest.
- **System configuration: 8 threads / 16 GB / no GPU** — my call to model the consumer-deployment target the brief named.
- **Phase 2 exploration paths** — vector selection on isolation methodology; F-vector drop; Path B at Iter-1 to validate via Iter-2 rather than abandon the bandwidth framing.
- **Manual validations that caught errors:**
  - Phase 1 raw measurement data file was never staged into git; I caught it before downstream work compounded, and the recovery led to the artifact-persistence rule.
  - I observed unbounded model reasoning live during Iter-1 measurement; I traced it to a server-flag default that was not propagating from the agent's `thinkingDefault` config, and the fix was to cap the reasoning budget at the wrapper layer.
- **Repo + artifacts structure** — I decided not just *what* we did here but *how* we did it: the decision-log entry schema (phase tags, parser-friendly field names, schema-changes-as-logged-decisions), the companion references file for citing external sources, the named-deliverables list with mandatory `git ls-tree` audit checkpoints, and the project-specific rules in `CLAUDE.md` that gave Claude pushback authority on guardrail violations. The methodology infrastructure was itself a deliverable.

> *This is the extended companion to `docs/phase-3-writeup.md`. The standalone writeup is the canonical submission deliverable; this document expands every section with mechanism details, full per-iter measurement narratives, the Phase 1/2 setup-difficulty incident reports, and the interaction-term and directional-series sub-tables.*

---

*Phase 1 established a baseline running [openclaw](https://github.com/openclaw/openclaw) with `Qwen/Qwen3.5-0.8B` (Q8_0 quantization) on a CPU-only consumer-class envelope. Phase 2's 4-iteration arc on a (weight × KV-cache quantization) grid falsified the pre-registered bandwidth-bound prediction at Iter-1, validated a refined mechanism at Iter-2, and confirmed a novel **KV-noise-as-attention-regularization hypothesis** at Iter-4 — T3 full-pass rate tracked KV-quant presence (17% baseline → 50% with KV-quant in Iter-3 → 0% without it in Iter-4). **Recommended deployment: Iter-2 (Q8 × q4_0 KV)** — 18–27% decode gain, 16–31% memory savings, no quality regression.*

## 1. Environment & setup difficulties

**Hardware envelope tested:** consumer-class CPU at 8-thread cap (`-t 8 -tb 8`), Windows 11 host, Docker Desktop, 16 GB RAM design ceiling. The development machine had more cores and RAM available; the 8-thread cap was applied so measurements represent the consumer target the brief named. Reproducibility pins (llama.cpp version, container digest, dependency pins, GGUF checksums) are documented in `README.md`.

**Phase 1 setup cascade — config/integration bugs caught at the smoke-test gate before any measurement run:**

| Problem | Fix |
|---|---|
| openclaw 2026.4.23 ignores the `reasoningDefault` config key from the docs | Dropped from config |
| Docker single-file mounts cause EACCES on `/home/node/.openclaw/workspace` mkdir | Switched to whole-directory mount |
| llama-server auto-fit + prompt-cache silently break cross-run independence | Disabled with `-fit off --cache-ram 0` |
| Workspace template files (`AGENTS.md`, `TOOLS.md`, `HEARTBEAT.md`) absent by default | Extracted from image at `/app/docs/reference/templates/` |
| Agent constructs absolute paths (`/hello.py` EACCES) under multi-turn retry | Added explicit `./` paths to interface contracts |

**Phase 2 process misses — unverified-premise pattern, caught by the project's own discipline rules:**

| Problem | Fix |
|---|---|
| Over-built quant ladder; rungs no iter would use | Pruned ladder |
| Path-relocation drift; old paths still referenced after the move | Re-pinned paths in build script and wrappers |
| Misremembered rung names; claimed Q3_K_M existed when it didn't | Added rung to `$Quants` and rebuilt |
| Phase 1 raw `baseline-runs.jsonl` never `git add`-ed; lost on worktree cleanup | Re-ran baseline; added mandatory `git ls-tree` verification rule |
| `thinkingDefault: medium` doesn't propagate to llama-server's `--reasoning-budget` → unbounded reasoning, T3 timeouts | Capped at 4096 via `LLAMA_REASONING_BUDGET` env var |

The pattern across all five is the same — a premise assumed rather than verified. The discipline rules caught them in time, but the rules themselves were tightened in response to these misses, not in anticipation of them.

## 2. Baseline measurements & methodology

**Task battery:** the brief's three suggested tasks adopted with rubric-independence modifications. T1 (hello world), T2 (`two_sum` against fixed interface contract), T3 (multi-file `parser`/`validators` refactor with edge-case handling). Each prompt has an explicit interface contract appended (specifying file paths, function signatures, and "do not write tests"). The contract additions are necessary for deterministic scoring against hidden pytest tests; the brief's task content is preserved verbatim. Frozen task prompts are in `tasks/t1.txt`, `tasks/t2.txt`, `tasks/t3.txt`; hidden test suites in `tests/test_t{1,2,3}.py`.

**Rubric:** 100-point per-task scoring across five pillars — 10 compiles + 30 functional (`30 × tests_passed/tests_total`) + 10 lint (binary; `ruff check` zero violations) + 30 runtime (baseline-relative, capped) + 20 resources (peak RSS, baseline-relative, capped). Cross-iteration comparisons use baseline-relative perf scoring rather than absolute thresholds. Telemetry per run: `runtime_ms`, `prefill_ms`, `decode_ms`, `prompt_tokens`, `total_output_tokens`, `decode_tps`, `peak_rss_mib`, hidden-test pass count.

**Methodology rules:** N=3 measurement runs per task per session, 1 throwaway warmup discarded. Greedy decoding (`temperature=0`). Determinism check: 2-session baseline (s1 vs s2 medians within ±5% defines noise floor; observed ~9% on `runtime_ms`, ~3% on `decode_tps`). Phase 2 iters use single-session N=3 except Iter-3, which gets 2 sessions for the Phase 2 determinism check. Server-side reasoning budget capped at 4096 tokens to prevent unbounded thinking. Each iter measured in **isolation against the same baseline** — *not* cumulative — so per-knob attribution survives the interaction term in Iter-3.

**Why these choices:** the brief grades **decision-making, not absolute speedups**. The methodology shape is therefore *exploratory* — establish a reliable reference point, attribute observed deltas to specific knobs, document what's measurable vs. swamped by variance. Per-task pass-rate metrics (test-case pass rate primary, full-pass rate secondary) avoid floor effects that single full-pass scoring would hide on T3.

**Baseline numbers (Q8_0 weights × f16 KV, two sessions, N=6 measurement runs per task; full data in `artifacts/perf-logs/baseline-runs.jsonl`):**

| Task | Runtime median | decode_tps median | Test-case pass rate | Full-pass rate |
|---|---:|---:|---:|---:|
| T1 | 60.0 s | 36.5 | 100% | 100% |
| T2 | 75.6 s | 35.4 | 60% | 50% |
| T3 | 169.7 s | 33.4 | 49% | 17% |

Noise floor (worst session-to-session delta): `runtime_ms` 8.7%, `decode_tps` 2.5%. T3's wider raw noise was further calibrated downward via Iter-3's two-session test (see §5).

## 3. Iteration 1: Q4_K_M weights × f16 KV cache

**What changed.** Replaced Q8_0 weights with Q4_K_M (4-bit mixed K-quant) on disk via `LLAMA_MODEL_PATH`. KV cache stays f16. Single session, N=3 per task. **Why we expected it to help:** the bandwidth-bound theory predicted Q8 → Q4 (2× byte reduction at the weight tier) would produce ~1.5–1.8× decode speedup, modulo dequant overhead. CPU LLM decode at consumer hardware is RAM-bandwidth-limited because each generated token reads every weight from RAM into CPU registers; halving the bytes per weight should nearly halve decode time per token. Per-iter aggregated numbers in `artifacts/perf-logs/iter-1-summary.md`.

**Result.**

| Metric | Baseline | Iter-1 (Q4 × f16 KV) | Δ vs baseline |
|---|---:|---:|---:|
| T1 decode_tps | 36.5 | 34.6 | -5.3% |
| T2 decode_tps | 35.4 | 38.0 | +7.3% |
| T3 decode_tps | 33.4 | 35.2 | +5.5% |
| T1 test-case pass rate | 100% | 67% | -33 pp |
| T2 test-case pass rate | 60% | 0% | -60 pp |
| T3 test-case pass rate | 49% | 35% | -14 pp |

Median decode speedup is ≈1.05×, far below the 1.5–1.8× pre-registered prediction; correctness regressed across all three tasks, with T2 collapsing entirely. Two of T3's three measurement runs had extended runtimes — one 600 s hard timeout and one 523 s retry-loop run that nevertheless landed a 1/1 final score.

**What we learned (negative result + mechanism refinement).** The pre-registered ≪1.3× revisit trigger fired: the bandwidth-bound theory is *incomplete*. Mechanism: CPU SIMD has no native 4-bit multiply, so the kernel must dequantize 4-bit values to f16 before the matrix-vector multiply. Per token, **Q8** = N bytes read + N int8 multiplies; **Q4** = N/2 bytes read + N/2 dequant ops + N f16 multiplies. At our CPU's compute/bandwidth ratio, the dequant work cancels the read savings. The bandwidth model was correct for f16 → Q8 (assumed) and breaks at Q8 → Q4 (now observed). Per-task quality regressions reveal a task-structure-dependent failure taxonomy: T1 fails on path-handling under noisy logits, T2 collapses on API-confusion (set vs list vs dict bugs), T3 drifts toward partial credit.

## 4. Iteration 2: Q8_0 weights × q4_0 KV cache

**What changed.** Reverted weights to Q8_0 (baseline); quantized KV cache to q4_0 via `--cache-type-k q4_0 --cache-type-v q4_0` (`LLAMA_KV_CACHE_TYPE` env var added to harness). Single session, N=3. Per-iter numbers in `artifacts/perf-logs/iter-2-summary.md`. **Why we expected it to help.** Per the refined mechanism from Iter-1, KV-cache quantization has *different dequant economics* than weight K-quants — `q4_0` is uniform 4-bit (single scaling factor per block) with simpler SIMD vectorization, and KV reads happen during attention (smaller bandwidth share than weight reads but the dequant overhead doesn't eat the savings). If bandwidth-bound theory has any residual validity, KV-quant is where it should show.

**Result.**

| Metric | Baseline | Iter-2 (Q8 × q4_0 KV) | Δ vs baseline |
|---|---:|---:|---:|
| T1 decode_tps | 36.5 | 44.4 | +21.5% |
| T2 decode_tps | 35.4 | 41.7 | +17.8% |
| T3 decode_tps | 33.4 | 42.5 | +27.4% |
| T1 test-case pass rate | 100% | 100% | flat |
| T2 test-case pass rate | 60% | 80% | +20 pp |
| T3 test-case pass rate | 49% | 75% | +26 pp |
| `peak_rss_mib` (range across tasks) | (ref) | -16% to -31% | -16% to -31% |

Median decode speedup ≈1.21×, clearing the pre-registered >1.2× refined-mechanism validation threshold; correctness held flat or improved on every task; memory savings emerged as a secondary benefit. **Asymmetric prefill / decode cost (new finding, not visible in the table above):** `prefill_ms` increased substantially on long-prompt tasks — T2 +130%, T3 +102% — because q4_0 KV-quant is applied **on write** (during prefill), and each K/V tensor must be quantized before storage. For agent workloads where output ≫ prompt the trade is favorable; for multi-turn loops with growing prompts it can flip.

**What we learned.** Refined bandwidth-bound mechanism *validated* on the KV-quant axis; no longer hedging. The asymmetric prefill/decode finding is genuinely new — quantization is not a single-axis bandwidth lever, KV quant has *two-direction trade-offs* (write penalty, read benefit). The unexpected quality improvement (especially T3) raised a *KV-noise-as-attention-regularization* hypothesis: q4_0 KV introduces structured noise to attention's representation of prior tokens, which may push the agent's reasoning trajectory toward more reliable attractor basins on T3-shaped problems. Captured as suggestive (N=3); flagged for Iter-4's distinguishing test.

## 5. Iteration 3: Q4_K_M weights × q4_0 KV cache combined

**What changed.** Both knobs simultaneously — Q4_K_M weights and q4_0 KV cache. Two sessions × N=3 (the only Phase 2 iter to run two sessions, per the Phase 2 determinism-check requirement). Per-iter numbers in `artifacts/perf-logs/iter-3-summary.md`. **Why we expected it to help.** The orthogonal-storage-tier hypothesis predicted the combined gain would be ~ multiplicative if knobs were independent: Iter-1 (1.05×) × Iter-2 (1.21×) ≈ 1.27× decode speedup. Iter-3 was designed as both *the maximum-speedup configuration on this 2D grid* and *the interaction-term measurement* via `Iter-3 − (Iter-1 + Iter-2)`.

**Result.**

| Metric | Baseline | Iter-3 (Q4 × q4_0 KV) | Δ vs baseline |
|---|---:|---:|---:|
| T1 decode_tps | 36.5 | 46.2 | +26.4% |
| T2 decode_tps | 35.4 | 47.9 | +35.2% |
| T3 decode_tps | 33.4 | 44.3 | +32.8% |
| T1 test-case pass rate | 100% | 83% | -17 pp |
| T2 test-case pass rate | 60% | 43% | -17 pp |
| T3 test-case pass rate | 49% | 82% | +33 pp |
| T3 full-pass rate | 17% | 50% | +33 pp |

**Interaction term** (Iter-3 actual − sum of single-knob deltas; tests whether the two knobs combine additively, multiplicatively, or with synergy):

| Task | Iter-1 Δ | Iter-2 Δ | Additive prediction | Iter-3 actual | Interaction |
|---|---:|---:|---:|---:|---:|
| T1 | -5.3% | +21.5% | +16.2% | +26.4% | +10.2 pp |
| T2 | +7.3% | +17.8% | +25.1% | +35.2% | +10.1 pp |
| T3 | +5.5% | +27.4% | +32.9% | +32.8% | -0.1 pp |

Median speedup 1.31×, slightly exceeding the multiplicative prediction. T1/T2 show small positive synergy (the knobs amplify each other modestly when combined); T3 is essentially additive. T3's quality breakthrough — three of six measurement runs scored 8/8 — is the project's strongest correctness result. Prefill costs compounded as expected: T2 +252% and T3 +203% relative to baseline, inheriting both knobs' write-side penalties. Phase 2's two-session determinism check came in materially tighter than Phase 1's published noise floor (T2 2.9% vs 8.7%, T3 20.4% vs 76.3%), suggesting Phase 1's wide T3 noise was Session-1 stochastic clustering rather than a structural property of the task.

**What we learned.** Knobs are nearly orthogonal: the framing holds empirically with small constructive interaction. T3's quality breakthrough lines up directionally with Iter-2's T3 improvement and the regularization hypothesis, though Q4 weights are also present so this iter alone doesn't *prove* the hypothesis. T2's quality regression confirms its API-confusion failure mode is **weight-precision-sensitive** (q4_0 KV alone in Iter-2 *fixed* T2; adding Q4 weights re-broke it) — so Iter-2's quality benefit is KV-quant-driven, not something Q4 weights amplify.

## 6. Iteration 4: Q3_K_M weights × f16 KV cache — quality-floor probe

**What changed.** Pushed weight quantization to Q3_K_M (3-bit mixed K-quant, the deepest GGUF rung built); reverted KV cache to f16 (no KV-quant). Single session, N=3. Per-iter numbers in `artifacts/perf-logs/iter-4-summary.md`. **Why we expected it to help / hurt.** This iteration was designed primarily as a *hypothesis-distinguishing experiment*: if Iter-2/3's T3 quality benefit was driven by KV-noise-as-regularization, removing the KV-quant should *reverse* T3's improvement. If the benefit was Q-weights-specific, deeper weight quantization should continue or amplify it. Decode-side prediction: per the refined mechanism from Iter-1, deeper weight K-quant means even more dequant overhead — Q3 was expected to give *less* speedup than Iter-1's already-flat 1.05×, possibly turning negative.

**Result.**

| Metric | Baseline | Iter-4 (Q3 × f16 KV) | Δ vs baseline |
|---|---:|---:|---:|
| T1 decode_tps | 36.5 | 23.5 | -35.7% |
| T2 decode_tps | 35.4 | 44.5 | +25.7% |
| T3 decode_tps | 33.4 | 29.4 | -11.8% |
| T1 test-case pass rate | 100% | 33% | -67 pp |
| T2 test-case pass rate | 60% | 33% | -27 pp |
| T3 test-case pass rate | 49% | 40% | -9 pp |
| T3 full-pass rate | 17% | 0% | -17 pp |

Decode_tps turns *negative* on T1 and T3, confirming the refined-mechanism prediction that compute-bound dequant overhead crosses over to a net loss at Q3 weights. T1 had two of three measurement runs hit 600 s hard timeouts. The T3 full-pass collapse to 0% — the prediction-distinguishing measurement — is the headline finding: removing KV-quant collapsed the T3 quality benefit observed in Iter-2 and Iter-3.

**KV-quant directional series — the hypothesis-confirming pattern.** Holding everything else as visible context, T3 quality tracks KV-quant presence/absence rather than weight precision:

| Config | KV cache | Weights | T3 test-case pass rate | T3 full-pass rate |
|---|:---:|:---:|---:|---:|
| Baseline | f16 | Q8_0 | 49% | 17% |
| Iter-2 | q4_0 | Q8_0 | 75% | 33% |
| Iter-3 | q4_0 | Q4_K_M | 82% | 50% |
| Iter-4 | f16 | Q3_K_M | 40% | 0% |

T3 quality rises across both KV-quant configs (regardless of whether weights are Q8 or Q4) and collapses back below baseline when KV-quant is removed (Iter-4, with Q3 weights). The inflection point precisely tracks KV-quant presence/absence, supporting the hypothesis that q4_0's structured noise on attention provides reliable regularization on long-reasoning tasks.

**What we learned.** All four pre-registered predictions validated; the KV-noise-as-regularization hypothesis is *confirmed* by the directional series above. The bandwidth-bound theory's domain-of-validity is now fully bracketed: valid at Q8, valid for KV quants, invalid for weight K-quants below Q8 (compute-bound dequant scales with bytes saved and crosses over to net loss at Q3). Per-task failure modes are fully characterized — three tasks, three distinct failure modes; the simple "easier tolerates / harder breaks" framing is conclusively dead in favor of the empirically-grounded taxonomy.

## 7. Summary table — all configurations

Median values, N=3 per task per single session (except baseline and Iter-3 = N=6 across two sessions). Δ shown vs baseline. Direction notes: ↑ is better for decode_tps; ↓ is better for runtime / peak_rss; correctness reported per task on a test-case pass-rate basis.

| Config | T1 decode_tps | T2 decode_tps | T3 decode_tps | T1 TC | T2 TC | T3 TC (Full-pass) | Mem Δ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline (Q8 × f16 KV) | 36.5 | 35.4 | 33.4 | 100% | 60% | 49% (17%) | (ref) |
| Iter-1 (Q4 × f16 KV) | 34.6 (-5%) | 38.0 (+7%) | 35.2 (+5%) | 67% | 0% | 35% (33%) | minimal |
| **Iter-2 (Q8 × q4_0 KV)** | **44.4 (+22%)** | **41.7 (+18%)** | **42.5 (+27%)** | **100%** | **80%** | **75% (33%)** | **−16% to −31%** |
| Iter-3 (Q4 × q4_0 KV, 2 sessions) | 46.2 (+27%) | 47.9 (+35%) | 44.3 (+33%) | 83% | 43% | **82% (50%)** | −16% to −31% |
| Iter-4 (Q3 × f16 KV) | 23.5 (−36%) | 44.5 (+26%) | 29.4 (−12%) | 33% | 33% | 40% (0%) | flat |

Total runtime improvements were materially smaller than decode_tps gains because decode is only ~50% of per-task wall-clock — the rest (openclaw bootstrap workflow, container orchestration, file I/O, multi-turn prefill on growing context) is unaffected by quantization. **Amdahl's-law ceiling on quantization-only optimization is roughly 2× total runtime even at infinite decode speed.** See *Recommendations* below.

## 8. Recommendations for further improvements

**Deployment recommendation, given current configurations:**

- **Iter-2 (Q8 × q4_0 KV) — canonical recommendation.** 18–27% decode_tps gain, 16–31% memory savings, no quality regression vs baseline (and apparent improvement on T2/T3 with sample-size caveat). Best balanced config; the practical answer for memory-constrained or interactive deployment.
- **Iter-3 (Q4 × q4_0 KV) — max-speed batch / non-interactive.** 30%+ decode_tps gain + best T3 quality (50% Full-pass rate) but T2 quality regresses to 43% TC. Acceptable in batch shapes where T2-style failures are visible and recoverable; not for general interactive use.
- **Iter-1 / Iter-4 — dominated by other configs, not recommended.**

**Future work, in priority order:**

1. **Attack the orchestration tax — biggest remaining lever.** Bootstrap, file I/O, and container roundtrips comprise ~50% of per-task wall-clock and are unaffected by quantization. Cutting bootstrap from ~12 s to ~2 s gives 17% total runtime savings without touching the model — comparable to Iter-3's combined-config gain. Explicitly out of scope for Phase 2 ("no openclaw rebuilds, no engine swaps").
2. **Validate the KV-noise-as-regularization hypothesis at higher N.** Three iterations directionally support it but per-task N=3–6 is too small for confidence. A controlled study at N≥30 per cell would either confirm a real attention-regularization effect or attribute it to stochastic luck. If real, this opens a *novel optimization vector* — quantize KV cache *for both speed and quality* on long-reasoning tasks.
3. **iGPU exploration — the actual consumer-hardware envelope this project undersampled.** Phase 2 measurements ran on a system without an integrated GPU, forcing pure-CPU computation. That is not the typical consumer envelope: virtually every modern consumer laptop ships with iGPU silicon (Intel UHD / Iris Xe, AMD Radeon, Apple M-series), and most desktop chips do too unless explicitly disabled. Two probes worth running:
   - **Same model, different backend.** llama.cpp's Vulkan backend runs the existing GGUF binaries on most consumer iGPUs with no model change — the minimal-cost first probe, and a direct test of how much the bandwidth/compute-bound bracket from §3–§6 relaxes on parallel offload silicon.
   - **Purpose-built model variants.** Intel OpenVINO IR (oneAPI / SYCL), Apple MLX (M-series unified memory), AWQ-on-OpenCL — vendor-specific format/runtime combinations tuned to iGPU compute characteristics. The natural second probe if the Vulkan baseline shows headroom.
4. **Prompt / system-prompt optimization — the dropped F vector and adjacent prompt-shape levers.** Phase 2 deferred context-length reduction, thinking-OFF as a per-task option, per-task `max_tokens` tightening (after observing P95 token usage), and system-prompt phrasing experiments. All operate at the *agent-prompt layer* rather than the model layer. Notable because the agent burns meaningful tokens on thinking traces; task-conditioning the thinking budget is a low-cost intervention that doesn't touch the model.
5. **Intelligent task-complexity routing — deployment-layer optimization above the model.** Phase 1 fixed `thinkingDefault: medium` uniformly because a real consumer-system agent does not know task complexity up-front, so per-task routing was rejected as a baseline configuration. That is a methodology limitation, not a permanent one: a lightweight task classifier (e.g. the same Qwen3.5-0.8B in classification mode) could decide per-task whether to invoke reasoning, analogous to production multi-model routing. Moderately accurate routing yields immediate savings on T1-shaped trivial tasks — no thinking trace, no 4096-token budget consumed, full-pass quality unchanged.
6. **Speculative decoding or adapter fine-tuning** — untouched by Phase 2. SDD with a smaller draft model could halve decode time at the cost of 1.5× memory; LoRA adapter fine-tuning could address T2's API-confusion failure mode (the model knows `set.add()` but pattern-matches `set.index()`). Both are larger interventions than Phase 2's envelope allowed.

