# Visual system for web interfaces

## Compose from content

Follow [Layout](https://developer.apple.com/design/human-interface-guidelines/layout) and [Typography](https://developer.apple.com/design/human-interface-guidelines/typography). Identify the first decision someone must make. Align its label, supporting information, and action along a shared edge. Use smaller gaps inside a group than between groups. Try spacing and headings before adding containers or dividers.

- **Dense interfaces.** Keep comparison data on a common baseline, use aligned numeric columns and tabular digits where useful, and leave repeated actions in predictable locations. Keep meaningful row and column headers when adapting a table.
- **Reading interfaces.** Constrain line length separately from full-width media. Use the existing type family and a compact hierarchy of title, section, body, label, and supporting text. Use weight and space before shrinking secondary text.
- **Responsive layout.** Start from a logical DOM order. Use flexible tracks and intrinsic sizing. Change the arrangement when actual content collides, including translated labels, enlarged text, and long unbroken values. Keep horizontal scrolling local to data that needs two dimensions. Check logical start/end alignment in supported writing directions.

Example for a settings screen — At wide widths, align a setting name and description in one column and its control in another. When the description or control stops fitting, place the control directly below the description. Keep the label association and keyboard order. A divider between sections can replace a separate card around each row.

## Assign color by purpose

Use [Color](https://developer.apple.com/design/human-interface-guidelines/color) and [Dark Mode](https://developer.apple.com/design/human-interface-guidelines/dark-mode) to decide roles. Map these roles to existing tokens, CSS custom properties, or theme APIs. Add only missing roles that the feature needs.

| Roles | Decision |
|---|---|
| Canvas, surface, overlay, separator | Make layers distinguishable under both themes, including when a shadow disappears. |
| Primary text, supporting text, link | Check each on its actual surfaces. Keep essential information readable at its real size. Identify inline links with an additional cue such as an underline. |
| Action fill and foreground | Test the pair together in default, hover, pressed, and selected states. A pale accent in dark mode may need dark text. |
| Focus, selection, status | Keep these meanings independent. Show focus on an already selected item. Pair status colors with words, shapes, or distinct symbols. |

Honor the existing theme policy. If the interface has an explicit appearance choice, test it against the opposite OS preference. For a new system-following theme, use `prefers-color-scheme` and align native form controls through `color-scheme`. Check forced colors before relying on shadows or background fills for boundaries.

Example — A calendar cell can be both selected and unavailable. Use a selection outline, visible unavailable marker, and an accessible name that includes the date and availability. Give keyboard focus its own visible treatment. Avoid one background override that loses another state.

## Coordinate geometry, symbols, and depth

- **[Shape](https://developer.apple.com/videos/play/wwdc2025/356/?time=833).** Inventory the component family's existing corner radii. Use consistent silhouettes for controls, containers, and read-only badges. For tightly nested rounded rectangles with uniform inset, try an inner radius of `max(0px, outer radius − inset)` as a geometric starting point. Inspect the result at real size. Independently positioned controls can keep their standard shape.
- **[Icons](https://developer.apple.com/design/human-interface-guidelines/icons).** Use the project's available vector set. Match viewBox, optical size, stroke weight, caps, and baseline. Let monochrome SVGs inherit `currentColor`. Size the interactive area separately from the artwork. Use a text label for an ambiguous symbol. Mirror directional symbols only when their meaning follows reading direction.
- **[Materials](https://developer.apple.com/design/human-interface-guidelines/materials).** Keep reading and data layers stable. Use a border or shadow to establish an overlap. Consider translucent navigation when the underlying context helps orientation. Supply a legible solid surface first. Enhance it with blur only when supported and usable over varied content. Restore opacity for reduced transparency where supported. Avoid stacking glass panels or animating large blurs.

Check an actual busy screen and a sparse screen. If decorative treatment competes with the primary task, simplify the treatment first.
