"""Courtside scraper: pulls public NBA data into data/*.json for the site.
Runs on GitHub Actions. Public data only; nothing personal lives here."""
import json, os, re, time, datetime as dt
import requests

SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
COMMON = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba"
SEASON_START = dt.date(2026, 10, 20)
SEASON_END = dt.date(2027, 4, 12)  # last day of the regular season (scan the full schedule)
DATA = "data"
S = requests.Session()
S.headers["User-Agent"] = "courtside-personal-fantasy-tool/1.0"

# Arena lat, lon, UTC offset (standard time)
ARENAS = {
 "ATL": (33.757, -84.396, -5), "BOS": (42.366, -71.062, -5), "BKN": (40.683, -73.975, -5),
 "CHA": (35.225, -80.839, -5), "CHI": (41.881, -87.674, -6), "CLE": (41.496, -81.688, -5),
 "DAL": (32.790, -96.810, -6), "DEN": (39.749, -105.008, -7), "DET": (42.341, -83.055, -5),
 "GS": (37.768, -122.388, -8), "HOU": (29.751, -95.362, -6), "IND": (39.764, -86.155, -5),
 "LAC": (33.945, -118.341, -8), "LAL": (34.043, -118.267, -8), "MEM": (35.138, -90.051, -6),
 "MIA": (25.781, -80.188, -5), "MIL": (43.045, -87.917, -6), "MIN": (44.979, -93.276, -6),
 "NO": (29.949, -90.082, -6), "NY": (40.751, -73.993, -5), "OKC": (35.463, -97.515, -6),
 "ORL": (28.539, -81.384, -5), "PHI": (39.901, -75.172, -5), "PHX": (33.446, -112.071, -7),
 "POR": (45.532, -122.667, -8), "SAC": (38.580, -121.500, -8), "SA": (29.427, -98.438, -6),
 "TOR": (43.643, -79.379, -5), "UTAH": (40.768, -111.901, -7), "WSH": (38.898, -77.021, -5),
}


def get(url, headers=None, **params):
    for i in range(3):
        try:
            r = S.get(url, params=params, headers=headers, timeout=30)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(1 + i * 2)
    return None


def load(name, default):
    p = os.path.join(DATA, name)
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return default


def save(name, obj):
    with open(os.path.join(DATA, name), "w") as f:
        json.dump(obj, f, separators=(",", ":"))


def num(v):
    try:
        return float(v)
    except Exception:
        return 0.0


def made_att(v):
    m = re.match(r"(\d+)-(\d+)", str(v or ""))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


# ---------- schedule / games ----------
def scan_scoreboards(games):
    today = dt.datetime.utcnow().date()
    d = SEASON_START
    end = max(SEASON_END, today + dt.timedelta(days=9))
    while d <= end:
        key = d.strftime("%Y%m%d")
        # past days already fully final don't need re-scanning
        day = [g for g in games.values() if g.get("sd") == key]
        past_done = d < today - dt.timedelta(days=2) and day and all(g["st"] == "post" for g in day)
        if not past_done:
            sb = get(f"{SITE}/scoreboard", dates=key, limit=100)
            for ev in (sb or {}).get("events", []):
                comp = ev["competitions"][0]
                teams = {c["homeAway"]: c for c in comp["competitors"]}
                st = comp["status"]["type"]
                games[ev["id"]] = {
                    "d": ev["date"], "sd": key,
                    "h": teams["home"]["team"]["abbreviation"],
                    "a": teams["away"]["team"]["abbreviation"],
                    "hs": int(num(teams["home"].get("score"))),
                    "as": int(num(teams["away"].get("score"))),
                    "st": "post" if st.get("completed") else st.get("state", "pre"),
                    "box": games.get(ev["id"], {}).get("box", 0),
                }
            time.sleep(0.2)
        d += dt.timedelta(days=1)
    return games


def parse_box(gid, g, logs):
    js = get(f"{SITE}/summary", event=gid)
    if not js:
        return False
    for side in js.get("boxscore", {}).get("players", []):
        team = side["team"]["abbreviation"]
        opp = g["a"] if team == g["h"] else g["h"]
        home = 1 if team == g["h"] else 0
        for block in side.get("statistics", []):
            labels = [l.upper() for l in block.get("labels", [])]
            ix = {l: i for i, l in enumerate(labels)}
            for a in block.get("athletes", []):
                st = a.get("stats") or []
                if a.get("didNotPlay") or not st:
                    continue
                val = lambda k: st[ix[k]] if k in ix and ix[k] < len(st) else 0
                mins = num(val("MIN"))
                if mins <= 0:
                    continue
                fgm, fga = made_att(val("FG"))
                tpm, tpa = made_att(val("3PT"))
                ftm, fta = made_att(val("FT"))
                ath = a["athlete"]
                pid = ath["id"]
                p = logs.setdefault(pid, {"n": ath.get("displayName"), "g": []})
                p["n"] = ath.get("displayName", p["n"])
                p["t"] = team
                p["p"] = (ath.get("position") or {}).get("abbreviation", "")
                p["g"] = [r for r in p["g"] if r[0] != gid]
                p["g"].append([gid, g.get("sd", g["d"][:10].replace("-", "")), team, opp, home, round(mins, 1),
                               int(num(val("PTS"))), int(num(val("REB"))), int(num(val("AST"))),
                               int(num(val("STL"))), int(num(val("BLK"))), int(num(val("TO"))),
                               fgm, fga, ftm, fta, tpm, 1 if a.get("starter") else 0])
                p["g"].sort(key=lambda r: r[1])
    return True


# ---------- injuries / news ----------
def injuries():
    js = get(f"{SITE}/injuries") or {}
    out = []
    for team in js.get("injuries", []):
        for inj in team.get("injuries", []):
            a = inj.get("athlete", {})
            det = inj.get("details", {}) or {}
            out.append({
                "n": a.get("displayName"),
                "t": (a.get("team") or {}).get("abbreviation"),
                "s": inj.get("status"),
                "f": (det.get("fantasyStatus") or {}).get("abbreviation"),
                "c": inj.get("shortComment", ""),
                "d": inj.get("date"),
                "r": det.get("returnDate"),
                "x": " ".join(filter(None, [det.get("side"), det.get("type"), det.get("detail")])),
            })
    return out


def news(old, logs):
    """ESPN API news (has player tags) + headlines from many outlets' public feeds."""
    import news_sources
    out = []
    js = get(f"{SITE}/news", limit=60) or {}
    for a in js.get("articles", []):
        url = ((a.get("links") or {}).get("web") or {}).get("href", "")
        if not url:
            continue
        names = [c.get("description") for c in a.get("categories", []) if c.get("type") == "athlete"]
        out.append({"h": a.get("headline"), "s": news_sources._clean(a.get("description", "")),
                    "p": a.get("published"), "u": url, "a": [n for n in names if n], "src": "ESPN"})
    players = {p["n"] for p in logs.values() if len(p["g"]) >= 3 and p.get("n")}
    arts, diag = news_sources.collect(S, players)
    out += arts
    # de-duplicate the same story within an outlet; keep newest first
    seen, final = set(), []
    for n in sorted(out, key=lambda n: n.get("p") or "", reverse=True):
        key = (n.get("src"), re.sub(r"[^a-z0-9]", "", (n.get("h") or "").lower())[:70])
        if key in seen:
            continue
        seen.add(key)
        final.append(n)
    save("sources.json", {"updated": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "sources": diag})
    return final[:450]


# ---------- bios (birthdate) + career ----------
def bios_and_career(logs, bio, career):
    today = dt.date.today().isoformat()
    n_bio = n_car = 0
    for pid in sorted(logs, key=lambda k: -len(logs[k]["g"])):
        if not (bio.get(pid) or {}).get("dob") and n_bio < 500:
            js = get(f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/{pid}") or {}
            bio[pid] = {"dob": (js.get("dateOfBirth") or "")[:10]}
            n_bio += 1
            time.sleep(0.15)
        c = career.get(pid)
        stale = not c or (dt.date.fromisoformat(c["u"]) < dt.date.today() - dt.timedelta(days=7))
        if stale and n_car < 120:
            js = get(f"{COMMON}/athletes/{pid}/stats")
            rows = []
            for cat in (js or {}).get("categories", []):
                if cat.get("name") != "averages":
                    continue
                labels = [l.upper() for l in cat.get("labels", [])]
                ix = {l: i for i, l in enumerate(labels)}
                for s in cat.get("statistics", []):
                    v = s.get("stats", [])
                    g = lambda k: num(v[ix[k]]) if k in ix and ix[k] < len(v) else 0.0
                    yr = (s.get("season") or {}).get("year") or (s.get("season") or {}).get("displayName")
                    rows.append([yr, g("GP"), g("MIN"), g("PTS"), g("REB"), g("AST"),
                                 g("STL"), g("BLK"), g("TO"), g("3PM") or g("3PT")])
            career[pid] = {"u": today, "s": rows}
            n_car += 1
            time.sleep(0.15)


# ---------- weather ----------
def weather():
    out = {}
    done = {}
    for t, (lat, lon, _) in ARENAS.items():
        k = (round(lat, 1), round(lon, 1))
        if k not in done:
            done[k] = get("https://api.open-meteo.com/v1/forecast", latitude=lat, longitude=lon,
                          daily="weather_code,snowfall_sum,precipitation_sum,temperature_2m_min",
                          timezone="auto", forecast_days=8)
            time.sleep(0.1)
        d = (done[k] or {}).get("daily")
        if d:
            out[t] = {"d": d["time"], "c": d["weather_code"], "s": d["snowfall_sum"],
                      "p": d["precipitation_sum"], "tmin": d["temperature_2m_min"]}
    return out


PROJ_IDS = {"0", "1", "2", "3", "6", "11", "13", "14", "15", "16", "17", "40", "42"}


def ownership():
    """% rostered across ESPN fantasy leagues (public, no key). Keyed by ESPN athlete id."""
    today = dt.date.today()
    year = today.year + 1 if today.month >= 9 else today.year
    js = get(f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{year}/segments/0/leaguedefaults/1",
             headers={"X-Fantasy-Filter": json.dumps({"players": {"limit": 1200,
                 "sortPercOwned": {"sortPriority": 1, "sortAsc": False}}})},
             view="kona_player_info") or {}
    out = {}
    for e in js.get("players", []):
        pl = e.get("player") or {}
        o = pl.get("ownership") or {}
        pct = o.get("percentOwned")
        if pct is None:
            continue
        rk = ((e.get("ratings") or {}).get("0") or {}).get("totalRanking")
        slots = pl.get("eligibleSlots") or []
        elig = [n for i, n in [(0, "PG"), (1, "SG"), (2, "SF"), (3, "PF"), (4, "C")] if i in slots]
        proj = {}
        for st in pl.get("stats") or []:
            if st.get("statSourceId") == 1 and st.get("statSplitTypeId") == 0 and st.get("seasonId") == year:
                av = st.get("averageStats") or {}
                proj = {k: round(v, 2) for k, v in av.items() if k in PROJ_IDS}
        out[str(pl.get("id"))] = [round(pct, 1), round(o.get("percentChange") or 0, 2), rk, pl.get("fullName"),
                                  round(o.get("percentStarted") or 0, 1), ",".join(elig), proj]
    return out


def main():
    os.makedirs(DATA, exist_ok=True)
    games = scan_scoreboards(load("games.json", {}))
    logs = load("logs.json", {})
    n = 0
    for gid, g in sorted(games.items(), key=lambda kv: kv[1]["d"]):
        if g["st"] == "post" and not g.get("box") and n < 400:
            if parse_box(gid, g, logs):
                g["box"] = 1
            n += 1
            time.sleep(0.2)
    save("games.json", games)
    save("logs.json", logs)
    save("injuries.json", injuries())
    save("news.json", news(load("news.json", []), logs))
    bio, career = load("bio.json", {}), load("career.json", {})
    bios_and_career(logs, bio, career)
    save("bio.json", bio)
    save("career.json", career)
    save("weather.json", weather())
    own = ownership()
    if own:
        save("own.json", own)
    save("arenas.json", ARENAS)
    save("meta.json", {"updated": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
                       "games": len(games), "players": len(logs), "boxes_this_run": n})


if __name__ == "__main__":
    main()
