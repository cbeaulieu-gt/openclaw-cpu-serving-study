# Decision Log

This file is the append-only record of every non-trivial decision made during the open-claw-agent take-home project. See `CLAUDE.md` (project root) for the logging rules and entry format. The final write-up is generated from this log, so completeness matters more than brevity.

---

<!--
## D-NNN [<Phase>] — <short title> — YYYY-MM-DD

Phase tag is one of: [Setup] | [Execution/Baseline] | [Execution/Iter-N] | [Execution/Cross] | [Doc Prep]

**Context:**

**Options considered:**
- **A (chosen):**
- **B:** — rejected because
- **C:** — rejected because

**Decision:**

**Reasoning:**

**Expected consequence:**

**Revisit trigger:**
-->

## D-001 [Setup] — Add phase tags to decision log entries — 2026-04-24

**Context:** The decision log format had just been introduced (in `CLAUDE.md`) with a flat chronological numbering scheme. Before logging any project decisions, the user proposed a refinement: tag every entry by the project phase in which it occurred.

**Options considered:**
- **A (chosen):** Add a `[Phase]` tag in the entry header, alongside the existing `D-NNN` ID and date. Defined tag vocabulary: `[Setup]`, `[Execution/Baseline]`, `[Execution/Iter-N]`, `[Execution/Cross]`, `[Doc Prep]`.
- **B:** Keep a flat chronological log, infer phase at write-up time from context/date. Rejected because reconstructing phase after the fact is error-prone and the final write-up needs decisions grouped topically, not chronologically.
- **C:** Use separate per-phase log files (e.g. `decisions-setup.md`, `decisions-execution.md`). Rejected because it fragments a log that's already small (expected <~20 entries) and makes cross-phase references (`supersedes D-004`) awkward.

**Decision:** Tag every entry with a single phase label in the header. Chronological `D-NNN` ordering is preserved; phase is the second (topical) axis.

**Reasoning:** *(user's words)* Tagging each decision by when it occurred will help organize it later at write-up time, even though the numbering already implies chronology. The two axes serve different purposes: numbering preserves the story of how thinking evolved, while phase tags let the final document group decisions topically.

**Expected consequence:** At write-up time, decisions can be filtered/grouped by phase with a simple grep or markdown heading scan, making it straightforward to produce per-phase rationale sections in the final deliverable.

**Revisit trigger:** If the phase taxonomy proves too coarse (e.g. Iter-N sub-phases need finer splits) or too rigid (decisions that genuinely span phases pile up in `Execution/Cross`), revisit the tag vocabulary.

---

## D-002 [Setup] — Log format policy: paraphrase allowed, single file, parser-friendly — 2026-04-24

**Context:** While logging D-001, two meta-questions surfaced about how the decision log itself should be written and organized. The user resolved both in one reply.

**Options considered (Q1 — Reasoning field content):**
- **A (chosen):** Paraphrase and interpretation allowed in the **Reasoning** field. Exact user wording is not required.
- **B:** Verbatim-only Reasoning field, with a separate **Interpretation** field for Claude's gloss. Rejected because the user stated their verbatim words are not important for this project.

**Options considered (Q2 — File organization):**
- **A (chosen):** Single `docs/decisions.md` file containing all decisions across all phases. Phase tags provide grouping; file stays flat.
- **B:** Sub-files per phase or per domain (meta vs. technical). Rejected because the project scope is small (expected <~20 entries) and the user plans to post-process the log via automated extraction/summation, for which one file is simpler.

**Decision:** (1) Reasoning field may contain paraphrase and interpretation. (2) Keep a single decisions file; rely on phase tags, not file splits, for grouping. (3) **New downstream constraint:** the log will be consumed by an extraction/summation script at write-up time, so field names and header shape must stay stable and machine-parseable.

**Reasoning:** User stated verbatim words are not critical, and that the log is "mostly for post-processing — expect to run extraction and summation against it." The post-processing use case is the deciding factor for keeping a single flat file: a parser operating on one file is trivial, while cross-file aggregation adds incidental complexity with no benefit at this scope.

**Expected consequence:** Entries can be written more naturally (no forced-quote gymnastics). The log doubles as a parseable data source for the final write-up, so the CLAUDE.md format rules become a de facto schema — any change to field names or header structure is itself a breaking change that must be logged.

**Revisit trigger:** If the log grows beyond ~30 entries, or if paraphrasing begins drifting from the user's actual intent in a way that matters for the write-up, reconsider splitting files or reintroducing a verbatim-only field.

---

## D-003 [Setup] — Adopt explicit anti-over-engineering guardrails — 2026-04-24

**Context:** User identified a personal tendency toward over-engineering and asked for guardrails before any project work begins. The 4-hour effort budget and the brief's "depth over breadth" mandate make this project especially exposed to YAGNI violations — every unit of time spent on scaffolding, abstractions, or speculative infrastructure is a unit not spent on measurements, iterations, or the write-up.

**Options considered:**
- **A (chosen):** Codify a concrete, trigger-based guardrail in `CLAUDE.md`: a three-question YAGNI test applied before any new work, a named list of anti-patterns Claude will flag on sight, and explicit permission for Claude to push back bluntly when either party drifts into scope creep. Log overrides as decisions.
- **B:** Informal reminder — user and Claude both watch for over-engineering without a written rule. Rejected because vague rules get ignored under time pressure, which is precisely when they're needed most.
- **C:** Strict no-new-work rule — reject anything not explicitly named in the brief, full stop. Rejected as too brittle: some tooling (like this decision log) legitimately serves a named deliverable and shouldn't be blocked.

**Decision:** Adopt Option A. Added a new "Anti-Over-Engineering Guardrails" section to `CLAUDE.md` containing the YAGNI test, an anti-pattern checklist (premature abstraction, speculative generality, gold-plating, scope creep, framework-ification, premature tooling optimization), a pushback protocol, and a single narrow exemption for decision-log infrastructure.

**Reasoning:** User stated the tendency explicitly and asked for enforcement. Making the guardrail concrete and trigger-based (rather than "try not to over-engineer") gives both parties a checklist to run, which survives time pressure better than a general aspiration. The exemption for the decision log prevents the guardrail from cannibalizing a deliverable-serving artifact. Also saved as a cross-project user memory so future projects inherit the default.

**Expected consequence:** Claude will challenge proposed work — from either party — that can't pass the YAGNI test, and will name the anti-pattern explicitly. Overrides are allowed but get logged, which means the final write-up can honestly discuss trade-offs (including ones we made against our own rule). Net expectation: tighter scope adherence, more time on measurements and write-up, fewer speculative side projects.

**Revisit trigger:** If the guardrail is producing false positives (blocking work that's obviously needed) or if overrides start dominating the log (signal the rule is mis-calibrated), revisit. Also revisit if the project scope formally expands beyond the 4-hour take-home framing.

---

## D-004 [Setup] — Confirmed project sources (openclaw, Qwen3.5-0.8B, submission repo) — 2026-04-24

**Context:** Three open questions from project start — open-claw repo location, the exact identity of "Qwen 3.5 0.8B", and whether a submission GitHub remote existed — needed resolution before any Phase 1 work. User supplied concrete URLs; Claude verified each.

**Options considered:** No real alternatives — these are the sources the user is providing. The only prior uncertainty was whether they existed / matched the brief. The "options" here are Claude's prior hypotheses, which verification overturned.

**Decision:** Proceed with:
- **Agent:** `https://github.com/openclaw/openclaw` (public, MIT, **TypeScript**, highly active)
- **Model:** `Qwen/Qwen3.5-0.8B` on Hugging Face (800M params, Apache 2.0, Instruct post-trained, hybrid Gated DeltaNet + sparse MoE, multimodal with vision encoder, 262k native context, released Feb 2026)
- **Submission repo:** `https://github.com/cbeaulieu-gt/intel-open-claw-agent` (private, empty, admin access)

**Reasoning:** User confirmed all three as the authoritative sources for the take-home. Verification (GitHub API + HF page fetch) confirmed all three exist and are accessible. Claude's prior doubt about Qwen3.5-0.8B was based on training-data gaps, not genuine evidence of nonexistence — see correction below.

**Expected consequence:** Phase 1 work can begin against a known target. Two implications worth tracking into later decisions:
1. **Agent is TypeScript, not Python.** Brief says Python "preferred, any language acceptable" — so not a violation, but inference-engine integration (llama.cpp, Ollama, bindings, or separate inference server) becomes a design choice with different options than a Python agent would have.
2. **Model is multimodal with a vision encoder.** For a coding agent we only need text; the vision tower is dead weight. Potential optimization path for Phase 2 (text-only quantizations, strip vision weights) — not a commitment, a flag.

**Self-correction noted (for write-up):** In an earlier exchange Claude stated plainly that "Qwen 3.5 0.8B does not exist" — conflating "absent from my training data" with "does not exist in reality." The user pushed back, Claude verified via `huggingface.co`, and the model was confirmed real (released Feb 2026, after Claude's training cutoff). This is logged as a reminder that user-supplied artifact names should be *verified*, not *disputed from memory*, and as an honest trace for the Phase 3 write-up.

**Revisit trigger:** If either source URL changes or is superseded (e.g. openclaw renames, a Qwen3.5-0.8B text-only variant drops), log a new decision rather than silently switching.

---

## D-005 [Setup] — One-time exemption: initial commit pushed directly to `main` — 2026-04-24

**Context:** Global CLAUDE.md forbids committing or pushing directly to `main`; all work must go via feature branch + PR. However, the submission repo is brand-new and empty — there is no `main` yet to branch off, and no PR workflow can exist until `main` has a first commit.

**Options considered:**
- **A (chosen):** One-time exemption. The initial commit (this project's existing `CLAUDE.md`, decision log, brief PDF + extracted text, `.gitignore`) is pushed directly to `main` to bootstrap the repository. All subsequent changes follow the standard feature-branch + PR workflow.
- **B:** Push an empty commit to `main` via the GitHub web UI, then immediately create a feature branch for the first real commit. Rejected as ceremony — it adds two commits and an empty PR for no real benefit, and an initial empty commit provides nothing to branch-protect against either.
- **C:** Open a PR from a feature branch into a not-yet-existing `main`. Rejected as impossible — GitHub requires a base branch to merge into.

**Decision:** Make the initial commit directly on `main` and push. Log the exemption here. All subsequent commits go through feature branches + PRs, with no further exceptions.

**Reasoning:** The global rule exists to prevent *unreviewed changes* to a *working* trunk. Neither condition applies when the trunk does not yet exist. An empty-repo bootstrap commit is categorically different from day-to-day work on `main`. Logging the exemption here makes the deviation visible and auditable rather than silent.

**Expected consequence:** Repo is initialized with the current planning artifacts (CLAUDE.md, decisions D-001 through D-005, the brief) as the first commit. From commit #2 onward, the standard feature-branch workflow applies — including for adding the first source code / Phase 1 setup work.

**Revisit trigger:** N/A — this is a one-time exemption. Any future desire to push directly to `main` must be re-justified in a new decision entry.




