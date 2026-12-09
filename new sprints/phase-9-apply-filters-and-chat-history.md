# Sprint 9 — Apply filters and preserve chat history

## Prerequisite checks

- [ ] Verify the Sprint 8 editor loads the applied preferences and displays the existing conversation.
- [ ] Identify the current recommendation request and vending-machine pan so both submission paths can reuse them.

## Scope

- Add a green **Apply filters** button at the bottom of the right sidebar. Track draft selections separately from the preferences used for the current shelf. Disable the button while the values match, including after the user reverts all edits. Enable it when any mood, time, budget, or distance value has changed. Compare mood selections as a set, and keep **Free** distinct from **Any budget**.
- Generate recommendations only when the user presses **Apply filters** or sends a nonempty chat message. Clicking controls, opening the editor, and typing without sending leave the current recommendations in place. If the user sends chat while sidebar edits are pending, apply those edits with the message in one request. Any field explicitly changed in the message takes precedence over its draft selection.
- Once a response is ready, pan back to the normal vending-machine shelf and display the new picks. Use the existing reduced-motion behavior. A successful zero-result response also returns to the shelf and shows the empty state. If the request fails, keep the editor open with its draft and show a retryable error.
- Keep the user's messages and robot responses in session history. Append successful filter-driven recommendations as robot responses. Reopening **Edit preferences** restores the dialogue history and the latest applied controls.

## Acceptance checks

- [ ] Opening **Edit preferences** shows the green button disabled. Changing each control enables it, and reverting all controls disables it again. Mood toggle order alone does not count as a change.
- [ ] Change several filters and type in the composer without sending. No recommendation request is made. Pressing **Apply filters** makes one request with all changed controls.
- [ ] Sending additional information makes one request. When there are pending filter edits, the request combines them with the message. An explicit time limit in the message replaces the draft time limit.
- [ ] Each successful submission returns to the vending-machine shelf. The shelf updates once, with the newest successful response. Repeated clicks and older responses do not overwrite newer picks.
- [ ] Reopening the editor displays both the earlier chat and the most recent robot recommendations. The sidebar shows the applied values and the button starts disabled.
- [ ] Confirm keyboard access and the reduced-motion transition. Simulate a failed request and confirm the draft and history are still available for retry.

## Definition of done

- [ ] Verify both submission paths in the local preview, including request counts, the return to the shelf, and history restoration.
- [ ] Record how the editor handles zero results and failures. Confirm the existing vending-machine recommendation and dispense workflow still works.
