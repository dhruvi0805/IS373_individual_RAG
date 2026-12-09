# Sprint 8 — Edit Preferences dialogue and sidebar

## Prerequisite checks

- [ ] Identify how the current search records its applied moods, time, budget, and distance. Verify that the editor can hydrate from those applied values, including cleared limits and a $0 budget.
- [ ] Confirm the recommendation response exposes the ordered picks and robot explanations needed by the dialogue.
- [ ] Verify Sprint 7 can distinguish a follow-up from a topic change before wiring continued dialogue to search.

## Scope

Replace the Edit Preferences content with a dialogue box and remove “Your Currency.” Show the user's messages on the right. Show the robot's responses and its top two available recommendations on the left, in search rank order. Provide a text composer so the user can add details and continue the conversation.

Move all preference controls into a right-hand sidebar, stacked vertically in this order:

1. **Mood** — Multi-select chips. Preselect every supported mood applied from the user's message and any moods already selected manually. Allow the user to select or unselect each mood. Changes refine the search.
2. **Time** — Dropdown initialized to the applied time limit or range. Include an “Any time” option to clear it.
3. **Budget** — Dropdown initialized to the applied budget or range. Distinguish “Free” ($0) from “Any budget.”
4. **Distance** — Dropdown initialized to the applied distance limit. Include “Anywhere” to clear it and retain the current distance reference point.

Keep one set of applied preferences for chat and the sidebar. An explicitly stated change in chat updates its corresponding control. A sidebar change overrides the prior value for that field. Other applied fields stay in place. Keep custom values selectable when an applied value falls outside the presets.

## Acceptance checks

- [ ] Clicking **Edit preferences** opens the dialogue and sidebar. The dialogue has right-aligned user messages and left-aligned robot responses with up to two ranked picks. The controls appear only in the sidebar in the specified order.
- [ ] Open the editor after a search with two recognized moods, 20 minutes, $0, and a three-mile limit. Both mood chips are selected, and the dropdowns show the exact applied values.
- [ ] Deselect a mood and change time, budget, and distance. The next search uses the updated values. Clearing budget with **Any budget** removes the cap, while **Free** applies $0.
- [ ] Send a follow-up such as “I only have 10 minutes now.” The message appears on the right, Time updates to 10 minutes, and the robot responds on the left with refreshed picks. Other applied controls retain their values.
- [ ] If a request returns one or zero eligible activities, the robot shows one or zero picks and provides the corresponding explanation. A slow earlier response cannot replace the result of a later edit or message.
- [ ] Closing and reopening the editor within the same session restores the conversation and the latest applied values. The composer, mood chips, dropdowns, and exit control are keyboard accessible.

## Definition of done

- [ ] Verify the dialogue and sidebar on desktop and a narrow viewport, with each control reachable and usable.
- [ ] Demonstrate a complete local flow from a vending-machine search through a sidebar refinement and a typed follow-up. Record the applied filters and resulting picks.

## Local verification

- The browser replay started with Creative and Playful selected, a 20-minute limit, Free, and three miles. The dialogue showed Reverse charades and Two-person sketch swap in rank order.
- Deselecting Creative, clearing the budget, and sending “I only have 10 minutes now” kept Playful and the three-mile distance. Reopening the editor preserved those controls and the transcript.
- The sidebar stacks beneath the dialogue at phone width. The independent Sprint 7 skill-building rules remain separate from this editor.
