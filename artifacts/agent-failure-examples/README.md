# Agent Failure Examples

Preserved verbatim copies of agent submission code that exhibits notable failure modes. These are **concrete empirical evidence** for the methodology / process-learning sections of the Phase 3 write-up. The originals live (transiently) under `submissions/<task>/<session-run>/`, which is gitignored — preserving them here ensures the evidence survives across worktree cleanups.

Each file in this directory is the **agent's actual output** with no modifications. Filenames encode `<task>-<iteration>-<run-id>-<failure-mode>_<original-filename>` for at-a-glance categorization.

## Index

### `t2-iter-1-r2-infinite-loop_two_sum.py`

**When:** Phase 2 Iter-1 first attempt (Q4_K_M weights, f16 KV), session 1, run 2.
**Task:** T2 — implement `two_sum(nums, target)` with the contract from `tasks/t2.txt`.
**Failure mode:** Infinite loop in `while left < len(nums)`. The loop's increment branch grows `right` unbounded (it never increments `left`), so the termination condition never trips.
**Triggered:** Issue #10 — pytest hung indefinitely trying to execute this submission, which surfaced the harness's missing subprocess timeouts on `_run_pytest` and `_run_ruff`.
**Two combined bugs:**

1. **`current_sum = left + right`** — sums the **indices**, not the values at those indices. Should be `nums[left] + nums[right]`. Pattern-matches a "two pointer" template but misuses what the pointers point at.
2. **`right += 1` in the `else` branch** — increments the right pointer when the (incorrectly-computed) sum is too large. Combined with bug 1, this means `right` grows past `len(nums) - 1` while `left` never moves. The `while left < len(nums)` condition never trips.

**Trace** (`nums=[2,7,1,8,9,6,1,5,2]`, `target=7`):
- `left=0`, `right=8` → `current_sum = 0 + 8 = 8 > 7` → `right += 1` (`right=9`)
- `left=0`, `right=9` → `current_sum = 0 + 9 = 9 > 7` → `right += 1` (`right=10`)
- ... `right` grows forever, `left` stays at 0, loop never exits

**Why this matters for the write-up:** small models pattern-match across structurally-similar templates without precise reasoning about what each variable represents. The agent "knew" the two-pointer approach exists, but didn't reason about whether its loop bound was actually a termination guarantee for the increment pattern it wrote. The mistake is *plausible* — the code looks like a two-pointer solution at a glance — which is why it's a concrete example of the model's stochastic API/algorithm-confusion failure mode that the project's noise floor reflects.

**Harness response after Issue #10 fix:** pytest is killed at `PYTEST_TIMEOUT_S = 120` seconds; the run is scored as 0 tests passed; the sweep continues to the next run. Without the fix (which is what hit during the iter-1 first attempt), the harness hung for 30+ minutes consuming ~520 CPU seconds before the user manually exited.

## How to add examples

When a future iter or baseline session surfaces another distinctive failure mode worth preserving:

1. Copy the agent's file from `submissions/<task>/<session-run>/` to this directory.
2. Rename to `<task>-<iteration>-<run-id>-<short-failure-tag>_<original-filename>`.
3. Append a section to this README documenting the trace, the failure mode, the harness response, and why it matters for the write-up.
4. Commit alongside the decision entry that cites it.
