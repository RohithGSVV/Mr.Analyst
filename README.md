# Mr.Analyst

A private, local scouting workspace for BGMI, starting with GodLike Esports and selected tournament records from 2024 onward.

## Run on Windows

The local dashboard needs Python 3.11+. The optional background collector also needs Google Chrome and the packages in requirements.txt.

```powershell
cd D:\WorkSpace\Mr.Analyst
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:8765. Use `python app.py --port 8766` to select another port. The server listens on loopback. Reviews are saved in `data/analyst.sqlite` across restarts. Back up this file with the server stopped.

For PostgreSQL, install `python -m pip install -r requirements-postgres.txt` and set `DATABASE_URL` to a PostgreSQL connection URI in your environment or local `.env`. Startup creates tables and imports the catalog. Pointing at another database starts a separate workspace.

## Explore the local archive

Open Team directory to select a profile. Team form uses the event end year, stage, tier and organizer filters. Each placement has equal weight. Finish point share is the sum of known finish points divided by the corresponding total points. Remaining points may include bonuses. Blank values are unknown. KIE rankings have a separate snapshot date.

Head to head includes only results for the same event and stage. The point difference is the selected team's score minus its opponent's score. Select an event name to see its saved standings. The directory and standings cover the full archive. Analytical views run locally, with optional NVIDIA calls when you explicitly request an answer or note.

## AI scouting notes

Sign into [NVIDIA Build](https://build.nvidia.com/thinkingmachines/inkling-2-mini) and select **Generate API Key**. Copy `.env.example` to `.env` if a local configuration does not exist, then set `NVIDIA_API_KEY` there and restart. The server calls `thinkingmachines/inkling-2-mini` at NVIDIA's chat completions endpoint. The provider offers a free prototype endpoint subject to account availability and quota.

Generating a note sends the filtered aggregate stats and up to 60 selected phase observations to NVIDIA. The browser displays source references beside the generated note. Local data entry, search, filtering and statistics work without a key.

## Coverage and review workflow

The starter catalog includes sourced GodLike results from BGMS 2024 (league and playoffs), BMPS 2024, BGIS 2025 and BMPS 2026. Calendar entries can appear before participation is confirmed. Dates are event windows in India. Links on results and calendar rows lead to their sources. The local app starts with scheduled collection off. It uses the existing database, or a small GodLike starter catalog on a clean install. To maintain the initial seed, edit `catalog.json` and run `python sync_catalog.py`. IDs must stay stable when an organizer changes dates or spelling. The sync updates matching rows transactionally and preserves match reviews.

Search by team name, alias or region. Narrow the results table and rotation views independently by event tier, organizer type and competitive stage. Missing values display as a dash. Finish points follow each event's scoring system and can differ from the number of eliminations.

Choose **Log a phase** after reviewing a broadcast or team POV. Enter one observation per team, event, stage, match number and circle phase. Match numbers are stage-wide. Use game-clock seconds for reveal, departure, first entry of an outside player and majority entry. Use separate video-clock seconds for the footage link. YouTube links open at the saved timestamp. For other providers the timestamp is shown beside the link. Edit an existing review to correct or complete its evidence.

Record which players were already inside using the alive and inside counts at reveal. The analysis groups observations into all inside, all outside and split starts. Median entry time uses observed majority-entry timestamps for phases without a majority already inside. Record zero finishes only when coverage supports a complete zero count. Leave uncovered values blank. The zone chart shows assigned finishes and the number of scored phases per reviewed phase. Route history begins empty until footage is reviewed.

## Automatic updates

Use the project's virtual environment for subsequent launches. Run only one collector per database. Running python collect.py from that environment triggers a refresh immediately. Set AUTO_COLLECT=1 in .env and restart only when you want scheduled collection. It checks KRAFTON every six hours and broadcast listings every 30 minutes while the server runs. The status table records successes and failures, retaining the most recent successful counts. Load newer records to see a completed sync.

The importer reads KRAFTON India Esports tournament cards, third-party listings, the ranking table and compatible grand-finals leaderboards. Dates are the organizer's event windows, which can include registration. Official listings take precedence over the starter dates. Rankings are dated in India and updated in place for the same day. Team labels are normalized for punctuation and spacing. Rebrands can still produce multiple profiles. The Indian circuit includes international teams, so a team's home region requires separate confirmation.

YouTube discovery reads recent public feed titles from KRAFTON India Esports, Skyesports, Upthrust and NODWIN. The optional Kick connector checks live channel titles using server credentials from https://kick.com/settings/developer. Set KICK_CLIENT_ID, KICK_CLIENT_SECRET and KICK_CHANNELS (comma-separated channel slugs) in .env before restarting. Links are candidates based on title matching. A stream listing does not establish movement, participation or kills. Video analysis requires a separate authorized footage source. The app currently stores phase reviews entered by the analyst.

Ask the analyst sends a question, the latest ranking, up to 40 results and up to 20 phase observations for one team to NVIDIA. Repeated identical requests reuse a small in-memory cache. Private team accounts, subscriptions and public hosting are outside this local build.

## Verify

```powershell
python -m unittest -v
```
