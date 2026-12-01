import json, urllib.request
def g(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
        return json.loads(r.read())
def pr(t, x, n=900): print("PX", t, json.dumps(x, ensure_ascii=False)[:n])
for liga, f in [("esp.1", "20261130"), ("eng.1", "20261129"), ("col.1", "20261130")]:
    try:
        d = g(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{liga}/scoreboard?dates={f}")
        if not d.get("events"): print("PX sin", liga); continue
        ev = d["events"][0]["id"]
        s = g(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{liga}/summary?event={ev}")
        ro = s.get("rosters") or []
        print("PX", liga, ev, "nrosters", len(ro))
        for r in ro[:2]:
            print("PX rkeys", list(r.keys()), r.get("homeAway"), r.get("formation"), len(r.get("roster") or []))
            for x in (r.get("roster") or [])[:2]: pr("ros", {k: x.get(k) for k in ("starter", "jersey", "position", "athlete", "formationPlace", "subbedIn", "subbedOut")}, 600)
        pr("gi", s.get("gameInfo"), 300)
        break
    except Exception as e: print("PX err", liga, e)
for u in ["https://site.api.espn.com/apis/site/v2/sports/soccer/col.1/news?limit=3&lang=es&region=co",
          "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/news?limit=3&lang=es&region=mx",
          "https://site.web.api.espn.com/apis/site/v2/sports/soccer/col.1/news?limit=3&lang=es&region=co"]:
    try:
        n = g(u)
        for a in (n.get("articles") or [])[:2]: print("PX news", u[-30:], a.get("published"), a.get("headline"))
    except Exception as e: print("PX news err", u, e)
