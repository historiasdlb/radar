# Radar de Partidos - fixture de las copas (llaves por rondas)
# Guarda copas.json con todos los partidos de cada copa de la temporada actual (fuente: ESPN).
# La app lo lee para dibujar el cuadro de eliminatorias (ida / vuelta / global).
import json, os, time, urllib.request, calendar
from datetime import datetime, timezone, timedelta

COPAS = {143: ("Copa del Rey", "esp.copa_del_rey"), 45: ("FA Cup", "eng.fa"), 48: ("EFL Cup", "eng.league_cup"),
         137: ("Coppa Italia", "ita.coppa_italia"), 81: ("DFB Pokal", "ger.dfb_pokal"),
         66: ("Coupe de France", "fra.coupe_de_france"), 241: ("Copa Colombia", "col.copa")}
BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
UA = {"User-Agent": "Mozilla/5.0 (compatible; RadarDePartidos)"}

def pedir(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))

def partido(e):
    co = (e.get("competitions") or [{}])[0]
    loc = vis = None
    for c in co.get("competitors", []):
        if c.get("homeAway") == "home": loc = c
        else: vis = c
    if not loc or not vis: return None
    est = ((e.get("status") or {}).get("type") or {}).get("state", "pre")
    ronda = ""
    notas = co.get("notes") or []
    if notas: ronda = notas[0].get("headline", "")
    if not ronda: ronda = (e.get("season") or {}).get("slug", "").replace("-", " ")
    def n(c): return (c.get("team") or {}).get("shortDisplayName") or (c.get("team") or {}).get("displayName", "")
    def g(c):
        try: return int(c.get("score"))
        except Exception: return None
    return {"id": e.get("id"), "fecha": e.get("date", ""), "ronda": ronda,
            "estado": "FT" if est == "post" else "LIVE" if est == "in" else "NS",
            "local": n(loc), "visita": n(vis), "gl": g(loc), "gv": g(vis),
            "gano_local": bool(loc.get("winner")), "gano_visita": bool(vis.get("winner"))}

def main():
    hoy = datetime.now(timezone.utc) - timedelta(hours=5)
    temporada = hoy.year if hoy.month >= 7 else hoy.year - 1
    salida = {"actualizado": hoy.strftime("%Y-%m-%d %H:%M"), "temporada": temporada, "copas": {}}
    for lid, (nombre, cod) in COPAS.items():
        vistos, partidos = set(), []
        for k in range(11):                       # agosto .. junio, mes por mes
            mes = (7 + k) % 12 + 1
            anio = temporada + (1 if mes < 8 else 0)
            ult = calendar.monthrange(anio, mes)[1]
            url = "%s%s/scoreboard?limit=100&dates=%d%02d01-%d%02d%02d" % (BASE, cod, anio, mes, anio, mes, ult)
            try:
                for e in pedir(url).get("events", []):
                    if e.get("id") in vistos: continue
                    vistos.add(e.get("id"))
                    p = partido(e)
                    if p: partidos.append(p)
            except Exception as ex:
                print("  ", nombre, anio, mes, "->", ex)
            time.sleep(0.3)
        partidos.sort(key=lambda p: p["fecha"])
        print(nombre, cod, len(partidos), "partidos")
        if partidos:
            salida["copas"][str(lid)] = {"nombre": nombre, "partidos": partidos}
    with open("copas.json", "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    main()
