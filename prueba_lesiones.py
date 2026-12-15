import json, urllib.request
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"error": str(e)}
B = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
sb = get(B + "esp.1/scoreboard")
ev = (sb.get("events") or [{}])[0]
eid = ev.get("id"); print("evento", eid, ev.get("name"))
s = get(B + "esp.1/summary?event=" + str(eid))
print("summary claves:", list(s.keys()))
print("injuries:", json.dumps(s.get("injuries"))[:600])
print("rosters:", json.dumps(s.get("rosters"))[:700])
cs = ev["competitions"][0]["competitors"]
tid = cs[0]["team"]["id"]; print("team", tid, cs[0]["team"]["displayName"])
for u in ("esp.1/teams/%s" % tid, "esp.1/teams/%s/injuries" % tid, "esp.1/teams/%s/roster" % tid):
    d = get(B + u); print(u, "->", list(d.keys())[:12] if isinstance(d, dict) else d)
    if "injuries" in d: print("  injuries:", json.dumps(d["injuries"])[:500])
    if u.endswith("roster") and d.get("athletes"):
        a = d["athletes"][0]; print("  atleta:", json.dumps(a)[:600])
d = get("https://sports.core.api.espn.com/v2/sports/soccer/leagues/esp.1/teams/%s/injuries" % tid); print("core injuries:", json.dumps(d)[:500])
