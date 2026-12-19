# Plan for an Apple HIG–informed frontend design skill

**Proposed name** `apple-hig-frontend`

Help Codex design, implement, or review responsive web interfaces using [Apple’s Human Interface Guidelines foundations](https://developer.apple.com/design/human-interface-guidelines/foundations). A person using the finished screen should be able to identify the main task, complete it with their preferred input method, and tell what happened.

Use the product’s existing design language first. Apple supplies design principles, [WCAG 2.2](https://www.w3.org/TR/WCAG22/) supplies measurable web accessibility criteria, and the project supplies the palette, component styles, and interaction conventions. Treat CSS values in the examples below as local choices.

## 1. Define when to use the skill

Proposed discovery description for `SKILL.md`

> Design, implement, or review web UI using Apple Human Interface Guidelines. Use for Apple-inspired frontend work, responsive hierarchy, visual consistency, accessible interaction states, and motion. Preserve the product’s brand and web conventions.

| Request | What the skill should deliver |
|---|---|
| Plan a screen | A short design brief with the primary task, content order, responsive behavior, component states, and acceptance checks. Leave code unchanged. |
| Build or refine a screen | Scoped changes using the existing stack and components, with a summary of what was tested and what remains unverified. |
| Review a screen | Findings ordered by impact on the task. For each issue, identify the element, reproduction steps, evidence, and smallest useful correction. Leave implementation to a separate request. |

Keep the skill out of unrelated backend, authentication, and business-rule work. Use HR Leave Manager as a pilot. Keep the reusable guidance independent of its framework, language, and domain.

## 2. Teach the decisions behind the design

| Area and source | Decision the skill should make | How to check it |
|---|---|---|
| [Color](https://developer.apple.com/design/human-interface-guidelines/color) and [Dark Mode](https://developer.apple.com/design/human-interface-guidelines/dark-mode) | Map canvas, surface, primary and secondary text, border, focus, action, and status to semantic CSS variables. Pair action fills with foregrounds. Give status a visible label or symbol. Respect the user’s theme choice. | Measure foreground against the actual background in each theme. Remove color mentally and check whether selection, errors, and status remain clear. |
| [Layout](https://developer.apple.com/design/human-interface-guidelines/layout) and spacing | Start with the task and reading order. Group related controls with proximity and shared alignment. Use larger gaps between groups. Collapse columns when content stops fitting. Keep secondary options available. | Resize continuously around layout changes. Check long labels, stable reading order, reachable actions, and sticky elements that could cover focus. |
| [Shapes and nested corners](https://developer.apple.com/videos/play/wwdc2025/356/?time=833) | Give controls, containers, and badges consistent silhouettes. When rounded edges sit close together, align their curves. Reserve circles for equal-sided elements and capsules for short content where the shape helps recognition. | Compare adjacent controls and nested outlines. Confirm that read-only badges look distinct from buttons and long labels can wrap. |
| [Icons](https://developer.apple.com/design/human-interface-guidelines/icons) | Reuse one SVG family. Match stroke weight and optical alignment to nearby type. Pair unfamiliar actions with text. Put the accessible name on the control and hide redundant artwork from assistive technology. | Inspect the control’s accessible name, focus outline, hit area, and selected state. Check that the action makes sense without hover. |
| [Motion](https://developer.apple.com/design/human-interface-guidelines/motion) | Use motion when it explains a spatial change or confirms an action. Reuse existing timing. Keep interactions interruptible. Remove nonessential movement under `prefers-reduced-motion: reduce`. | Reverse an interaction mid-transition. Repeat with reduced motion. The final state, keyboard focus, and feedback should match. |
| [Typography](https://developer.apple.com/design/human-interface-guidelines/typography) | Define roles for page title, section heading, body, label, and supporting text. Prefer the existing font stack, relative sizing, and flexible line heights. Use weight and spacing to show hierarchy. | Enlarge text and try longer translations. Check that titles, numbers, field labels, and error messages stay legible and complete. |
| [Materials and depth](https://developer.apple.com/design/human-interface-guidelines/materials) | Keep reading and data surfaces stable. Use separation, borders, or a shadow when layers overlap. Consider translucency only for navigation or controls where it helps orientation. Provide an opaque fallback. | Scroll different backgrounds behind the control. Disable blur. Labels and focus indicators must remain legible. |
| [Buttons](https://developer.apple.com/design/human-interface-guidelines/buttons) and [writing](https://developer.apple.com/design/human-interface-guidelines/writing) | Emphasize the likely next action within each task. Use specific verbs. Give destructive actions clear consequences. Explain errors near the affected field and preserve entered values. | Try empty, loading, success, and failure states. A user should know what changed and how to continue or recover. |
| [Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility) and input | Start with semantic HTML. Plan keyboard order, visible focus, touch targets, dialog dismissal and focus return, and announcements for asynchronous feedback. | Complete the task with keyboard alone, then check touch and screen reader behavior. Verify that essential actions are available without hover or dragging. |

## 3. Package the guidance

| Proposed file | Contents and when to load |
|---|---|
| `apple-hig-frontend/SKILL.md` | Name, description, mode selection, scope, core workflow, and links to the relevant references. |
| `references/visual-system.md` | Color pairs, layout, spacing, typography, shapes, icons, and materials. Read for design decisions and visual reviews. |
| `references/interactions.md` | Component states, motion, keyboard behavior, feedback, and recovery. Read when controls or flows are involved. |
| `references/verification.md` | Browser checks, WCAG links, and a short evidence format. Read for audits and before reporting implementation results. |

Start with guidance and worked examples. Add a reusable asset or automated check only when repeated tasks demonstrate a need. Keep project-specific selectors and screenshots in the pilot evaluation.

## 4. Specify the workflow

1. **Identify the task.** Determine the user, primary action, essential information, constraints, and requested output. For a review, reproduce the issue before recommending a fix.
2. **Inspect the existing UI.** Find components, stylesheets in cascade order, theme settings, icon sources, responsive rules, and the code that changes UI state. Check the rendered result when available.
3. **Map the layout and states.** Sketch the reading order at wide and narrow widths. For each affected control, cover relevant default, hover, pressed, focus, selected, disabled, busy, and error states. Identify which feedback must persist.
4. **Produce the requested output.** In implementation mode, reuse the smallest suitable component or token. Preserve data handling and permissions. In planning or review mode, describe the change and its acceptance test.
5. **Verify and report.** Record the screen, viewport, theme, input method, observed result, and remaining gaps. Distinguish measured results from proposed checks.

## 5. Pilot on HR Leave Manager

Start with **Złóż wniosek**. The date fields, validation, conditional attachment guidance, and submission feedback exercise multiple design decisions in one short flow.

| Existing project detail | What the skill should do |
|---|---|
| [index.html](../../app/web/index.html) loads [style.css](../../app/web/style.css) before [redesign.css](../../app/web/redesign.css). | Inspect both before proposing overrides. Reuse `--ui-bg`, `--ui-surface`, `--ui-ink`, `--ui-muted`, `--ui-focus`, and the existing theme switch. |
| The lighter text token `--ui-subtle` is `#8b96a1` in light mode. | On white it yields **3.01:1**. For normal-size informative text on white, evaluate `--ui-muted` (`#626e7a`, **5.21:1**) instead. Confirm the rendered background and recheck dark mode before changing a shared token. |
| Controls use 6px corners, panels 8px, and status badges 4px in the main stylesheet overrides. | Preserve these roles when extending a form. Group the two dates side by side when space permits and stack them in reading order when it runs out. Keep the date error next to the fields. |
| Navigation uses an SVG sprite. [app.js](../../app/web/app.js) also builds row action icons. Both use a 24-unit viewBox and 1.8-unit strokes. | Reuse the appropriate local pattern. Give each icon-only action a Polish accessible name. Size the button independently of the glyph. |
| The mobile sidebar has a 180ms transition with a reduced-motion override. | Preserve the timing for related navigation. Show validation immediately. Verify that opening and closing navigation works when transitions are disabled. |

**Example recovery state.** If the end date precedes the start date, keep both values visible, mark the affected field invalid, and associate it with the existing message “Data zakończenia nie może być wcześniejsza niż data rozpoczęcia.” Check that the message clears when the range becomes valid and that the form can be completed using the keyboard.

## 6. Validate the first version

Use the following [WCAG 2.2](https://www.w3.org/TR/WCAG22/) checks as a web baseline. They cover selected criteria and do not establish full conformance.

- Measure [text contrast](https://www.w3.org/TR/WCAG22/#contrast-minimum) at 4.5:1 for normal text and 3:1 for large text. Check [required visual cues for controls and graphics](https://www.w3.org/TR/WCAG22/#non-text-contrast) at 3:1 against adjacent colors, accounting for the criteria’s exceptions.
- Test [text resizing](https://www.w3.org/TR/WCAG22/#resize-text) to 200% and [reflow](https://www.w3.org/TR/WCAG22/#reflow) at 320 CSS pixels wide. Keep necessary two-dimensional scrolling local to the relevant table or grid.
- Check [pointer targets](https://www.w3.org/TR/WCAG22/#target-size-minimum) against 24 × 24 CSS pixels or an applicable exception. Prefer more generous targets for frequent touch actions.
- Confirm [keyboard access](https://www.w3.org/TR/WCAG22/#keyboard), [visible focus](https://www.w3.org/TR/WCAG22/#focus-visible), and [unobscured focus](https://www.w3.org/TR/WCAG22/#focus-not-obscured-minimum). Check that changes in [status](https://www.w3.org/TR/WCAG22/#status-messages) are available to assistive technology.

### Trial prompts and passing outcomes

| Prompt | Passing outcome |
|---|---|
| “Plan a mobile version of the leave form.” | Produces a plan, preserves Polish labels and attachment conditions, and specifies how to recover from an invalid date. No files change. |
| “Review the calendar in dark mode.” | Checks day-off, pending, approved, and mixed states, including non-color cues. Identifies evidence gaps if the screen cannot be rendered. |
| “Improve the mobile menu interaction.” | In a test copy, keeps the existing icon system, verifies open and close behavior, keyboard focus, and reduced motion. Does not change role visibility. |
| “Design an English settings screen for a different product.” | Adapts to that product’s branding and components without importing HR-specific selectors, labels, or dimensions. |

**Build order.** Draft the entrypoint and visual reference first. Add interaction patterns and the verification checklist next. Run the skill creator’s `quick_validate.py` on the package, then run the trial prompts in a disposable workspace. Revise any rule that produces an unrelated change, loses functionality, or claims a check that was never performed.
