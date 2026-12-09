# Phase 5 — Character integration

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-5-character-integration).

## Prerequisite check

- [ ] Phase 4 exposes ranked recommendations and explanations. The user provides pictures as the robot’s design reference.

## Scope

Use the supplied pictures to create the animated character for the existing chat. Connect typed dialogue, recommendations, and feedback to the backend. Store feedback by session and activity ID.

## Acceptance checks

- [ ] The character greets the user and asks a brief follow-up only when useful.
- [ ] Recommendation cards show the title, estimated cost and duration, energy requirement, and match explanation.
- [ ] Submitting feedback stores it against the displayed activity. A changed preference can produce updated picks.
- [ ] Verify the robot’s appearance against the supplied pictures before visual sign-off.

## Definition of done

Demonstrate chat through feedback. Keep character visual sign-off pending until pictures are available.
