# Phase 2 — Activity dataset

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-2-activity-dataset).

## Prerequisite check

- [ ] Phase 1 provides SQLite, sqlite-vec, and the selected Ollama embedding model.

## Scope

Curate 20–40 records with stable IDs, descriptions, benefits, moods, goals, energy, social level, estimated cost and duration, and environment. Generate embedding text and store each vector with its activity ID.

## Acceptance checks

- [ ] Every record has a valid ID, ordered cost and time ranges, and a vector with the configured dimensions.
- [ ] Re-importing unchanged records adds no duplicates. A meaningful activity edit updates its corresponding vector.

## Definition of done

The seed dataset and repeatable import are ready for retrieval.
