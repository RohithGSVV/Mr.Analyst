# Mr.Analyst

A private, local scouting workspace for BGMI, starting with GodLike Esports and selected tournament records from 2024 onward.

## Run on Windows

Requires Python 3.11+. The default SQLite backend uses the Python standard library.

```powershell
cd D:\WorkSpace\Mr.Analyst
python app.py
```

Open http://127.0.0.1:8765. Use `python app.py --port 8766` to select another port. The server listens on loopback. Reviews are saved in `data/analyst.sqlite` across restarts. Back up this file with the server stopped.

For PostgreSQL, install `python -m pip install -r requirements-postgres.txt` and set `DATABASE_URL` to a PostgreSQL connection URI in your environment or local `.env`. Startup creates tables and imports the catalog. Pointing at another database starts a separate workspace.

## AI scouting notes

Sign into [NVIDIA Build](https://build.nvidia.com/thinkingmachines/inkling-2-mini) and select **Generate API Key**. Copy `.env.example` to `.env` if a local configuration does not exist, then set `NVIDIA_API_KEY` there and restart. The server calls `thinkingmachines/inkling-2-mini` at NVIDIA's chat completions endpoint. The provider offers a free prototype endpoint subject to account availability and quota.

Generating a note sends the filtered aggregate stats and up to 60 selected phase observations to NVIDIA. The browser displays source references beside the generated note. Local data entry, search, filtering and statistics work without a key.

## Coverage and review workflow

The starter catalog includes sourced GodLike results from BGMS 2024 (league and playoffs), BMPS 2024, BGIS 2025 and BMPS 2026. Calendar entries can appear before participation is confirmed. Dates are event windows in India. Links on results and calendar rows lead to their sources. The initial catalog is curated. To maintain it, edit `catalog.json` and run `python sync_catalog.py`. IDs must stay stable when an organizer changes dates or spelling. The sync updates matching rows transactionally and preserves match reviews.

Search by team name, alias or region. Narrow the results table and rotation views independently by event tier, organizer type and competitive stage. Missing values display as a dash. Finish points follow each event's scoring system and can differ from the number of eliminations.

Choose **Log a phase** after reviewing a broadcast or team POV. Enter one observation per team, event, stage, match number and circle phase. Match numbers are stage-wide. Use game-clock seconds for reveal, departure, first entry of an outside player and majority entry. Use separate video-clock seconds for the footage link. YouTube links open at the saved timestamp. For other providers the timestamp is shown beside the link. Edit an existing review to correct or complete its evidence.

Record which players were already inside using the alive and inside counts at reveal. The analysis groups observations into all inside, all outside and split starts. Median entry time uses observed majority-entry timestamps for phases without a majority already inside. Record zero finishes only when coverage supports a complete zero count. Leave uncovered values blank. The zone chart shows assigned finishes and the number of scored phases per reviewed phase. Route history begins empty until footage is reviewed.

## Verify

```powershell
python -m unittest -v
```
