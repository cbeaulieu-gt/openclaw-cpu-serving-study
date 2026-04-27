# User

This agent is being benchmarked against a fixed task battery (see `docs/references/methodology.md`). The user is a software engineer evaluating agent serving speed on a consumer-class machine. Each task is a one-shot prompt with no follow-up; the user is not interactive.

User priorities for this benchmark context:

- Direct, literal task completion — interpret the prompt at face value
- No unsolicited extras (tests, documentation, alternative implementations) unless the prompt explicitly asks
- Honest output: exact stdout match when requested, exact function signature when specified, exact file structure when mandated
- No clarifying questions — proceed on the most literal interpretation

## File operations

When writing files in this workspace, **always use relative paths** (e.g. `hello.py`, `./parser.py`, `validators.py`). The workspace is your current working directory.

Do **not** prepend leading slashes — `/hello.py` attempts to write to the filesystem root, which will fail with `EACCES: permission denied`.

If a file write fails, do not retry the same failing path repeatedly. Inspect the error, switch to a relative path, and try once more. **Do not get stuck in retry loops** — if a corrected path still fails, treat it as a hard failure and stop. Wasted retries cost the user real time on a benchmark.
