# DopaMenu kiosk dialogue sprint

Branch `codex/dialogue-interface`

Help users get an activity recommendation with a short conversation or by using the existing quick picks. This sprint covers typed input on the kiosk screen and reuses the existing CSS. Voice dictation is scheduled for a later sprint. The preference editor, vending, receipts, saved activities, and history are outside the scope of the redesign.

## 1. Open with “Hey, how are you feeling today?”

Show the prompt and a text box on the kiosk screen. Let users answer naturally in a single message. Carry forward any mood, time, budget, or place they volunteer. For example, “I’m restless, I have 20 minutes, and I want something free outdoors” gives DopaMenu enough information to search immediately.

The planned voice version adds a mic beside the text box. Dictation fills the same box with editable text so users can review the transcript before sending it. Typed replies and transcripts use the same preference capture and search flow.

## 2. Ask only for missing time or budget

- If the user says “I’m restless and have 20 minutes,” ask “What’s your budget?”
- If they say “I want something free,” ask “How much time do you have?”
- If both are missing, ask “How much time do you have, and what’s your budget?”
- If both are provided, show results immediately.

Accept a typed reply or a quick reply such as **15 min**, **Free**, or **Any budget**. When a quick reply fills one field, keep it and ask only for the remaining field. Treat **Free** as a budget of zero and **Any budget** as an explicit choice to leave the budget open.

Offer **Show me ideas** on the follow-up so users can proceed with just their mood. Apply the information they already supplied and leave unanswered limits open.

## 3. Offer “Skip to quick picks”

Put a small **Skip to quick picks** link below the text box. It opens the existing selection interface for mood, time, budget, and distance. Prefill the preferences already captured, including custom values such as 20 minutes or $12.50. Carry the original mood and place wording into the note so the user can still edit it.

## 4. Rank by vector closeness

Apply supplied limits to the activity catalog first. Time, budget, and explicit distance limits narrow the eligible set. Place wording in the note informs the semantic query, and supported explicit setting requirements such as “outdoors only” narrow the set using catalog traits.

Compare the query embedding with each eligible activity’s stored embedding. Order **Best match** results by descending cosine similarity, with the closest match first. Keep **Price** and **Time** available as user-selected sorts.

## Acceptance checks

- A complete first message such as “I’m restless, I have 20 minutes, and I want something free” opens results immediately. Every result takes at most 20 minutes and costs $0.
- A message with only time prompts for budget. A message with only budget prompts for time. A message with neither shows the combined prompt.
- In the combined prompt, tapping **15 min** keeps the time and leaves only the budget question. Tapping **Any budget** then opens results without a price cap.
- With only a mood provided, **Show me ideas** opens results without adding a time or budget cap. If one limit was supplied, it still applies.
- **Skip to quick picks** opens the existing wizard and preserves captured notes and custom limits.
- **Best match** orders the eligible results by descending cosine similarity. Price and time sorts, editing preferences, and dispensing with a receipt still work.
- In the later voice sprint, a transcript can be edited and submitted through the same text box. The same submitted text produces the same preference capture and search request whether it was typed or dictated.

---

# Sprint 2 · Kiosk input and controls

Build on the dialogue flow in `codex/dialogue-interface`. Keep the existing kiosk styling and quick-pick destination.

## Composer and layout

- Use “restless...” as the opening placeholder. When the empty text box has focus, pressing **Tab** inserts the placeholder as editable text and advances focus to **Send**. If the user has already typed something, Tab advances focus without changing the reply. Shift+Tab keeps its normal backward navigation.
- Replace **Continue** with a compact **Send** button directly below the text box. The button sends the current reply and is disabled while it is empty. Enter still sends the reply, and Shift+Enter inserts a line break.
- Center **Skip to quick picks** below the composer and Send button, with spacing above it. It still opens the existing selection interface and carries over captured preferences.

## Time and budget

- Show controls only for the missing fields. Ask for time or budget individually when the other is already known. Show both controls if both are missing.
- Pair each draggable slider with a numeric field. Dragging the slider updates its field. Typing a valid whole number updates the selected value. Label time in **minutes** and budget in **dollars**, so typing `20` means 20 minutes in the time field and $20 in the budget field.
- Accept positive integers for time and nonnegative integers for budget. A budget of `0` means **Free**. Give invalid values an inline error and keep the previous valid value available until the user corrects the entry.
- Keep **Any budget** and **Show me ideas** available. An untouched slider leaves that limit unanswered, and **Show me ideas** applies only the limits already entered.

## Acceptance checks

- Tab fills “restless...” once in an empty composer, moves focus to Send, and leaves the text editable. Tab never overwrites an existing reply.
- Send works by click or keyboard. **Skip to quick picks** is centered beneath the composer and opens the current wizard.
- Dragging either slider updates its numeric field. Typing `20` for time and `12` for budget searches with a 20-minute cap and a $12 cap.
- Blank fields can remain unanswered. Decimals and negative values receive inline feedback. A budget of `0` searches for free activities.
- When the opening message supplies both limits, the kiosk goes straight to results. **Best match** continues to rank eligible activities by cosine similarity.

---

# Sprint 3 · Separate time and budget screens

Keep the kiosk’s existing visual style, preference carryover, and cosine-similarity ranking.

## Opening screen

- Put **Send** immediately to the right of the text box.
- Set the placeholder and Tab-to-fill text to “I'm restless and bored and I have 20 mins...”. Keep the inserted text editable and move focus to **Send** after Tab fills the empty box.

## Time screen

- If time and budget are both missing, show Time first, then Budget. If only one is missing, go directly to that screen. If the opening reply supplies both, show results immediately.
- Replace the time slider with a clock face and a draggable hand. Highlight the arc from the start position to the hand so the selected duration is visible. Show the exact duration alongside the clock.
- Put editable **Hours** and **Minutes** fields to the side of the clock. Keep the hand, highlighted arc, and fields in sync. Convert the two fields to total minutes for search. Make the hand keyboard-adjustable and allow the numeric fields to set the duration directly.
- Make hour boundaries clear when turning the hand through a full revolution. Keep a visible hour count so durations such as 20 minutes and 1 hour 20 minutes are distinguishable.

## Budget screen

- Keep the slider and whole-number field synchronized. Place a visible dollar sign next to the amount and label the control **Budget**.
- Keep **Any budget** available. A value of **$0** means free activities.

## Actions and layout

- Rename **Show me ideas** to **Pick for me**. Offer it on the time and budget screens so users can go straight to results with the preferences they already supplied.
- Make **Skip to quick picks** a full-width button aligned to the bottom of the kiosk screen. Center the label, include a right arrow inside the button, and retain captured preferences when the existing wizard opens.

## Acceptance checks

- Tab fills the new example and focuses the Send button to the right. Sending that example opens Budget because the reply already supplies 20 minutes.
- A mood-only reply opens Time first. Confirming a duration opens Budget. A reply with both limits goes straight to results.
- Dragging or keyboard-adjusting the hand updates the arc and fields. Entering 1 hour and 20 minutes updates the clock and sends an 80-minute limit.
- The budget field displays amounts such as **$12**, and submitting that value applies a $12 cap.
- **Pick for me** retains already supplied limits and leaves unanswered limits open. **Skip to quick picks** stays at the bottom and opens the existing wizard with captured values.

---

# Sprint 4 · Chat home and faster picks

Keep the existing kiosk styling and carry preferences forward between screens. This sprint changes the opening screen and preference controls.

## Chat-style home screen

- Center the greeting, composer, and **Surprise me** action horizontally and vertically in the kiosk’s main content area. Center-align the greeting and composer text.
- Remove the visible **Your reply** label. Keep an accessible label on the text box.
- Put a small upward-arrow Send button inside the text box on the right. Reserve space for it so typed text and the placeholder stay clear of the button. Keep the existing Enter-to-send and Tab-to-fill behavior.
- Keep **Skip to quick picks** at the bottom. In the quick-pick wizard, remove the mood text box and keep the selectable moods. Carry any mood text already submitted into the search.

## Surprise me

- Add a small, centered **Surprise me** action below the composer. One tap generates picks without asking follow-up questions.
- Randomize mood, time, and budget across the suggested activities so the shelf can show a mix of moods, durations, and prices. Sample across categories represented in the catalog and avoid duplicate activities.
- When a sampled combination has no matching activities, try another combination. If the catalog has limited variety, show the distinct picks it has.

## Time and budget

- Replace the clock and numeric time fields with four presets. Use **10–15 mins**, **15–30 mins**, **30 mins–1 hr**, and **1 hr+**.
- Keep the budget picker and label its endpoints **$0** and **$100**. Add **Free**, **Under $15**, **$15–$30**, and **$45+** as one-tap presets. The slider remains available for exact caps, including values between $30 and $45.
- Treat the presets as ranges. **Free** matches $0, **Under $15** excludes $15, and the plus options have no upper bound. Preserve time and budget volunteered in the chat so the kiosk can skip questions that have already been answered.

## Acceptance checks

- The opening screen is centered, the composer has no visible label, and the up-arrow button submits the reply.
- **Skip to quick picks** opens the mood choices without a text box, and any already submitted mood text still informs the search.
- **Surprise me** opens results in one tap and shows distinct activities across multiple moods, durations, and prices where the catalog supports that mix.
- Time selection uses only the four presets. Budget displays both endpoints and all four presets, and preset searches respect their ranges.

---

# Sprint 5 · Centered dialogue and direct budget selection

## Dialogue layout

- Center the primary content group horizontally and vertically on each dialogue screen. Apply this to Home, Time, and Budget. Center-align the prompt, controls, and secondary action within the group.
- Keep the bottom quick-picks button on Home and Time. Remove **Skip to quick picks** from the Budget screen so the Budget content centers in the available vertical space without a footer.
- Rename **Pick for me** to **Surprise me** on Time and Budget. Open a varied set of picks in one tap, honoring preferences the user already provided and leaving the unanswered limits open. Home **Surprise me** continues to start with open preferences.

## Budget selection

- Remove the **Any budget** readout above the slider. Keep the slider endpoints at **$0** and **$100**. Show the current dollar amount while the user adjusts the slider.
- Keep **Free**, **Under $15**, **$15–$30**, and **$45+** in the two-column grid. Put **Any budget** in a row of its own directly underneath, spanning both columns.
- Remove **Find my fun** from Budget. Releasing the slider submits the final amount as an inclusive cap. Updating the amount while dragging only changes the readout. Selecting a preset immediately applies its range and opens results. Selecting **Any budget** immediately opens results with no price cap.
- Make the slider usable by keyboard. Arrow keys adjust the amount and update the readout. Enter or Space submits the displayed amount.

## Acceptance checks

- Home, Time, and Budget each center their primary content on both axes. Budget has no quick-picks footer.
- Time and Budget show **Surprise me**. It keeps captured preferences and returns varied eligible picks.
- **Any budget** appears once on Budget, below the four presets at full width.
- Dragging the slider to $27 displays the amount as it changes. Releasing submits one search with a $27 cap.
- Every budget preset opens results on selection, and **Any budget** applies no cap. There is no separate submit button.

---

# Sprint 6 · Clearer actions and budget confirmation

## Budget screen

- Remove the small visible **Budget** label above the slider. Keep **What’s your budget?** as the screen heading and give the slider an accessible name.
- Keep the **$0** and **$100** endpoints and show the exact dollar amount while the slider moves.
- When the user releases the slider, keep the selected amount visible for one second before opening results. If they adjust the slider again during that second, cancel the pending search and start a new one-second pause on the next release.
- Apply the same pause when someone confirms the slider value by keyboard. Budget presets and **Any budget** still submit immediately. Selecting one during the pause cancels the pending slider search.

## Surprise me

- Use the existing dark-green primary button style wherever **Surprise me** appears in the kiosk, including Home, Time, and Budget. Make it span the available content width with its text centered.
- Keep the current selection behavior. Home starts with open preferences. Time and Budget carry forward preferences already provided.

## Acceptance checks

- The Budget screen has no small **Budget** label above the slider, and the slider remains identifiable to assistive technology.
- Releasing at **$27** holds that amount on screen for one second, then runs one search with a $27 cap. Moving the slider again during the pause prevents the stale amount from being submitted.
- Selecting a budget preset, **Any budget**, or **Surprise me** during the pause cancels the queued slider search.
- **Surprise me** appears as a full-width dark-green primary button on Home, Time, and Budget.

---

# Sprint 7 · Animated processing and faster quick picks

## Dialogue budget and processing

- Remove **Surprise me** from **What’s your budget?**. Keep **Any budget** as the option to continue without a price cap.
- When the user selects a budget preset or releases the slider, start the slow pan immediately and display **Processing order**. Keep the selected amount or preset visible as the motion begins so the user can confirm what they chose.
- Run the search during the transition. Once the results are ready, continue the existing pan to the stocked shelf and resume the normal snack selection and dispense flow. Keep **Processing order** visible if the search takes longer than the opening animation, and show the existing error with a way to retry if loading fails.

## Quick picks

- Remove **Next question**. Selecting a mood, time, or budget option applies it and advances to the next screen. Keep Back available so users can revise an earlier choice.
- On Time, remove the **Up to 45 min** readout. Place **Any time** on its own full-width fifth row beneath the four presets.
- On Budget, place **Any budget** on its own full-width fifth row beneath the four presets. Selecting a preset advances to Distance. Releasing the budget slider saves the final amount and slowly fades to Distance. Slider movement updates the amount without advancing.
- On Distance, selecting a distance option or releasing the slider starts the same processing transition and loads results. Keep the final distance visible as the transition starts.

## Acceptance checks

- Dialogue Budget has no **Surprise me**. A preset selection or slider release immediately starts motion, shows **Processing order**, and preserves the selected amount long enough to see it.
- Quick picks progresses from Mood to Time to Budget to Distance to results using selections alone. Back allows the user to revise a choice.
- **Any time** and **Any budget** each span both preset columns on their own row. Time has no **Up to 45 min** readout.
- Moving either slider does not advance. Budget release fades to Distance once, and Distance release starts one search. Clicking a distance option starts the same search transition.
- Once results are ready, the shelf pan, activity selection, dispensing, and receipt still work.

---

# Sprint 8 · Composer alignment and simpler transitions

- Left-align the caret, placeholder, and typed text inside the home composer. Keep the composer centered on the screen and the Send arrow aligned inside its right edge.
- Restore the original continuous pan out from Budget to the shelf. Start panning immediately when the user selects a budget option or releases the slider. Let the search run during the pan and show loading feedback if results are still pending when it finishes.
- Rename **Any mood** to **Skip** in Quick Picks. Selecting **Skip** advances to Time with no mood preset selected and preserves any mood already entered in the chat.

## Acceptance checks

- The empty caret starts at the left edge, and the placeholder and typed text share the same left alignment.
- Selecting a budget or releasing the slider immediately starts one continuous pan to the shelf.
- On the Quick Picks mood screen, **Skip** moves directly to Time without adding a mood preset.

---

# Sprint 9 · Continuous pan after Quick Picks and preference edits

- When the user confirms Distance at the end of **Skip to quick picks**, pan directly from the touchscreen to the full vending machine. This applies to selecting a distance preset and releasing the distance slider.
- When the user submits **Edit preferences**, use the same continuous pan from the editor to the full machine.
- Start fetching results as the pan begins. If results are still loading when the camera reaches the full machine, keep **Processing order** visible there. Populate the shelf when results arrive without moving the camera again.
- Use the single-pan behavior already established for the dialogue Budget screen.

## Acceptance checks

- Finishing Quick Picks starts one uninterrupted pan, whether Distance was selected by preset or slider.
- Submitting edited preferences starts one uninterrupted pan and refreshes the shelf using the new preferences.
- A slower search leaves the camera at the full machine with loading feedback. When results arrive, the shelf updates in place.

---

# Sprint 10 · Full-screen kiosk layout

- Remove the outer frame around the middle window and expand the kiosk content to fill the browser viewport edge to edge.
- Keep the vending machine and its touchscreen as part of the interface. Scale and position them for the available space on desktop and mobile.
- Update the camera framing so the dialogue, stocked shelf, and dispense animation fit within the full-screen layout.

## Acceptance checks

- The kiosk fills the available browser viewport without the outer window border or margins.
- On desktop and mobile, the dialogue controls, stocked shelf, and collection area remain reachable.
- The camera pans and dispensing animation work in the full-screen layout.

---

# Sprint 11 · Taller vending machine in full view

- Make the vending machine cabinet taller than it is wide whenever the full machine is visible. Center the cabinet within the existing edge-to-edge kiosk layout.
- Scale the cabinet to fit the available viewport on desktop and mobile. Keep the shelf, touchscreen, and collection slot visible and usable.
- Check that the pan from the touchscreen lands on the taller cabinet and that the dispense animation still reaches the collection slot.

- When **Surprise me** is selected on Home or Time, pan immediately from the touchscreen to the full machine in one continuous motion. Fetch picks during the pan and keep **Processing order** visible at the full machine if results are still loading.

## Acceptance checks

- The full-view cabinet is taller than it is wide on desktop and mobile.
- The camera transition ends with the full cabinet in view, and an activity can still be selected and dispensed.
- **Surprise me** starts the pan immediately on Home and Time. The shelf fills in place when results arrive.

---

# Sprint 12 · Left-side sorting and 11:10 cabinet

- Move the sort controls from above the vending machine to a rail on its left in the full-machine view. Reclaim the space above the cabinet and keep the rail reachable on narrow screens.
- Replace the dropdown with a vertical single-select group. List **Best matches**, **Price**, and **Distance** in that order, with **Best matches** selected when the shelf first opens.
- Keep Best matches in recommendation order. Sort Price from lowest to highest and Distance from nearest to farthest. Place activities with unknown distance after those with a known distance.
- Set the full-view cabinet height-to-width ratio to **11:10**. Scale both dimensions together to fit beside the sort rail and within the available viewport.

## Acceptance checks

- The three sort options are visible simultaneously to the left of the machine. Exactly one is selected at a time, and the choices work by keyboard.
- Best matches is preselected. Price and Distance reorder the existing shelf, with unknown distances listed last.
- The full-view cabinet maintains the 11:10 ratio on desktop and mobile. The touchscreen, shelf, and collection slot remain reachable after the camera pan.
