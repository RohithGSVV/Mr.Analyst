CREATE TABLE IF NOT EXISTS teams (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, aliases TEXT NOT NULL, region TEXT NOT NULL, game TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, game TEXT NOT NULL, region TEXT NOT NULL,
 organizer TEXT NOT NULL, category TEXT NOT NULL, tier TEXT, start_date TEXT NOT NULL, end_date TEXT NOT NULL, source TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS results (
 event_id TEXT NOT NULL REFERENCES events(id), team_id TEXT NOT NULL REFERENCES teams(id), stage TEXT NOT NULL,
 placement INTEGER, matches INTEGER, wins INTEGER, finish_points INTEGER, points INTEGER, source TEXT NOT NULL,
 PRIMARY KEY(event_id, team_id, stage)
);
CREATE TABLE IF NOT EXISTS reviews (
 team_id TEXT NOT NULL REFERENCES teams(id), event_id TEXT NOT NULL REFERENCES events(id), stage TEXT NOT NULL,
 round_no INTEGER NOT NULL, map TEXT NOT NULL, phase INTEGER NOT NULL, alive INTEGER NOT NULL, inside INTEGER NOT NULL,
 reveal INTEGER NOT NULL, depart INTEGER, entry INTEGER, majority INTEGER, losses INTEGER, finishes INTEGER,
 origin TEXT NOT NULL, via TEXT NOT NULL, destination TEXT NOT NULL, mode TEXT NOT NULL, shape TEXT NOT NULL,
 source TEXT NOT NULL, vod_second INTEGER NOT NULL,
 PRIMARY KEY(team_id,event_id,stage,round_no,phase)
);
CREATE TABLE IF NOT EXISTS matches (
 event_id TEXT NOT NULL REFERENCES events(id), stage TEXT NOT NULL, round_no INTEGER NOT NULL, map TEXT NOT NULL,
 PRIMARY KEY(event_id,stage,round_no)
);

CREATE TABLE IF NOT EXISTS rankings (
  team_id TEXT NOT NULL REFERENCES teams(id), observed_on TEXT NOT NULL, rank_no INTEGER NOT NULL,
  total_points INTEGER NOT NULL, wins INTEGER NOT NULL, status TEXT NOT NULL, PRIMARY KEY(team_id,observed_on)
);
CREATE TABLE IF NOT EXISTS broadcasts (
  url TEXT PRIMARY KEY, platform TEXT NOT NULL, channel TEXT NOT NULL, title TEXT NOT NULL,
  published TEXT NOT NULL, seen_at TEXT NOT NULL, kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_log (
  source_name TEXT PRIMARY KEY, status TEXT NOT NULL, checked_at TEXT NOT NULL, success_at TEXT, item_count INTEGER
);
