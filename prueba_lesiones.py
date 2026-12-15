import json, urllib.request
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"error": str(e)}
B = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
sb = get(B + "esp.1/scoreboard?dates=20261212")
ev = [e for e in sb.get("events", []) if e["status"]["type"]["completed"]][:1] or sb.get("events", [])[:1]
eid = ev[0]["id"]; print("evento", eid, ev[0]["name"])
s = get(B + "esp.1/summary?event=" + eid)
r = s["rosters"][0]
print("roster n:", len(r["roster"]), "claves entrada:", list(r["roster"][0].keys()))
for x in r["roster"][:3] + r["roster"][12:15]:
    a = x.get("athlete", {})
    print(json.dumps({k: x.get(k) for k in ("active", "starter", "subbedIn", "subbedOut", "position", "formationPlace")}), a.get("displayName"),
          json.dumps(x.get("stats"))[:400])
print("formation:", r.get("formation"))
print("gameInfo/lastFive:", json.dumps(s.get("lastFiveGames"))[:200])
for u in ("https://sportscore.com/api/v1/injuries/", "https://sportscore.com/api/v1/lineups/", "https://sportscore.com/api/v1/players/?sport=football&limit=2",
          "https://sportscore.com/api/v1/fixtures/?sport=football&limit=1&status=upcoming"):
    d = get(u); print(u, "->", json.dumps(d)[:700])
