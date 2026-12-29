# HANDOFF.md

## Completed
- Bug hunt: fixed DST offsets for naive times, readings lost in dedup, crashes on bad values, meal appended to an unterminated line, `</script>` in meal text breaking the page, mg/dL charts, latest-glucose unit, active-time %, `--serve` ignoring `--labworks`/`--hba1c`, export missing logged meals, server serving its whole directory, cross-site meal POSTs.
- Not yet deployed to the LXC.

## Current State
- 22 tests pass. Minor, unfixed: target labels in the hourly patterns and Lab Results stay mmol/L in mg/dL mode; no DNS-rebinding protection. pytest is not installed system-wide, use a throwaway venv.
- Deployed on the small scripts LXC in `~/Documents/Projects/LibreLinkUp-Monitor` (system unit `librelinkup-monitor.service`, port 8000). Deploy: `git pull --ff-only`, then `systemctl restart librelinkup-monitor`.
- Data there comes from `~/Documents/Projects/LibreLinkUp-Importer` (`librelinkup-importer.timer`, every 5 min).
- To test without touching real meals, run the server with `HOME` set to a temp dir (`--demo` still reads and writes `~/Documents/.librelink/meals.jsonl`).

## Next Step
- Deploy the fixes, then pick one (ask user which first): daily meal summary (carbs per day), start/end date-time range picker with calendar, or research a free phone meal-logging app with an API.
- Files: `TASKS.md`, `dashboard.py`, `meals.py`.
