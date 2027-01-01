# HANDOFF.md

## Completed
- 2027-01-01: tests run on GitHub on every push and pull request (`.github/workflows/test.yml`, calls `DutchProcrastinator/workflows` `@v1` with pytest 9.1.1, Python 3.14, read-only token). Remove that file to roll back.
- 2026-12-31: glucose curve turns red below 3.9 (`dashboard.py`); deployed to the LXC.
- 2026-12-31: optional 24-hour clock toggle, also for entering meal times (`dashboard.py`, `i18n.py`, `README.md`); deployed to the LXC.
- 2026-12-31: fixed the product search hanging on "Searching..." by moving to `search.openfoodfacts.org`; deployed.
- 2026-12-30: optional calories, fat and protein on meals; Dutch dish aliases and NEVO 2025 in meal search; deployed.

## Current State
- 34 tests pass; nothing uncommitted. NEVO results not checked visually; meal form and 24-hour time fields not yet tried on a real phone.
- NEVO results have no serving size, so grams are entered by hand.
- Minor, unfixed: target labels in the hourly patterns and Lab Results stay mmol/L in mg/dL mode; no DNS-rebinding protection or login.
- If online search fails, cached products and NEVO still work.
- Deployed on the small scripts LXC in `~/Documents/Projects/LibreLinkUp-Monitor` (system unit `librelinkup-monitor.service`, port 8000). Deploy: `git pull --ff-only`, then `systemctl restart librelinkup-monitor`. A newer NEVO zip must also be copied to its `~/Documents/.librelink`.
- Data there comes from `~/Documents/Projects/LibreLinkUp-Importer` (`librelinkup-importer.timer`, every 5 min).
- Food lookup: `python foods.py "query"` (`--offline`), or `GET /api/foods?q=…[&online=1]` (online needs an `X-Food-Search: 1` header).

## Next Step
- Pick one (ask user which first): daily meal summary (carbs per day), or start/end date-time range picker with calendar (its time inputs must follow the 24-hour toggle).
- Files: `TASKS.md`, `dashboard.py`.
