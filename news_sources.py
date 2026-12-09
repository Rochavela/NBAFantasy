"""Multi-outlet NBA headlines from public RSS/Atom feeds.
Stores only headline, a short teaser, date, link and source name (like any news reader).
If an outlet has no working feed, falls back to Google News headlines for that outlet's site."""
import re, html, time, urllib.parse, datetime as dt, email.utils
import xml.etree.ElementTree as ET

# (name, domain, [feed URLs to try in order])
SOURCES = [
    ("ESPN", "espn.com", ["https://www.espn.com/espn/rss/nba/news"]),
    ("NBA.com", "nba.com", ["https://www.nba.com/news/rss.xml"]),
    ("CBS Sports", "cbssports.com", ["https://www.cbssports.com/rss/headlines/nba/"]),
    ("Yahoo Sports", "sports.yahoo.com", ["https://sports.yahoo.com/nba/rss/", "https://sports.yahoo.com/nba/rss.xml"]),
    ("The Ringer", "theringer.com", ["https://www.theringer.com/rss/nba/index.xml", "https://www.theringer.com/nba/rss"]),
    ("The Athletic", "nytimes.com/athletic", ["https://www.nytimes.com/athletic/rss/nba/"]),
    ("NBC Sports", "nbcsports.com", ["https://www.nbcsports.com/nba.rss", "https://www.nbcsports.com/nba/rss"]),
    ("NBC News", "nbcnews.com", []),
    ("Fox Sports", "foxsports.com", []),
    ("Sports Illustrated", "si.com", ["https://www.si.com/nba/rss", "https://www.si.com/rss/si_nba.rss"]),
    ("USA Today", "usatoday.com", ["https://rssfeeds.usatoday.com/usatodaycomnba-topstories"]),
    ("AP", "apnews.com", []),
    ("Reuters", "reuters.com", []),
    ("Washington Post", "washingtonpost.com", ["https://feeds.washingtonpost.com/rss/sports"]),
    ("CNN", "cnn.com", []),
    ("BBC Sport", "bbc.com", ["https://feeds.bbci.co.uk/sport/basketball/rss.xml"]),
    ("The Guardian", "theguardian.com", ["https://www.theguardian.com/sport/nba/rss"]),
    ("Sporting News", "sportingnews.com", ["https://www.sportingnews.com/us/nba/rss", "https://www.sportingnews.com/us/rss/nba"]),
    ("Bleacher Report", "bleacherreport.com", ["https://bleacherreport.com/nba.rss"]),
    ("ClutchPoints", "clutchpoints.com", ["https://clutchpoints.com/nba/feed", "https://clutchpoints.com/feed"]),
    ("BasketballNews", "basketballnews.com", ["https://www.basketballnews.com/rss", "https://www.basketballnews.com/feed"]),
    ("SLAM", "slamonline.com", ["https://www.slamonline.com/feed/"]),
    ("Basketball Forever", "basketballforever.com", ["https://www.basketballforever.com/feed", "https://www.basketballforever.com/rss"]),
    ("Complex", "complex.com", []),
    ("EssentiallySports", "essentiallysports.com", ["https://www.essentiallysports.com/nba-basketball-news/feed/", "https://www.essentiallysports.com/feed/"]),
    ("Sportskeeda", "sportskeeda.com", ["https://www.sportskeeda.com/feed/basketball", "https://www.sportskeeda.com/basketball/feed"]),
    ("Yardbarker", "yardbarker.com", ["https://www.yardbarker.com/rss/sport/12", "https://www.yardbarker.com/nba/rss"]),
    ("On3", "on3.com", ["https://www.on3.com/nba/feed/"]),
]
# Unambiguous NBA words, plus city+nickname for nicknames shared with other sports (Kings, Heat, Titans...)
TEAMS = ["NBA", "Celtics", "Cavaliers", "Cavs", "Mavericks", "Mavs", "Nuggets", "Pistons", "Clippers", "Lakers", "Grizzlies",
         "Timberwolves", "Pelicans", "Knicks", "76ers", "Sixers", "Trail Blazers", "Raptors", "Pacers",
         "Atlanta Hawks", "Brooklyn Nets", "Charlotte Hornets", "Chicago Bulls", "Golden State Warriors", "Houston Rockets",
         "Miami Heat", "Milwaukee Bucks", "Oklahoma City Thunder", "OKC", "Orlando Magic", "Phoenix Suns", "Portland Trail Blazers",
         "Sacramento Kings", "San Antonio Spurs", "Utah Jazz", "Washington Wizards", "Wembanyama", "NBA Cup"]
TEAM_RE = re.compile(r"\b(" + "|".join(re.escape(t) for t in TEAMS) + r")\b")
UA = {"User-Agent": "Mozilla/5.0 (compatible; Courtside/1.0; personal fantasy news reader)",
      "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5"}


def _text(el, *names):
    for n in names:
        for child in el:
            tag = child.tag.split("}")[-1]
            if tag == n:
                if n == "link" and child.get("href"):
                    return child.get("href")
                return (child.text or "").strip()
    return ""


def _clean(s, n=180):
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def _date(s):
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except Exception:
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_feed(xml_bytes):
    root = ET.fromstring(xml_bytes)
    items = [e for e in root.iter() if e.tag.split("}")[-1] in ("item", "entry")]
    out = []
    for it in items:
        title = _clean(_text(it, "title"), 220)
        link = _text(it, "link") or _text(it, "guid")
        if not title or not link.startswith("http"):
            continue
        out.append({"h": title, "s": _clean(_text(it, "description", "summary")),
                    "p": _date(_text(it, "pubDate", "published", "updated", "date")), "u": link})
    return out


def google_news(domain, session):
    q = urllib.parse.quote(f"NBA site:{domain} when:3d")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    r = session.get(url, headers=UA, timeout=20)
    if r.status_code != 200:
        return [], url
    items = parse_feed(r.content)
    for i in items:
        i["h"] = re.sub(r"\s+-\s+[^-]{2,40}$", "", i["h"])  # drop " - Outlet" suffix
        i["s"] = ""
    return items, url


def collect(session, player_names, per_source=25, days=5):
    """Returns (articles, diagnostics)."""
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    names = sorted(player_names, key=len, reverse=True)
    name_re = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b") if names else None
    arts, diag = [], {}
    for src, domain, feeds in SOURCES:
        items, via, used = [], None, None
        for f in feeds:
            try:
                r = session.get(f, headers=UA, timeout=20)
                if r.status_code == 200 and b"<" in r.content[:200]:
                    items = parse_feed(r.content)
                    if items:
                        via, used = "rss", f
                        break
            except Exception:
                pass
            time.sleep(0.2)
        def nba_count(lst):
            return sum(1 for it in lst if TEAM_RE.search(f'{it["h"]} {it["s"]}') or (name_re and name_re.search(f'{it["h"]} {it["s"]}')))
        if not items or nba_count(items) == 0:
            try:
                items, used = google_news(domain, session)
                via = "google-news" if items else None
            except Exception:
                items = []
            time.sleep(0.5)
        kept = 0
        for it in items:
            if it["p"] and it["p"] < cutoff:
                continue
            text = f'{it["h"]} {it["s"]}'
            ath = sorted(set(name_re.findall(text))) if name_re else []
            if not ath and not TEAM_RE.search(text):
                continue  # not NBA
            it.update({"src": src, "a": ath})
            arts.append(it)
            kept += 1
            if kept >= per_source:
                break
        diag[src] = {"via": via, "n": kept, "url": used}
    return arts, diag
