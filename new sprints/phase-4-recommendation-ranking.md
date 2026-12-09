# Phase 4 — Recommendation ranking

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-4-recommendation-ranking).

## Prerequisite check

- [ ] Phase 3 supplies candidate IDs and scores, with cost and duration ranges available from Phase 2.

## Scope

Apply explicit hard budget and duration limits, then rank by similarity and compatibility with mood, benefits, energy, and social preferences. Select up to two and pass their recorded attributes to Ollama for explanations.

## Acceptance checks

- [ ] An over-budget or over-time record is excluded even if it has the highest similarity. A $0 limit selects free activities only.
- [ ] One or zero eligible matches produces one or zero recommendations with a clear reason.
- [ ] Explanations use the selected IDs and supported attributes. Record the scoring weights and tie-break rule.

## Definition of done

The same inputs reproduce the selection, and every explanation can be traced to the matching activity.
