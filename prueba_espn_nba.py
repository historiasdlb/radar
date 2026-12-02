# Prueba: que datos de la NBA da ESPN (gratis, sin key)
import json, urllib.request
B = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))
try:
    d = get(B + "/scoreboard")
    ev = d.get("events", [])
    print("Partidos hoy:", len(ev))
    for e in ev[:3]:
        c = e["competitions"][0]
        print(" ", e["name"], e["status"]["type"]["name"], "| odds:", json.dumps(c.get("odds", []))[:300])
    print("Equipos de hoy (ids):", [t["team"]["id"] for e in ev[:1] for t in e["competitions"][0]["competitors"]])
except Exception as x: print("scoreboard ERROR", x)
try:
    s = get("https://site.api.espn.com/apis/v2/sports/basketball/nba/standings")
    ent = s["children"][0]["standings"]["entries"][0]
    print("Standings ejemplo:", ent["team"]["displayName"], [(x["name"], x.get("displayValue")) for x in ent["stats"]][:30])
except Exception as x: print("standings ERROR", x)
try:
    e0 = d["events"][0]["competitions"][0]["competitors"][0]["team"]["id"]
    t = get(B + "/teams/" + e0 + "/statistics")
    cats = t["results"]["stats"]["categories"] if "results" in t else t.get("splits", {}).get("categories", [])
    print("Stats equipo:", json.dumps(cats)[:900])
except Exception as x: print("team stats ERROR", x)
