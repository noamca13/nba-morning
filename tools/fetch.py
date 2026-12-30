#!/usr/bin/env python3
"""Collects last night's NBA facts into raw/<date>.json. Runs in GitHub Actions, standard library only.

<date> is the morning in Israel; the games are those of the US date one day earlier.
Safe to run many times: games are refreshed and videos are added to those already found.
"""
import json, os, re, sys, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/"
IL = ZoneInfo("Asia/Jerusalem")
FIX = {"GS": "GSW", "SA": "SAS", "NY": "NYK", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS", "PHO": "PHX", "BRK": "BKN"}
CHANNELS = {"NBA": "UCWJ2lWNubArHWmf3FIHbfcQ", "trailblazers": None, "sixers": None}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def js(url):
    return json.loads(get(url))


ab = lambda t: FIX.get(t["abbreviation"], t["abbreviation"])
num = lambda v: int(v) if re.fullmatch(r"[+-]?\d+", str(v)) else 0


def game(eid):
    d = js(API + "summary?event=" + eid)
    comp = d["header"]["competitions"][0]
    g = {"id": eid, "recap": (d.get("article") or {}).get("headline", "")}
    for c in comp["competitors"]:
        g[c["homeAway"]] = {
            "t": ab(c["team"]), "s": int(c["score"]),
            "q": [int(float(x.get("displayValue") or x.get("value") or 0)) for x in c.get("linescores", [])],
        }
    g["players"], g["dnp"], g["starters"], g["why"], g["out"], g["jersey"] = {}, {}, {}, {}, {}, {}
    for side in d["boxscore"].get("players", []):
        t, st = ab(side["team"]), side["statistics"][0]
        lab, rows = st["labels"], []
        for a in st["athletes"]:
            name = a["athlete"]["displayName"]
            if a["athlete"].get("jersey"): g["jersey"][name] = str(a["athlete"]["jersey"])
            if a.get("didNotPlay") or not a.get("stats"):
                g["dnp"].setdefault(t, []).append(name)
                if a.get("reason"): g["why"][name] = a["reason"]
                continue
            if a.get("starter"): g["starters"].setdefault(t, []).append(name)
            v = dict(zip(lab, a["stats"]))
            three = lambda *k: next((v[x] for x in k if x in v), "0-0").replace("-", "/")
            rows.append([name, v.get("MIN", "0"), num(v.get("PTS")), num(v.get("REB")), num(v.get("AST")), num(v.get("STL")),
                         num(v.get("BLK")), num(v.get("TO")), three("FG"), three("3PT", "3P"), three("FT"), num(v.get("PF")), num(v.get("+/-"))])
        first = g["starters"].get(t, [])
        rows.sort(key=lambda r: (r[0] not in first, -int(str(r[1]).split(":")[0] or 0)))
        g["players"][t] = rows
    for side in d.get("injuries", []):  # injury report: [name, status, body part, detail, side]
        t = ab(side["team"])
        for x in side.get("injuries", []):
            y = x.get("details") or {}
            g["out"].setdefault(t, []).append([x["athlete"]["displayName"], x.get("status", ""), y.get("type", ""), y.get("detail", ""), y.get("side", "")])
    g["totals"] = {}
    for side in d["boxscore"].get("teams", []):
        s = {x["name"]: x.get("displayValue") for x in side["statistics"]}
        pick = lambda *k: num(next((s[x] for x in k if s.get(x)), 0))
        g["totals"][ab(side["team"])] = [pick("totalRebounds"), pick("assists"), pick("steals"), pick("blocks"), pick("totalTurnovers", "turnovers")]
    # how exciting it was: win-probability travel, lead changes, the hole the winner climbed out of
    wp = [x["homeWinPercentage"] for x in d.get("winprobability", [])]
    g["excitement"] = round(sum(abs(b - a) for a, b in zip(wp, wp[1:])), 2)
    home_won, lead, changes, hole, late = g["home"]["s"] > g["away"]["s"], 0, 0, 0, None
    for p in d.get("plays", []):
        diff = p.get("homeScore", 0) - p.get("awayScore", 0)
        if diff and lead and (diff > 0) != (lead > 0):
            changes += 1
        lead = diff or lead
        hole = max(hole, -diff if home_won else diff)
        if p.get("period", {}).get("number") == 4 and re.match(r"[0-4]:|\d+\.\d", p.get("clock", {}).get("displayValue", "")) and late is None:
            late = abs(diff)
    g.update(leadChanges=changes, winnerTrailedBy=hole, marginWith5Left=late)
    return g


def standings():
    d = js("https://site.api.espn.com/apis/v2/sports/basketball/nba/standings")
    out = {}
    for conf in d["children"]:
        rows = []
        for e in conf["standings"]["entries"]:
            s = {x["name"]: x for x in e["stats"]}
            rows.append([ab(e["team"]), int(s["wins"]["value"]), int(s["losses"]["value"]),
                         int(s.get("playoffSeed", {}).get("value", 99)), s.get("streak", {}).get("displayValue", "")])
        rows.sort(key=lambda r: (-r[1] / max(1, r[1] + r[2]), r[3]))
        out["west" if "West" in conf["name"] else "east"] = rows
    return out


def videos(old, since):
    seen = {v["id"]: v for v in old}
    ns = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
    for name, cid in CHANNELS.items():
        try:
            if not cid:
                m = re.search(rb'"(?:externalId|channelId)":"(UC[\w-]{22})"', get("https://www.youtube.com/@" + name))
                if not m:
                    raise ValueError("channel id not found")
                cid = m.group(1).decode()
            for e in ET.fromstring(get("https://www.youtube.com/feeds/videos.xml?channel_id=" + cid)).findall("a:entry", ns):
                pub, link = e.find("a:published", ns).text, e.find("a:link", ns).get("href")
                if pub < since or "/shorts/" in link:
                    continue
                stat = e.find(".//m:statistics", ns)
                vid = e.find("y:videoId", ns).text
                seen[vid] = {"id": vid, "title": e.find("a:title", ns).text, "channel": name, "published": pub,
                             "views": int(stat.get("views")) if stat is not None else 0}
        except Exception as ex:
            print("videos:", name, ex)
    return sorted(seen.values(), key=lambda v: -v["views"])


def main():
    day = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else datetime.now(IL).strftime("%Y-%m-%d")
    d = datetime.strptime(day, "%Y-%m-%d")
    us = d - timedelta(days=1)
    path = os.path.join(ROOT, "raw", day + ".json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    out = {"date": day, "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"), "problems": []}
    ev = js(API + "scoreboard?dates=" + us.strftime("%Y%m%d"))["events"]
    out["scheduled"], out["games"] = len(ev), []
    prev = {g["id"]: g for g in old.get("games", [])}
    for e in ev:
        state = e["status"]["type"]
        if state.get("name") in ("STATUS_POSTPONED", "STATUS_CANCELED"):
            out["scheduled"] -= 1
            continue
        if not state.get("completed"):
            out["problems"].append("not finished: " + e["shortName"])
            continue
        try:
            out["games"].append(game(e["id"]))
        except Exception as ex:
            out["problems"].append(f"{e['shortName']}: {ex!r}")
            if e["id"] in prev:
                out["games"].append(prev[e["id"]])
    try:
        out["standings"] = standings()
    except Exception as ex:
        out["standings"] = old.get("standings")
        out["problems"].append(f"standings: {ex!r}")
    out["tonight"] = []
    for e in js(API + "scoreboard?dates=" + d.strftime("%Y%m%d"))["events"]:
        c = {x["homeAway"]: ab(x["team"]) for x in e["competitions"][0]["competitors"]}
        t = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(IL)
        out["tonight"].append([c["away"], c["home"], t.strftime("%Y-%m-%d %H:%M")])
    out["status"] = {}  # league injury report, only the reader's two players: name -> [status, body part, detail]
    try:
        for side in js(API + "injuries").get("injuries", []):
            for x in side.get("injuries", []):
                n = (x.get("athlete") or {}).get("displayName")
                if n in ("Deni Avdija", "LeBron James"):
                    y = x.get("details") or {}
                    out["status"][n] = [x.get("status", ""), y.get("type", ""), y.get("detail", "")]
    except Exception as ex:
        print("injury report:", repr(ex))  # nice to have, never holds the edition back
    out["videos"] = videos(old.get("videos", []), (us + timedelta(hours=22)).strftime("%Y-%m-%dT%H:%M"))
    out["ready"] = bool(out["games"]) and len(out["games"]) == out["scheduled"] and not out["problems"] or out["scheduled"] == 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(day, "games", len(out["games"]), "of", out["scheduled"], "videos", len(out["videos"]), "ready", out["ready"], out["problems"])


main()
