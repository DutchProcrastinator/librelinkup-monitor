# HANDOFF.md

## Completed
- 2026-12-31: optional 24-hour clock toggle, also for meal times. Tested in the browser with demo data; pushed, not yet deployed to the LXC.
- 2026-12-31: fixed the product search hanging on "Searching..." by moving to `search.openfoodfacts.org`; deployed to the LXC.
- 2026-12-30: meals store optional calories, fat and protein (form, list, tooltip, CSV). Tested in the browser with demo data; deployed to the LXC.
- 2026-12-30: meal search knows Dutch dish aliases and includes NEVO 2025 dishes and unpackaged food; deployed to the LXC with the zip. Files: `foods.py`, `dashboard.py`, `i18n.py`, `tests/test_foods.py`, `README.md`.
- Earlier: meals with several items, Open Food Facts product search with a local cache (both deployed).

## Current State
- 34 tests pass; nothing uncommitted. NEVO results not checked visually in the form; meal form not yet tried on a real phone.
- NEVO results have no serving size, so grams are entered by hand.
- Minor, unfixed: target labels in the hourly patterns and Lab Results stay mmol/L in mg/dL mode; no DNS-rebinding protection or login.
- If online search fails, cached products and NEVO still work.
- Deployed on the small scripts LXC in `~/Documents/Projects/LibreLinkUp-Monitor` (system unit `librelinkup-monitor.service`, port 8000). Deploy: `git pull --ff-only`, then `systemctl restart librelinkup-monitor`. A newer NEVO zip must also be copied to its `~/Documents/.librelink`.
- Data there comes from `~/Documents/Projects/LibreLinkUp-Importer` (`librelinkup-importer.timer`, every 5 min).
- Food lookup: `python foods.py "query"` (`--offline`), or `GET /api/foods?q=…[&online=1]` (online needs an `X-Food-Search: 1` header).

## Next Step
- Pick one (ask user which first): daily meal summary (carbs per day), or start/end date-time range picker with calendar.
- Files: `TASKS.md`, `dashboard.py`.
