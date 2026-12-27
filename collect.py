"""Periodically read public BGMI tournament listings, rankings and broadcast links."""
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

from db import connection, init, query, rows, ROOT

KIE = "https://kraftonindiaesports.com"
RANKINGS = KIE + "/rankings"
THIRD = KIE + "/thirdPartyTournaments"
OFFICIAL = KIE + "/globalTournaments"
CHANNELS = {
    "KRAFTON India Esports": "UCugG6-k5QGbq_iDEPAnG4NQ",
    "Skyesports": "UCrsY_XXxKmCI8AI8gRf-0uw",
    "Upthrust Esports": "UCnMM5HJs5y6qCKqnefg8Oig",
    "NODWIN Gaming": "UCbgq4Y6WypFnBBzrBDgR0zA",
}
BGMI = re.compile(r"\b(?:BGMI(?:LIVE)?|BGIS|BMPS|BMIC|BMSD|BGMS|Battlegrounds Mobile India)(?=\b|\d)", re.I)
DATE = r"\d{1,2}(?:st|nd|rd|th)? [A-Za-z]{3,9} \d{4}"
IST = timezone(timedelta(hours=5, minutes=30))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def day(value):
    parts = re.fullmatch(r"(\d+)\D* ([A-Za-z]+) (\d{4})", value)
    if not parts:
        raise ValueError("Unexpected event date")
    d, month, year = parts.groups()
    return datetime.strptime(f"{d} {month[:3]} {year}", "%d %b %Y").date().isoformat()


def normalized(name):
    return re.sub(r"[\W_]+", "", name.casefold())


def identifier(prefix, text):
    return prefix + hashlib.sha256(text.encode()).hexdigest()[:20]


def upsert(db, table, record, keys):
    columns = list(record)
    assignments = [f"{key}=excluded.{key}" for key in columns if key not in keys]
    sql = (f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)}) "
           f"ON CONFLICT ({','.join(keys)}) DO UPDATE SET {','.join(assignments)}")
    query(db, sql, tuple(record.values()))


def team_id(db, known, name):
    key = normalized(name)
    if not key:
        raise ValueError("Missing team name")
    if key not in known:
        tid = identifier("kie-team-", key)
        query(db, "INSERT INTO teams(id,name,aliases,region,game) VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",
              (tid, name, "", "Unconfirmed", "BGMI"))
        known[key] = tid
    return known[key]


def save_events(events, standings):
    if not events:
        raise ValueError("No tournament cards found")
    with connection() as db:
        existing = {(normalized(e["name"]), e["end_date"][:4]): e for e in rows(db, "events")}
        known = team_lookup(db)
        for event in events:
            old = existing.get((normalized(event["name"]), event["end_date"][:4])) if event["source"] != THIRD else None
            if old:
                event["id"] = old["id"]
                event["tier"] = event["tier"] or old["tier"]
            upsert(db, "events", event, ["id"])
            for result in standings.get(event["source"], []):
                tid = team_id(db, known, result["team"])
                fields = {k: result[k] for k in ("placement", "finish_points", "points", "wins")}
                upsert(db, "results", dict(team_id=tid, event_id=event["id"], stage="Grand finals",
                       source=event["source"], **fields), ["team_id","event_id","stage"])
    return len(events)


def team_lookup(db):
    return {normalized(alias): t["id"] for t in rows(db,"teams") if t["game"] == "BGMI"
            for alias in [t["name"], *t["aliases"].split(",")] if alias.strip()}


def save_rankings(records):
    if not records or [r["rank_no"] for r in records] != list(range(1,len(records)+1)):
        raise ValueError("Missing or duplicate ranking rows")
    with connection() as db:
        known = team_lookup(db)
        snapshot = datetime.now(IST).date().isoformat()
        if len({normalized(r["team"]) for r in records}) != len(records):
            raise ValueError("Ambiguous team labels")
        query(db, "DELETE FROM rankings WHERE observed_on=?", (snapshot,))
        for record in records:
            tid = team_id(db, known, record["team"])
            upsert(db, "rankings", dict(team_id=tid, observed_on=snapshot, rank_no=record["rank_no"],
                   total_points=record["points"], wins=record["wins"], status=record["status"]),
                   ["team_id","observed_on"])
    return len(records)


def paginated(page, url):
    page.goto(url, wait_until="domcontentloaded")
    first = 1
    while first <= 5000:
        page.wait_for_function(r"""n => new RegExp('Showing\\s+'+n+'\\s*-\\s*[1-9]').test(document.body.innerText)""", arg=first)
        body = page.locator("body").inner_text()
        start, end, total = map(int, re.search(r"Showing\s+(\d+)\s*-\s*(\d+) of (\d+) records", body).groups())
        if start != first or end < start:
            raise ValueError("Unexpected pagination")
        yield body, end - start + 1
        if end >= total:
            return
        page.wait_for_timeout(300)
        page.get_by_role("button", name="Next", exact=True).last.evaluate("button=>button.click()")
        first = end + 1
    raise ValueError("Pagination exceeded collection limit")


def rankings(page):
    result = []
    for body, count in paginated(page, RANKINGS):
        batch = []
        for line in body.splitlines():
            fields = [v.strip() for v in line.strip().split("\t")]
            if len(fields) >= 7 and fields[0].isdigit() and fields[-1].isdigit() and fields[-2].isdigit():
                batch.append(dict(rank_no=int(fields[0]), team=fields[1], status=fields[2],
                                  points=int(fields[-2]), wins=int(fields[-1])))
        if len(batch) != count:
            raise ValueError(f"Expected {count} ranking rows, got {len(batch)}")
        result.extend(batch)
    return save_rankings(result)


def event(name, start, end, source, tier=None):
    if start > end:
        raise ValueError("Reversed dates")
    third = source == THIRD
    key = normalized(name) + start if third else source.lower()
    return dict(id=identifier("kie-", key), name=name.strip(), game="BGMI", region="India",
                category="Third-party" if third else "Official", tier=tier, start_date=start,
                end_date=end, source=source, organizer="KIE third-party listing" if third else "KRAFTON India")


def third_party(page):
    events = []
    pattern = rf"([^\n]+)\n[^\n]+\nDates\n({DATE}) to ({DATE})\n(Tier \d+)"
    for body, count in paginated(page, THIRD):
        cards = re.findall(pattern, body)
        if len(cards) != count:
            raise ValueError(f"Expected {count} tournament cards, got {len(cards)}")
        events.extend(event(name, day(start), day(end), THIRD, tier) for name,start,end,tier in cards)
    return save_events(events, {})


def leaderboard(text):
    if "GRAND FINALS LEADERBOARD" not in text.upper():
        return []
    part = re.split("GRAND FINALS LEADERBOARD", text, flags=re.I)[1].strip().splitlines()
    header = [k.strip().upper() for k in part[0].split("\t")]
    expected = ["RANK", "TEAM NAME", "FINISH POINTS", "POSITION POINTS", "TOTAL POINTS", "WWCD"]
    if header != expected:
        return []
    found = []
    for line in part[1:]:
        fields = [v.strip() for v in line.strip().split("\t")]
        if len(fields) != 6 or not all(fields[i].isdigit() for i in [0,2,3,4,5]):
            break
        rank, name, finishes, _, points, wins = fields
        found.append(dict(placement=int(rank), team=name, finish_points=int(finishes), points=int(points), wins=int(wins)))
    return found


def official(page):
    page.goto(OFFICIAL, wait_until="domcontentloaded")
    page.wait_for_function("()=>[...document.links].some(a=>a.innerText.includes('Dates'))")
    cards = page.evaluate("""()=>[...document.links].map(a=>[a.href,a.innerText])""")
    entries = {}
    standings = {}
    for url, title in cards:
        if not url.startswith(KIE + "/"):
            continue
        match = re.search(rf"Dates\n({DATE}) to ({DATE})", title)
        if match and day(match[2]) >= "2024-01-01":
            entries[url] = event(title.splitlines()[0], day(match[1]), day(match[2]), url)
        if "/activetournaments/" in url.lower() and url not in entries:
            page.goto(url, wait_until="domcontentloaded")
            page.get_by_text(re.compile("^Start Date:?$",re.I)).first.wait_for()
            body = page.locator("body").inner_text()
            dates = re.search(rf"Start Date:?\s+({DATE})\s+End Date:?\s+({DATE})", body, re.I)
            name = re.search(r"Open main menu\s+([^\n]+)", body)
            if dates and name:
                entries[url] = event(name[1], day(dates[1]), day(dates[2]), url)
    failed = 0
    for url, item in entries.items():
        if "/pasttournaments/" not in url.lower() or not BGMI.search(item["name"]):
            continue
        try:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_function("()=>/ABOUT THIS TOURNAMENT|LEADERBOARD|HIGHLIGHTS/i.test(document.body.innerText)",timeout=10000)
            page.wait_for_timeout(800)
            standings[url] = leaderboard(page.locator("body").inner_text())
        except Exception:
            failed += 1
    if not entries:
        raise ValueError("Missing event listing")
    count = save_events(list(entries.values()), standings)
    run_source("KRAFTON · Finals tables", lambda: sum(bool(table) for table in standings.values()), failed)
    return count


def read(url, data=None, headers=None):
    request = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(request,timeout=15) as response:
        return response.read(4_000_000)


def broadcast_kind(title):
    if re.search(r"\bMAP (?:FEED|STREAM|VIEW)\b",title,re.I):
        return "Map feed"
    if re.search(r"trailer|teaser|format explained|recap|highlight|promo|interview|podcast|#shorts|are you ready",title,re.I):
        return "Event update"
    return "Broadcast candidate"


def youtube_entries(xml, channel):
    root = ET.fromstring(xml)
    if not root.tag.endswith("}feed"):
        raise ValueError("Invalid YouTube feed")
    for entry in root.findall("{*}entry"):
        title = entry.findtext("{*}title","")
        video = entry.findtext("{*}videoId","")
        if BGMI.search(title) and re.fullmatch(r"[\w-]{11}",video):
            yield dict(url="https://www.youtube.com/watch?v="+video, channel=channel, platform="YouTube",
                       title=title, kind=broadcast_kind(title), published=entry.findtext("{*}published",""))


def save_links(links):
    with connection() as db:
        for link in links:
            upsert(db, "broadcasts", dict(**link, seen_at=now()), ["url"])
        expiry = (datetime.now(timezone.utc)-timedelta(days=28)).isoformat()
        query(db,"DELETE FROM broadcasts WHERE seen_at < ?",(expiry,))
    return len(links)


def youtube(channel, cid):
    return save_links(list(youtube_entries(read("https://www.youtube.com/feeds/videos.xml?channel_id="+cid),channel)))


def kick():
    channels = [s.strip().lower() for s in os.getenv("KICK_CHANNELS","").split(",") if s.strip()]
    if not channels or not os.getenv("KICK_CLIENT_ID") or not os.getenv("KICK_CLIENT_SECRET"):
        return None
    if any(not re.fullmatch(r"[a-z0-9_-]+",s) for s in channels):
        raise ValueError("Invalid Kick channel slug")
    form = urllib.parse.urlencode(dict(grant_type="client_credentials", client_id=os.environ["KICK_CLIENT_ID"],
                                     client_secret=os.environ["KICK_CLIENT_SECRET"])).encode()
    token = json.loads(read("https://id.kick.com/oauth/token",form))["access_token"]
    links = []
    for slug in set(channels):
        raw = read("https://api.kick.com/public/v1/channels?slug="+slug, headers={"Authorization":"Bearer "+token})
        for channel in json.loads(raw)["data"]:
            stream = channel.get("stream") or {}
            title = channel.get("stream_title") or ""
            if stream.get("is_live") and BGMI.search(title):
                links.append(dict(url="https://kick.com/"+slug,channel=slug,platform="Kick",
                                  title=title,kind=broadcast_kind(title),published=stream.get("start_time") or now()))
    return save_links(links)


def run_source(name, fetch, failed=0):
    try:
        count = fetch()
        status = "Needs configuration" if count is None else "Updated"
        if failed:
            status = f"Partial ({failed} failed)"
    except Exception as error:
        count = None
        status = "Refresh failed · " + type(error).__name__
    with connection() as db:
        old = query(db, "SELECT * FROM sync_log WHERE source_name=?", (name,)).fetchone()
        last = old["success_at"] if old else None
        total = old["item_count"] if old else None
        upsert(db,"sync_log",dict(source_name=name, status=status, checked_at=now(),
               success_at=now() if count is not None else last, item_count=count if count is not None else total),
               ["source_name"])
    if sys.stdout:
        print(name.replace("\u00b7", "-"), status.replace("\u00b7", "-"), count, flush=True)


def poll_kie():
    from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("CHROME_CHANNEL","chrome"),headless=True)
        try:
            page = browser.new_page(timezone_id="Asia/Kolkata",locale="en-IN")
            page.set_default_timeout(30000)
            page.route("**/*",lambda route: route.abort() if route.request.resource_type in ("image","font","media") else route.continue_())
            for label, task in [("Rankings",rankings),("Third-party",third_party),("Official",official)]:
                def fetch_task():
                    try:
                        return task(page)
                    except BrowserTimeout:
                        return task(page)
                run_source("KRAFTON · "+label, fetch_task)
        finally:
            browser.close()
    return 3


def refresh(kie=True, feeds=True):
    if feeds:
        for channel, cid in CHANNELS.items():
            run_source("YouTube · "+channel,lambda:youtube(channel,cid))
        run_source("Kick",kick)
    if kie:
        run_source("KRAFTON · Browser", browser_job)


def browser_job():
    # Support the previous python app.py launch command after a local venv install.
    local_python = ROOT / ".venv" / "Scripts" / "python.exe"
    if local_python.is_file() and not local_python.samefile(sys.executable):
        import subprocess
        subprocess.run([str(local_python), "-X", "utf8", str(ROOT / "collect.py"), "--kie"],
                       check=True, timeout=600)
        return 3
    return poll_kie()


def scheduler():
    while True:
        try:
            with connection() as db:
                checks = {r["source_name"]:datetime.fromisoformat(r["checked_at"]) for r in rows(db,"sync_log")}
            current = datetime.now(timezone.utc)
            def due(name, minutes):
                return name not in checks or current-checks[name] >= timedelta(minutes=minutes)
            refresh(kie=due("KRAFTON · Browser",360),feeds=due("Kick",30))
        except Exception as exc:
            if sys.stdout:
                print("Collector will retry:",type(exc).__name__,flush=True)
        time.sleep(60)


def start():
    if os.getenv("AUTO_COLLECT","1") == "1":
        threading.Thread(target=scheduler,daemon=True,name="bgmi-collector").start()


if __name__ == "__main__":
    init()
    if "--kie" in sys.argv:
        poll_kie()
    else:
        refresh()
