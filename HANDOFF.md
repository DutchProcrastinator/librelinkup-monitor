# HANDOFF.md

## Completed
- Meals with several items (2026-12-30; tried in the desktop browser; deployed to the LXC the same day). Files: `meals.py`, `dashboard.py`, `i18n.py`.
- Product search in the meal form (Open Food Facts, sold in the Netherlands) with a local product cache; header wraps on phones. Files: `foods.py`, `dashboard.py`, `i18n.py`, `tests/test_foods.py`.
- Researched phone meal loggers: none fit (no public API, no meal time, or no documented diary read), so meals are logged in the dashboard.
- Deployed to the LXC 2026-12-29; service active, search endpoint answered there.

- Meal search: Dutch dish aliases and NEVO dishes (`foods.py`, zip in `~/Documents/.librelink`). Deployed to the LXC 2026-12-30 (zip copied to its `~/Documents/.librelink`; a newer NEVO release must be copied there too).

## Current State
- 30 tests pass. Not yet tried on a real phone.
- Minor, unfixed: target labels in the hourly patterns and Lab Results stay mmol/L in mg/dL mode; no DNS-rebinding protection or login.
- Open Food Facts often answers 503; cached products still work.
- Deployed on the small scripts LXC in `~/Documents/Projects/LibreLinkUp-Monitor` (system unit `librelinkup-monitor.service`, port 8000). Deploy: `git pull --ff-only`, then `systemctl restart librelinkup-monitor`.
- Data there comes from `~/Documents/Projects/LibreLinkUp-Importer` (`librelinkup-importer.timer`, every 5 min).
- Food lookup: `python foods.py "query"` (`--offline`), or `GET /api/foods?q=…[&online=1]` (online needs an `X-Food-Search: 1` header).

## Next Step
- Pick one (ask user which first): daily meal summary (carbs per day), start/end date-time range picker with calendar.
- Files: `TASKS.md`, `dashboard.py`, `foods.py`.
