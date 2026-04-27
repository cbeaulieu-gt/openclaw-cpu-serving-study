# Phase 3 Write-Up — Optimizing a Local AI Agent on a Small Language Model

**Repository:** [`cbeaulieu-gt/intel-open-claw-agent`](https://github.com/cbeaulieu-gt/intel-open-claw-agent)
**Author:** Christopher Beaulieu
**Date:** 2026-04-26

> **AI tool disclosure.** Claude Code (Anthropic) was used extensively throughout this project as an aid. Areas of utilization included research, ideation, code/document generation, and validation.

## My Contributions

I'm an experienced ML systems consumer. I have built pipelines around models that someone else trained and tuned but I am new to the territory of model tuning, quantization internals, inference-engine engineering, and CPU-level optimization, which is the territory this project is *about*. This is why I relied on AI/Claude heavily in many aspects of this project: AI helped me traverse unfamiliar terrain rather than bluff through it. This is also why I emphasized exploring paths over proving gains, and why I documented every methodology choice. To try and show what I was thinking at each step as I went into territory unfamililar to me while working on the project deliverable.

**Guidelines I held myself to:**

- **Anti-over-engineering guardrails** — I have a personal tendency toward over-engineering and asked for explicit guardrails subject to both myself and Claude throughout. *Example*: a setup phase had spiralled across five issues building workspace configuration from scratch; a single diagnostic question I asked — *"is there no default configuration? are we trying to build something that already exists?"* — short-circuited the search and led me to adopt the framework's canonical templates instead.
- **Mandatory decision logging** — every fork-in-the-road captured with rejection rationale + reasoning, so the write-up is defensible. *Example*: my final deployment recommendation picked the broadly-gaining configuration over a flashier one with a single-task quality breakthrough; the log made the trade-off explicit and resistible to recency bias.
- **Artifact persistence** — every artifact referenced by a committed file must itself be in `git ls-tree`; I tightened the rule in response to a real miss I surfaced mid-project.
- **Strict reproducibility** — every measurement-affecting choice pinned by exact value (Docker image digest, `llama.cpp` commit, GGUF SHA-256 manifest, Python dependency versions). Variance was (to the best of my ability) reduced by turning model temperature to zero and normalizing the system. My goal is not just eval reproducibility but the ability to walk back to any prior step and validate or pivot from there if a result needs to be re-examined.
- **Project framing** — *"the goal is not to prove optimization gains, it's to explore paths against a baseline."* *Example*: when one task showed wide measurement variance, I chose to fold the noise into Phase 2 interpretation as a constraint rather than expand the measurement budget — accepting honestly what the data could and couldn't say. 

**Significant contributions and decisions:**

- **Initial rubric** — 100-point five-pillar scoring; baseline-relative performance scoring; dual pass-rate metrics was my own.
- **Infra setup with Docker** — I chose the infra setup we would use myself and did my own setup to facilitate the work environment along with the prec prebuilt GHCR image pinned by tag *and* digest.
- **System configuration: 8 threads / 16 GB / no GPU** — my call to model the consumer-deployment target the brief named.
- **Phase 2 exploration paths** — I chose the specific paths we would pursue: vector selection on isolation methodology; F-vector drop; Path B at Iter-1 to validate via Iter-2 rather than abandon the bandwidth framing.
- **Manual validations that caught errors:**
  - Phase 1 raw measurement data file was never staged into git; I caught it before downstream work compounded, and the recovery led to the artifact-persistence rule.
  - I observed unbounded model reasoning live during Iter-1 measurement; I traced it to a server-flag default that was not propagating from the agent's `thinkingDefault` config, and the fix was to cap the reasoning budget at the wrapper layer.
  - I manually validated iter runs at each phase which led to multiple changes to the logging, agent setup, and harness files early on and decided on the correct course of action based on my observations
- **Repo + artifacts structure** — I decided not just *what* we did here but *how* we did it: the decision-log entry schema (phase tags, parser-friendly field names, schema-changes-as-logged-decisions), the companion references file for citing external sources, the named-deliverables list with mandatory `git ls-tree` audit checkpoints, and the project-specific rules in `CLAUDE.md` that gave Claude pushback authority on guardrail violations. The methodology infrastructure was itself a deliverable.

> *Companion document `docs/phase-3-writeup-deep.md` expands every section below with full mechanism details, the Phase 1/2 setup-difficulty incident reports, and the interaction-term + directional-series sub-tables.*

---

*Phase 1 established a baseline running [openclaw](https://github.com/openclaw/openclaw) with `Qwen/Qwen3.5-0.8B` (Q8_0 quantization) on a CPU-only consumer-class envelope. Phase 2's 4-iteration arc on a (weight × KV-cache quantization) grid falsified the pre-registered bandwidth-bound prediction at Iter-1, validated a refined mechanism at Iter-2, and confirmed a novel **KV-noise-as-attention-regularization hypothesis** at Iter-4 — T3 full-pass rate tracked KV-quant presence (17% baseline → 50% with KV-quant in Iter-3 → 0% without it in Iter-4). **Recommended deployment: Iter-2 (Q8 × q4_0 KV)** — 18–27% decode gain, 16–31% memory savings, no quality regression.*

## 1. Setup & methodology

**Envelope:** consumer-class CPU at 8-thread cap (`-t 8 -tb 8`), Windows 11 + Docker Desktop, 16 GB RAM design ceiling. The development machine had more cores and RAM available; the 8-thread cap was applied to model the consumer-deployment target the brief named. Reproducibility pins (llama.cpp `b8922`, openclaw container digest, Python dependency pins, GGUF SHA-256 manifest at `artifacts/sha256-manifest.txt`) are documented in `README.md`.

**Setup difficulties.** Phase 1 surfaced a 7-issue config/integration cascade caught at a mandatory smoke-test gate before any measurement run; selected examples:

| Problem | Fix |
|---|---|
| openclaw 2026.4.23 ignores the `reasoningDefault` config key from the docs | Dropped from config |
| llama-server auto-fit + prompt-cache silently break cross-run independence | Disabled with `-fit off --cache-ram 0` |
| Agent constructs absolute paths (`/hello.py` EACCES) under multi-turn retry | Added explicit `./` paths to interface contracts |

Phase 2 added 5 unverified-premise process misses caught by the project's own discipline rules:

| Problem | Fix |
|---|---|
| Phase 1 raw `baseline-runs.jsonl` never `git add`-ed; lost on worktree cleanup | Re-ran baseline; added mandatory `git ls-tree` verification rule |
| `thinkingDefault: medium` doesn't propagate to llama-server's `--reasoning-budget` → unbounded reasoning, T3 timeouts | Capped at 4096 via `LLAMA_REASONING_BUDGET` env var |

The pattern across all is the same: a premise assumed rather than verified. The discipline rules caught them in time, but the rules themselves were tightened in response to these misses, not in anticipation. Full incident reports are in the companion deep document.

**Task battery:** the brief's three suggested tasks adopted with rubric-independence modifications. T1 (hello world), T2 (`two_sum` against fixed interface contract), T3 (multi-file `parser`/`validators` refactor with edge-case handling). Each prompt has an explicit interface contract appended (file paths, function signatures, "do not write tests") for deterministic scoring against hidden pytest suites.

**Rubric:** 100 points/task across five pillars — 10 compiles + 30 functional (`30 × tests_passed/tests_total`) + 10 lint (binary; `ruff check` zero violations) + 30 runtime (baseline-relative, capped) + 20 resources (peak RSS, baseline-relative, capped). Cross-iter comparisons use baseline-relative perf scoring rather than absolute thresholds.

**Methodology rules:** N=3 measurement runs/task/session + 1 throwaway warmup. Greedy decoding (`temperature=0`). Each Phase 2 iter measured in **isolation against the same baseline** (not cumulative) so per-knob attribution survives the interaction term in Iter-3. Server-side reasoning budget capped at 4096 tokens to prevent unbounded thinking.

## 2. Iterations & results

| Config | T1 decode_tps | T2 decode_tps | T3 decode_tps | T1 TC | T2 TC | T3 TC (Full-pass) | Mem Δ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline (Q8 × f16 KV) | 36.5 | 35.4 | 33.4 | 100% | 60% | 49% (17%) | (ref) |
| Iter-1 (Q4 × f16 KV) | 34.6 (-5%) | 38.0 (+7%) | 35.2 (+5%) | 67% | 0% | 35% (33%) | minimal |
| **Iter-2 (Q8 × q4_0 KV)** | **44.4 (+22%)** | **41.7 (+18%)** | **42.5 (+27%)** | **100%** | **80%** | **75% (33%)** | **−16% to −31%** |
| Iter-3 (Q4 × q4_0 KV, 2 sessions) | 46.2 (+27%) | 47.9 (+35%) | 44.3 (+33%) | 83% | 43% | **82% (50%)** | −16% to −31% |
| Iter-4 (Q3 × f16 KV) | 23.5 (−36%) | 44.5 (+26%) | 29.4 (−12%) | 33% | 33% | 40% (0%) | flat |

**Iter-1 (Q4_K_M weights, f16 KV) — falsified the bandwidth-bound prediction.** Predicted 1.5–1.8× decode speedup; observed 1.05×. Quality regressed catastrophically on T2 (60% → 0%). The pre-registered revisit trigger fired and the bandwidth-bound theory was refined rather than abandoned.

**Iter-2 (Q8 weights, q4_0 KV) — validated the refined mechanism.** Decode +18–27%; correctness flat-or-improved across all three tasks; memory −16% to −31%. T3 quality jumped 49% → 75% — unexpected enough to motivate the *KV-noise-as-attention-regularization* hypothesis. Asymmetric prefill cost surfaced: KV-quant pays a write-side cost during prefill (T2 +130%, T3 +102%) in exchange for the read-side decode benefit.

**Iter-3 (combined: Q4_K_M × q4_0 KV) — strongest single finding.** Decode +26–35%; T3 full-pass-rate jumped from 17% baseline to **50%** (3 of 6 runs scored 8/8 — the project's strongest correctness result). Knobs are nearly orthogonal with small constructive interaction; the additive prediction matched within ~10 pp on all three tasks. T2 quality regressed back to 43%, confirming T2's API-confusion failure is *weight-precision-sensitive*.

**Iter-4 (Q3_K_M weights, f16 KV) — confirmed the hypothesis by reversal.** With KV-quant removed, T3 full-pass collapsed to 0%. Decode regressed on T1 (-36%) and T3 (-12%), confirming compute-bound dequant scales to a net loss at Q3 weights. The directional series (T3 TC: 49% baseline → 75% Iter-2 → 82% Iter-3 → 40% Iter-4) tracks KV-quant presence/absence independent of weight precision.

Total runtime improvements were materially smaller than decode_tps gains because decode is only ~50% of per-task wall-clock — orchestration (openclaw bootstrap, container roundtrips, file I/O, multi-turn prefill on growing context) is unaffected by quantization. **Amdahl's-law ceiling on quantization-only optimization is roughly 2× total runtime even at infinite decode speed.**

## 3. Key findings

**Refined bandwidth/compute-bound bracket.** The original *"CPU LLM decode is RAM-bandwidth-limited"* framing is correct only at Q8 weights and across all KV-quant levels. For weight K-quants below Q8 the limit is *compute-bound on the dequant kernel*, not bandwidth-bound: CPU SIMD has no native 4-bit multiply, so the kernel must dequantize 4-bit values to f16 before each matrix-vector multiply. Per token, **Q8** = N bytes read + N int8 multiplies; **Q4** = N/2 bytes read + N/2 dequant ops + N f16 multiplies. At our CPU's compute/bandwidth ratio, the dequant work cancels the read savings. Iter-1 falsified the bandwidth prediction; Iter-2 + Iter-4 bracketed where it does and doesn't apply.

**KV-noise-as-attention-regularization hypothesis (novel finding).** q4_0 KV-cache quantization improved quality on T3 in two distinct configurations (Iter-2 and Iter-3); removing it collapsed quality back below baseline (Iter-4). The directional series tracks KV-quant presence/absence independent of weight precision. Suggested mechanism: q4_0 introduces structured noise to attention's representation of prior tokens, which may push the agent's reasoning trajectory toward more reliable attractor basins on long-reasoning tasks. Captured as suggestive (per-task N=3–6); a controlled high-N study is in *Future work*.

**Per-task failure-mode taxonomy.** Three tasks, three distinct failure modes under quantization stress: T1 fails on path-handling under noisy logits, T2 collapses on API-confusion patterns (set vs list vs dict bugs), T3 drifts toward partial credit. The simple "easier-tolerates / harder-breaks" framing died in favor of the empirically-grounded taxonomy.

## 4. Recommendations

**Deployment, given measured configurations:**

- **Iter-2 (Q8 × q4_0 KV) — canonical recommendation.** 18–27% decode gain, 16–31% memory savings, no quality regression vs baseline. Best balanced config.
- **Iter-3 (Q4 × q4_0 KV) — max-speed batch.** 30%+ decode gain plus best T3 quality (50% full-pass) but T2 quality regresses to 43%. Acceptable in batch shapes where T2-style failures are visible and recoverable.
- **Iter-1 / Iter-4 — dominated by other configs, not recommended.**

**Future work, in priority order:**

1. **Attack the orchestration tax.** Bootstrap, file I/O, and container roundtrips are ~50% of per-task wall-clock and unaffected by quantization. Cutting bootstrap from ~12 s to ~2 s gives 17% total runtime savings. Out of scope for Phase 2 ("no openclaw rebuilds, no engine swaps").
2. **Validate the KV-noise hypothesis at higher N.** Per-task N=3–6 is too small for confidence; a controlled N≥30/cell study would either confirm an attention-regularization effect or attribute the directional pattern to luck.
3. **iGPU exploration — the consumer envelope this project undersampled.** Phase 2 ran without an iGPU, forcing pure-CPU; consumer laptops virtually all ship with iGPU silicon (Intel UHD/Iris Xe, AMD Radeon, Apple M-series). Two probes: (a) llama.cpp's Vulkan backend on existing GGUFs (no model change), (b) vendor-specific runtimes (Intel OpenVINO IR, Apple MLX, AWQ-on-OpenCL) tuned to iGPU compute characteristics.
4. **Prompt / system-prompt optimization.** Phase 2 deferred context-length reduction, thinking-OFF as a per-task option, per-task `max_tokens` tightening, and system-prompt phrasing experiments. Agent-prompt-layer levers, low-cost relative to model-layer changes.
5. **Intelligent task-complexity routing.** A lightweight classifier could decide per-task whether to invoke reasoning (analogous to production multi-model routing), saving the 4096-token thinking budget on trivial tasks.
6. **Speculative decoding or adapter fine-tuning.** SDD with a smaller draft model could halve decode time at 1.5× memory; LoRA adapter fine-tuning could close T2's API-confusion gap. Both larger interventions than Phase 2 allowed.

