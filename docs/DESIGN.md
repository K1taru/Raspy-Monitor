# Raspy Monitor UI design

Raspy Monitor uses dark slate surfaces, green for active or healthy states, cyan for information, amber for caution, and rose for danger. Readings, status, and available actions lead the interface.

## Design tokens

[App.css](../Frontend/src/styles/App.css) defines the tokens and shared components. Each feature stylesheet owns its layout.

| Role | Convention |
| --- | --- |
| Typography | System sans for headings, labels, and controls. System monospace with tabular numerals for readings, timestamps, and release identifiers. Use the 12, 14, 16, 18, and 20px steps for supporting text, body text, and panel headings. Page titles and the sign-in display headline scale within their own ranges. |
| Spacing | A 4px base rhythm. Use 8px for closely related controls, 12–16px within sections, and the fluid panel and layout gaps between groups. |
| Surfaces | Share the 8px control radius and 12px panel radius. Use borders to distinguish panels and reserve elevation for menus and dialogs. |
| Color | Use text and surface tokens for the default state. Pair semantic color with a label, value, or meaningful selected state. Use the common focus outline and verify its visibility against the surrounding surface. |
| Controls | Use `.btn` with primary, ghost, danger, and choice variants as needed. Choice controls use `aria-pressed`, and project tabs use `aria-selected`. Use `.field` for text fields and `.range` for native sliders. Keep common controls at least 44px tall. |
| Feedback | Use `.notice` for inline feedback, `.badge` for short statuses, and [LoadingStatus](../Frontend/src/components/LoadingStatus.jsx) for labeled loading feedback. Keep the feedback visible under reduced motion. |

## Layout and interaction

- [Dashboard](../Frontend/src/styles/Dashboard.css) shares a centered 88rem container and fluid gutters across the header, navigation, content, and footer. Navigation wraps as needed so each section stays visible. The overview reflows from one column to two at 48rem and three at 76rem. The desktop gives CPU readings and core meters a wider column.
- [Charts](../Frontend/src/styles/SystemChart.css) scale the plot height between 15rem and 26rem. Metric buttons serve as the legend and retain the units when narrow charts hide the longer axis titles. [Processes](../Frontend/src/styles/ProcessList.css) wraps filters and keeps horizontal table scrolling inside a keyboard-focusable region.
- [Sign-in](../Frontend/src/styles/Login.css) uses one centered form below 56rem and adds the product introduction on wider layouts. OTP entry preserves all six fields at narrow widths and supports paste and keyboard editing.
- [StepUp](../Frontend/src/components/StepUp.jsx) and [CameraDialog](../Frontend/src/components/CameraDialog.jsx) use the shared native dialog surface. Confirmation actions stack below 30rem. The camera preview reserves a 4:3 area with a viewport-relative height limit. Check initial focus, Escape, visible dismiss controls, and focus return.
- [Hardware controls](../Frontend/src/styles/SystemControls.css) and the [fan curve](../Frontend/src/styles/FanCurve.css) use labeled native ranges and visible row actions. The [CI/CD board](../Frontend/src/styles/CicdDashboard.css) places live Pi status beside activity at 56rem and adapts activity rows to the width of their panel.

## Motion

[Motion.css](../Frontend/src/styles/Motion.css) owns timing and easing. Use property-specific transitions for feedback or updates that can be interrupted. Keep tab switches, section disclosure, and live chart refreshes immediate.

| Use | Timing |
| --- | --- |
| Hover and color feedback | 140ms with standard ease |
| Pointer press | 140ms with ease-out and a subtle scale |
| Chevron state | 180ms with ease-out and immediate updates for keyboard focus |
| Live meters | 240ms with ease-in-out using a left-anchored transform |
| Sign-in stage and feedback entry | 180ms opacity fade |
| Dialog entry | 220ms opacity and a gentle scale from the center |

Reduced motion removes entry, press scaling, and spinner rotation and makes state changes immediate. Verify narrow and wide layouts, long labels, text scaling, keyboard navigation, and reduced motion. See the [browser verification guide](testing.md).
