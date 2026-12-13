# Verify the changed experience

Select checks that exercise the task and its failure modes. These are targeted [WCAG 2.2](https://www.w3.org/TR/WCAG22/) checks and product-quality tests. Passing them alone cannot establish full conformance.

## Reproduce the flow

1. Use the project's available preview, fixtures, and test harness. Establish the initial state, relevant user role, and intended outcome. Use fictional data and a safe test environment for mutations.
2. Run the primary path and a likely recovery path. Include long labels, empty results, pending requests, or repeated activation where relevant. Check the visible result and the resulting control state.
3. Inspect the rendered interface at wide and narrow widths and around layout changes. Test the project's themes, including a manual override when available. Scroll behind pinned surfaces and verify the focused control stays usable.
4. Use the keyboard to enter, operate, and leave the feature. Try touch or pointer input without hover. Check accessible names, roles, state changes, and announcements. State separately whether an actual screen reader was used.
5. Where motion exists, repeat with reduced motion and interrupt a transition. Where contrast depends on layers, test a solid fallback and varied underlying content.

## Measure where applicable

| Check | Passing evidence |
|---|---|
| [Text contrast](https://www.w3.org/TR/WCAG22/#contrast-minimum) | At least 4.5:1 for normal text or 3:1 for large text, subject to the criterion's exceptions. Large text starts at 18pt regular or 14pt bold. Compare unrounded ratios. |
| [Non-text contrast](https://www.w3.org/TR/WCAG22/#non-text-contrast) | Required visual information identifying active controls, states, and meaningful graphics reaches 3:1 against adjacent colors where applicable. Check the actual layer behind each cue. |
| [Use of color](https://www.w3.org/TR/WCAG22/#use-of-color) | Selection, status, errors, and actions remain understandable without hue differences. |
| [Resize text](https://www.w3.org/TR/WCAG22/#resize-text) and [reflow](https://www.w3.org/TR/WCAG22/#reflow) | Test text enlargement to 200% and separately test vertically scrolling content at 320 CSS pixels wide. Check for clipped content, lost functions, and page-wide scrolling in both directions. Isolate legitimate two-dimensional layouts such as comparison grids. |
| [Pointer targets](https://www.w3.org/TR/WCAG22/#target-size-minimum) | Measure the interactive area. Aim for at least 24 × 24 CSS pixels or verify an applicable exception, including the spacing rule. Give frequent touch actions more room where practical. |
| [Keyboard](https://www.w3.org/TR/WCAG22/#keyboard), [visible focus](https://www.w3.org/TR/WCAG22/#focus-visible), and [focus obstruction](https://www.w3.org/TR/WCAG22/#focus-not-obscured-minimum) | Complete the task without a pointer. Confirm focus is visible and the focused component is never entirely hidden by author-created content. Aim to keep it fully visible. |
| [Status messages](https://www.w3.org/TR/WCAG22/#status-messages) | Assistive technology can determine relevant status updates without requiring a focus change. Verify important messages are announced once when testing with a screen reader. |

When calculating contrast, trace the winning foreground and background styles including opacity, overlays, and gradients. A ratio computed from two declared tokens only describes that pair. For example, opaque `#888888` on white yields about 3.54:1, insufficient for regular small text. Verify the actual rendered pairing and check other consumers before changing a shared token.

## Report evidence concisely

- **Review** — Lead with blockers, followed by recoverable friction and cosmetic inconsistencies. For each finding, give the location, user impact, reproduction conditions, evidence, and a focused correction with a retest.
- **Implementation** — Summarize changed behavior, checks actually run, and specific gaps. Distinguish automated assertions, visual inspection, and assistive-technology tests.
- **Plan** — Describe checks as expected outcomes. A screenshot can support a layout observation. Keyboard order, motion, and asynchronous behavior need separate evidence.

Example finding — “At 320 CSS pixels, tabbing from the final field places Save entirely behind the pinned footer. The user cannot see which control is active. Reserve scroll space for the footer and repeat the keyboard path at 320px and 200% text size.”
