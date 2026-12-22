import json, urllib.request
B = "https://site.api.espn.com/apis/site/v2/sports/"
def get(u):
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(r, timeout=30) as x: return json.loads(x.read().decode())
for nombre, ruta, fechas in [("UFC", "mma/ufc", "20261101-20261221"), ("ATP", "tennis/atp", "20261115"), ("WTA", "tennis/wta", "20261110"), ("ATP-prox", "tennis/atp", "20270105-20270112"), ("UFC-prox", "mma/ufc", "20261222-20270131")]:
    print("=" * 12, nombre, fechas)
    try:
        s = get(f"{B}{ruta}/scoreboard?dates={fechas}&limit=100")
        ev = s.get("events", [])
        print("eventos:", len(ev), [ (e.get("name"), e.get("date")) for e in ev[:5]])
        if not ev: continue
        e = ev[0]
        print("claves evento:", list(e.keys()))
        print("status:", json.dumps(e.get("status"))[:200])
        cs = e.get("competitions", [])
        print("competitions:", len(cs), "groupings:", len(e.get("groupings", [])))
        if not cs and e.get("groupings"):
            g = e["groupings"][0]; print("grouping:", g.get("grouping"), list(g.keys())); cs = g.get("competitions", [])
            print("competitions en grouping:", len(cs))
        c = cs[0]
        print("claves competition:", list(c.keys()))
        print("status comp:", json.dumps(c.get("status"))[:200])
        print("competitor 0:", json.dumps(c["competitors"][0])[:700])
        print("odds:", json.dumps(c.get("odds"))[:300])
        print("note/type:", json.dumps(c.get("type")), json.dumps(c.get("notes"))[:150])
    except Exception as ex:
        print("ERROR", ex)
