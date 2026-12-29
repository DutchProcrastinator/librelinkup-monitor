# HANDOFF.md

## Completed
- Bug hunt: fixed DST offsets for naive times, readings lost in dedup, crashes on bad values, meal appended to an unterminated line, `</script>` in meal text breaking the page, mg/dL charts, latest-glucose unit, active-time %, `--serve` ignoring `--labworks`/`--hba1c`, export missing logged meals, server serving its whole directory, cross-site meal POSTs.
- Deployed to the LXC 2026-12-29 and verified.

## Current State
- 26 tests pass. Minor, unfixed: target labels in the hourly patterns and Lab Results stay mmol/L in mg/dL mode; no DNS-rebinding protection. pytest is not installed system-wide, use a throwaway venv.
- Deployed on the small scripts LXC in `~/Documents/Projects/LibreLinkUp-Monitor` (system unit `librelinkup-monitor.service`, port 8000). Deploy: `git pull --ff-only`, then `systemctl restart librelinkup-monitor`.
- Data there comes from `~/Documents/Projects/LibreLinkUp-Importer` (`librelinkup-importer.timer`, every 5 min).
- To test without touching real meals, run the server with `HOME` set to a temp dir (`--demo` still reads and writes `~/Documents/.librelink/meals.jsonl`).

## Food Lookup
- `python foods.py "query"` (`--offline` for cache only). The meal form uses it through `GET /api/foods?q=…[&online=1]` (online needs an `X-Food-Search: 1` header).

## Next Step
- Pick one (ask user which first): daily meal summary (carbs per day), start/end date-time range picker with calendar, or NEVO foods in the meal search.
- Files: `TASKS.md`, `dashboard.py`, `meals.py`, `foods.py`.
