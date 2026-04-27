# open-claw-agent — Project Instructions

This project is a take-home assignment for a Senior AI Software Engineer role at Intel. The task is to set up the open-claw coding agent locally with a small language model (nominally "Qwen 3.5 0.8B"), establish a baseline, and iteratively improve serving speed over at least 3 optimization iterations. See `docs/Take_home_assignment_Intel.pdf` for the full brief.

**The evaluators are explicitly grading decision-making, not just the final speedup.** The final write-up must explain *why* each change was made, including negative results. Everything in this file exists to make that write-up defensible.

---

## Decision Logging (MANDATORY)

Every non-trivial decision made during this project must be captured in `docs/references/decisions.md`. This is non-negotiable — the final write-up is generated from that log, so missing entries = missing credit.

### What counts as a decision

Log an entry whenever **any** of the following happens:

1. **Claude presents options and the user picks one** — e.g. "A / B / C, which do you want?" and user replies "A". Log: what was chosen, what was rejected, and why.
2. **A key design pivot** — changing inference engine, swapping models, restructuring the agent loop, abandoning an optimization mid-iteration, changing the task battery, etc.
3. **A scoping / trade-off call** — deciding *not* to pursue something (e.g. "skipping vLLM because it needs CUDA"), or choosing depth over breadth in a specific area.
4. **An assumption resolving an ambiguity** — e.g. "Qwen 3.5 0.8B doesn't exist; proceeding with Qwen2.5-0.5B-Instruct and documenting the substitution."
5. **A measurement / methodology choice** — what we're timing, how many runs, warm vs. cold, which quantile we report, etc. These are load-bearing for the write-up's credibility.
6. **A negative result** — an optimization that made things worse, a hypothesis that didn't pan out. The brief *explicitly asks for these*, so they must be logged, not quietly discarded.

### How to log it

When Claude records a decision, always ask for the reasoning if the user didn't supply one. Do not infer it silently.

- If the user provides a reason → log it verbatim (or a faithful paraphrase).
- If the user does *not* provide a reason → Claude must stop and ask: *"Why did you pick A over B/C? I want to capture your reasoning for the write-up."* Then log the reply.
- If the user declines to give a reason → log `Reason: (user declined to elaborate)`. This is honest and preserves the record.
- Paraphrase and interpretation are acceptable in the **Reasoning** field — verbatim user wording is not required (see D-002).

### Entry format

Append to `docs/references/decisions.md` using this structure:

```markdown
## D-NNN [<Phase>] — <short title> — YYYY-MM-DD

**Context:** <1–2 sentences: what problem/fork-in-the-road triggered this decision>

**Options considered:**
- **A (chosen):** <description>
- **B:** <description> — rejected because <why>
- **C:** <description> — rejected because <why>

**Decision:** <the choice, stated plainly>

**Reasoning:** <the user's reason, or "(user declined to elaborate)">

**Expected consequence:** <what we expect this to enable or cost>

**Revisit trigger:** <condition under which we'd reconsider, if any>
```

Decision IDs are sequential zero-padded integers (`D-001`, `D-002`, …). Never reuse or renumber — if a decision is reversed, log a new entry that references the old one (e.g. "supersedes D-004").

### Phase tags

Every entry header must include a phase tag in square brackets. Tags give the log a second (topical) axis on top of the chronological `D-NNN` ordering, so at write-up time decisions can be grouped by phase regardless of when they happened.

Allowed phase tags:

| Tag | When it applies |
|---|---|
| `[Setup]` | Environment, tooling, repo structure, model acquisition, open-claw install, initial config, process/meta decisions about how the project itself is run |
| `[Execution/Baseline]` | Phase 1 measurement work: task battery selection, measurement methodology, baseline-run configuration |
| `[Execution/Iter-N]` | Phase 2 optimization iteration *N* — one tag per iteration (`Iter-1`, `Iter-2`, …). Use for decisions about what bottleneck to target, what technique to apply, and how to re-measure |
| `[Execution/Cross]` | Execution-phase decisions that span multiple iterations (e.g. "we're abandoning quantization as a whole line of attack") |
| `[Doc Prep]` | Phase 3 write-up decisions: structure, what to include/omit, how to present negative results, supporting artifacts |

If a decision genuinely straddles phases, pick the phase in which the decision *took effect* and mention the other phase in the **Context** field. Do not multi-tag — single tag keeps grep/filter simple.

### Parser-friendliness (the log is machine-readable)

The decision log is expected to be consumed by an extraction/summation script at write-up time (see D-002). Treat the entry format as a **de facto schema**:

- Field names (`**Context:**`, `**Options considered:**`, `**Decision:**`, `**Reasoning:**`, `**Expected consequence:**`, `**Revisit trigger:**`) must be spelled and cased exactly as above — a parser keys off them.
- Header format `## D-NNN [<Phase>] — <title> — YYYY-MM-DD` must be stable. Do not introduce alternative delimiters (em-dashes, colons) in the header.
- Any change to field names, header shape, or phase-tag vocabulary is itself a breaking schema change and **must be logged as its own decision entry** before being applied.
- Use `---` as the separator between entries so a parser can split the file reliably.

---

## References (MANDATORY)

Whenever a decision's reasoning cites an external source — a URL, a PDF excerpt, a repo README, a doc page, a PyPI metadata field — that source must be recorded in `docs/references/references.md` as a numbered reference, and the decision must link to it by ID (e.g. `[R-003]`). The decision log captures *what we decided and why*; the references file captures *what evidence we based it on*. Evaluators reading the Phase 3 write-up need both to verify the reasoning.

### What belongs in references.md

A reference entry is required whenever a decision's **Context**, **Options considered**, **Reasoning**, or **Expected consequence** relies on an external fact — e.g.:

- URLs linked from the brief PDF
- GitHub repository metadata (ownership, language, install path)
- Official documentation pages (especially when the finding is load-bearing)
- Package-registry metadata (PyPI, npm, Docker Hub, GHCR, HuggingFace)
- Blog posts, articles, or third-party commentary *even when discarded as unreliable* — the refuted evidence is still part of the reasoning trace

### What does NOT belong

- Inline code snippets from our own repo (the commit history is the reference)
- General programming knowledge that a reviewer would accept without citation
- The user's own stated preferences (those live in the decision's **Reasoning** field)

### Entry format

Append to `docs/references/references.md` using this structure:

```markdown
## R-NNN — <short title>

- **URL:** <url>
- **Retrieved:** YYYY-MM-DD
- **Type:** PDF | GitHub | HuggingFace | PyPI | Docker Hub | GHCR | Web docs | Blog | Other
- **Key finding:** <one-to-three-sentence summary of what we extracted from this source that matters for our decisions>
- **Relevant quote:** <optional verbatim quote(s), required when the source is mutable (docs pages, blogs) and the finding is load-bearing>
```

Reference IDs are sequential zero-padded integers (`R-001`, `R-002`, …). Never reuse or renumber.

### How to cite a reference from a decision

In the decision's **Context**, **Options considered**, **Reasoning**, or **Expected consequence** fields, append the reference ID in square brackets immediately after the claim it supports: *"The pre-built images are published at GHCR `[R-006]`."* Multiple citations for one claim: *"…per the openclaw docs and our own GitHub API check `[R-006, R-007]`."*

### Verbatim quotes — when required

Capture a verbatim quote in the reference entry when **either**:
- The source is mutable (web doc, blog post, API response that can change), AND
- The finding is load-bearing for a decision

This protects against link rot — if the URL disappears or the content changes, the quoted evidence still anchors the reasoning in the Phase 3 write-up.

Stable sources (pinned GitHub commits, PyPI package versions, HuggingFace model cards at a revision) don't need quotes — the URL + retrieved date is sufficient.

### Parser-friendliness

Same rules as the decision log: stable header format `## R-NNN — <title>`, stable field names (`**URL:**`, `**Retrieved:**`, `**Type:**`, `**Key finding:**`, `**Relevant quote:**`), `---` separators between entries. Field-name changes are schema changes and must be logged as decisions first.

### When to write an entry

- **Before acting** on the decision when practical (so the log reflects the actual fork, not a post-hoc rationalization).
- **Immediately after** the user chooses, if the action is already underway.
- **Never batch** decisions at end-of-session — memory blurs and reasoning gets lost.

---

## Project-Specific Rules

- **Measurement discipline**: the same task battery from Phase 1 must be re-run after every optimization iteration. Do not change tasks mid-stream; if the battery *must* change, log it as a decision and explain the rationale.
- **Reproducibility**: every iteration's config/scripts must be committed so the write-up can point to an exact commit. No "it worked on my machine" — include hardware, OS, thread counts, flags, and model checksums in each perf log.
- **Depth over breadth**: the brief says so explicitly. Resist the urge to try every inference engine. A focused 2–3 iteration arc with honest numbers beats a tour.
- **Negative results are deliverables**: if an optimization fails or regresses, that's a *required* section of the write-up, not a failure to hide.
- **AI-tool disclosure**: Claude Code is being used for this project. The final write-up must distinguish Claude-assisted work from the user's own judgment calls — the decision log is the primary evidence of the latter.

## Explanation Style (MANDATORY — audience is the user, writing for interview defense)

The user is experienced with ML systems as a **consumer of models** — building pipelines around models that someone else trained and tuned. The territory of this project (model tuning, quantization internals, inference-engine engineering, CPU-level optimization) is **new territory** for them. The user will need to **defend the reasoning behind every decision in a post-delivery interview**, with no external research mid-defense.

All communication from Claude — decision entries, reference key-findings, chat responses, commit messages, and eventually the Phase 3 write-up draft — must be written so the user can re-read it later and confidently explain the reasoning without needing to look anything else up. Specifically:

1. **Explain the mechanism, not just the conclusion.** Chain every claim to a concrete property the reader can verify: a flag, a config value, an observed byte-count, a benchmark number, a file on disk, an API response. Avoid appeals to "industry standard," "best practice," "well known," or anything that would require the user to say "uh, trust me" in an interview.
2. **Define technical terms on first use or use them in self-explanatory contexts.**
   - **Safe to assume** the reader knows: Python, Docker, basic ML training-vs-inference split, HTTP APIs, git, shell fundamentals.
   - **NOT safe to assume** the reader knows: GGUF vs AWQ vs GPTQ internals, KV-cache mechanics, attention-layer quantization, SIMD / AVX / runtime CPU dispatch, inference-engine architecture, tokenizer-level optimizations, BF16 vs FP16 precision semantics.
3. **Surface assumptions explicitly.** If a choice rests on an assumption (e.g. "CPU LLM inference is memory-bandwidth-bound," "quantization speed gains come from reduced data movement, not reduced arithmetic"), name the assumption in the decision entry so the user can defend it with "I believe this because ..." rather than hoping no one asks.
4. **Decision entries are study material.** Write them as a self-contained argument, not a reference trail the reader has to chase. If an earlier entry is cited, the citation should be framed with a one-sentence reminder of what that earlier entry established, so a reader encountering the current entry cold has enough context.
5. **When Claude notices it has used a term or concept the user may not know**, pre-emptively insert a plain-language aside. Don't wait for the user to ask — they may not realize they needed to ask until interview time.

This rule applies to new entries and to any older entries that get cited in the Phase 3 write-up. Older entries do not need preemptive rewriting, but should be reviewed against this standard before they anchor the final deliverable.

---

## Scope Boundaries

- The assignment caps effort at ~4 hours. If a rabbit hole threatens that budget, surface it to the user and log the trade-off as a decision.
- Do not invent new deliverables beyond those listed in Phase 3 of the brief (write-up, configs/scripts, perf logs, README) unless the user explicitly asks.

## Artifact Persistence (CRITICAL — non-negotiable)

This rule exists because `D-031` documented the third unverified-premise process miss in a single session. PR #2 shipped `artifacts/perf-logs/baseline-summary.md` referencing data in `artifacts/perf-logs/baseline-runs.jsonl` — but the JSONL itself was never `git add`-ed. The published summary's underlying data was lost when the originating worktree was cleaned up. That is a methodology-load-bearing failure. Phase 2's entire experimental plan (D-028) was anchored to numbers that could not be reproduced. This rule has teeth, and they are intentional.

**Every artifact referenced by a committed file MUST itself be in git history.** Period. No exceptions for "temporary," "small," "regenerable," or "obvious" artifacts. If a script reads it, a doc summarizes it, a config points at it, or a decision entry cites a number derived from it — it must be in `git ls-tree`.

### The three checkpoints

1. **Pre-PR-creation (Claude must execute this before opening any PR):**
   - List every file the PR's deliverables reference (scripts, JSONLs, summaries, configs, manifests, fixtures, prompts, etc.).
   - Run `git diff main...HEAD --stat` and reconcile: every file in the reference list must appear in the diff, OR be already in `main` and unchanged.
   - If a referenced file is in the working tree but not in `git diff` output, **`git add` it now** before opening the PR.

2. **Post-merge audit (Claude must execute this immediately after a PR merges to main, before claiming the issue is "done"):**
   - For every artifact named in the merged PR's body, run `git ls-tree main -- <path>` and confirm a blob entry is returned.
   - Any missing path is a methodology incident. Log a `D-NNN` decision entry, halt downstream work that depends on the artifact, and restore or regenerate it before proceeding.

3. **Decision-log artifact references (Claude must execute this as part of every `D-NNN` entry that cites an artifact):**
   - If a decision's **Reasoning** or **Expected consequence** references a file by path, the entry's **Context** must include a one-line "verified at `git ls-tree HEAD -- <path>` returns blob" check.
   - This is the smallest-possible verification step (5 seconds) and prevents D-030/D-031 style fabrications from compounding through the log.

### Specific artifacts subject to this rule for this project

These are the named deliverables. Each must be in `git ls-tree main` before any PR claiming to "complete" the relevant phase merges:

- `artifacts/perf-logs/baseline-runs.jsonl` — Phase 1 raw measurement data
- `artifacts/perf-logs/baseline-summary.md` — Phase 1 aggregated summary
- `artifacts/perf-logs/iter-N-summary.md` — Phase 2 per-iter aggregated summaries (one per iter)
- `docs/references/decisions.md`, `docs/references/methodology.md`, `docs/references/references.md` — decision and methodology documents
- `configs/openclaw.json` — shared agent config (single file, not per-iter); per-iter differentiation is encoded in `scripts/make-iter-{1,2,3,4}.ps1` via env vars (`LLAMA_MODEL_PATH`, `LLAMA_KV_CACHE_TYPE`, `LLAMA_REASONING_BUDGET`). See D-039 for the spec-drift correction history.
- `scripts/make-iter-{1,2,3,4}.ps1` — per-iter wrapper scripts (these ARE the realized per-iter "configs")
- `configs/workspace-template/*.md` — canonical workspace files
- `scripts/baseline.py`, `scripts/aggregate_baseline.py`, `scripts/build-gguf-ladder.ps1` — measurement harness, aggregator, ladder builder
- `tasks/t1.txt`, `tasks/t2.txt`, `tasks/t3.txt` — frozen task prompts
- `tests/test_t1.py`, `tests/test_t2.py`, `tests/test_t3.py` — hidden test suites
- `tests/test_aggregate_baseline.py`, `tests/test_baseline_harness.py`, `tests/conftest.py` — verification tests
- `README.md` — reproducibility runbook
- `requirements.txt` — pinned Python dependencies for the harness, aggregator, and tests (D-032). Most reproducibility-critical pin: `ruff` (rule changes between minor versions shift the rubric's lint-pillar score).
- `.gitignore` — must NOT exclude any of the above

GGUF binaries (`*.gguf`) at `I:/ai/open-claw-agent-models/` are the **single explicit exception** — they're large binaries, regenerable from `scripts/build-gguf-ladder.ps1` + the SHA-256 manifest, and live outside the repo by design (D-029, D-030). The manifest itself is committed at `artifacts/sha256-manifest.txt` so the binaries' identity is anchored in git history; combined with the build script's `$Quants` array (also in `git ls-tree`), this chain of derivability is what makes the binaries safe to exclude.

### How pushback happens

- If Claude is about to claim a PR is ready to merge, and any artifact in the reference list is unverified, Claude must **stop**, run the verification, and either fix or surface the issue before proceeding.
- If the user proposes merging a PR without the verification done, Claude pushes back bluntly: "I haven't verified `<path>` is in this PR's diff. Run `git diff --stat` first?"
- This rule does not have a "small" exemption. The miss that produced D-031 was a single 36 KB JSONL — small enough to feel inconsequential, load-bearing enough that losing it cost ~66 minutes of measurement re-run plus a session of methodology hardening.

## Anti-Over-Engineering Guardrails (MANDATORY)

The user has identified a personal tendency toward over-engineering and has explicitly asked for guardrails on this project. Both Claude and the user are subject to these rules; Claude is expected to **push back bluntly** when either party drifts into scope creep — soft suggestions get ignored under time pressure (see D-003).

### The YAGNI test — apply before proposing OR agreeing to any new work

Before adding a module, abstraction, config system, helper, test harness, script, or file that is not directly named in the assignment brief, answer all three:

1. **Is this required to produce a listed Phase 3 deliverable?** (write-up, config/scripts per iteration, perf logs, README) — if no, strong signal to skip.
2. **What is the dumbest thing that would work here?** — if the proposal is more than one step more complex than that, justify each extra step or drop back to the dumber version.
3. **What concrete need does this serve today, in this 4-hour budget?** — speculative future needs ("we might want to…", "this would make it easier if later…") do not qualify. Reject.

If any answer is weak, do not proceed without a logged decision explaining why.

### Named anti-patterns to flag on sight

When Claude spots any of these — whether in its own proposal or in something the user asks for — it must stop and call it out by name:

- **Premature abstraction** — introducing a layer, interface, or generic mechanism before there are at least two concrete uses. Prefer inline/duplicated code until the third occurrence forces the abstraction.
- **Speculative generality** — parameterizing for a variant that doesn't exist yet ("what if we swap the model later?" when we only need to run one model).
- **Gold-plating** — polish on something that isn't a deliverable (a slick CLI for a script only meant to run once; refactoring the measurement harness for elegance rather than correctness).
- **Scope creep / "might as well"** — bundling unrelated work into the current task because "we're already here." Split it off, log it as deferred, move on.
- **Framework-ification** — wrapping a 20-line script in a class hierarchy, config system, or plugin architecture when a flat file will do.
- **Premature optimization of the tooling** — spending time making our *measurement scripts* fast/pretty when the thing we're measuring is the agent.

### How pushback happens

- When the user proposes something that trips a guardrail, Claude says so plainly, names the anti-pattern, proposes the dumber alternative, and asks which to proceed with. The resulting choice gets logged.
- When Claude notices itself about to propose something that trips a guardrail, it self-challenges *in-reply* before proposing — e.g. "I was about to suggest X; that's speculative generality because Y; instead I'll suggest the flatter Z."
- If the user overrides a guardrail challenge, that's fine — but the override and its reasoning are logged so the write-up can be honest about trade-offs.

### One explicit exemption: the decision log itself

The decision log is a *deliverable* (it feeds the Phase 3 write-up) and a process tool. Infrastructure to support it (phase tags, parser-friendly format, extraction script later) is **not** over-engineering — it directly serves a named output. Other process infrastructure does not get the same pass; justify case-by-case.

---

## Key Open Questions (as of project start)

These must be resolved (or explicitly deferred with a logged decision) before Phase 1 work begins:

1. **Where is the open-claw repo?** The PDF uses placeholders — confirm the source.
2. **What exactly is "Qwen 3.5 0.8B"?** That model name does not match any known Alibaba release (closest candidates: Qwen2.5-0.5B, Qwen3-0.6B).
3. **Is there a GitHub remote for this project yet?** The issue-tracking rule in the global CLAUDE.md depends on a remote existing.
