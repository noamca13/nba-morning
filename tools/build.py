#!/usr/bin/env python3
"""edit/<date>.json (Claude's words) + raw/<date>.json (facts) -> data/<date>.json, data/latest.json, data/index.json.
Stops with a list of errors, and writes nothing, if a fact is off or a spoiler could leak.
Usage: python3 tools/build.py 2026-12-30 [--partial]     (--partial: some box scores may be missing)"""
import json, os, re, sys
from datetime import datetime, timezone

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load = lambda p, d=None: json.load(open(os.path.join(R, p))) if os.path.exists(os.path.join(R, p)) else d
day, partial = sys.argv[1], "--partial" in sys.argv
raw, ed, names = load(f"raw/{day}.json"), load(f"edit/{day}.json"), load("tools/names.json", {})
MINE = ["POR", "PHI"]
TEAM = {"ATL": "אטלנטה|הוקס|Hawks", "BOS": "בוסטון|סלטיקס|Celtics", "BKN": "ברוקלין|נטס|Nets|Brooklyn", "CHA": "שארלוט|הורנטס|Hornets", "CHI": "שיקגו|בולס|Bulls",
        "CLE": "קליבלנד|קאבס|קאבלירס|Cavaliers", "DAL": "דאלאס|מאבריקס|Mavericks", "DEN": "דנבר|נאגטס|Nuggets", "DET": "דטרויט|פיסטונס|Pistons", "GSW": "גולדן סטייט|ווריורס|Warriors",
        "HOU": "יוסטון|רוקטס|Rockets", "IND": "אינדיאנה|פייסרס|Pacers", "LAC": "קליפרס|Clippers", "LAL": "לייקרס|Lakers", "MEM": "ממפיס|גריזליס|Grizzlies", "MIA": "מיאמי|היט|Heat",
        "MIL": "מילווקי|באקס|Bucks", "MIN": "מינסוטה|טימברוולבס|Timberwolves", "NOP": "ניו אורלינס|פליקנס|Pelicans", "NYK": "ניו יורק|ניקס|Knicks", "OKC": "אוקלהומה|ת׳אנדר|Thunder",
        "ORL": "אורלנדו|מג׳יק|Magic", "PHI": "פילדלפיה|פילי|סיקסרס|76|Sixers|Philadelphia", "PHX": "פיניקס|סאנס|Suns", "POR": "פורטלנד|בלייזרס|Blazers|Portland",
        "SAC": "סקרמנטו|קינגס|Kings|Sacramento", "SAS": "סן אנטוניו|ספרס|Spurs", "TOR": "טורונטו|ראפטורס|Raptors", "UTA": "יוטה|ג׳אז|Jazz", "WAS": "וושינגטון|וויזארדס|Wizards"}
err, warn = [], []
PART = {"Achilles": "אכילס", "Ankle": "קרסול", "Foot": "כף רגל", "Toe": "בוהן", "Heel": "עקב", "Knee": "ברך", "Leg": "רגל", "Lower Leg": "שוק", "Calf": "שוק", "Shin": "שוק", "Thigh": "ירך",
        "Quadriceps": "ירך קדמית", "Quad": "ירך קדמית", "Hamstring": "ירך אחורית", "Groin": "מפשעה", "Adductor": "מפשעה", "Hip": "מפרק ירך", "Abdomen": "בטן", "Oblique": "בטן", "Back": "גב", "Lower Back": "גב",
        "Ribs": "צלעות", "Rib": "צלעות", "Chest": "חזה", "Pectoral": "חזה", "Shoulder": "כתף", "Elbow": "מרפק", "Forearm": "אמה", "Wrist": "שורש כף היד", "Hand": "כף יד", "Finger": "אצבע", "Thumb": "אגודל",
        "Neck": "צוואר", "Head": "ראש", "Concussion": "זעזוע מוח", "Face": "פנים", "Nose": "אף", "Eye": "עין", "Illness": "מחלה", "Rest": "מנוחה", "Suspension": "השעיה", "Personal": "סיבה אישית",
        "Coach's Decision": "החלטת מאמן", "Not Injury Related": "לא פציעה"}
MORE = {"Surgery": "ניתוח", "Fracture": "שבר", "Ruptured": "קרע", "Tear": "קרע", "Torn": "קרע"}
STAR = {"POR": "Deni Avdija", "PHI": "LeBron James"}
def absent(e, g, t, rs):
    """Who missed the game: [[name, reason]] from the injury report, and [name] the coach left on the bench"""
    played, dnp, why = {r[0] for r in rs}, g.get("dnp", {}).get(t, []), g.get("why", {})
    rep = {x[0]: x for x in g.get("out", {}).get(t, []) if x[0] not in played}
    for n in dnp:
        if n not in rep and why.get(n) and "COACH" not in why[n].upper(): rep[n] = [n, "Out", "", "", ""]
    bench = [n for n in dnp if n not in rep]
    allhe = [heb(n) for n in list(played) + list(rep) + bench]
    show = lambda n: full(n) if allhe.count(heb(n)) > 1 else heb(n)
    out = []
    for n, _, part, more, _ in rep.values():
        if part not in PART: warn.append(f"{e['id']}: no Hebrew for the reason of {n}: {part or why.get(n, '')!r}, only the name is shown (add to PART)")
        out.append([show(n), ", ".join(x for x in (PART.get(part), MORE.get(more)) if x)])
    for n in list(rep) + bench:
        if n not in names: err.append(f'name missing in tools/names.json: "{n}"')
    return {"out": out, "dnp": [show(n) for n in bench]}
if not raw or not ed:
    sys.exit("missing raw or edit file for " + day)
if not raw.get("ready") and not partial:
    err.append(f"raw is not complete: {raw.get('problems')}")

heb = lambda n: names.get(n, {}).get("s") or n.split()[-1]
full = lambda n: names.get(n, {}).get("f") or heb(n)
pair = lambda g: {g["home"]["t"], g["away"]["t"]}
games, used = [], set()
for e in ed["games"]:
    a, b = e["id"].split("-")
    g = next((x for x in raw["games"] if pair(x) == {a, b}), None)
    if not g:
        err.append(f"{e['id']}: no such game in raw"); continue
    used.add(g["id"])
    o = {"id": e["id"], "home": g["home"], "away": g["away"], "text": e["text"], "chips": e.get("chips", []), "video": e.get("video")}
    locks = [t for t in MINE if t in pair(g)]
    if locks:
        o["locks"] = locks
    elif e.get("watch"):
        o["watch"] = e["watch"]
        if not 1 <= e["watch"]["rating"] <= 5: err.append(e["id"] + ": rating must be 1-5")
    for s in (g["home"], g["away"]):
        if s.get("q") and sum(s["q"]) != s["s"]: err.append(f"{e['id']}: quarters of {s['t']} do not add up")
    rows = {r[0]: (t, r) for t, rs in g.get("players", {}).items() for r in rs}
    if rows:
        o["box"] = []
        for t in e["id"].split("-"):
            rs, tt = g["players"][t], g["totals"].get(t, [0] * 5)
            sc = next(s["s"] for s in (g["home"], g["away"]) if s["t"] == t)
            if sum(r[2] for r in rs) != sc: err.append(f"{e['id']}: points of {t} players do not add up to {sc}")
            last = [heb(r[0]) for r in rs]
            five = g.get("starters", {}).get(t, [])
            if len(five) != 5 or {r[0] for r in rs[:5]} != set(five): warn.append(f"{e['id']}: no clear starting five for {t}"); five = []
            for r in rs:
                if r[0] not in names: err.append(f'name missing in tools/names.json: "{r[0]}"')
            o["box"].append({"team": t, "totals": [sc] + tt, "five": len(five), **absent(e, g, t, rs), "rows": [[(heb(r[0]) if last.count(heb(r[0])) == 1 else names.get(r[0], {}).get("i", "") + heb(r[0]))] + r[1:] for r in rs]})
    elif not partial:
        err.append(e["id"] + ": no box score")
    # his two players: did they play, and their line. The page shows an absence before the game is opened
    for t in locks:
        n = STAR[t]
        if n in rows:
            r = rows[n][1]
            o.setdefault("star", {})[t] = {"n": [r[2], r[3], r[4]], "fg": r[8], "tp": r[9], "stl": r[5], "blk": r[6], "min": r[1]}
            if rows[n][0] != t: err.append(f"{e['id']}: {n} is no longer in {t}")
            if n not in [p[1] for p in e["players"]]: err.append(f"{e['id']}: {n} played and must be in players")
        elif rows:
            part = next((x[2] for x in g.get("out", {}).get(t, []) if x[0] == n), "")
            o.setdefault("star", {})[t] = {"off": 1, "why": PART.get(part, "")}
            if n not in g.get("dnp", {}).get(t, []) + [x[0] for x in g.get("out", {}).get(t, [])]: warn.append(f"{e['id']}: {n} is on no list of {t}, check that he is still there")
    o["players"] = []
    for t, n, line in e["players"]:
        o["players"].append([t, full(n), line])
        if rows:
            if n not in rows: err.append(f"{e['id']}: {n} is not in the box score"); continue
            r = rows[n][1]
            for pat, i in ((r"(\d+) נק׳", 2), (r"(\d+) ריב׳", 3), (r"(\d+) אס׳", 4), (r"(\d+) חט׳", 5), (r"(\d+) חס׳", 6)):
                m = re.search(pat, line)
                if m and int(m[1]) != r[i]: err.append(f"{e['id']}: {n} line says {m[0]}, box says {r[i]}")
    games.append(o)
for g in raw["games"]:
    if g["id"] not in used: err.append("not written up: " + "-".join(pair(g)))

# ---- spoilers: nothing outside a locked item may touch a game the reader has not watched yet
ids = {g["id"]: g for g in games}
lockedg = [g for g in games if g.get("locks")]
terms = []
for g in lockedg:
    rg = next(x for x in raw["games"] if pair(x) == {g["home"]["t"], g["away"]["t"]})
    for t in pair(rg):
        terms += TEAM[t].split("|") + [t]
        ppl = [r[0] for r in rg.get("players", {}).get(t, [])] + rg.get("dnp", {}).get(t, []) + [x[0] for x in rg.get("out", {}).get(t, [])]
        for n in ppl:
            terms += [n, n.split()[-1]] + [x for x in (names.get(n, {}).get("f"), names.get(n, {}).get("s")) if x]
    terms += ["דני", "לברון", "LeBron", "Deni"]
terms = {t for t in terms if len(t) > 2}
playing = {r[0] for g in raw["games"] if not (pair(g) & set(MINE)) for rs in g.get("players", {}).values() for r in rs}
other = {x for n in playing for x in (names.get(n, {}).get("s"), n.split()[-1]) if x}   # same surname, someone else
def leak(where, *txt):
    s = " ".join(json.dumps(t, ensure_ascii=False) for t in txt if t)
    for t in terms:
        if re.search(r"(?<![\w׳])(?<![\w׳]{2}-)[ובלמהשכ]{0,2}" + re.escape(t) + r"(?!-?[\w׳])", s):
            (warn if t in other else err).append(f"possible spoiler in {where}: {t}")
hidden = {g["id"] for g in lockedg}
hero = ed.get("hero")
if hero:
    if hero["game"] not in ids: err.append("hero game not found")
    if hero["game"] in hidden: err.append("hero is a locked game")
    if ids.get(hero["game"], {}).get("watch"): err.append("hero is a 'worth watching' game, it would give the result away")
    leak("hero", hero["title"], hero["sub"])
story = ed.get("story") or {}
for k in ("player", "number"):
    x = story.get(k)
    if not x: warn.append(f"story.{k} is missing, its screen is skipped"); continue
    if x["game"] not in ids: err.append(f"story.{k}: unknown game"); continue
    if x["game"] in hidden or ids[x["game"]].get("watch"): err.append(f"story.{k}: must come from an open game")
    if x["t"] not in x["game"].split("-"): err.append(f"story.{k}: {x['t']} did not play in {x['game']}")
    leak("story." + k, x)
nums = {n: v for g in raw["games"] for n, v in g.get("jersey", {}).items()}
for k, x in (("hero", hero or {}), ("story.player", story.get("player") or {})):
    j = x.get("jersey")
    if j and nums and str(j["num"]) not in [v for n, v in nums.items() if n.split()[-1].upper() == j["name"] or re.sub(r"[^A-Z]", "", n.upper()).endswith(re.sub(r"[^A-Z]", "", j["name"]))]: warn.append(f"{k}: jersey number {j['num']} of {j['name']} is not the one in raw")
for k in ("stories", "pulse"):
    for i, x in enumerate(ed[k]):
        if x.get("lock"):
            if x["lock"] not in ids: err.append(f"{k}[{i}]: unknown lock")
        else: leak(f"{k}[{i}]", {a: b for a, b in x.items() if a != "video"}, (x.get("video") or [None, None])[1])
for g in games:
    if g["id"] not in hidden: leak("game " + g["id"], g["text"], g["chips"], g["players"], (g["video"] or [0, ""])[1])
leak("injuries", ed.get("injuries")); leak("line", ed["line"])
# a "worth watching" game must not be given away elsewhere either
for g in games:
    if g.get("watch"):
        for t in (g["home"]["t"], g["away"]["t"]):
            for k in ("stories", "pulse"):
                for i, x in enumerate(ed[k]):
                    if x.get("lock") != g["id"] and re.search(TEAM[t], json.dumps(x, ensure_ascii=False)): warn.append(f"{k}[{i}] mentions {t}, which is in 'worth watching'")
            if re.search(TEAM[t], ed["line"]): warn.append("line mentions " + t)

# ---- form
blob = json.dumps(ed, ensure_ascii=False)
if re.search("[–—]", blob): err.append("long dash found, use only ' - '")
vids = {v["id"]: v for v in raw.get("videos", [])}
def video(v, where):
    if not v: return
    if not re.fullmatch(r"[\w-]{11}", v[0]): err.append(f"{where}: bad video id")
    elif v[0] not in vids and not partial: warn.append(f"{where}: video {v[0]} is not in raw, check it")
    elif re.search("FULL GAME HIGHLIGHTS|EXTENDED", vids.get(v[0], {}).get("title", "")): err.append(f"{where}: full-game highlights do not play in Israel")
for g in games: video(g["video"], g["id"])
for s in ed["stories"]: video(s.get("video"), s["title"])
if not raw.get("standings"): err.append("no standings")

for w in sorted(set(warn)): print("CHECK:", w)
if err:
    print("\n".join("ERROR: " + e for e in sorted(set(err)))); sys.exit(1)
now = datetime.now(timezone.utc).isoformat(timespec="seconds")
# every game of the coming night, his teams first, with a warning when his player may miss it
tonight = []
for a, h, t in raw.get("tonight", []):
    o = {"a": a, "h": h, "t": t[11:16], "at": t}
    for k in MINE:
        s = raw.get("status", {}).get(STAR[k])
        if k in (a, h) and s and s[0].lower() not in ("active", "available", "probable"):
            # hurt in a game he has not watched yet: the note waits until that game is opened
            last = next((g["id"] for g in games if k in g.get("locks", []) and not g.get("star", {}).get(k, {}).get("off")), None)
            o.setdefault("note", []).append({"who": k, "out": s[0].lower() == "out", "why": PART.get(s[1], ""), **({"lock": last} if last else {})})
    tonight.append(o)
tonight.sort(key=lambda o: (not {o["a"], o["h"]} & set(MINE), o["at"]))
out = {"date": day, "built": now, "hero": hero, "story": story, "games": games, "stories": ed["stories"], "pulse": ed["pulse"], "injuries": ed.get("injuries"),
       "standings": {k: [r[:3] for r in v] for k, v in raw["standings"].items()}, "top10": ed.get("top10"), "tonight": tonight}
os.makedirs(R + "/data", exist_ok=True)
idx = [x for x in load("data/index.json", []) if x["date"] != day] + [{"date": day, "line": ed["line"]}]
idx.sort(key=lambda x: x["date"])
dump = lambda p, o: open(os.path.join(R, p), "w").write(json.dumps(o, ensure_ascii=False, separators=(",", ":")))
dump(f"data/{day}.json", out); dump("data/index.json", idx[-60:])
if idx[-1]["date"] == day: dump("data/latest.json", out)
print("OK", day, len(games), "games,", sum(bool(g.get("box")) for g in games), "box scores")
