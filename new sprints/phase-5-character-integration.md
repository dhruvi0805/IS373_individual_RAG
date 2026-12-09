# Phase 5 — Character integration

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-5-character-integration).

## Prerequisite check

- [x] Phase 4 exposes ranked recommendations and explanations.
- [x] Received the robot references and saved the [six-view turnaround](../evidence/dopamenu-robot-turnaround.png).

## Scope

Use the supplied pictures to create the animated character for the existing chat. Connect typed dialogue, recommendations, and feedback to the backend. Store feedback by session and activity ID.

## Acceptance checks

- [x] The existing touchscreen greets the user and prompts for a direction when the message is too vague. A message with enough context goes directly to ranked picks.
- [x] Vending-machine picks show the activity title, estimated cost and duration, energy requirement, and catalog-grounded explanation.
- [x] A live local run verified that feedback was stored by session and activity ID, a subsequent vote updated the row, and a mismatched session was rejected. Changing the budget to $0 and time to ten minutes returned different picks.
- [x] The integrated 2D sprite uses the turnaround's ivory shell, muted sage trim, paired ear nubs, dark faceplate, and mint expression.

## Definition of done

The local [vending machine](http://127.0.0.1:8001/) runs typed dialogue through ranking, feedback, and signed dispensing. The animated robot appears for the greeting, follow-up, processing state, and ranked activity explanation. Its hover animation respects reduced-motion preferences. The six-view sheet is the design reference for the sprite. The existing Surprise me flow still fills 12 slots.
