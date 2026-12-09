# Phase 6 — Testing and evaluation

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-6-testing-and-evaluation).

## Prerequisite check

- [ ] Phases 1–5 are available for end-to-end testing. Assemble scenarios with expected activities before running them.

## Scope

Evaluate retrieval, constraint handling, top picks, explanations, stage timing, and whether feedback can affect later ranking.

## Acceptance checks

- [ ] Cover differing moods, budgets, energy and social preferences, missing limits, and zero eligible matches.
- [ ] Compare retrieved candidates and final picks against expected matches. Verify explanations against the SQLite records.
- [ ] Run the Docker stack locally and record actual retrieval and generation times, failures, and any blocked checks.

## Definition of done

Save reproducible steps and measured results for the prototype.
