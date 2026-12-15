# Monitoring

## Purpose and Scope

Monitoring covers current Pi health, historical samples, charts, and viewing, searching, or sorting the active process list.

## Key Files and Entry Points

- [Dashboard](../../Frontend/src/pages/Dashboard.jsx) fetches current data and history. [SystemChart](../../Frontend/src/components/SystemChart.jsx) displays time ranges and [ProcessList](../../Frontend/src/components/ProcessList.jsx) polls and filters processes.
- [Metrics routes](../../Backend/routes/metrics/system.py) expose `GET /metrics/current` and `GET /metrics/history`. The [process route](../../Backend/routes/metrics/processes.py) exposes `GET /processes`. All require a session.
- [Metrics service](../../Backend/services/metrics.py) reads psutil and Linux data, collects samples, and prunes SQLite history.

## Data and Control Flow

The dashboard polls current metrics every two seconds and refreshes the default history query every 30 seconds. The process view polls every five seconds while mounted. Independently, the backend samples approximately once a minute and prunes data older than 24 hours. History returns UTC timestamps in ascending order. The API clamps the requested range to 1–24 hours. The chart offers 1, 6, and 24 hour views. The series controls show the units and selected state, and the focused chart uses the arrow keys to inspect samples. The process table scrolls horizontally within its own focusable region on narrow screens.

## Rules and Constraints

Keep collection cadence, browser polling, and history retention separate. If a metric changes units or shape, trace the live response, stored samples if applicable, history response, and display formatting. Clear timers when views unmount and keep chart updates readable without replaying animations on every poll.

## Common Change Scenarios

- Adding a live metric starts in `get_system_metrics`. Include storage and history changes if the metric needs a trend.
- Changing process display starts in ProcessList. Check the process service and endpoint when changing the fields available to the client.

## Testing and Verification

Use the [HTTPS browser test](../../Frontend/tests/security.spec.js) for authenticated polling and charts and the [responsive browser tests](../../Frontend/tests/responsive.spec.js) for chart selection, table sorting and filtering, and dashboard breakpoints. For history data changes, check UTC ordering and each supported range using the [local development setup](../../setup/SETUP.md).

## Related Documentation

[Architecture](../architecture.md) covers collection and storage. [Design](../../DESIGN.md) covers data presentation, responsive layouts, and motion.
