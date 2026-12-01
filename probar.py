import json, urllib.request
def g(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 RadarDePartidos"}), timeout=40) as r:
        return json.loads(r.read())
def pr(t, x, n=900): print("PX", t, json.dumps(x, ensure_ascii=False)[:n])
try:
    d = g("https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard?dates=20261130")
    ev = d["events"][0]["id"]; print("PX ev", ev)
    s = g(f"https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/summary?event={ev}")
    print("PX skeys", list(s.keys()))
    ro = s.get("rosters") or []
    for r in ro[:1]:
        print("PX rkeys", list(r.keys()), r.get("formation"))
        for x in (r.get("roster") or [])[:3]: pr("ros", x, 700)
    pr("h2h", s.get("headToHeadGames"), 500)
    pr("gi", s.get("gameInfo"), 400)
except Exception as e: print("PX espn err", e)
try:
    n = g("https://site.api.espn.com/apis/site/v2/sports/soccer/col.1/news?limit=3")
    for a in (n.get("articles") or [])[:2]: pr("news", {k: a.get(k) for k in ("headline", "description", "published", "links", "images")}, 700)
except Exception as e: print("PX news err", e)
try:
    f = g("https://sportscore.com/api/v1/fixtures/?sport=football&status=upcoming&limit=200&date=2026-12-02")
    print("PX up n", f.get("count"), len(f.get("matches") or []))
    m = f["matches"][0]; pr("up", m, 600)
    h = g(f"https://sportscore.com/api/v1/h2h/?sport=football&team1={m['home_slug']}&team2={m['away_slug']}&limit=5")
    pr("h2h", h, 1200)
    st = g(f"https://sportscore.com/api/v1/standings/?sport=football&competition={m['competition_slug']}")
    pr("st", st, 1200)
    ts = g(f"https://sportscore.com/api/v1/topscorers/?sport=football&competition={m['competition_slug']}")
    pr("ts", ts, 900)
except Exception as e: print("PX ss err", e, getattr(e, "read", lambda: b"")()[:300])
try:
    pr("geo", g("https://geocoding-api.open-meteo.com/v1/search?name=Medell%C3%ADn&count=3&language=es&format=json"), 600)
    pr("met", g("https://api.open-meteo.com/v1/forecast?latitude=6.25,51.5&longitude=-75.56,-0.12&hourly=temperature_2m,precipitation_probability,precipitation,wind_speed_10m,weather_code&timezone=America/Bogota&start_date=2026-12-01&end_date=2026-12-01"), 700)
except Exception as e: print("PX met err", e)
