from collections import defaultdict
from statistics import median
from urllib.parse import urlsplit
from db import query

STAGES = ("Qualifiers", "League", "Semifinals", "Playoffs", "Grand finals")
MAPS = ("Erangel", "Miramar", "Sanhok", "Vikendi", "Rondo", "Livik")
MODES = ("Unclear", "On foot", "Vehicle", "Mixed", "Held position")
SHAPES = ("Unclear", "Together", "Split", "Regrouping")

def integer(data, field, low, high, optional=False):
    value = data.get(field)
    if optional and value in ("", None):
        return None
    if isinstance(value, bool) or not str(value).isascii() or not str(value).isdigit():
        raise ValueError(f"{field} must be a whole number")
    n = int(value)
    if not low <= n <= high:
        raise ValueError(f"{field} must be between {low} and {high}")
    return n

def save_review(db, data):
    review = {}
    for field in ("team_id", "event_id", "stage", "map", "origin", "via", "destination", "mode", "shape", "source"):
        value = data.get(field, "")
        if not isinstance(value, str) or len(value) > (2048 if field == "source" else 200):
            raise ValueError(f"Invalid {field}")
        review[field] = value.strip()
    for field, choices in (("map", MAPS), ("stage", STAGES), ("mode", MODES), ("shape", SHAPES)):
        if review[field] not in choices:
            raise ValueError(f"Select a supported {field}")
    url = urlsplit(review["source"])
    if url.scheme != "https" or not url.hostname:
        raise ValueError("Provide an HTTPS footage link")
    if not query(db, "SELECT 1 FROM teams t JOIN events e ON e.game=t.game WHERE t.id=? AND e.id=?",
                 (review["team_id"], review["event_id"])).fetchone():
        raise ValueError("Select a tracked team and an event from the same game")
    for field, low, high in (("phase", 1, 12), ("alive", 1, 4), ("round_no", 1, 500),
                             ("reveal", 0, 7200), ("vod_second", 0, 172800)):
        review[field] = integer(data, field, low, high)
    review["inside"] = integer(data, "inside", 0, review["alive"])
    for field in ("depart", "entry", "majority"):
        review[field] = integer(data, field, review["reveal"], 7200, optional=True)
    if review["entry"] is not None and review["majority"] is not None and review["entry"] > review["majority"]:
        raise ValueError("First entry must precede majority entry")
    review["losses"] = integer(data, "losses", 0, review["alive"], optional=True)
    review["finishes"] = integer(data, "finishes", 0, 100, optional=True)
    # One map per stage round, including concurrent tagging of different zones.
    match_key = (review["event_id"], review["stage"], review["round_no"])
    query(db, "INSERT INTO matches (event_id,stage,round_no,map) VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
          (*match_key, review["map"]))
    match = query(db, "SELECT map FROM matches WHERE event_id=? AND stage=? AND round_no=?", match_key).fetchone()
    if match["map"] != review["map"]:
        raise ValueError(f"This round is already recorded on {match['map']}")
    keys = ("team_id", "event_id", "stage", "round_no", "phase")
    fields = list(review)
    assignments = ",".join(f"{f}=excluded.{f}" for f in fields if f not in keys)
    sql = (f"INSERT INTO reviews ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)}) "
           f"ON CONFLICT ({','.join(keys)}) DO UPDATE SET {assignments}")
    query(db, sql, tuple(review.values()))

def favour(row):
    if row["inside"] == row["alive"]:
        return "Inside"
    return "Outside" if row["inside"] == 0 else "Split"

def metrics(reviews):
    phases = defaultdict(list)
    pulls = defaultdict(list)
    for r in reviews:
        phases[r["phase"]].append(r)
        pulls[favour(r)].append(r)
    zones = []
    for phase, group in sorted(phases.items()):
        counts = [r["finishes"] for r in group if r["finishes"] is not None]
        zones.append(dict(phase=phase, finishes=sum(counts) if counts else None, scored=len(counts), reviews=len(group)))
    splits = []
    for pull, group in sorted(pulls.items()):
        times = [r["majority"]-r["reveal"] for r in group if r["majority"] is not None and r["inside"]*2 <= r["alive"]]
        splits.append(dict(pull=pull, reviews=len(group), timed=len(times),
                           median_entry_seconds=median(times) if times else None))
    return dict(zones=zones, pulls=splits, observed_phases=len(reviews))
