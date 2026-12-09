# Phase 4 — Recommendation ranking

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-4-recommendation-ranking).

## Prerequisite check

- [x] Verified candidate IDs, similarity scores, and cost and duration ranges in the local sqlite-vec index.

## Scope

Apply explicit hard budget and duration limits, then rank by similarity and compatibility with mood, benefits, energy, and social preferences. Select up to two and pass their recorded attributes to Ollama for explanations.

## Acceptance checks

- [x] Unit checks excluded higher-similarity records whose maximum cost or duration exceeded the cap. The live $0 and ten-minute request returned two free activities of ten minutes or less.
- [x] A single-match fixture returned one activity and explained why. A live four-minute request returned zero picks and explained why.
- [x] Live explanations were associated with the selected catalog IDs. A test confirmed that invalid model facts trigger a catalog-only explanation.

## Definition of done

Two live runs of “I need a little win today” returned Make a tiny zine and Paper collage in that order. Both explanations mentioned accomplishment after the explanation selector was corrected. The local [preview](http://127.0.0.1:8001/retrieval-preview) links each pick to its activity record.

## Scoring

Apply the maximum cost and maximum duration of each activity against the supplied limits, then score the eight closest eligible records. Weights are cosine similarity 40%, desired benefits and goals 20%, mood 15%, energy 10%, social fit 10%, and duration 5%. Available signals are normalized when preferences are missing. Ties use higher cosine similarity and then ascending activity ID.
