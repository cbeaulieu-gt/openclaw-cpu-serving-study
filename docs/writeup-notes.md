# Write-Up Notes

Append-only scratchpad of user-voiced summaries, phrasings, and observations captured while they're fresh. This file seeds the Phase 3 write-up — distilled content is easier to polish into the final deliverable than to reconstruct from structured logs after the fact. Entries here are **not** decisions (see `decisions.md`) and **not** citations (see `references.md`); they are draft prose and observations in the user's voice.

Entries are dated and phase-tagged so a reader can trace the project's narrative arc alongside the formal decision record.

---

## 2026-04-24 [Setup → Phase 1 kick-off]

### Phase 1 chosen approach: Docker Prebuilt + Llama Server + Model

Reasons:
- Docker Desktop is already set up locally
- Prebuilt images avoid needing to build our own image
- Building the image at this point was not deemed necessary — preliminary evaluation determined that 4 of 5 optimization paths from the brief are available without custom builds (quantization, inference-engine choice, hardware-specific tuning all live in the model server; prompt/context optimizations work via volume-mounted Skills). Only agent-architecture changes would require a rebuild, and those are not one of our chosen Phase 2 paths.

### Issues encountered during setup

- **Ambiguity in the assignment instructions.** Some listed commands referenced packages or methods that do not exist as described (e.g. `pip install -r requirements.txt` inside `openclaw/openclaw`, which has no `requirements.txt`; the `openclaw-plus` pip package claimed by a third-party article, which does not appear in any authoritative source). The brief's visible text also contained placeholder URLs (`<open-claw-repo>`, `<open-claw-image>`); the real targets were embedded as PDF hyperlink annotations on the page-1 text — dropped by default text extraction and only recovered once the PDF's link metadata was read directly.
- **Ambiguity in research materials — closely-named alternatives.** There are two real projects named "OpenClaw" on the open-source ecosystem: (1) `github.com/openclaw/openclaw`, a TypeScript personal-AI-assistant platform, which is Intel's linked target; and (2) the PyPI `openclaw` package, a Python agent-orchestration framework maintained by `markolofsen` and sourced at `github.com/commandoperator/cmdop-sdk`. Both are real and legitimate projects; neither is a red-herring. The distinction was only resolvable by extracting Intel's direct link from the PDF hyperlink annotations — the plain-text brief alone is genuinely insufficient to disambiguate.

### Learning on the job: the default-context misconfiguration that nearly crashed the dev machine

Loading the BF16 model into `llama-cli` at default settings consumed nearly all spare memory on the 64 GB development machine. Investigation showed the cause was llama.cpp's KV cache — a per-token attention buffer that scales linearly with context window — being allocated for Qwen3.5-0.8B's full native 262k-token context, which works out to about 13 GB of KV cache alone on top of the ~1.4 GB of model weights and ~2 GB of compute workspace.

The interesting wrinkle is that Task Manager's default "Memory" column showed only ~8–9 GB attributed to the `llama-cli` process, while system-wide memory usage was at ~100%. The other ~30 GB was committed-but-not-yet-resident memory that the OS had reserved on llama's behalf but hadn't paged in. Switching Task Manager to show the "Commit Size" column would have surfaced the full reservation. Killing the process released all of it instantly, dropping system memory back to 40%.

This forced a useful discussion: the brief frames the deployment target as a "consumer laptop / resource-constrained system," which we anchored to **16 GB RAM as the design ceiling** — using ZDNET's 2026 RAM-standards article (16 GB is now the consumer-PC standard) as the reference. Recalibrating from "what fits on my 64 GB dev machine" to "what fits on a 16 GB consumer system" changed the budget calculation entirely, and we landed on `-c 4096` as the constant context size — comfortable for any task in our battery, leaves substantial OS headroom on the target, and stays constant across all Phase 2 iterations so quantization-driven memory savings show up as a clean single-variable improvement.

The "learning on the job" angle is genuine: this is new territory for the user (model tuning vs. consuming pre-tuned models in pipelines), and the default-configuration footgun was a useful early lesson. It also surfaced a methodology rule worth keeping: **always specify `-c` explicitly on every llama invocation** — defaults are unsafe for any model with large native context windows. Captured formally in D-012.

---

## 2026-04-25 [Setup] — Building the GGUF ladder: forced torch deviation, deprecated CLI, and a self-correction on per-file references

The D-014 ladder-build script (`scripts/build-gguf-ladder.ps1`) succeeded on its third attempt. The first two failures were instructive enough to log:

### Forced deviation: torch version unpinned

llama.cpp at tag b8922 pins `torch~=2.6.0` in `requirements/requirements-convert_hf_to_gguf.txt`. Torch 2.6 has no wheels for Python 3.14 (the user's installed Python). The earliest 3.14-compatible torch is 2.9.0. We pinned our own `torch==2.9.0` and stripped the b8922 torch line from the requirements file before pip-installing the rest.

This is a *forced* deviation, not a chosen one. The defensibility argument for the write-up is mechanism-based: `convert_hf_to_gguf.py` uses torch only for two narrow purposes — loading safetensors (via the `safetensors` library, which torch wraps) and numeric casts (bfloat16 → float16). Both APIs are stable across torch 2.6 / 2.9 / 2.10. The convert script does not use any torch feature that changed between those versions, so the substitution is *behaviorally* equivalent for our use case despite being a *version* mismatch.

The honest write-up sentence: *"Conversion deviated from b8922's pinned `torch~=2.6.0` to `torch==2.9.0` because Python 3.14 has no torch 2.6 wheels available. The convert script's torch usage (safetensors loading + numeric casts) is API-stable across these versions, so the substitution is behaviorally equivalent."*

### Deprecated `huggingface-cli`, replaced by `hf`

Modern `huggingface_hub` ships `hf` as the canonical CLI; `huggingface-cli` was renamed and now prints a deprecation warning and refuses to download. Same flags, same auth model, same behavior — purely a rename. The script was updated to use `hf download`. Worth noting only because anyone reading older llama.cpp documentation will see `huggingface-cli` examples that no longer work.

### Cascade-error footgun: PowerShell native-command exit codes

The first run produced cascading errors at steps 4–6 because `$ErrorActionPreference = 'Stop'` does *not* halt PowerShell on native-command non-zero exits unless `$PSNativeCommandUseErrorActionPreference = $true` is also set (PS 7+). Without it, the script marched past pip's torch-install failure and produced confusing downstream errors that obscured the root cause. This is a known PowerShell wart since native-command error semantics were added in PS 7.3. Methodology rule worth keeping for this project: **every PowerShell script must set both `$ErrorActionPreference = 'Stop'` and `$PSNativeCommandUseErrorActionPreference = $true` at the top.** The latter is more important, not less.

### Self-correction: D-014 promised per-GGUF reference entries; CLAUDE.md restricts references to external sources

D-014's *Expected consequence* said *"Each output GGUF gets a `R-NNN` reference entry with SHA256, file size, and the script invocation that produced it."* On reflection, that contradicts CLAUDE.md's explicit rule that `references.md` entries are for *external* facts only. Produced reproducibility artifacts belong in committed manifests, not the reference log. Adding 5 R-NNN entries for our own outputs would be process bloat — exactly what the user's "keep items low" Phase 2 budget signal warned against.

Resolution: only **R-015** (the HF source weights at pinned revision `2fc06364`) was added as an external reference. The five GGUF outputs (F16 intermediate + Q8_0/Q6_K/Q5_K_M/Q4_K_M ladder) live in `.models/qwen3.5-0.8b-gguf/sha256-manifest.txt`, which is committed alongside the script. Future decisions citing a specific GGUF reference the manifest by path + filename, not an R-NNN.

### Build outcome

All five GGUFs produced cleanly. Quantize CPU times from the run log: Q8_0 = 2.81 s, Q6_K = 4.04 s, Q5_K_M = 4.06 s, Q4_K_M = 4.30 s — total ~15 s of CPU work across the ladder. File sizes: F16 1.52 GB, Q8_0 812 MB, Q6_K 630 MB, Q5_K_M 585 MB, Q4_K_M 528 MB. The Q8_0/Q6_K/Q5_K_M/Q4_K_M sizes match mradermacher's community-converted equivalents byte-for-byte, which is a useful side-quest validation: our self-converted ladder is byte-size-identical to a reputable community converter's outputs, suggesting the quantization math is fully deterministic and version-stable across recent llama.cpp tags. Doesn't prove byte-identical *contents* (the metadata blocks may differ), but the structural conversion logic is clearly the same.

### Architecture footnote (for Phase 2 thinking)

The convert log surfaced layer names like `attn_qkv`, `ssm_a`, `ssm_alpha`, `ssm_conv1d` — confirming the hybrid Gated-DeltaNet + State Space Model architecture noted in D-004. Phase 2 quantization may behave differently on SSM layers vs. attention layers; if accuracy regressions at lower quants cluster on SSM blocks, that's a concrete mechanism we can name in the write-up. Filed for now; not actionable until measurements exist.

---

## 2026-04-25 [Setup → Phase 1 ready] — Smoke test passes (Stage A + Stage B); ctx bumped to 32768; Docker as test rig vs deployment

The Phase 1 setup is **complete**. Two-stage smoke test verified the full inference + agent pipeline end-to-end. D-015 captures the ctx-value bump that Stage B forced.

### Stage A — llama-server alone (curl from host, no Docker)

Started llama-server with the D-014 self-converted Q8_0 GGUF at the original `-c 4096` and probed both OpenAI-compatible endpoints:

- `GET /v1/models` returned the model metadata correctly. Server reports the model under id `qwen3.5-0.8b-q8_0.gguf`. Our request used the no-`.gguf` form (`qwen3.5-0.8b-q8_0`) and the server accepted it — llama-server is permissive about the `model` field in single-model serve mode.
- `POST /v1/chat/completions` produced output. Pipeline at the inference layer: confirmed working.

Order-of-magnitude perf observed (single-shot, **not a benchmark**): prompt processing ~190–380 tok/s, generation ~61 tok/s. These are sanity-check numbers, not measurements.

Total inference-side resident memory at `-c 4096`: 763 (model) + 48 (KV) + 489 (compute) MiB ≈ **1.30 GB**.

### Methodology finding from Stage A: thinking mode is on by default

Qwen3.5-0.8B has thinking enabled in its embedded chat template (the template auto-emits `<think>` after `<|im_start|>assistant`). Even trivial prompts ("say hello") generated 500+ tokens of `<think>...</think>` reasoning before the model produced an answer — at `max_tokens=64` and `max_tokens=512` both, the model hit the length cap *while still mid-thinking* and never emitted a real answer. This is going to bite the benchmark if we don't handle it explicitly.

Disabling per-request via `chat_template_kwargs.enable_thinking: false` works cleanly — verified the model returns just `"hello"`, `finish_reason=stop`, 2 tokens generated, `reasoning_content=""`. The flag is runtime-toggleable at three layers:

| Layer | Toggle | Restart cost |
|---|---|---|
| Per-request | `chat_template_kwargs.enable_thinking: false` in JSON body | None |
| openclaw config | `reasoning: false` on the model definition (likely maps to the request-level flag, but unverified on the wire) | Restart container |
| llama-server | `--chat-template-file <override.jinja>` | Restart server |

The docker image is innocent here — chat-template behavior is *embedded in the GGUF metadata* but consults runtime kwargs at template-render time, so per-request toggling actually works. No image rebuild ever required.

For benchmarking, this is `D-016 [Execution/Baseline]` material when we hit task battery freeze: **do we benchmark with thinking on (realistic agent behavior, slower) or off (faster, less representative)?** Pinning the chosen value explicitly per measurement is non-negotiable — the flag's easy toggleability makes accidental drift between runs a real risk that would corrupt iteration deltas. Filed for that decision; not deciding now.

### Stage B — openclaw container reaching host llama-server

First attempt at `-c 4096` (matching D-012) failed with openclaw's hard policy error: *"Model context window too small (4096 tokens; minimum is 16000)."* This is openclaw's agent-runtime floor, separate from any memory budget concern. Bumped to 32768 per D-015, smoke test passed structurally.

Pipeline verified end-to-end:

| Layer | Status |
|---|---|
| openclaw container starts under `docker run` | ✅ |
| Config file mounted at `/home/node/.openclaw/openclaw.json` and parsed | ✅ |
| Provider `local` resolved from config | ✅ |
| Model `local/qwen3.5-0.8b-q8_0` resolved from config | ✅ |
| Container → `host.docker.internal:8080` → host's llama-server | ✅ |
| llama-server received the request and generated a response | ✅ |
| JSON output returned to openclaw and printed to stdout | ✅ |

### Methodology finding from Stage B: openclaw is opinionated about agent setup

`infer model run` is **not** "send raw prompt, get raw response." openclaw wraps every model call in agent infrastructure: a system prompt, a suite of tool definitions (read/write/etc.), and an *"agent identity bootstrap"* workflow that triggers when `IDENTITY.md` and `BOOTSTRAP.md` don't exist in `/workspace/`. We didn't mount `/workspace`, so the agent went into "I just woke up, who am I?" mode instead of answering our literal prompt — the smoke-test output was the agent confused about its environment, not a response to "Reply with just the single word: hello."

This is *correct* for the brief's framing. We're benchmarking the **coding agent**, not the raw model. openclaw's overhead (system prompts, tool harness, bootstrap orchestration) is exactly what's being measured. The right benchmark goes through openclaw, not bypasses it.

The benchmark-design implication is `D-016`-shaped: how do we make agent behavior consistent across runs? Three candidates worth weighing at task-battery-freeze time:
- **(a) Pre-populate `IDENTITY.md`/`BOOTSTRAP.md`** so bootstrap is skipped on every run.
- **(b) Use a fresh state dir per run** as a consistent cold-start baseline (every run starts with the same bootstrap workflow).
- **(c) Mount a working `/workspace`** and design tasks around the agent's tool-using shape (i.e. tasks become "implement function X in workspace/foo.py" rather than "what is 2+2"). This is closest to how a real coding agent gets used.

(c) is the most realistic for a coding-agent benchmark; (a) is the simplest for getting consistent measurements. Logged for D-016; not deciding now.

### Testing vs deployment framing (load-bearing for the write-up)

The user articulated a distinction that the write-up needs to lean on:

> Docker is a project-time testing convenience, not a deployment recommendation. A real Windows agent product wouldn't ship as a Docker container — Docker Desktop is a developer tool, not common on consumer Windows systems. A real product would be a native install. The Docker Desktop overhead in our memory projections (4–8 GB on Win/Mac, ~0 on Linux) should be subtracted when reasoning about real product footprint.

Concrete numbers at the chosen `-c 32768`:
- llama-server resident: **~1.7 GB** (763 MiB model + 461 MiB context + 489 MiB compute, measured from the Stage B server start log)
- openclaw container idle: **~0.4–0.6 GB** (estimated; not yet measured precisely. Easy follow-up via `docker stats` if Phase 1 perf logs need firmer numbers.)
- Docker Desktop VM overhead (Win/Mac only): **4–8 GB** (Docker Desktop default; configurable but ~4–8 GB is typical)

So the **agent stack itself** is ~2 GB resident; the rest is the test-rig artifact. Perf-log entries for Phase 1 measurements should distinguish:
- *Test-rig footprint*: what we actually observe on this dev machine (with Docker Desktop)
- *Product-equivalent footprint*: what a deployed product would show (subtract the Docker Desktop VM overhead)

This framing is the difference between "our agent uses 6–10 GB on a 16 GB Windows system" (looks bad) and "our agent uses ~2 GB; the rest is the dev test rig" (defensible).

### Setup phase is complete

The `[Setup]` decision arc covers:
- **Process / meta:** D-001 (phase tags), D-002 (log format), D-003 (anti-over-engineering), D-005 (main-branch one-time exemption)
- **Source identification:** D-004 (openclaw repo, Qwen3.5-0.8B, submission repo)
- **Branching strategy:** D-007 (single Phase 1 branch)
- **Toolchain pins:** D-006 (Docker), D-008 (GHCR image), D-009 (image tag + digest), D-010 (llama.cpp b8922), D-011 (GGUF format forced), D-012 (explicit `-c` rule), D-015 (`-c 32768` value)
- **Model + ladder:** D-013 (Q8_0 baseline choice), D-014 (self-converted ladder via pinned llama.cpp)

Verified end-to-end via the two-stage smoke test described above.

### Next phase

`[Execution/Baseline]`. Open questions to settle, in roughly the order they need answering:

1. **D-016: thinking-mode pinning + agent state-dir strategy.** Settled together because both are about making agent behavior reproducible across runs.
2. **D-017 (or similar): task battery freeze.** Extract the three brief-suggested tasks verbatim, freeze the prompts, design hidden test cases per the rubric draft, settle the deterministic scoring details (what we time, what we sample, how we score quality).
3. **D-018 (or similar): perf measurement methodology.** Wall-clock vs inference-only, peak RSS vs average, sample interval, warm vs. cold runs, how many iterations per data point.

Once those are in hand, the Phase 1 baseline run can produce numbers that mean something.

---

## 2026-04-25 [Execution/Baseline → AI-tool disclosure for Phase 3]

Two honest-disclosure notes captured at D-018 sign-off, for the Phase 3 write-up's AI-tool-disclosure section.

**On the testing methodology specifically:** I relied more heavily on Claude here than on most other parts of the project. Rubric design, statistical methodology (N=3, warm-up, determinism check), and the ML-engineer "what's missing" sanity check that surfaced token counts and prefill/decode telemetry were Claude's contributions — this is an area outside my direct expertise (software engineering vs. ML evaluation). My contribution was scoping which of the flagged items to actually adopt given the 4-hour project budget, and the YAGNI/anti-over-engineering filtering on what to *not* add.

**On the rubric specifically:** The initial draft (`docs/evaluation-rubric-draft.md`, captured 2026-04-25 during Setup) was self-made. It got the *structural* parts correct — the 5-pillar score allocation, deterministic decoding, the hidden-tests independence, and the "two-chronometers" reasoning that drove D-017's task #3 modification. But it was *naive on performance measurement*: no token-count fields, no prefill vs decode split, N=1 sample treated as sufficient. These gaps were caught during the D-018 sanity-check and required significant revision before the final methodology was workable for honest Phase 2 attribution. The contrast itself is a useful trace for the write-up — it shows where the software-engineering perspective got me, and where it stopped being enough.

---

## 2026-04-25 [Execution/Baseline → infrastructure friction during bring-up]

The first baseline smoke-test attempt surfaced **two consecutive infra issues** in ~10 minutes — both caught and resolved cheaply because of D-018's mandatory smoke-test gate. Worth documenting because the same issues caught after a full session-1 run would have cost ~25 min apiece in wasted measurement time. The pattern itself is what's noteworthy, not the individual fixes.

### Issue 1 — Config schema rejection (D-019)

openclaw 2026.4.23 (D-009 pinned image) returned `Config invalid: agents.defaults: Unrecognized key: "reasoningDefault"` and exited with code 1. The openclaw thinking docs at `docs.openclaw.ai/tools/thinking` (R-017) document `reasoningDefault` as a sibling of `thinkingDefault`, but the pinned image — cut on the same day as its tag (`2026.4.23`) — does not recognize it. The docs describe a feature not yet shipped in our image (or shipped in a newer release that we deliberately did not pin to). Fix: drop the key (D-019). Cost: ~5 min from "smoke test ran" → "config fixed and committed."

### Issue 2 — Docker single-file mount EACCES (D-020)

After D-019 fixed the config, the second smoke-test attempt failed with `EACCES: permission denied, mkdir '/home/node/.openclaw/workspace'`. Root cause: bind-mounting a single file (`configs/openclaw.json`) into a container forces Docker to auto-create the parent directory owned by root. openclaw runs as the non-root `node` user inside the container and cannot create siblings of openclaw.json (e.g. its internal `workspace/` subdirectory) in a root-owned parent. Fix: mount a per-run host-owned temp directory containing a copy of openclaw.json, rather than mounting the single file (D-020). Cost: ~5 min from "EACCES surfaced" → "harness fix committed."

### Pattern observation — for the Phase 3 write-up

These aren't sophisticated technical problems. They're typical first-day setup friction with a recently-released open-source agent platform. They're worth honestly documenting because:

1. **They demonstrate the smoke-test gate's concrete value.** D-018 mandated a single-task no-warmup run before committing to the full ~25-min session 1, on the principle that wiring issues are cheaper to surface early. That principle paid out twice in the first ten minutes of baseline bring-up. The methodology was correct on its face; this is empirical confirmation.

2. **They honestly characterize "get the agent running on a consumer machine."** The brief explicitly asks us to "Document any setup issues encountered and how you resolved them." This is exactly that. The temptation to gloss over routine setup friction in the write-up should be resisted — those minutes are part of the actual cost of running this stack and are useful data for an evaluator imagining their own consumer-system deployment.

3. **They illustrate a real trade-off behind D-009's image-by-digest pin.** Pinning by digest gives reproducibility (D-019's reasoning re-affirms this); the cost is riding the image at a point in time, with whatever docs lag and bugs that snapshot includes. Both issues here are direct consequences of that trade-off, and both were resolvable without changing the pin. The trade-off is a *good* one — but it is a trade-off, and the write-up should name it.

### What did NOT need a decision entry

The harness's previous `subprocess.run(["python", ...])` → `sys.executable` fix was a routine bug fix — known anti-pattern, mechanical correction, no methodology implication. Not every fix needs `D-NNN` weight. The infra issues here are different: they involve choices about how the harness manages state and how we handle docs-vs-image lag, both of which are methodology decisions that future iterations (or reviewers) need to understand. Hence the decision entries.

### Issue 3 — llama-server auto-fit and prompt cache (D-021)

After D-019 + D-020 unblocked the smoke test, the third smoke-test attempt actually reached llama-server's startup. The startup log emitted *"common_init_result: fitting params to device memory, for bugs during this step try to reproduce them with -fit off"* and *"srv load_model: prompt cache is enabled, size limit: 8192 MiB"*. Neither was a hard failure — the smoke test continued running. But both are silent measurement contaminants: auto-fit could quietly reduce our `-c 32768` if memory ran short on a reviewer's machine; the 8 GiB prompt cache would let runs N=2 and N=3 of the same task benefit from N=1's cached prefill, skewing the median toward "warm" prefill values. Disabled both with explicit `-fit off` and `--cache-ram 0` flags (D-021).

### Issue 4 — openclaw workspace-path mismatch (next D-NNN, pending fix)

After D-019 + D-020 + D-021 unblocked everything technically, the smoke test ran end-to-end for 190 seconds (vs. an expected ~2 seconds for "Hello World"). Inspection of the response JSON (`docs/perf-logs/_runtime/openclaw-response-t1-s1-r1.json`) showed why: openclaw ran the **entire identity-bootstrap workflow** (creating USER.md, IDENTITY.md, SOUL.md, deleting BOOTSTRAP.md) before getting to the user's task. Our pre-populated IDENTITY.md + BOOTSTRAP.md (D-016) were ignored — they were mounted at `/workspace` (a path we chose), but openclaw looks for bootstrap files at `--workspace ~/.openclaw/workspace` (i.e. `/home/node/.openclaw/workspace` inside the container) by default. Two consequences:

1. **D-016's bootstrap-skip strategy never had a chance.** We mounted the right files in the wrong place. openclaw saw an empty workspace and ran the bootstrap workflow on every smoke-test attempt where the infra layer worked at all. The 190s runtime is dominated by this dance, not by inference cost.
2. **The bootstrap file set is bigger than D-016 anticipated.** The agent's response references USER.md, IDENTITY.md, SOUL.md (and via `openclaw doctor`, also AGENTS.md, TOOLS.md, MEMORY.md, HEARTBEAT.md). Pre-populating IDENTITY.md alone is not sufficient — openclaw checks all the bootstrap-set files for non-empty content.

Fix in progress; will land as the next `D-NNN` decision after we pick a path (minimal pre-population vs. comprehensive `openclaw onboard` capture vs. accept the overhead).

### Meta-observation: manual artifact scanning as a discovery mechanism

A pattern worth elevating from the individual issues — **the most subtle issues we found (D-021, Issue 4) were caught not by hard failures but by reading the raw diagnostic artifacts**. The harness's own checks (`compile_ok: true`, `openclaw_exit_code: 0`, populated JSONL row) reported "everything completed cleanly" for the latest run. The user noticed the `-fit` log line by tailing `llama-server-session3.log` directly; the bootstrap mismatch by reading the openclaw response JSON. Both required actually opening the artifact, not trusting the harness summary.

This is methodologically important because:

- **Hard failures cost ~30 seconds to diagnose** (the harness exits, the error is in the log). Silent issues cost much more — they corrupt measurement until somebody notices the runtime is "weird" or the perf numbers don't make sense. By the time you notice, you may have already collected dozens of contaminated rows.
- **Automated assertions catch what they were designed to catch.** They cannot catch "the system worked, but produced the wrong kind of result." Only a human reading the artifacts can spot that, and only if they take the time to actually read them.
- **The raw artifacts (`docs/perf-logs/_runtime/`, llama-server logs) are committed-or-not-committed deliberately** in `methodology.md`'s schema (raw responses gitignored under `_runtime/`, perf log JSONL committed). Both layers are needed — the JSONL is for aggregation, the raw artifacts are for human inspection.

**Practical recommendation for Phase 2 iterations and beyond:** after the first run of any new iteration's measurement sweep, before committing the perf log, *open at least one raw response JSON and skim at least ~50 lines of llama-server's log*. Most iterations will show nothing surprising, but the cost of looking is ~2 minutes; the cost of NOT looking and silently corrupting an entire iteration's perf numbers is hours of re-measurement. The smoke-test step (D-018) catches structural problems; the manual scan catches semantic problems. Both gates pay for themselves repeatedly during baseline bring-up.

**Honest framing for the write-up:** "We caught X by running the smoke test" is reasonable. "We caught Y by reading the raw response JSON" is more honest about how the measurement methodology actually works in practice — the human-in-the-loop is part of the methodology, not a workaround for an inadequate harness. A future fully-automated benchmark suite could add structured assertions for these specific symptoms (e.g. "warn if any single run's runtime exceeds 10× the task's expected baseline") but those assertions are themselves discoveries that came from manual inspection in the first place.

### Issue 5 — workspace template was insufficient AND we were reinventing (D-024)

The third smoke-test run (post D-022 fixes + D-021 + D-019 + D-020) produced `runtime_ms: 437438` (7+ minutes) and a final response of just `"Context overflow: prompt too large for the model."` Two cascading findings:

1. **Bootstrap workflow STILL ran** despite our 3-file pre-population (D-022). `submissions/` got polluted with AGENTS.md, TOOLS.md, HEARTBEAT.md — files openclaw created during the bootstrap workflow. The 3-file minimum was missing the openclaw-structural files.
2. **The bootstrap workflow is multi-turn internally**, accumulating context across turns. With thinking ON (D-016), each turn adds 500–5000 tokens of trace. By the final turn (where the agent should answer the user's prompt), the conversation history exceeded the 32K context window — overflow, no real response produced.

I initially proposed reversing D-016 (turning thinking off) as the fix. **The user pushed back:** *"why do you think the thinking mode is whats filling up the context and not just the lack of a full onboarding environment?"* That was the right question. Bootstrap is the load-bearing problem (it forces multi-turn accumulation); thinking mode just makes each turn fatter. Without bootstrap, the model.run is single-turn — fits comfortably regardless of thinking mode.

### Meta-observation: the user's clarifying question that broke the spiral

The pivot moment for this whole arc came from a single-sentence question: *"is there no default configuration? are we trying to build something that already exists?"*

We had been five issues deep into a discovery spiral — each individual issue legitimate, each fix defensible — when the user asked the right meta-question. The answer was yes: openclaw ships canonical workspace templates inside its image at `/app/docs/reference/templates/`, and a dedicated `openclaw setup` command. We had been authoring identity files from scratch and iteratively guessing which structural files the bootstrap detection wanted, when openclaw provided both as first-class parts of its distribution.

This is methodologically important and belongs in the Phase 3 write-up's "what I would do differently" framing:

- **The manual-scanning meta-pattern** (documented earlier in this file) catches issues that automated harness checks miss. The user's clarifying question is the same instinct applied at a higher level — "is the framework already solving this?" rather than just "is the harness reporting this correctly?"
- **The right time to ask the meta-question is FIRST**, not fifth-issue-deep. In hindsight: before authoring `IDENTITY.md`/`USER.md`/`SOUL.md` content for D-016 and D-022, we should have inspected the openclaw image for canonical templates. The information was always there; we just didn't look.
- **The discovery spiral itself is honest signal in the write-up.** D-019 → D-020 → D-021 → D-022 → D-023 → D-024 are not "wasted work" — each captures a real finding. But the *pattern* of incremental discovery vs. the eventual pivot to "use what's already there" is itself a methodology lesson worth naming. When you find yourself five fixes deep into a problem, ask whether you should have asked a different question to begin with.

D-024 lands the hybrid fix (canonical structural templates from the image + our generalist identity files), preserving D-016/D-022's measurement-neutrality reasoning while satisfying openclaw's bootstrap-completeness check. Whether that fix actually works is the next smoke test — but the larger methodology lesson stands regardless of that outcome.

### Issue 6 — workspace-path interpretation (D-025 + D-026 cascade)

After D-024 finally allowed the smoke test to complete end-to-end, the first real session-1 attempt surfaced a different class of problem: the agent (Qwen3.5-0.8B with thinking on) repeatedly tried to write files at filesystem root (`/hello.py` etc.), failing with EACCES because the openclaw container runs as non-root. Sometimes the agent recovered fast (~17s); sometimes it got stuck retrying for 9+ minutes until the harness's 10-min timeout killed docker.

The fix cascaded:
- **D-025 (workspace context):** added a "File operations" section to USER.md telling the agent to use relative paths and explicitly forbidding retry loops. **Partially worked** — T1 recovered from EACCES quickly (~17s vs ~9min stuck), but T2 still hit a 100% failure rate on its first measurement run (~9-min timeout). For a 0.8B model with thinking on and ~17K tokens of bootstrap-injected system prompt, the workspace-context content (USER.md) is too far from the model's primary attention surface to be reliably attended to during tool-use decisions.
- **D-026 (prompt-level):** added explicit `./` prefixes and "(relative path)" parentheticals to the interface-contract portions of all three task prompts. The brief-derived opening sentences remain verbatim; only D-017's added interface contracts get the modification. The prompt is the highest-priority context for the model's attention; this is the right level for the intervention to actually land.

Methodology preservation across this cascade: D-017 (battery), D-018 (rubric), D-016 (thinking config), D-022 / D-024 (workspace structure) all stay intact. D-025 and D-026 only modify *our* additions (workspace context + interface contracts), not the brief-derived content.

**Honest narrative for the write-up:** the cascading deviation D-016 → D-022 → D-024 → D-025 → D-026 is exactly the kind of empirical-grounded methodology refinement the brief grades. Each step was the smallest defensible move at the time; each was forced by observed evidence; none speculate beyond what the data showed. The D-025 → D-026 cascade in particular is also a consequence of the Docker-isolated environment (see § Docker-friction pattern entry above) — a native install would not have triggered this class of issue at all, because the agent's writes would have landed in the user's writable home directory.

### The broader Docker-friction pattern (would-do-differently / future-work)

Stepping back from the individual fixes: **two of the friction surfaces we have hit so far are Docker-specific**, not openclaw-specific or methodology-specific:

1. **Docker Desktop VM overhead** (4–8 GB on Win/Mac, see § Testing vs deployment framing earlier in this file) inflates the consumer-machine footprint projection and forced an explicit "test-rig vs product-equivalent" framing distinction. A native install would not have this layer at all.
2. **Docker bind-mount permission semantics** (D-020) — single-file mounts auto-create root-owned parent directories that conflict with openclaw's non-root `node` user inside the container. Resolved by mounting per-run host-owned temp dirs, but the underlying friction is fundamentally a containerization artifact.

Plus the general "hookups" ergonomics that are easy to take for granted: `host.docker.internal` for container→host networking, multi-volume mount choreography per run, container-vs-host process separation for telemetry capture (we capture llama-server's logs from the *host* process, not from inside the container — possible only because llama-server runs natively). None of these are *bugs* — they are integration-layer complexity that would not exist for a native install of openclaw.

3. **Restrictive container permissions force agent-instruction workarounds (D-025 + D-026).** During session 1 attempts, the agent (Qwen3.5-0.8B with thinking on) repeatedly tried to write files at filesystem root (`/hello.py`, `/two_sum.py`) — failing with `EACCES: permission denied` because the openclaw container runs as the non-root `node` user with no write access to `/`. The agent doesn't reason consistently about container filesystem boundaries; some runs recover from EACCES, some get stuck retrying for 9+ minutes. We had to add D-025 (workspace-context guidance in USER.md) and then D-026 (explicit `./` paths in the task prompts themselves) to compensate. **A native install of openclaw on the host would not have this issue** — the agent would write to the user's home directory or a working directory, no permission negotiation required. The D-025 → D-026 cascade is a direct consequence of running the agent inside a permission-isolated container with a small model that doesn't internalize the filesystem layout from workspace context alone.

**Honest "what I would do differently" assessment:** D-008's prebuilt-image choice was correct given what was known at the time — the reasoning (no Node toolchain needed, prebuilt is the fastest reviewer-reproduction path) still holds. The Docker friction we have encountered does not invalidate that reasoning; it would just have been weighted slightly more heavily in the original trade-off. A native install would have had its *own* friction — Node 24 requirement, platform-specific path quirks (Windows file separators, executable extensions), less reproducible across reviewer machines. It is not obvious native would have been *less* friction overall; just *different* friction. Docker's pinned-digest reproducibility (D-009) remains the right call for a take-home where reviewer reproduction is part of the deliverable.

**Future-work exploration: self-build of openclaw.** D-008 filed self-build as a narrow Phase 2 pivot trigger ("only rebuild if Phase 2 needs agent-loop edits"). Worth expanding here as a broader future-work option independent of any specific Phase 2 iteration:

*When self-build becomes attractive:*
- **Agent-loop modifications.** Reducing LLM round-trips, changing tool-call parallelism, custom caching strategies, alternative bootstrap workflows — these all live in openclaw's TypeScript source (per D-008 / `[R-009]`) and are inaccessible from the prebuilt image. Self-build is the only path.
- **Prompt / system-template modifications.** openclaw's elaborate identity-bootstrap workflow and system-level prompts are baked into the image. If a future iteration wants to test "what if we skip the bootstrap entirely" or "what if the system prompt is half the length," that needs source-level changes.
- **Reducing Docker friction generally.** A native install (or a self-build that targets host-direct execution) removes the mount/permission/networking layer entirely. More attractive once friction has accumulated, but it trades the reproducibility advantage for ergonomics.

*Practical setup notes (for if this is picked up later):*
- Clone `openclaw/openclaw`, install Node 24 (the only hard dependency)
- Run `./scripts/docker/setup.sh` per `[R-006]` to build the image, or execute openclaw natively from the source tree
- For agent-loop edits: modify `src/agents/` per `[R-009]`'s architecture overview; rebuild and swap into the harness's `OPENCLAW_IMAGE` constant (or replace the docker invocation with a direct subprocess call to the native openclaw binary)
- Self-build sacrifices D-009's digest pin — would need a parallel reproducibility strategy (pin a specific upstream commit SHA + record exact build commands + checksum the resulting binary/image)

*Honest framing for the write-up:* Docker was the right call for Phase 1 — reproducibility matters, friction was bounded, we shipped on schedule. The accumulated friction makes self-build a more visible *option* for Phase 2+ work that touches openclaw's internals. Not a "should have done this from the start" — a "this is the natural next exploration if the project continues."

---

## Phase 3 framing seed: split-modality deployment based on per-task quality floor — 2026-04-26 [Doc Prep / Execution/Iter-4]

(Captured at the time D-029 was logged — converts the per-task asymmetry expected from Iter-1 and Iter-4 into a future-work framing for the Phase 3 write-up.)

**Anticipated observation from Phase 2 (specifically Iter-1 and Iter-4):** the per-task asymmetry under aggressive weight quantization. Easy tasks (T1 hello world, T2 two_sum) are expected to tolerate Q4_K_M and possibly Q3_K_M weights cleanly — baseline already shows them near or at saturated test-case pass rates with stable runtimes (per session 1 / session 2 data, T1 effectively 100% on measurement runs, T2 near 100% outside agent-variance failures). Complex tasks (T3 multi-file refactor) are expected to break first under aggressive precision reduction — baseline already shows T3 at high variance and partial-credit performance, with much less representational headroom to spare.

**Forward-looking implication:** a *single uniform quant level for all tasks* is the wrong deployment shape. Either:

- the chosen level is too aggressive for the hardest tasks (quality regresses, the agent fails on tasks it would have completed at higher precision), or
- the chosen level is too conservative for the easiest tasks (we leave free throughput on the table — the model could have run at much lower precision for these tasks with no quality cost).

A more efficient deployment is **split modality**: route simple tasks to a heavily-optimized model variant (aggressive quant, possibly low/no thinking mode for max throughput) and complex tasks to a higher-baseline configuration (less aggressive quant, full thinking mode). Conceptually similar to how reasoning-model "think hard" / "think harder" budgets work — but applied at the **deployment-time precision** layer rather than the **runtime token-budget** layer.

**Why this framing is *earned by the data, not speculation*:** the per-task quality-floor data from Iter-1 (Q4_K_M weights) and Iter-4 (Q3_K_M weights) gives concrete breakpoints per task. Three outcomes are possible and all are reportable:

1. **T1/T2 hold at Q3, T3 breaks at Q4 or Q3** — split-modality framing is empirically supported. The data would justify a future-work proposal to build a complexity-routing layer.
2. **All tasks hold at Q3** — the quality floor is below our probe; either there's even more headroom (measure Q2 if budget allows) or the tasks are too easy to expose the floor. Split-modality framing weakens but the methodology lesson stands.
3. **T1 or T2 break at Q3** — the assumption that simple tasks tolerate aggressive quantization is wrong. Split-modality framing collapses, and we report the negative finding.

**Out of scope:** actually building a routing layer or adaptive deployment system. The write-up notes split-modality as a future-work direction the data would justify, citing the per-task quality-floor measurements as the evidence. We are not implementing it within this project's budget.

**Connects to existing decisions:**

- The per-task structure of the rubric (D-018) and the per-task pass-rate aggregation (D-027) already resist cross-task averaging — which is what makes this framing visible in the data at all. If we had reported one aggregate correctness number, the asymmetry would be invisible and split-modality would not even be a candidate framing.
- D-029 is the decision that made Iter-4 a real measurement rather than a contingent probe — without that measurement the framing has only one data point (Q4) and can't draw a curve.
- The thinking-mode pinning in D-016 (`thinkingDefault: medium`, fixed across all tasks at baseline) is the *opposite* of split modality — uniform thinking budget across tasks regardless of complexity. Phase 2 doesn't change that, but the split-modality framing implicitly questions it for future work.

**Why this matters for the write-up's narrative arc:** "we measured speedup" is a deliverable. "We mapped where the model's precision headroom actually lives, and the per-task asymmetry implies a deployment architecture different from what we ran" is a *finding* — it converts measurement into design insight. The brief grades decision-making transparency; this framing makes the data productive beyond the immediate speedup number.

---

## D-014 ladder over-build — process learning — 2026-04-26 [Setup retro]

(Companion note to D-029. Surfaces the over-build honestly so the Phase 3 write-up can discuss it as a process learning rather than burying it.)

**What happened:** D-014 built a 4-rung GGUF quant ladder (`Q8_0, Q6_K, Q5_K_M, Q4_K_M`) before the iteration plan was scoped. After D-030 (the correction entry that fixed an unrelated rung-naming error in D-029), the actual ladder grows to 5 rungs once `Q3_K_M` is added: `{Q8_0, Q6_K, Q5_K_M, Q4_K_M, Q3_K_M}`. The locked Phase 2 plan (D-028 + D-029, with rung names corrected by D-030) uses Q8_0 (baseline), Q4_K_M (Iter-1 + Iter-3), and Q3_K_M (Iter-4) — **three of the five rungs**. `Q6_K` and `Q5_K_M` are built but not measured by any iteration. Utilization: 60% (3 of 5).

**Why it happened:** the build script (`scripts/build-gguf-ladder.ps1`) is parameterized — it loops over a `$Quants` array. Adding extra entries at D-014 time felt nearly free at the *script* level. The over-build was at the *invocation* level: choosing to run the conversion for Q6 and Q5 before any iteration plan justified them. Classic speculative-generality (CLAUDE.md anti-over-engineering: "parameterizing for a variant that doesn't exist yet").

**What the recovery looks like:**
- D-029 added Q3_K_M to the iteration plan as a quality-floor probe. D-030 (logged after the rung-name discrepancy was caught) added Q3_K_M to the build script — Q3 was claimed as already-built when in fact it wasn't, so the recovery has two halves: a measurement-plan addition (D-029) and a script-state correction (D-030).
- `Q6_K` and `Q5_K_M` stay unused. Marginal cost was conversion runtime (~5–10 min per rung) and ~1.1 GB of disk between them; engineering cost was zero (array entries, not new code).
- This note acknowledges the miss rather than retroactively trimming the ladder pretending it was always 3 rungs.

**Why this paragraph belongs in the Phase 3 write-up:** the brief grades decision-making transparency, including process self-criticism. "We over-built the ladder, recovered most of it, acknowledge the miss" is a stronger framing than silently using 2 rungs and hoping no one asks why D-014 specced 4. The latter looks like sloppy planning; the former demonstrates the project's anti-over-engineering guardrails actually worked — they caught the miss in time to convert part of it into measurement, not just in time to feel bad about it.

**The lesson worth generalizing:** scope the iteration plan *before* invoking parameterized infrastructure. The script being right-sized doesn't justify running it speculatively. "What's the dumbest thing that would work?" applies to invocations, not just to the code itself.

---

## Companion process learning: unverified-premise propagation (D-030 caught it, paired with the D-014 over-build above) — 2026-04-26 [Doc Prep]

(Captured at the time D-030 was logged. Documents a process miss separate from the over-build above but with the same root cause, useful as paired write-up material.)

**What happened:** between D-028 and D-029, Claude referenced specific GGUF rung names (`Q3_K_M` as a member of the ladder) without ever grepping `scripts/build-gguf-ladder.ps1` to verify. The error originated in D-028's prose, propagated forward into D-029, the over-build retro paragraph above, the body of GitHub Issue #6, and `docs/interview-prep.md` § 2 + § 5. It was caught only when the rebuilt artifacts at `I:/ai/open-claw-agent-models/` were listed and `Q3_K_M` was visibly absent. D-030 is the correction record.

**Root cause:** identical to the D-014 over-build above — assuming infrastructure state without verifying. In the over-build case, Claude assumed extra rungs were "free to build, might as well" without scoping the plan first. In this case, Claude assumed the ladder contained a rung that wasn't there and propagated the assumption forward. Both are the same failure mode: decisions resting on unverified premises about artifact state.

**Why both belong in the Phase 3 write-up together:** they're not redundant — they're two instances of the same discipline gap, caught at two different points by two different mechanisms (anti-over-engineering guardrails for the first, artifact-listing verification for the second). Together they make the case that the project's verification habits work, and that the failures are honestly disclosed when they happen rather than buried. The brief grades exactly this kind of transparent self-criticism.

**Generalizable lesson:** when a decision rests on a claim about *what artifacts exist* or *what infrastructure does*, verify the claim against the source (script contents, file listings, API responses) before logging the decision. The cost of a 5-second grep is far less than the cost of a downstream correction entry.

---

## Companion process learning #2: implementation-vs-decision drift (caught at make-baseline run-time, paired with D-029) — 2026-04-26 [Doc Prep]

(Captured at the time the baseline re-run kicked off after D-031/D-032 hardening landed. Documents a process miss adjacent to the previous unverified-premise misses but with a different failure mode.)

**What happened:** when D-029 relocated the GGUF artifact path from `<repo>/.models/qwen3.5-0.8b-gguf/` to `I:/ai/open-claw-agent-models/`, the build script (`scripts/build-gguf-ladder.ps1`) was updated to write to the new location, but `scripts/baseline.py`'s hardcoded model path was not updated. The drift was not caught at D-029-time, D-031-time, or D-032-time. It surfaced only when the user actually ran `make-baseline.ps1` and `_start_llama_server` failed with `FileNotFoundError` against the old `<repo>/.models/qwen3.5-0.8b-gguf/qwen3.5-0.8b-q8_0.gguf` path.

**Root cause:** different from the D-014 / D-030 / D-031 unverified-premise pattern. Here the decision was logged correctly and one downstream artifact (the build script) was updated. But a *second* downstream artifact (the harness) was overlooked because the decision's "Expected consequence" field did not enumerate every code site that referenced the old path. Implementation-vs-decision drift, not unverified-premise.

**Why this isn't its own D-NNN:** the underlying decision (D-029) is correct and unchanged. The fix — update `_start_llama_server` to use `LLAMA_MODEL_PATH` env var (following the existing `LLAMA_SERVER_BINARY` / `LLAMA_THREADS` pattern), defaulting to the relocated path — is "complete the implementation per the existing decision." That is bug-fix territory, not a new fork. The decision-log discipline is for forks; the bug fix gets a clean commit referencing D-029, and this paragraph captures the pattern as a fourth process-learning note.

**Generalizable lesson:** a decision's **Expected consequence** field should enumerate every code site / config / doc that the decision affects, not just summarize the change at a high level. Future decisions that move file paths (or change naming schemes, or reorganize directories) should include a `grep` audit list in the **Expected consequence** field — "the following files reference `<old-path>` and must be updated: ...". This converts the post-decision verification from "remember everywhere" to "follow the audit list," which is exactly the kind of mechanical step that survives time pressure.

**Where this slots in the Phase 3 write-up:** as a *fourth* paired item with the D-014 over-build retro + D-030 rung-name fabrication retro + D-031 missing-JSONL retro. The four together make the process-learning section more substantial than any single instance — they argue that the project's verification habits handle multiple distinct failure modes (unverified-premise × 3 + implementation-drift × 1), and that each was caught and corrected within the same session it surfaced.

---

## Companion process learning #3: configs that don't compose (caught during baseline re-run; fix at D-033) — 2026-04-26 [Doc Prep]

(Fifth process-learning paragraph in this file. Captured at the time D-033 logged the unbounded-reasoning fix. Distinct from the four prior failure modes — over-build, unverified-premise, implementation-drift, missing-artifact.)

**What happened:** the original Phase 1 baseline measurement, the post-PR-#2 re-run, and the diagnostic triage all ran with `reasoning-budget: activated, budget=2147483647 tokens` (INT_MAX) on the llama-server side. The `thinkingDefault: medium` setting in `configs/openclaw.json` did not propagate to llama-server's `--reasoning-budget` CLI flag. Each layer "looked correct" in isolation: the brief asked for medium thinking, the openclaw config set `thinkingDefault: medium`, openclaw 2026.4.23's docs mentioned the field was supported, and llama-server defaulted to its own (very permissive) reasoning behavior. Nothing flagged that the propagation between openclaw and llama-server was missing.

**Why it took until day-2 to surface:** Phase 1 produced workable baseline numbers despite the unbounded reasoning because the agent's *natural* reasoning length on T1/T2 fit comfortably within the 600s harness wall, and T3's runaway-thinking only fired on ~17% of measurement runs (1 timeout in 6). The same defect was always there; it took a re-run with slightly different stochastic agent behavior to push the timeout rate from 17% to 67% and force a deeper investigation.

**Root cause** (different from prior process-learnings): not unverified-premise, not implementation drift, not missing artifact. **Configs that don't compose.** Each layer's documentation said the right thing in isolation; nothing tested that the value actually propagated through to the runtime layer where it was supposed to take effect.

**Why the verification habit didn't catch it earlier:** the project's verification discipline (CLAUDE.md "Artifact Persistence" + the four prior process-learning paragraphs) emphasizes *file-level* verification — `git ls-tree`, file-content `grep`, etc. The unbounded-reasoning gap was *behavioral*: it manifested only as a wire-level state in llama-server's runtime log. There's no `git ls-tree HEAD -- reasoning-budget` to run. The check that catches this is **"inspect the wire-level log to verify runtime parameters match config-file aspirations"** — and that habit wasn't on the project's checklist before this incident.

**The fix that worked:** D-033 added `LLAMA_REASONING_BUDGET=4096` at the wrapper layer (`scripts/make-baseline.ps1`), which appends `--reasoning-budget 4096` to llama-server's startup args. Server-side fail-closed cap. The wrapper-layer placement was a deliberate architectural choice (per user voice in D-033) — methodology parameters live in the wrapper; the harness is a generic measurement engine. Confirmed empirically by `reasoning-budget: activated, budget=4096 tokens` + `(natural end)` deactivation in the next llama-server log, and by T3 dropping from 600s timeouts to 182.9s clean completions.

**Generalizable lesson:** when a configuration value crosses multiple layers (config file → application → underlying runtime), verify the value at the **runtime layer**, not just at the config-file layer. Logging like `n_threads = 8 / 32` and `reasoning-budget: activated, budget=N` from llama-server is *the source of truth* for what the runtime is doing — config values are aspirational; wire-level logs are authoritative. Add this to the project's verification checklist alongside the file-level checks.

**Where this slots in the Phase 3 write-up:** as a *fifth* paired process-learning item. The full set is now: D-014 over-build (unverified-premise / scope), D-030 rung-name fabrication (unverified-premise / facts), D-031 missing JSONL (unverified-premise / artifact), D-029 implementation drift (consequence-incomplete), D-033 config-that-doesn't-compose (cross-layer propagation gap). **Five distinct failure modes, all caught and corrected within the same session window.** The breadth of failure modes makes the case stronger than any single instance — the project's verification discipline isn't infallible (the gaps were latent for hours to days), but it is *self-correcting under stress*, and it captures the failures honestly rather than burying them. The brief grades exactly that kind of methodology transparency.

---

## Project framing: explore paths, not prove gains — 2026-04-26 [Doc Prep]

(Captured at the time the post-D-033 baseline was accepted as canonical, before Phase 2 starts. User-voice framing for the Phase 3 write-up's interpretation section.)

**User-voice quote:** *"the goal is not to prove optimization gains, its to explore paths against a baseline. we have made substantial effort to eliminate variance in the baseline but have to accept model and hardware limitations set on us combined with project scope."*

This framing distinguishes two project shapes:

**Shape A — proving optimization gains.** Requires tight baselines, narrow noise floors, statistically defensible per-iteration deltas. The deliverable is *"X technique gives Y% speedup with Z% confidence."*

**Shape B — exploring paths against a baseline.** Requires a baseline stable enough to use as a reference point, methodology consistent enough to attribute observed deltas to specific knobs, and honest documentation of what's measurable vs. what's swamped by variance. The deliverable is *"we explored these axes; here's what we observed; here's what stayed inside noise; here's what we can claim."*

The brief asks for **Shape B** explicitly: *"iteratively improve serving speed over at least 3 optimization iterations"* + *"evaluators are explicitly grading decision-making, not just the final speedup."* With this framing locked in, the post-D-033 baseline's wider T3 noise floor isn't a methodology failure — it's the empirical floor that defines what's *claimable* vs *observable* on T3 specifically.

### Variance sources we *acted on*

- Pinned llama.cpp tag (D-010, D-014)
- Pinned HF model revision (R-015) — even though build script doesn't enforce `--revision`, the cache metadata confirms today's build pulled the same revision as Phase 1
- Pinned Docker image digest (D-009)
- Capped reasoning budget to eliminate runaway-thinking timeouts (D-033)
- Pinned Python deps for rubric-affecting packages (D-032)
- Per-knob isolation methodology (D-028) so cross-iteration noise doesn't compound
- Hard cap on consumer-class thread count (D-023) so iteration deltas don't conflate with hardware utilization shifts

### Variance sources we *have to accept*

- CPU floating-point non-associativity → greedy decoding still varies between runs because float-add ordering is thread-schedule-dependent
- Multi-threaded matrix-multiply scheduling → adds non-determinism even with fixed seed
- The agent's stochastic API-confusion failure mode (set vs list vs dict) → real variance contributor on T2 specifically; not introduced by anything we did
- Multi-turn agent loop retry behavior → bounded by the reasoning cap (D-033) but not eliminated; long retry chains still drag runtime
- 4-hour project budget → can't run N=10+ sessions to drive medians arbitrarily tight

### How the Phase 3 write-up should open its methodology section

The methodology section should open with the Shape A vs Shape B distinction. *"We are not proving gains; we are exploring axes."* This reframes the wider T3 noise floor from a deficiency into a *known operating condition we adapted to*. It also primes the reader for the per-task differential interpretation (T1/T2 deltas claimable cleanly, T3 deltas reported with explicit noise-band caveats).

The five process-learning paragraphs above + this framing paragraph + D-034's calibration update together make the methodology section a stronger artifact than any single absolute speedup number could be. That's the brief's grading axis.

---

## The 10-minute wall is a context-saturation proxy, not a time budget — 2026-04-26 [Doc Prep]

(Captured from a user observation during Phase 2 Iter-1 setup, about the harness's 600s `OPENCLAW_TIMEOUT_S` and what it actually measures.)

**User-voice observation:** *"the model tends to fill up its context window right around the 10 minute mark when it fails... when it gets stuck in the loop it tends to either hit the median or exit right before. im wondering if we had a tokens/sec rate for a system if we are setting an artificial upper bound on the processing time due to filling up the context window."*

This is mechanistically correct, and it has implications the Phase 3 write-up should surface explicitly.

### The arithmetic

- Context window: 32,768 tokens (D-015's `-c 32768`).
- Observed `decode_tps` under retry-loop load: 22–37 tokens per second (slower under heavy multi-turn context).
- Initial system prompt + workspace bootstrap: ~5K tokens.
- Each multi-turn agent retry adds ~1.5–2K tokens of new context (failed tool result + fresh thinking + next attempt).

**Time to context saturation in a runaway loop** (rough): `(32768 - 5000) / decode_tps + per_turn_overhead × turns`. At `decode_tps = 30` and ~1.5K tokens per turn, the agent runs ~15 turns of retries before context fills, which translates to roughly 8–12 minutes wall-clock once you add prefill of the growing prompt each turn. The harness's 600s (`OPENCLAW_TIMEOUT_S`) isn't an arbitrary wall — **it's accidentally a context-saturation proxy** for this specific model + context size + decode-rate regime.

### Why this matters for the project's interpretation

1. **Two separate budgets, conflated.** The 600s harness timeout is a *time* budget. The 32K context window is a *token* budget. The agent's retry loop hits whichever it crosses first. On our consumer-class hardware (8 threads, ~30 tps), the two budgets cross at roughly the same point — so it *looks* like a time-bounded failure mode. On faster hardware (e.g. 100 tps), the same retry loop would saturate the context window in ~5 minutes, hitting the *token* budget while still inside the *time* budget. The failure mode would look different — same agent behavior, different harness-visible signature.
2. **Phase 2 quantization changes this dynamic.** Q4 weights decode ~1.5–1.8× faster than Q8. **A faster decode rate means more retry turns fit in the same wall-clock window AND more retries fit before context fills.** Iter-1 (Q4 weights) may produce different retry-loop dynamics than baseline (Q8) — not because the agent's *intent* changed, but because the *budget arithmetic* shifted.
3. **The harness's openclaw timeout doesn't observe context state.** It only observes wall-clock. If the model emits a context-full error and the agent loop terminates cleanly, the run completes inside 600s with whatever quality the agent achieved. If the agent loop somehow keeps trying after context-full (e.g. the tooling masks the error), the harness's timeout fires. We have no telemetry distinguishing these two cases today.

### Future-work direction (not in scope for this project)

The user's framing: *"maybe something worth thinking about how that could be used on constrained systems."* Concrete proposals worth surfacing in the Phase 3 write-up's "future work" section:

- **Token-budget timeout instead of (or in addition to) wall-clock timeout.** Cap the *total tokens generated by the agent loop* rather than wall-clock seconds. This decouples the budget from hardware speed. On any hardware, the agent gets the same "thinking budget" measured in tokens; only the wall-clock to consume it changes. This is roughly what `LLAMA_REASONING_BUDGET=4096` (D-033) does *per-request*, but extending it to *per-task* (across all turns of an agent loop) would be the natural generalization.
- **Context-window-utilization watchdog.** A separate process (or a llama-server hook) that monitors KV-cache fill state and emits a clean "context-full" signal back to the harness. The harness records this differently from a wall-clock timeout — distinguishing "agent ran out of room to think" from "agent got stuck in a loop the wall caught." Both are useful failure-mode categorizations for the rubric.
- **Per-turn token budget** instead of per-request. Currently `--reasoning-budget` caps thinking tokens per HTTP request. A wrapper-level cap on *total tokens across all turns of one task* would prevent a runaway-loop pattern even when individual turns are well-budgeted.

### Why this isn't in this project's scope

Implementing any of the above changes the methodology mid-stream and would force re-baselining. We're already calibrated against the wall-clock timeout per `methodology.md` § 3 and D-018. The Phase 3 write-up should surface the observation, explain the mechanism, and propose this as future work — *without* attempting to retrofit the change into Phase 2 measurement.

### Connection to existing decisions

- **D-015** locked `-c 32768`. That's the upper bound on context, by design (consumer-hardware-friendly RAM ceiling). The 10-minute wall is a downstream consequence of choosing 32K + ~30 tps decoder + multi-turn retries.
- **D-033** capped *per-request* reasoning at 4096 tokens. That bounds individual think bursts but doesn't bound *cumulative* context across turns. Different mechanism, different scope.
- **D-034** acknowledged wider noise floor on T3 specifically. Part of T3's noise is multi-turn retry-loop variance; if a future iteration of this project added a token-budget watchdog, T3 noise would likely shrink because the failure mode would be consistently caught at the same *agent-state* point regardless of decoder speed.

### What the user should defend in interview

If asked *"why does T3 hit ~10-minute timeouts?"* — the answer is **not** "because the timeout is set to 10 minutes." The answer is *"because the agent's retry loop on T3 fills the 32K context window in approximately that many minutes at our decode rate. On faster hardware the same loop would saturate sooner; on slower hardware it would saturate later. The 600s timeout is a coincidental wall that happens to land near context saturation for this configuration."* That's the kind of mechanism-chained answer the brief grades positively.

---

## Open methodology question: are warmup runs actually "polluted throwaway data," or are they the *cleaner* sample? — 2026-04-26 [Doc Prep]

(Captured from a user observation during Phase 2 Iter-1 setup, triggered by the question *"is there a statistically significant difference in warmup vs non-warmup runs for correctness."*)

**D-018 specified a warmup-and-discard protocol:** *"1 throwaway run per session before measuring; discarded from numbers."* The reasoning was conventional CPU-benchmark hygiene: prime OS file cache, allow llama.cpp internal allocator state to settle, etc. The warmup run was assumed to be *less representative* of steady-state behavior.

**Empirical inspection of baseline data points the other direction.** Running the comparison across all 24 baseline rows (6 warmup + 18 measurement, split per task per session):

| Task | Group | N | Test-case pass rate | Full-pass rate |
|---|---|---|---|---:|
| **T1** | warmup | 3 | **100.0%** | **100.0%** |
| | measurement | 9 | 88.9% | 88.9% |
| **T2** | warmup | 3 | **66.7%** | 33.3% |
| | measurement | 9 | 37.5% | 33.3% |
| **T3** | warmup | 3 | 52.9% | **33.3%** |
| | measurement | 7 | 46.9% | 14.3% |

**Pattern:** warmups score **at least as well** as measurements on every task, and on three of six (task × metric) cells they score **substantially better**. T2 has the largest gap (66.7% TC warmup vs 37.5% TC measurement = 29 percentage points).

### Statistical significance

With small samples (N=3 warmup vs N=7–9 measurement per task), Fisher's exact test on full-pass rates yields p≈1.0 for T2 and p≈0.6 for T3 — *not statistically distinguishable from chance at standard thresholds*. The signal is **suggestive**, not proven. More samples are needed.

### The mechanism we should consider

The plausible explanation is the *opposite* of what D-018 assumed:

- Warmups happen **first**, in a clean container/openclaw state with no accumulated docker artifacts, no stale openclaw plugin state, no prior-run residue inside the container's writable layers.
- Subsequent measurement runs may carry container-side state that subtly biases agent behavior — accumulated workspace state from prior runs, MCP plugin caches, openclaw internal scratch state.
- D-021 disabled `--cache-ram 0` and `-fit off` to remove **llama-server-side** state propagation between runs. The openclaw **container-side** state was never explicitly purged between runs in the same session.
- If this hypothesis holds, **measurement runs are the *contaminated* ones, not warmups.**

This is a hypothesis, not a finding. Sample sizes don't yet support a causal claim.

### Why we didn't change the protocol mid-project

D-018's contract is locked in for cross-iteration consistency. Changing the warmup-discard rule mid-stream (after Phase 1 baseline + during Phase 2) would invalidate iter comparisons against baseline. The integrity of the Iter-1 → Iter-4 isolation methodology requires the warmup convention to stay constant across all sessions. Any change has to wait for a future re-baseline cycle.

### Revisit at project end

After Phase 2 completes (Iter-1 / Iter-2 / Iter-3 / Iter-4 all run), re-run this analysis with the full data set (~6× the current sample size). With N≈18 warmups vs N≈54 measurements pooled across the full project, statistical significance becomes reachable. Three possible outcomes:

1. **Pattern holds and reaches significance** → D-018's warmup-discard protocol was empirically wrong for this benchmark. Document as a **methodology finding** in the Phase 3 write-up: stochastic-agent benchmarks may need different warmup discipline than CPU-bound numerical benchmarks. Concrete future-work proposal: include warmups in the canonical aggregation; or alternatively, *only* use warmups (treating subsequent runs as state-contaminated).
2. **Pattern dissolves at higher N** → the Phase 1 baseline observation was sampling noise. D-018's protocol holds; nothing methodology-wise needs revisiting. The honest disclosure is "we noticed an apparent warmup-vs-measurement gap during Phase 2 setup; with the full data set it disappeared."
3. **Pattern reverses on certain iters** → quantization-induced behavior shift may interact with warmup state in non-obvious ways (e.g. Q4 shows the gap, Q3 doesn't). Worth a per-iter analysis in the Phase 3 write-up.

All three outcomes are reportable. The honest framing in the eventual write-up is: **we noticed this, we documented it before it could be conveniently forgotten, we revisited it with more data, here's what the data said.** That's methodology transparency the brief grades.

### Connection to existing decisions

- **D-018** specifies the warmup-discard protocol. This entry doesn't supersede or revise it — D-018 stays in force for the project's duration.
- **D-021** disabled llama-server-side state propagation. The remaining state-propagation surface (openclaw container internals) is what the "measurements may be contaminated" hypothesis would point at.
- **D-027** specifies per-task TC pass rate as primary correctness metric. Without that lens (which separates per-task from cross-task aggregation), the warmup-vs-measurement gap on T2 would have been invisible — masked by averaging across tasks where the effect is smaller.

### What the user should defend in interview

If asked *"why did you discard warmup runs?"* — the answer is **not** "because the methodology said to." The answer is *"D-018's protocol was conventional CPU-benchmark hygiene; we followed it for consistency. Empirical inspection during Phase 2 raised an open question about whether warmups were actually less representative or more representative than measurement runs. We documented the finding, kept the protocol locked for cross-iteration consistency, and proposed re-evaluating it as future work. The full data set with all four iterations either confirmed or contradicted the suggestive pattern; we report the result without retconning the methodology."* That mechanism-chained, honest framing is more defensible than either "we discarded them because that's what you do" or "we changed the methodology when we didn't like the data."

---

## Why our quantization gains look modest in runtime: Amdahl's ceiling on agent-loop latency — 2026-04-26 [Doc Prep]

(Captured from a user observation during Iter-4 setup, after Phase 2 data revealed quantization gains were materially smaller in *total runtime* than in *decode_tps*. User's framing: *"this seems like another version of the single threaded/multi threaded optimization problem in programming."* Structurally correct.)

**The core observation.** Phase 2's quantization optimizations produced substantive `decode_tps` gains — Iter-2 +18-27%, Iter-3 +26-35% across tasks — but per-task *runtime* improvements were much smaller (often within noise). The reason is **Amdahl's law**: total speedup is bounded by the fraction of runtime that's actually optimizable.

**Decomposing per-task latency.** A typical T1 measurement run breaks down approximately as:

| Stage | Approximate share of total runtime | Affected by quantization? |
|---|---:|---|
| openclaw bootstrap workflow (plugin installs, MCP setup, identity formation) | ~20% (~12s of 60s) | No |
| Initial prefill on workspace context (~5K tokens) | ~13% (~8s) | Partially (Q4 weights faster reads, slower dequant — close to wash) |
| Decode of agent reasoning + tool calls + answer (~1000-1500 tokens at 35 tps) | ~47% (~28s) | **Yes (the only stage quantization affects)** |
| File I/O + tool calls + pytest scoring | ~20% (~12s) | No |

**Decode is roughly 50% of total runtime.** Even if you made decode infinitely fast, you'd cap total speedup at 2× — that's the Amdahl ceiling for any decode-only optimization on this workload shape.

**Empirical validation of the math:**
- Iter-3 measured ~30% decode-time reduction → predicted total runtime improvement: `0.47 × 0.30 = 14%`
- Observed: T2 -0.6%, T3 +4.5%, T1 +19.8% (timeout-dominated). Mostly within noise of the 14% prediction, with KV-quant's prefill cost (D-036's asymmetric finding) eating some of the decode gain on multi-turn workloads.

**The single-threaded-vs-multi-threaded analogy is precise.** In multi-threaded optimization, you parallelize a kernel and discover that:
- Total throughput is bounded by the serial portion (Amdahl's law).
- Optimizing the previously-bottleneck stage shifts the bottleneck somewhere else.
- Profiling reveals the "next slowest" component now dominates.

D-036's asymmetric prefill/decode finding is exactly this pattern: q4_0 KV-quant made decode reads cheaper, *but* made prefill writes more expensive — the bottleneck moved from one stage of inference to another. Optimizing changes what dominates.

### How to break past the Amdahl ceiling (future-work direction)

The non-decode portions of the workload were explicitly out of scope per D-028 ("no openclaw rebuilds, no engine swaps"). But naming the future-work targets is what evaluators read as understanding the problem domain:

| Optimization target | Current cost per task | Attack vector |
|---|---|---|
| Bootstrap workflow | ~12s (fixed) | Strip / cache the workspace template setup; pre-warm openclaw container |
| Tool I/O | ~12s (fixed) | Reduce openclaw container roundtrip; faster docker invocation |
| Multi-turn context prefill | scales with retries | Reduce retry rate (better path handling); cap context aggressively |
| Inference (the stage we did optimize) | ~28s | Quantization, faster CPU, GPU |

The *interesting* future-work proposal isn't "lower-bit quantization" (Iter-4 already showed Q3 hits the quality floor without giving more speed). It's **"strip the agent harness's fixed overhead before re-quantizing further."** Cutting bootstrap from 12s to 2s gives 17% total runtime savings — comparable to Iter-3's combined-config gain — without touching the model.

### What the user should defend in interview

If asked *"why are Phase 2's runtime gains modest given the decode gains were substantive?"* — the answer is:

> *"Amdahl's law applied to agent-loop latency. We optimized decode, which is ~50% of per-task runtime. Even if we'd hit the bandwidth-bound theory's predicted 1.8× decode gain — which we didn't, because of dequant overhead at low-bit K-quants — we'd have capped total runtime improvement near 30% from quantization alone. The remaining ~50% (orchestration, bootstrap, file I/O) is unaffected by anything happening at the model layer. Phase 2 measured what it set out to measure: the decode-optimization ceiling. Pushing past that ceiling requires attacking the orchestration tax, which was explicitly out of scope per D-028."*

Mechanism-chained, hardware-grounded, references standard CS reasoning about optimization bottlenecks.

---

## Phase 2 deployment recommendation: viability by workload shape — 2026-04-26 [Doc Prep]

(Captured from a user observation during Iter-4 setup: *"this model could never be useful on an end user system based on the constraints imposed."* The empirical answer is more nuanced than yes/no — it depends on workload shape.)

### Decode_tps is normal for this hardware/model. Total runtime is high *for this workload shape*.

The model itself is fast enough. Published `llama.cpp` benchmarks for ~0.8B-parameter models at Q8_0 on 8-thread x86 consumer CPU show 30-45 tps decode; we measured 35-48 tps across iters. The numbers are not abnormal *for inference*. What's abnormal is the multi-turn agent-loop overhead the harness layered on top.

### Comparison anchors

| Configuration | Approximate per-task latency for T1-style work |
|---|---|
| Cloud-served Qwen3.5-0.8B on H100 GPU (200-500 tps decode) | 5-15 seconds |
| Cloud-served Claude 3.5 Sonnet on GPU (50-100 tps decode, much higher quality) | 10-30 seconds |
| **Our local Qwen3.5-0.8B on 8-thread CPU at our agent-loop overhead** | **60-180 seconds** |
| Cloud-served Qwen3.5-0.8B at frontier-model agent-loop overhead | 20-40 seconds |

We're roughly 4-6× slower than cloud-served at this model size, almost entirely due to (a) CPU vs GPU decode rate gap and (b) the local agent-loop orchestration we layered on top. Quantization helps the first but not the second.

### Deployment viability by workload shape

**Viable on consumer CPU with this model:**

- **Single-turn text generation** (write a paragraph, summarize a doc, classify text) — ~3-10 seconds for 100-300 token outputs. Competitive with cloud APIs for non-interactive workflows.
- **Streaming chat with short turns** (1-2 sentence responses) — sub-second perceived latency due to streaming. Iter-2 (q4_0 KV) gives 18-25% throughput gain + 16-30% memory savings here.
- **Background batch tasks** (process N documents overnight, code review pre-screening, summarization pipelines) — wall-clock doesn't matter; throughput does. Iter-2 or Iter-3 directly applicable.
- **Code completion with tight context** (next-line suggestion) — a few hundred ms per suggestion. Single-turn, no multi-turn agent loop.

**Not viable on consumer CPU with this model+harness:**

- **Multi-turn coding agent with thinking, tool calls, retry loops, hidden tests** (the workload Phase 2 actually measured): 60+ seconds for "hello world" is too slow for *interactive* use. Latency band doesn't reach what humans tolerate (rough rule: <5s for interactive, <30s for "I'll wait", >60s for "I'll come back later").

### The Phase 2 deployment recommendation, crystallized per workload

- **Iter-2 (Q8 weights × q4_0 KV cache)** = best balanced config. 18% decode gain, 16-30% memory savings, quality not worse than baseline (sometimes better on T2/T3 with appropriate sample-size caveat). **The general-purpose recommendation.**
- **Iter-3 (Q4 weights × q4_0 KV cache)** = best max-speed config for compute-constrained batch/non-interactive use. 30% decode gain + best T3 quality (82.4% TC, 50% Full-pass) but T2 regresses; tolerable in batch shapes where T2-style failures are visible and recoverable.
- **Iter-1 / Iter-4** are dominated by other configs. Iter-1 gives nothing useful (1.05× decode, T1/T2 quality regression). Iter-4 is the quality floor (negative decode gains, severe T1/T2/T3 quality regression).

### What the user should defend in interview

If asked *"is this model deployable on consumer hardware?"* — the answer is:

> *"It depends on workload shape. The model itself runs at decode rates consistent with published benchmarks for this model size on consumer CPU (35-48 tps measured). For single-turn use cases — text generation, classification, streaming chat — it's viable, and our Iter-2 config (Q8 weights × q4_0 KV cache) gives 18% decode gain and 16-30% memory savings on top. For the specific multi-turn coding-agent workload the brief asked us to measure, the harness orchestration overhead (Amdahl's ceiling — bootstrap, file I/O, tool calls comprise ~50% of per-task latency) puts the configuration outside the interactive latency band regardless of quantization. Pushing past that requires attacking orchestration overhead, which was explicitly out of scope per D-028."*

Mechanism-chained, deployment-shape-aware, references the explicit project-scope constraint.
