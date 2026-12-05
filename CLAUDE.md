# nodus-retry — Claude instructions

## What this is, and where it sits

Retry policies and an idempotency gate: `RetryPolicy` plus six named policies,
`execute_with_retry` / `execute_with_retry_async`, `is_retryable_error`, and the
`EffectStore` protocol with `InMemoryEffectStore` and the durable `SqliteEffectStore`
(0.2.0), `EffectRecord`, `compute_action_id`. Published to **PyPI** as `nodus-retry`.
Pure stdlib, no required dependencies.

It does **not** depend on `nodus-lang` and is **not** a registered dependent (not in
`tools/nodus_lang_dependents.json` in `C:\dev\Coding Language`). The dependency runs the
other way, and that makes this package's API part of the language's behaviour:

- **nodus-lang imports it through the optional `retry` extra** (`nodus-lang[retry]`,
  `nodus-retry>=0.1.0` in the language's `pyproject.toml`). The names it uses, all under
  `try/except ImportError`:
  - `src/nodus/builtins/retry_module.py`: `execute_with_retry`, `RetryPolicy` and the
    `nodus_retry.policy` module. It calls `execute_with_retry(fn, policy=...)` and builds
    `RetryPolicy(max_attempts=, backoff_ms=, exponential_backoff=,
    high_risk_immediate_fail=)` from a `.nd` map.
  - `src/nodus/builtins/effects_module.py`: `nodus_retry.effect.compute_action_id`.
  - `src/nodus/vm/vm.py`: `nodus_retry.effect.InMemoryEffectStore`, the VM's default
    effect store.
  - `src/nodus/cli/doctor.py` reports whether `nodus_retry` is importable.
- **nodus-sdk declares it as a required dependency** and calls
  `execute_with_retry(_do_send, policy=...)` in `nodus_sdk/bridges/webhook.py`.
- `C:\dev\claw` also declares `nodus-retry>=0.1.0`.

## Running and testing

```powershell
cd C:\dev\nodus-retry
& "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest -q
```

**There is no CI in this repo**: a local run is the only check before merge. Ruff is not
configured and runs nowhere; `ruff check .` currently reports unused imports in `tests/`.

**Then run the language's tests that use this package**, from the language repo, because
this suite cannot see a break there:

```powershell
cd "C:\dev\Coding Language"
PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest -q tests/test_retry_cb_stdlib.py tests/test_effects.py
```

The language's `.venv` has this package installed editable, so those tests run against
your working tree. **nodus-lang's own CI does not install nodus-retry** (it is not in the
language's `requirements.txt`), and its retry tests `importorskip("nodus_retry")`, so a
break here shows up in the language's CI as skips, not failures. A local run is the only
place the two are tested together.

## Rules

- **Every upper-case `RetryPolicy` constant in `nodus_retry/policy.py` is reachable from
  `.nd` code.** Since nodus-lang #1111, `retry.call(f, {"name": "..."})` builds its table
  of named policies from `vars(nodus_retry.policy)` (upper-case, not `_`-prefixed,
  `isinstance(..., RetryPolicy)`), looked up case-insensitively. Adding such a constant
  adds a policy name to the language; renaming or removing one breaks `.nd` scripts that
  name it. Treat those constants as public API, versioned accordingly.
- **`resolve_retry_policy` is keyword-only and takes an execution type**
  (`"flow"`/`"agent"`/`"job"`/`"nodus"`), not a policy name. nodus-lang called it as
  `resolve_retry_policy(name.upper())` and every named policy failed with a `TypeError`
  until #1111 in the language repo.
- `RetryPolicy` is a frozen dataclass; do not mutate the named policies.
- `EffectStore` is a `@runtime_checkable` Protocol: a new store satisfies it by
  structure. `SqliteEffectStore` commits on every write, so a completed effect is durable
  before `complete()` returns; keep that if you touch it.
- `is_retryable_error` stays conservative (CONTRIBUTING.md).

## Version: one place

`pyproject.toml` (`version =`). There is no `__version__` and no test pins it. `README.md`
and `llms.txt` carry a status line naming the version; update them when releasing.

**`pip show nodus-retry` in the language's `.venv` reports the version the editable
install was made at, not the one in `pyproject.toml`**: the metadata is written at install
time. Re-run `python -m pip install -e . --no-deps` after a bump if anything reads
`importlib.metadata.version("nodus-retry")`.

## Release

Published on PyPI by hand; no tags or GitHub releases exist for past versions.

1. `CHANGELOG.md` `[Unreleased]` → `[X.Y.Z] — date`; bump `pyproject.toml`.
2. Run this suite and the language's retry tests above. PR to `main` and merge it (`main`
   requires a PR).
3. Clear `dist/` (it holds older builds), then `python -m build` from a clean tree and
   `python -m twine check dist/*`.
4. `python -m twine upload dist/nodus_retry-X.Y.Z*`. The account-scoped token lives in
   `~/.pypirc`. **Never write a token into any file in any repo.**
5. Tag `vX.Y.Z` and create the GitHub release **only after** the upload succeeds.
6. Confirm with `python -m pip install nodus-retry==X.Y.Z` in a fresh venv. PyPI's JSON API
   and simple index lag for minutes after an upload; that is not a failed upload.

## Repo mechanics

- **Default branch is `main`**, and merging requires a PR. Branch, PR, the user merges.
- Commit with the `Co-Authored-By: Claude <model you are running> <noreply@anthropic.com>`
  trailer.
- A commit or PR body with `fix`/`close`/`resolve` before `#N` closes issue N on merge, even
  after "not". Only use them for issues the change resolves. Issue numbers from the language
  repo (like #1111 above) are not this repo's issues: a bare `#N` here links to this repo.
  Write `Masterplanner25/Nodus#N`, and keep the keywords away from it too, since GitHub
  closes cross-repo references the same way.
- `CHANGELOG.md` entries go in `[Unreleased]` in the same PR as the change.
- `Session Handoff Summary.md` at the root is gitignored: local notes on where work
  stopped, never committed.
- Write files containing backslashes with the editor tools, not shell heredocs.
