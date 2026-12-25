# Testing Strategy

## What exists

The tests in `tests/` use `unittest` and cover levels 1 to 3 below without separate folders. Run them all, or one module:

```bash
python -m unittest discover -s tests -v
python -m unittest tests.test_graph -v
```

They do not need the internet. Some tests render pages and need Chromium (`python -m playwright install chromium`); the test with a real Obscura is skipped when it is not installed. Level 4, benchmarks, and load tests are targets.

## Test pyramid

1. **Unit tests** — per-module, mocked dependencies. See [UNIT_TESTS.md](UNIT_TESTS.md).
2. **Integration tests** — real store connections, mocked external targets. See [INTEGRATION_TESTS.md](INTEGRATION_TESTS.md).
3. **System tests** — full pipeline against a controlled test-fixture website. See [SYSTEM_TESTS.md](SYSTEM_TESTS.md).
4. **End-to-end tests** — real API calls against real (or near-real) targets in staging (not implemented). See [E2E_TESTS.md](E2E_TESTS.md).

## Special test categories
- **Benchmarks** for latency/cost per mode — see [BENCHMARKS.md](BENCHMARKS.md) and [PERFORMANCE_TARGETS.md](PERFORMANCE_TARGETS.md).
- **Load tests** for scaling/capacity validation — see [LOAD_TESTS.md](LOAD_TESTS.md).

## Definition of "tested enough to ship"
See [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md), [DONE_DEFINITION.md](DONE_DEFINITION.md), and [QUALITY_GATES.md](QUALITY_GATES.md).
