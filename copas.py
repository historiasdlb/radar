# Radar de Partidos - fixture de las copas (llaves por rondas)
# Guarda copas.json con todos los partidos de cada copa de la temporada actual.
# La app lo lee para dibujar el cuadro de eliminatorias (ida / vuelta / global).
import json, os, time, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

API = "https://v3.football.api-sports.io"
KEY = os.environ.get("API_KEY", "")
COPAS = {143: "Copa del Rey", 45: "FA Cup", 48: "EFL Cup", 137: "Coppa Italia",
         81: "DFB Pokal", 66: "Coupe de France", 241: "Copa Colombia"}

def api(ruta, **params):
    url = API + ruta + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-apisports-key": KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        datos = json.loads(r.read().decode("utf-8"))
    time.sleep(1)
    if datos.get("errors"):
        raise RuntimeError(str(datos["errors"]))
    return datos.get("response", [])

def main():
    hoy = datetime.now(timezone.utc) - timedelta(hours=5)
    temporada = hoy.year if hoy.month >= 7 else hoy.year - 1
    previo = {}
    if os.path.exists("copas.json"):
        try: previo = json.load(open("copas.json", encoding="utf-8"))
        except Exception: previo = {}
    salida = {"actualizado": hoy.strftime("%Y-%m-%d %H:%M"), "temporada": temporada, "copas": previo.get("copas", {})}
    for lid, nombre in COPAS.items():
        try:
            filas = api("/fixtures", league=lid, season=temporada, timezone="America/Bogota")
        except Exception as e:
            print("Copa", lid, "sin datos:", e)
            continue
        partidos = []
        for f in filas:
            fx, tm, go = f["fixture"], f["teams"], f["goals"]
            partidos.append({
                "id": fx["id"], "fecha": fx["date"], "ronda": f["league"].get("round", ""),
                "estado": fx["status"]["short"],
                "local": tm["home"]["name"], "visita": tm["away"]["name"],
                "gl": go["home"], "gv": go["away"],
                "gano_local": tm["home"].get("winner"), "gano_visita": tm["away"].get("winner"),
            })
        partidos.sort(key=lambda p: p["fecha"])
        if partidos:
            salida["copas"][str(lid)] = {"nombre": nombre, "partidos": partidos}
        print(nombre, len(partidos), "partidos")
    with open("copas.json", "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    main()
