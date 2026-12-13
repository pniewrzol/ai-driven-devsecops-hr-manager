# Interactions and feedback

Use [Buttons](https://developer.apple.com/design/human-interface-guidelines/buttons), [Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility), and [Writing](https://developer.apple.com/design/human-interface-guidelines/writing) to choose recognizable actions and recoverable states. Keep labels and feedback in the product's language.

## Choose a control by what changes

Prefer a link for navigation and a button for an action. Use native form controls when they express the right behavior. Reuse an accessible project component for complex patterns. Emphasize the likely next step within the current task. Give consequential actions specific labels such as “Delete draft” and explain the scope before commitment when recovery is difficult.

| State or event | Expected behavior |
|---|---|
| Ready, hover, pressed | Make the action apparent before hover. Give immediate feedback on press without shifting adjacent controls. |
| Keyboard focus | Show a distinct focus indicator using `:focus-visible`. Preserve logical focus order and avoid clipping outlines in scroll containers. |
| Current, selected, expanded | Expose the correct state for the control. Use `aria-current` for current navigation, `aria-pressed` for a toggle button, and `aria-expanded` for disclosure. Keep these separate from momentary press feedback. |
| Unavailable | Explain a prerequisite near the control if it would otherwise be unclear. Native disabled controls leave the tab order. If using `aria-disabled`, explicitly prevent activation by every input method. |
| Waiting | Preserve context. Guard against duplicate submissions. Show meaningful progress for perceptible waits and keep cancellation available where supported. |
| Success or failure | Confirm the result near the affected content. Retain input and offer a recovery path on failure. Restore available actions after the request settles. |
| Empty or filtered | Distinguish an empty collection from no matching results. Offer creation or clearing filters only when available to this user. |

For a button with only an icon, put a localized accessible name on the button and hide decorative SVGs from assistive technology. In a row of repeated actions, include the item context in the accessible name. Ensure the visible label is part of the name when present.

## Plan focus and recovery

- **Forms.** Keep visible labels when fields have values. Associate help and errors using stable IDs and `aria-describedby`. Mark invalid fields after validation. On failed submission, guide focus to the first invalid field or a linked error summary. Avoid moving focus on every keystroke. Clear stale errors after correction.
- **Example.** If the end date is earlier than the start date, retain both dates and explain the constraint beside the end field. Keep the error associated when the two columns stack. Once corrected, remove the error association while retaining the field's other help text.
- **Nonmodal navigation.** For a collapsible list of links, use a disclosure button with an expanded state. When closing with focus inside, return focus to the toggle before hiding the links. When resizing, keep the current destination and avoid leaving focus on a hidden element.
- **Modal navigation or dialog.** Give the dialog a name, move focus to a sensible starting point, keep focus inside, and make the background inert. Support an explicit close action and Escape for dismissible dialogs. Return focus to the opener or a logical successor if it disappeared.
- **Asynchronous feedback.** Update a stable `role="status"` region for routine confirmations without moving focus. Reserve alerts for urgent information. Avoid simultaneous live announcements and focus changes that repeat the same message.

## Give motion a job

Follow [Motion](https://developer.apple.com/design/human-interface-guidelines/motion). Choose the state change the transition explains. A drawer can enter from the edge it occupies. A frequently updated table usually benefits from stable rows and immediate feedback.

- Use existing timing and easing. Prefer transform or opacity for brief movement where appropriate. Avoid animating every changed property or delaying access to controls.
- Base visibility, focus, and interaction on actual state. A translated offscreen panel can still be focusable. Prevent hidden content from accepting input. Do not rely solely on a transition-end event to complete an action.
- With `prefers-reduced-motion: reduce`, remove nonessential displacement, scaling, and loops. Preserve the final state and feedback. If scripting motion, handle the preference there too.
- Reverse the action rapidly, dismiss it with the keyboard, and repeat without motion. Check for stale callbacks, duplicate overlays, focus loss, and blocked scrolling.
