# Phase 2 — Activity dataset

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-2-activity-dataset).

## Prerequisite check

- [x] Verified sqlite-vec v0.1.9 and Ollama `all-minilm` in the local Compose stack.

## Scope

Curate 20–40 records with stable IDs, descriptions, benefits, moods, goals, energy, social level, estimated cost and duration, and environment. Generate embedding text and store each vector with its activity ID.

## Acceptance checks

- [x] Verified 28 catalog-linked records with ordered cost and time ranges and one 384-dimensional vector per ID. A sqlite-vec cosine query returned the expected activity ID.
- [x] An unchanged re-import embedded zero records. Editing ACT-01 in an isolated database and seed copy updated exactly one vector.

## Definition of done

The seed dataset and repeatable import are ready for retrieval. The separate prototype tables coexist with all 83 existing catalog records.
