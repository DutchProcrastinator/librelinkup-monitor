# HANDOFF.md

## Completed
- Logged meals can be edited or deleted: "Logged Meals" card and edit dialog (`dashboard.py`, `i18n.py`), `PUT`/`DELETE /api/meals`, update/delete helpers (`meals.py`), tests in `tests/test_meals.py`; `README.md`, `TASKS.md`, `DECISIONS.md` updated.
- Rewriting `meals.jsonl` keeps its owner and mode (on the server it is owned by another user than the service's).
- Tested in browser on isolated demo data; deployed to the LXC 2026-12-29.

## Current State
- 15 tests pass; no known bugs. pytest is not installed system-wide, use a throwaway venv.
- Deployed on the small scripts LXC in `~/Documents/Projects/LibreLinkUp-Monitor` (system unit `librelinkup-monitor.service`, port 8000). Deploy: `git pull --ff-only`, then `systemctl restart librelinkup-monitor`.
- Data there comes from `~/Documents/Projects/LibreLinkUp-Importer` (`librelinkup-importer.timer`, every 5 min).
- To test without touching real meals, run the server with `HOME` set to a temp dir (`--demo` still reads and writes `~/Documents/.librelink/meals.jsonl`).

## Next Step
- Pick one (ask user which first): daily meal summary (carbs per day), start/end date-time range picker with calendar, or research a free phone meal-logging app with an API.
- Files: `TASKS.md`, `dashboard.py`, `meals.py`.
