# Raspy Monitor UI design

The dashboard uses a dark cyberpunk-industrial style. Its visual hierarchy puts readings, status, and available actions ahead of decoration.

## Visual foundations

- Use the surface, text, border, accent, glow, and shadow tokens in [App.css](Frontend/src/styles/App.css). Dark slate surfaces establish depth. Green and cyan accent the interface, amber signals caution, and red marks danger. Pair status colors with text or a labeled icon.
- Keep the typography roles defined in the theme. Orbitron and Rajdhani are display choices, Inter is the body face, and JetBrains Mono and Fira Code support technical values. Use consistent units and stable alignment for changing readings.
- Follow the existing card padding, grid gaps, border radii, and elevation in the nearest stylesheet. Use spacing to group related values and actions. Reuse Lucide icons and the shared button variants.

## Components and states

- Follow the [dashboard](Frontend/src/pages/Dashboard.jsx) for cards, URL-selected sections, and expandable groups. Give focused and selected controls distinct indicators. Keep dense tables and charts usable at narrow widths, including contained scrolling where a table needs it.
- Follow [SystemChart](Frontend/src/components/SystemChart.jsx) for time-range controls and polling charts. Label units and series clearly, make exact values discoverable, and provide a meaningful empty state. Keep frequently updated series readable without replaying entry animations.
- Follow [Login](Frontend/src/pages/Login.jsx) for credential inputs and OTP entry. Preserve visible labels, paste support, keyboard navigation, and feedback that tells users how to recover. Reserve space for loading and errors where it keeps controls from moving.
- Follow [StepUp](Frontend/src/components/StepUp.jsx) and [CameraDialog](Frontend/src/components/CameraDialog.jsx) for native dialogs. Give dialogs an accessible name and a visible dismiss action. Check initial focus, Escape, and focus return. Separate high-impact actions such as reboot from routine controls.
- Use [LoadingStatus](Frontend/src/components/LoadingStatus.jsx) for labeled loading feedback. Distinguish pending, empty, error, and unavailable states. Disable duplicate submissions while a request is pending and show an available recovery action after failure.

## Responsive and accessible behavior

The [dashboard stylesheet](Frontend/src/styles/Dashboard.css) stacks key grids on smaller screens. [Login.css](Frontend/src/styles/Login.css) switches to a compact single-column layout and preserves all six OTP fields. Shared confirmation actions stack on small screens.

When extending a surface, check narrow and wide layouts, long labels, zoom, and touch. Keep focus visible and unobscured, give icon-only controls accessible names, and use native controls with accurate selected, expanded, and disabled states. Aim for at least 4.5:1 contrast for normal text on its actual background and verify important status cues without color.

## Motion and transitions

[Motion.css](Frontend/src/styles/Motion.css) defines these shared defaults.

| Use | Existing timing |
| --- | --- |
| Interaction feedback | `--motion-interaction` at 140ms with `ease` |
| State changes such as chevron rotation | `--motion-state` at 180ms with `ease-in-out` |
| Meter values | `--motion-value` at 240ms with `ease-in-out` |
| Surface and page entry | 180ms for surfaces and 240ms for pages with `--motion-enter-ease` |

Use motion where it clarifies feedback, state, or a change of context. Keep keyboard navigation and repeated interactions immediate. Use property-specific CSS transitions for changes that can reverse or retarget, and prefer transform and opacity for movement and fading. Keep input responsive during transitions and make the final state independent of animation events. With reduced motion enabled, the shared stylesheet removes entrance animations and spinner rotation and sets transition durations to zero. Preserve visible status text and check both motion preferences when changing an interaction. See [browser verification](docs/testing.md).
