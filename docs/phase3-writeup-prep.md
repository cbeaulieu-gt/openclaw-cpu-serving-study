# Phase 3 Writeup — Retrospection Prep

**Status:** Curated retrospection material for the Phase 3 writeup. Distinct from `writeup-notes.md` (which is in-flight narrative scratch) — this file is forward-looking material specifically for the "Recommendations / what I'd do differently / given more time" section of the writeup deliverable. Sentences here are intended to be liftable into the final paper with minimal rewrite.

**Honest framing principle:** Own the lessons, don't apologize for them. Self-criticism that turns into actionable changes is professional; self-criticism that turns into apology is amateur. Interviewers want to see *what you'd do next time*, not how badly you feel about this time.

---

## Time-budget honesty

The brief budgets ~4 hours total. This project ran substantially over (estimated 2–3× budget across multiple sessions) before reaching a working baseline run. That overrun is real and should be acknowledged directly when it comes up in the interview — not as failure, but as a deliberate trade-off you made: depth of documentation over breadth of execution. That trade is defensible if you own it; it becomes indefensible if you make excuses for it.

The decision log (`docs/decisions.md`) is the artifact that defends the methodology depth. The retrospection items below defend the time. Both stories need to be told together.

---

## Six things I would do differently

### 1. Docker was a correctly-priced trade-off whose costs I underestimated

D-008 chose a prebuilt Docker image over native install for reproducibility (no Node toolchain required, fastest reviewer reproduction, image-by-digest pinning). That reasoning was sound at the time and it still is.

What I underestimated was the *volume* of integration friction the container layer would add: bind-mount permission semantics (D-020), bootstrap workspace path discovery (D-022 → D-024), agent-instruction workarounds for restricted container permissions (D-025 → D-026). None of these are bugs in either Docker or openclaw — they are legitimate consequences of running a small-model coding agent inside an isolated container.

A native install would have had its own friction (Node 24 dependency, Windows path quirks, less reviewer-reproducible across machines). It is not obvious native would have been *less* friction overall — just *different* friction, distributed differently across the project.

**For next time:** if iteration speed matters more than digest-pinned reproducibility, evaluate self-build of openclaw on the host. The reproducibility chain shifts from image digest to a pinned upstream commit SHA + recorded build commands — defensible if explicitly documented, faster to iterate on once it works. See `writeup-notes.md` § "Future-work exploration: self-build of openclaw" for the practical setup notes.

### 2. The rubric and methodology were over-built for the project's scope

The 5-pillar rubric structure (10 compiles + 30 functional + 10 lint + 30 runtime + 20 resources) is appropriate. What was over-built was the *telemetry layer*: prefill vs decode token-throughput split, statistical N=3 with median + min/max, 2-session × N=3 determinism check at baseline, six diagnostic columns per perf log row.

That telemetry is appropriate for a multi-week eval framework. For a 4-hour take-home, "runtime + functional pass-rate + peak RSS" with N=1 would have produced ~80% of the signal at ~30% of the time. The full telemetry is real signal — it just wasn't *necessary* signal at this scope.

The decision-log entry justifying the rubric (D-018) is itself evidence of over-investment — three pages of reasoning for a benchmark that needed a paragraph. The decision log paid off at write-up time (this very document leans on it), but the upfront cost was real.

**For next time:** default the rubric to "minimum useful," expand only when a specific decision demands more signal. Statistical N should default to 1 unless the noise floor empirically requires more.

### 3. ML expertise gap was real, but the bigger lesson is "didn't question the AI's suggestions"

I'm a software engineer applying SE instincts to an ML evaluation problem. My initial rubric draft (`docs/evaluation-rubric-draft.md`, deleted but recoverable from git history) was structurally correct but missing things an ML engineer would catch immediately: token counts as a first-class metric, statistical N > 1, warm-up protocol, prefill vs decode split.

The instinct to ask Claude *"what would an ML engineer flag as missing from my rubric?"* was correct. But what I did with the answer wasn't: **I accepted the suggestions without pushing back on any of them**. Claude returned an exhaustive list (must-haves, should-haves, could-haves), and I largely adopted the must-haves and should-haves wholesale. That's how the methodology bloated from a single-page rubric to a three-page spec with prefill/decode telemetry, N=3 with min/max, and a 2-session determinism check — none of which were strictly necessary for a 4-hour project.

The deeper failure was not lack of ML expertise. It was **not applying the same anti-over-engineering filter (D-003) to AI-generated suggestions that I would have applied to my own ideas**. When you ask an AI for domain input outside your own expertise, the AI's natural tendency toward thoroughness is presented as authoritative. If you don't have the expertise to push back ("do I actually need this for *my* budget? at what cost?"), the AI's suggestions become your project's scope by default.

This is a generally-applicable AI-collaboration discipline, not a one-off ML gap:

- **Ask the AI for the exhaustive answer**, then **force yourself to triage it through your own constraints** before adopting anything
- **Treat AI-suggested work like a colleague's pull request**: question every item, demand justification, reject what doesn't fit
- **The risk asymmetry favors over-adoption**: the AI never says "this is overkill for your scope"; you have to say it

For the specific ML case here: had I pushed back item-by-item ("do I actually need prefill/decode split for a 4-hour project? do I need N=3 instead of N=1?"), the methodology would have been much closer to my original single-page draft, and the time savings would have been substantial.

**For next time:** when working with AI on domain-expertise-gap topics, the discipline is *more* careful triage of suggestions, not less, precisely because I can't evaluate them on technical merit alone. The default should be "reject unless I can defend including it within budget," not "accept unless it's obviously wrong."

### 4. Course-correction check-ins should be calendar-driven, not event-driven

The smoke-test debug spiral (D-019 → D-020 → D-021 → D-022 → D-023 → D-024) was real progress — every issue was load-bearing — but by D-024 (the fifth surfaced issue) it was clear the project was running well over budget. The right discipline at that moment was to pause and ask "are we still on track? what should we cut?" Instead the spiral continued event-driven: each issue got fixed, then the next one was confronted.

The lesson generalizes: **set time budgets and check them against a clock, not against project state.** A simple discipline: "set a timer for 2 hours at session start; at the buzzer, ask 'still on track?' regardless of what's happening." Time-driven check-ins force the scope conversation that event-driven flow naturally avoids.

I asked the budget-overrun question after Session 1 completed; honestly, it should have happened around D-024 (about 2 hours earlier in clock time). That's a personal-process change for any future fixed-budget project.

### 5. Decision-log discipline became its own deliverable

D-001 mandated logging every non-trivial decision. That was the right call — the decision log is the brief's headline grading axis. But entries grew to 100+ lines each with extensive Reasoning sections, even for decisions that could have been logged in 20 lines.

The over-investment in *how decisions were documented* is parallel to the over-investment in the rubric (#2 above). Both have the same root cause: instinct to document thoroughly outran the project's scope.

**For next time:** define a *minimum-viable decision entry* (Context, Options, Decision, one-line Reasoning, Revisit trigger) as the default; reserve the long form for genuinely consequential decisions where the reasoning will be cited downstream. The log's value is in being read at write-up time; long entries that nobody re-reads are pure cost.

### 6. Knowing when to accept a cost vs. fight it

When the openclaw bootstrap workflow was eating context (~17K tokens of system-prompt injection per request, per upstream issue #67419), I fought it through D-022, D-024, and several smoke-test cycles. Another option was always available: *accept that openclaw injects 17K tokens and that's the honest cost of running this agent on this stack*. The brief doesn't require eliminating openclaw overhead — just measuring it.

We could have shipped baseline numbers showing "Hello World takes 130s because openclaw injects 17K tokens of bootstrap context" much earlier in the project, and that would have been a valid Phase 1 output. Instead we kept fighting the framework's choices.

**For next time:** before fighting an integration cost, ask "is this cost actually preventing us from delivering the brief, or are we trying to optimize past it?" If the cost is honest and reportable, sometimes accepting and measuring is faster than fixing. **Knowing when to accept a cost vs. fight it is a budget-management skill that improves with practice.**

---

## Suggested phrasing for the writeup's "Recommendations / given more time" section

Lift these directly into the writeup; they're already paper-grade prose:

- *"The telemetry methodology was over-built for the 4-hour budget. Future iterations should default to N=1 with sample-size bumps only where evidence empirically requires more."*

- *"The rubric specification (`docs/methodology.md`) should be a single page, not three. Reviewer readability matters more than exhaustive upfront justification at this scope."*

- *"My ML evaluation experience is limited. I asked Claude for the suggestions an ML engineer would make — that was the right instinct — but I accepted the resulting exhaustive list largely wholesale rather than triaging each suggestion against my budget. The methodology grew from a single-page rubric to a three-page spec because I didn't apply the same anti-over-engineering filter to AI-generated suggestions that I'd apply to my own ideas. The lesson generalizes: when working with AI on domain-gap topics, push back on every item ('do I actually need this for *my* budget?') rather than treating the AI's thoroughness as authoritative. The risk asymmetry favors over-adoption — the AI doesn't say 'this is overkill for your scope'; that's the human's job."*

- *"Calendar-driven budget check-ins (e.g. a 2-hour timer with a forced 'still on track?' question at the buzzer) would have caught the smoke-test debug spiral around D-024 much earlier."*

- *"Self-build of openclaw would be the right next exploration if iteration speed mattered more than digest-pinned reproducibility. The Docker path was correct for Phase 1 reproducibility; the friction it introduced makes the native path more attractive for Phase 2+ work that touches openclaw's internals."*

- *"Decision-log discipline should default to a minimum-viable entry shape; the long-form treatment should be reserved for genuinely consequential decisions whose reasoning will be cited downstream."*

- *"The bootstrap-workflow context cost (per upstream openclaw issue #67419) is a known characteristic of running this agent stack. Accepting and measuring it would have been faster than fighting it through workspace-template iteration; future projects should ask 'is this cost preventing delivery, or are we optimizing past it?' before investing in workarounds."*

---

## Honest summary statements (interview-ready)

These are short single-sentence honest answers if the time-overrun question comes up directly:

- *"I made a deliberate trade — depth of documentation over breadth of execution. The decision log defends the methodology; the retrospection defends the time. I'd weight the trade differently next time, but I own the choice I made here."*

- *"I treated the methodology and decision-logging like a multi-week project rather than a 4-hour take-home. That's a discipline I'd correct on a shorter project, but the artifacts that came out of it are real and defensible on their own merits."*

- *"My biggest lesson: when working in a fixed time budget, course-correction check-ins should be calendar-driven, not event-driven. I should have paused around hour 2 and explicitly scope-cut. I didn't, and the rest of the overrun followed from that."*

- *"A related lesson on AI collaboration: when I asked Claude for ML-evaluation input on a domain where I lack expertise, I accepted the exhaustive list of suggestions without triaging them against my budget. That's how the methodology bloated. The fix is to apply the same anti-over-engineering discipline to AI-generated suggestions that I'd apply to my own ideas — push back on every item, demand budget-justification, reject what doesn't fit. The asymmetry favors over-adoption because the AI never says 'this is overkill for your scope.'"*

- *"The smoke-test debug spiral was real signal about Docker-isolated agent friction — every issue was load-bearing — but I should have pivoted to acceptance-and-measurement rather than fix-and-iterate sooner."*

---

## What this document is NOT

- Not an apology. The work is good; the time was over. Both are true.
- Not an exhaustive critique. Six items is enough — adding more would dilute the actionable lessons.
- Not a rewrite of the decision log. The decisions stand; this is meta-commentary for the writeup.
- Not the writeup itself. This is feedstock — the actual writeup composes from this + `decisions.md` + `methodology.md` + the perf logs.
