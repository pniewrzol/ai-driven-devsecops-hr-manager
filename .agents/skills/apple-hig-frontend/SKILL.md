---
name: apple-hig-frontend
description: Design, implement, or review responsive web interfaces using Apple's Human Interface Guidelines (HIG). Use for Apple-inspired frontend design, visual hierarchy, adaptive layout, semantic color and dark mode, shapes, typography, icons, materials, accessible component states, and purposeful motion. Preserve product identity and web conventions.
---

# Apple HIG Frontend

Start with the task a person needs to complete, what they need to see first, and how they will recognize success. Apply [Apple's Foundations](https://developer.apple.com/design/human-interface-guidelines/foundations) to that task. Use the project's brand, browser conventions, and WCAG criteria for web decisions. Treat native measurements, APIs, fonts, and materials as platform-specific. Avoid importing a native look or new dependencies by default.

## Match the requested outcome

- **Plan or design brief** — Describe the primary action, reading order, wide and narrow layouts, relevant states, and observable acceptance checks. Keep files unchanged unless a deliverable was requested.
- **Build or refine** — Implement the requested scope in the existing stack. Reuse shared components, tokens, and interaction patterns. Exercise the changed flow and report results.
- **Review** — Prioritize findings by impact on completing the task. Give the location, triggering conditions, evidence, and smallest effective correction. Keep code unchanged unless fixes were requested. Clearly label risks inferred from source or screenshots.

When the request combines modes, deliver the requested combination. Keep unrelated business logic, permissions, routing, and user changes intact.

## Work from the product

1. Inspect relevant screens or supplied designs, components, styles in cascade order, theme precedence, icon sources, and the code controlling state. Preserve language, terminology, and density appropriate to the audience. With no existing design system, derive a small set of roles from the brief and real content.
2. Establish the hierarchy with actual labels and realistic data. Decide what stays visible, wraps, moves, or becomes progressively disclosed as space shrinks. Keep the primary task reachable and reading order coherent.
3. Read the relevant references below. Apply only decisions that affect this task. Prefer a local fix when changing a shared token would affect unrelated screens.
4. For each changed interaction, specify what happens on activation, while waiting, after success, and on failure or dismissal. Include keyboard and reduced-motion behavior. Preserve entered values on recoverable errors.
5. For implementation or review, verify behavior where possible. Distinguish observed results, calculations, and untested assumptions. Report meaningful limitations without claiming a full accessibility audit.

## References

- For layout, type, color, shape, icons, or layering, use [Visual system](references/visual-system.md).
- For actions, navigation, forms, feedback, and transitions, use [Interactions](references/interactions.md).
- For reviews, acceptance criteria, and checking implemented changes, use [Verification](references/verification.md).

Use the linked sources for exact platform guidance when needed. Identify proposed web design choices as project decisions.
