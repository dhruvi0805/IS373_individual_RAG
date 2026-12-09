# Phase 3 — Vector retrieval

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-3-vector-retrieval).

## Prerequisite check

- [ ] Phase 2 has queryable activity vectors and Phase 1 provides local generation.

## Scope

Extract mood, energy, goals, social preferences, and supplied constraints from dialogue. Embed the combined needs and retrieve about 5–10 candidates from sqlite-vec with cosine similarity.

## Acceptance checks

- [ ] A paraphrase such as “I need a little win” retrieves an activity associated with accomplishment.
- [ ] Omitted budget or time stays unset. Activity and query vectors use the same embedding model.
- [ ] Retrieved IDs and similarity scores resolve to real catalog records.

## Definition of done

Save representative retrieval results independently of generated explanations.
