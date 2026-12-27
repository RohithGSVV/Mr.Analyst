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

## Phase-by-phase plan

The goal is to let a coach search a team, see how it responds to different circles and opponents, and open the footage behind each claim. Start locally with BGMI and GodLike. Use 2024 as the baseline for results and record footage coverage separately for every match.

| Phase | Status | Work and how to check it |
| --- | --- | --- |
| 1. Local BGMI archive | Available | Keep teams, aliases, regions, dated KRAFTON official and third-party events, results and source links in SQLite. Search GodLike, open stage standings and compare shared events by tier and stage. Coverage varies by event. |
| 2. Review a rotation | Available | Record reveal, departure, first entry, majority entry, route, formation, losses and confirmed zone finishes. Compare inside, split and outside starts. Edit a zone and check that the old copy disappears. |
| 3. Read map and gameplay feeds | Experimental, current phase | Review BMPS 2026 Grand finals Match 14. Use OpenCV on selected frames to locate the white circle, estimate an orange label position and count green status bars. Open the linked footage to check each observation. |
| 4. Build a verified match timeline | Next | Pair recordings using the in-game clock, flag replays and cuts, calibrate camera pan and zoom against map landmarks, and read team tags, clock, kill feed and utility counts with OCR. Track identities across changes in team order. Queue uncertain readings for correction. Compare a complete match against manual labels and report missed detections, false positives, timing error and unobserved intervals. |
| 5. Compare team decisions | Planned | Expand from GodLike to other BGMI teams. Compare drop locations, vehicle use, split and regroup patterns, early and late entry, gatekeeping, utility use, losses and finishes by zone. Separate S-tier from lower tiers and league from playoffs and finals. Show reviewed sample sizes, roster changes and footage gaps alongside each comparison. |
| 6. Automate collection | Deferred | Extend the optional listings collector to match authorized YouTube and Kick recordings to events. Add resumable processing, duplicate checks, review queues and coverage tracking. Reprocess a recording without duplicating a match. Publish only verified observations to team profiles. |
| 7. Offer team access | Deferred | After local validation, evaluate hosting and processing costs. Add team accounts, workspace isolation, backups, a three-day trial and subscriptions. Validate access and restore tests before inviting teams. |
| 8. Expand to PUBG Mobile | Later | Add separate competition, roster and map data. Recalibrate broadcast layouts and repeat the validation process before sharing analysis across regions. |

AI is optional throughout. The analyst can already cite recorded results, reviews and selected GodLike observations. Phase 4 is the next step toward automatic match analysis. A finish total or a broadcast listing alone cannot tell us the route a team took.

## Try the Match lab

Open [Match lab](http://127.0.0.1:8765/#matchLab) to step through nine moments from GodLike’s Erangel win. The fixed case study stays labeled GodLike when you browse other teams. Compare the [map feed](https://www.youtube.com/watch?v=Iv8GFGchTUM&t=7421s) and [gameplay feed](https://www.youtube.com/watch?v=WhnQzZb04jk&t=7421s), then jump to [29:06 in game](https://www.youtube.com/watch?v=WhnQzZb04jk&t=7483s). The smoke inventory changed from 14 each to 13 for GodLike and three for Nebula. Review the terrain and cover before drawing conclusions about why.

The timeline in `match14.json` combines measured positions and green bars with visual checks of team identity, clock, finishes and utilities. The [match result](https://community.iqoo.com/in/thread/159732) is separate. These samples have gaps and stay outside the rotation database. Timestamps open near each observation and the feeds can differ by a few seconds.

1. Expand **Analyse a local screenshot or video frame with OpenCV**. Select an authorized, uncropped 16:9 image or video. Pause the video on a clear frame.
2. Choose **Map**, **Gameplay · side table** or **Gameplay · final two** and select **Analyse frame**. The browser sends one resized frame to the local server. The app does not store it or send it to NVIDIA.
3. Check the overlay and team identity against the recording. The map view estimates a label anchor. A 100% radius reading puts that anchor on the boundary. Edge support measures how many sampled angles have white pixels near the ring. It is not an accuracy score. A new circle changes the reference point. Team colours, HUD rows and banner order can change. A missing bar count is unknown.
4. Use **Rotation review** for confirmed observations. Save both the footage timestamp and the in-game timings. Never infer per-zone finishes from a running tally spanning multiple phases.

To sample a local recording every five seconds, run the following from the project directory. Change the path, layout and time range to match your recording. Layouts are `map`, `table` and `duel`.

```powershell
.\.venv\Scripts\python.exe vision.py "D:\Footage\match14.mp4" --layout map --start 60 --end 120 --step 5
```

Each line is a JSON measurement at a requested video second. The map crop starts at x = 320 on a 1330 × 748 frame. Coordinates are relative to that crop. The fields `dx` and `dy` use circle radii with positive directions right and down. The command leaves the database unchanged.

## Explore the local archive

Open Team directory to select a profile. Team form uses the event end year, stage, tier and organizer filters. Each placement has equal weight. Finish point share is the sum of known finish points divided by the corresponding total points. Remaining points may include bonuses. Blank values are unknown. KIE rankings have a separate snapshot date.

Head to head includes only results for the same event and stage. The point difference is the selected team's score minus its opponent's score. Select an event name to see its saved standings. The directory and standings cover the full archive. Analytical views run locally, with optional NVIDIA calls when you explicitly request an answer or note.

## AI scouting notes

Sign into [NVIDIA Build](https://build.nvidia.com/thinkingmachines/inkling-2-mini) and select **Generate API Key**. Copy `.env.example` to `.env` if a local configuration does not exist, then set `NVIDIA_API_KEY` there and restart. The server calls `thinkingmachines/inkling-2-mini` at NVIDIA's chat completions endpoint. The provider offers a free prototype endpoint subject to account availability and quota.

Generating a note uses the filtered aggregate stats and up to 60 of the newest matching phase observations, sorted by event end date, stage, match and zone. Each example includes the event, four game-clock fields and an explicit citation ID. The app sends these records to NVIDIA. The browser displays source references beside the generated note. Local data entry, search, filtering and statistics work without a key.

## Coverage and review workflow

The starter catalog includes sourced GodLike results from BGMS 2024 (league and playoffs), BMPS 2024, BGIS 2025 and BMPS 2026. Calendar entries can appear before participation is confirmed. Dates are event windows in India. Links on results and calendar rows lead to their sources. The local app starts with scheduled collection off. It uses the existing database, or a small GodLike starter catalog on a clean install. To maintain the initial seed, edit `catalog.json` and run `python sync_catalog.py`. IDs must stay stable when an organizer changes dates or spelling. The sync updates matching rows transactionally and preserves match reviews.

Search by team name, alias or region. Narrow the results table and rotation views independently by event tier, organizer type and competitive stage. Missing values display as a dash. Finish points follow each event's scoring system and can differ from the number of eliminations.

Choose **Log a phase** after reviewing a broadcast or team POV. Enter one observation per team, event, stage, match number and circle phase. Match numbers are stage-wide. Use game-clock seconds for reveal, departure, first entry of an outside player and majority entry. Use separate video-clock seconds for the footage link. YouTube links open at the saved timestamp. For other providers the timestamp is shown beside the link. Use **Edit review** to change a zone or correct the map on a single-review match. If other teams or zones share the match, check **Apply this map to all teams and zones** to correct them together. Moving onto an occupied zone is blocked. **Delete review** asks for confirmation and removes the match record when its last review is deleted.

Record which players were already inside using the alive and inside counts at reveal. The analysis groups observations into all inside, all outside and split starts. Median entry time uses observed majority-entry timestamps for phases without a majority already inside. Record zero finishes only when coverage supports a complete zero count. Leave uncovered values blank. The zone chart shows assigned finishes and the number of scored phases per reviewed phase. Route history begins empty until footage is reviewed.

## Automatic updates

Use the project's virtual environment for subsequent launches. Run only one collector per database. Running python collect.py from that environment triggers a refresh immediately. Set AUTO_COLLECT=1 in .env and restart only when you want scheduled collection. It checks KRAFTON every six hours and broadcast listings every 30 minutes while the server runs. The status table records successes and failures, retaining the most recent successful counts. Load newer records to see a completed sync.

The importer reads KRAFTON India Esports tournament cards, third-party listings, the ranking table and compatible grand-finals leaderboards. Dates are the organizer's event windows, which can include registration. Official listings take precedence over the starter dates. Rankings are dated in India and updated in place for the same day. Team labels are normalized for punctuation and spacing. Rebrands can still produce multiple profiles. The Indian circuit includes international teams, so a team's home region requires separate confirmation.

YouTube discovery reads recent public feed titles from KRAFTON India Esports, Skyesports, Upthrust and NODWIN. The optional Kick connector checks live channel titles using server credentials from https://kick.com/settings/developer. Set KICK_CLIENT_ID, KICK_CLIENT_SECRET and KICK_CHANNELS (comma-separated channel slugs) in .env before restarting. Links are candidates based on title matching. A stream listing does not establish movement, participation or kills. Video analysis requires a separate authorized footage source. The app currently stores phase reviews entered by the analyst.

Ask the analyst sends a question, the latest ranking, up to 40 results and up to 20 phase observations for one team to NVIDIA. GodLike questions also include the Match 14 sample notes and result. Each item has a source ID. Repeated identical requests reuse a small in-memory cache. Private team accounts, subscriptions and public hosting are outside this local build.

## Verify

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```
