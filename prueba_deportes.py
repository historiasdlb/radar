# Prueba (solo lectura): que devuelve ESPN para NFL, NHL, MLB, tenis y UFC desde GitHub Actions.
import json, urllib.request
from datetime import datetime, timedelta
B = "https://site.api.espn.com/apis"
DEP = {"nfl": "football/nfl", "nhl": "hockey/nhl", "mlb": "baseball/mlb", "atp": "tennis/atp", "wta": "tennis/wta", "ufc": "mma/ufc"}

def get(u):
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(r, timeout=30) as x:
        return json.loads(x.read().decode())

for k, ruta in DEP.items():
    print("=" * 20, k)
    try:
        n = 0
        for d in range(0, 8):
            f = (datetime.utcnow() + timedelta(days=d)).strftime("%Y%m%d")
            s = get(f"{B}/site/v2/sports/{ruta}/scoreboard?dates={f}&limit=100")
            ev = s.get("events", [])
            n += len(ev)
            if ev and d < 8 and "mostrado" not in globals().get("_m", {}):
                e = ev[0]; c = e["competitions"][0]
                print(f, "eventos:", len(ev), "| estado:", e["status"]["type"]["name"], "| nombre:", e.get("name"))
                print("  competitors:", [(t.get("homeAway"), t.get("team", t.get("athlete", {})).get("displayName") if isinstance(t.get("team", t.get("athlete")), dict) else None, t.get("records"), t.get("score")) for t in c["competitors"]][:2])
                print("  odds:", json.dumps(c.get("odds"), ensure_ascii=False)[:400])
                print("  claves competitor:", list(c["competitors"][0].keys()))
                globals()["_m"] = {"mostrado": 1}
                break
        globals()["_m"] = {}
        print("eventos en 8 dias (hasta el primero con partidos):", n)
    except Exception as e:
        print("scoreboard ERROR", e)
    try:
        s = get(f"{B}/v2/sports/{ruta}/standings")
        ch = s.get("children", [])
        ent = ch[0]["standings"]["entries"][0] if ch else (s.get("standings", {}).get("entries") or [None])[0]
        print("standings OK | stats:", [x["name"] for x in ent.get("stats", [])][:60] if ent else None)
    except Exception as e:
        print("standings ERROR", str(e)[:100])
