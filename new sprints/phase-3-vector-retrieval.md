# Phase 3 — Vector retrieval

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-3-vector-retrieval).

## Prerequisite check

- [x] Verified the local Compose stack with 28 activity vectors, sqlite-vec, and `qwen2.5:0.5b`.

## Scope

Extract mood, energy, goals, social preferences, and supplied constraints from dialogue. Embed the combined needs and retrieve about 5–10 candidates from sqlite-vec with cosine similarity.

## Acceptance checks

- [x] “I need a little win today” extracted accomplishment and retrieved Make a tiny zine and Paper collage among the top eight.
- [x] Omitted budget and time stayed unset. The explicit $15, free, 30-minute, and 90-minute examples were captured. The index and queries used `all-minilm` with 384 dimensions.
- [x] All four scenarios returned eight distinct IDs in descending cosine similarity. Every ID resolved to a catalog record with a matching title.

## Definition of done

Local preview at [/retrieval-preview](http://127.0.0.1:8001/retrieval-preview). The existing vending-machine browse route passed its paper collage smoke check, and all eight existing Python tests passed.

## Observed results

- “I need a little win today.” The top candidate was No-screen puzzle circuit (0.318160). Two accomplishment-tagged activities appeared lower in the list.
- “I am exhausted and want to make something on my own. I have $15 and 30 minutes.” Extracted low energy and solo preference. Make a tiny zine ranked first (0.472337).
- “I have 1 hour and 30 minutes, want to meet up with friends, and need a challenge.” Extracted 90 minutes and group preference. Mystery-object interviews ranked first (0.516968).
- “I am restless and want to do something free outdoors.” Extracted a $0 budget and retrieved New-turn walk first (0.511609). Paid candidates still appeared because hard filtering is Phase 4.

The revised prompt and source-text checks removed unsupported energy and social values in these scenarios. The model can still put a goal word such as “challenge” in the mood field. Numeric limit capture currently recognizes numeric amounts with dollar or time units and common free-rather-than-paid phrasing.
