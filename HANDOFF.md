# HANDOFF.md

## Completed
- Edit/delete logged meals ("Logged Meals" card, `meals.py`, `PUT`/`DELETE /api/meals`); verified in browser on isolated demo data, 15 tests pass. Deployed to the LXC 2026-12-29.
- Dashboard handles data gaps: curves break at >30 min gaps, empty periods clear the KPIs (`dashboard.py`); verified in browser on synthetic data, 14 tests pass.
- Dashboard auto-refresh no longer closes the meal form or resets UI: reload is JS-driven and paused while a dialog is open or a text field is focused; meal draft, AGP toggle, hidden legend series, scroll and disclaimer dismissal persist (`dashboard.py`).
- Meal form now translated (moved its HTML before the i18n pass; added `paused` to `i18n.py`).
- Verified in browser on demo data (`--demo --serve --port 8765`); 14 tests pass.

## Current State
- Deployed on the small scripts LXC in `~/Documents/Projects/LibreLinkUp-Monitor` (system unit `librelinkup-monitor.service`, port 8000). Deploy: `git pull --ff-only`, then `systemctl restart librelinkup-monitor`.
- Data there comes from `~/Documents/Projects/LibreLinkUp-Importer` (`librelinkup-importer.timer`, every 5 min; re-enabled 2026-12-29).
- Clean working tree on `main`, in sync with `origin`.
- pytest not installed system-wide; use a throwaway venv.

## Next Step
- Pick one (ask user which first): daily meal summary (carbs per day), start/end date-time range picker with calendar, or research a free phone meal-logging app with an API.
- Files: `TASKS.md`, `dashboard.py`, `meals.py`.
