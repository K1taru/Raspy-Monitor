# Raspy Monitor UI design

Raspy Monitor uses dark console surfaces, faint scanlines and grid lines, and green-to-cyan gradients. Green marks healthy and active states, cyan marks information, amber marks caution, and rose marks danger. Readings, status, and available actions lead the interface.

## Design tokens

[App.css](../Frontend/src/styles/App.css) defines the tokens and shared components. Each feature stylesheet owns its layout.

| Role | Convention |
| --- | --- |
| Typography | Use Orbitron for the wordmark, headings, and console labels, JetBrains Mono with tabular numerals for readings and identifiers, and system sans for body text. At the base scale, body text is 14px, data labels are 12px, and panel headings are 18px. Overview readings are 24px and increase to 30px at 48rem. At the default browser text size, the rem scale grows from 100% at a 1280px viewport to 125% at 1760px and above. The scale follows browser text preferences. The Latin variable fonts are served locally with their [licenses](../Frontend/public/fonts/). |
| Spacing | Use a 4px base rhythm, with 8px between related controls and 16px for panel padding and gaps at the base scale. At 30rem and below, panel padding and gaps are 12px at the default browser text size. The dashboard frame caps at 70rem with fluid outer gutters, up to 1400px at the wide desktop scale. |
| Surfaces | Share the 6px control radius and 10px panel radius. Cards use a subtle gradient edge and shadow, inset surfaces use a lighter gradient, and menus and dialogs use the overlay shadow. |
| Color | Use the shared accent gradient for brand text, normal overview readings, primary actions, and the admin badge. Use the meter gradient for progress and the active navigation indicator. Selected filters and tabs use a tinted surface and accent border. Use cyan units alongside the overview readings and use warning and danger colors for readings and icons at their respective thresholds. |
| Controls | Use `.btn` with primary, ghost, danger, and choice variants as needed. Choice controls use `aria-pressed`, and project tabs use `aria-selected`. Use `.field` for text fields and `.range` for native sliders. At the base scale, controls have a 36px minimum height, which increases to 44px when a coarse pointer is available. Text inputs use 1rem text. |
| Feedback | Use `.notice` for inline feedback, `.badge` for short statuses, and [LoadingStatus](../Frontend/src/components/LoadingStatus.jsx) for labeled loading feedback. Keep the feedback visible under reduced motion. |

## Layout and interaction

- [Dashboard](../Frontend/src/styles/Dashboard.css) aligns the toolbar, navigation, panels, and footer to the shared frame. Navigation wraps as needed so each section stays visible. At 56rem the toolbar stays at the top and places Log out beside the account menu. The overview reflows from one panel column to two at 48rem and three equal columns at 76rem. Each metric panel uses two columns of centered reading tiles, with icons for temperature, frequency, and utilization.
- [Charts](../Frontend/src/styles/SystemChart.css) use a 16rem plot, increasing to 20rem at 48rem. The plot legend identifies the visible series. The metric buttons retain their units when narrow charts hide longer axis titles. [Processes](../Frontend/src/styles/ProcessList.css) wraps filters and keeps horizontal table scrolling inside a keyboard-focusable region.
- [Sign-in](../Frontend/src/styles/Login.css) centers the terminal emblem and form in a card up to 24rem wide. At 56rem the card sits beside three feature panels. The six OTP fields start blank, fit narrow widths, and support paste and keyboard editing. A rejected code clears the fields and returns focus to the first digit. Reloading while the challenge is valid resumes the code screen.
- [StepUp](../Frontend/src/components/StepUp.jsx) and [CameraDialog](../Frontend/src/components/CameraDialog.jsx) use the shared native dialog surface. Confirmation actions stack below 30rem. The Change password dialog can reveal both new-password fields and shows a mismatch beside the confirmation field. The camera preview reserves a 4:3 area with a viewport-relative height limit. Check initial focus, Escape, visible dismiss controls, and focus return.
- [Hardware controls](../Frontend/src/styles/SystemControls.css) place the CPU profile and fan controls side by side from 56rem. The [fan curve](../Frontend/src/styles/FanCurve.css) aligns vertical speed sliders with editable temperature and percentage fields. On narrow screens the point bank scrolls inside the card while the speed scale stays visible. The [CI/CD board](../Frontend/src/styles/CicdDashboard.css) places live Pi status beside activity at 56rem and adapts activity rows to the width of their panel.

## Motion

[Motion.css](../Frontend/src/styles/Motion.css) owns timing, easing, and entrance effects. Use one entrance per view or sign-in stage. Pointer navigation and disclosures get a brief transition, and keyboard selection shows the new content immediately. Use property-specific transitions for changes that can reverse, such as the active underline and live meters. Chart traces update in place during polling.

| Use | Timing |
| --- | --- |
| Hover and color feedback | 140ms with standard ease |
| Pointer press | 140ms with ease-out and a subtle scale |
| Chevron state and navigation underline | 180ms with ease-out and immediate updates for keyboard focus |
| Live meters | 240ms with ease-in-out using a left-anchored transform |
| Dashboard views and sign-in introduction | 240ms rise and fade |
| Sign-in stage, metric disclosure, and account menu | 180ms with ease-out, with the menu anchored to its trigger edge |
| Inline feedback entry | 180ms opacity fade |
| Dialog entry | 220ms opacity and a gentle scale from the center |
| System online indicator | Two pulses on dashboard entry |

Reduced motion removes entry, press scaling, and spinner rotation and makes state changes immediate. Verify narrow and wide layouts, long labels, text scaling, keyboard navigation, and reduced motion. See the [browser verification guide](testing.md).
