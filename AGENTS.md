# AGENTS.md

## Project Overview
`LibreLinkUp-Monitor` — Python CLI and dashboard toolkit for visualizing, summarizing, and exporting FreeStyle Libre 2 glucose data from `glucose.jsonl`.

## Cold-Start Rules
- Read `HANDOFF.md` (if present), `TASKS.md`, and `DECISIONS.md` before exploring or editing files.
- Keep `AGENTS.md` strictly under 60 lines.

## State-Sync Rules
- Verify scripts/tests run cleanly before committing.
- Keep `TASKS.md`, `DECISIONS.md`, `README.md`, and `HANDOFF.md` current as work progresses.

## Coding Standards (Python)
- Target Python 3.11+.
- Keep functions small, single-purpose, and well-typed.
- Support reading `glucose.jsonl` without mutating the source file.

## Verification
- Run `python -m pytest` (use a throwaway venv if pytest is missing) or the relevant CLI/dashboard script before committing.
- Try the dashboard with `HOME` set to a temp dir: even `--demo` reads and writes the real `meals.jsonl`.

## Architecture
- No third-party runtime dependencies. Personal data (meals, product cache) lives in `~/Documents/.librelink`, never in the repo.
- Dashboard times shown in the browser go through `clock()` so the 24-hour toggle applies.
- Open Food Facts: search online only on an explicit action (10/min limit); cache every returned product.
- NEVO: read from the RIVM `NEVO*.zip` next to the food cache; never commit or download it (the user accepts RIVM's conditions). Keep values unchanged and show the version.

## Git Hygiene
- Make small, atomic commits after verified changes.
- Always `git push` to `origin` without asking first when a remote is configured.
