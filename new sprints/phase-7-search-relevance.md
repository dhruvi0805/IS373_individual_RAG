# Sprint 7 — Search relevance and skill-building intent

## Prerequisite checks

- [ ] The local Docker app can retrieve activities through Ollama embeddings and sqlite-vec. Record the active pool and current model tags before changing retrieval.
- [ ] Reproduce the ranking for “creative and want to learn a new skill” in fresh sessions and after “boba” or “moving my body.” Save the top activity IDs and scores for comparison.
- [ ] Review the active catalog for activities that teach or practice a specific skill. Verify which are creative and beginner-friendly using their descriptions.

## Scope

Use the current message on its own when it expresses a complete request or changes the topic. Reuse prior activity intent and compatible constraints for dependent follow-ups such as “something cheaper.” Let new explicit instructions override prior ones.

When the user explicitly asks to learn or practice a skill, require verified skill-building metadata. Treat creative interest as a preference unless the user says it is mandatory. Prioritize introductory activities for requests about trying something new. Use verified activity attributes to describe those picks. Determining whether a user has already tried them is outside this sprint.

Keep local Ollama embeddings, sqlite-vec, cosine ordering among eligible records, catalog-grounded explanations, and the 12-result cap. Return fewer places when the eligible pool is smaller. Show a clear empty state when no activity fits the request.

## Acceptance checks

- [ ] “Creative and want to learn a new skill” prioritizes verified learning activities such as wheel throwing, origami, or card magic. Food, ordinary walks, and casual games without a taught skill do not appear.
- [ ] The same creative request returns the same ordered activity IDs in a fresh session, after “boba,” and after “moving my body,” given the same applicable filters.
- [ ] “Moving my body” after “boba” returns movement-focused picks ahead of food.
- [ ] “Something cheaper” retains the previous activity intent and lowers the price relative to the preceding pick. If no cheaper activity fits, the app explains that outcome.
- [ ] A creative skill-building query still honors explicit cost, duration, and setting limits. One, several, or zero eligible records produce the corresponding number of picks up to 12.
- [ ] An introductory activity is described using its catalog facts. The response avoids claiming it is new to the user.

## Definition of done

- [ ] Save before-and-after results for the topic-switch, follow-up, and skill-building cases.
- [ ] Verify the local vending-machine flow, including ordering, explanations, and the empty state. Record any remaining catalog gaps or ambiguous phrases.
