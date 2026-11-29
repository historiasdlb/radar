# Prueba: revisa si el plan gratis da acceso a la NBA de esta temporada
import json, os, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone

KEY = os.environ.get("API_KEY", "")
API = "https://v1.basketball.api-sports.io"
hoy = datetime.now(timezone(timedelta(hours=-5))).strftime("%Y-%m-%d")

def api(ruta, **params):
    url = API + ruta + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-apisports-key": KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        print("Consultas que quedan (baloncesto):", r.headers.get("x-ratelimit-requests-remaining"))
        return json.loads(r.read().decode("utf-8"))

for temporada in ("2025-2026", "2026-2027"):
    d = api("/games", date=hoy, league=12, season=temporada, timezone="America/Bogota")
    print("Temporada", temporada, "errores:", d.get("errors"), "partidos:", len(d.get("response", [])))
    for g in d.get("response", [])[:3]:
        print("  ", g["time"], g["teams"]["home"]["name"], "vs", g["teams"]["away"]["name"], g["status"]["short"])
    if d.get("response"):
        t = d["response"][0]["teams"]["home"]["id"]
        s = api("/statistics", league=12, season=temporada, team=t)
        print("Estadisticas errores:", s.get("errors"))
        print(json.dumps(s.get("response", {}), ensure_ascii=True)[:1500])
        break
