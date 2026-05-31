# Contributing to nodus-retry

## Setup

```bash
git clone https://github.com/Masterplanner25/nodus-retry.git
cd nodus-retry
pip install -e ".[dev]"
```

## Running tests

```bash
pytest tests/ -q
```

## Code style

- Python 3.11+
- No required external dependencies (stdlib only)
- `EffectStore` is a `@runtime_checkable` Protocol — new backends satisfy
  it by structure, not inheritance
- Named policies are frozen dataclasses — do not mutate them
- `is_retryable_error` must remain conservative: false negatives (retrying
  a non-retryable error) are worse than false positives

## Submitting changes

1. Fork the repo and create a branch from `main`
2. Add tests for any new behaviour
3. Ensure `pytest tests/ -q` passes
4. Open a pull request with a description of what changes and why
