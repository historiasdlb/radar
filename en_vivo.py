# Radar de Partidos - marcadores en vivo
# Corre cada 15 minutos. Solo gasta 1 consulta cuando hay partidos de hoy.json en juego.
# Guarda los marcadores en en_vivo.json y marca los aciertos apenas termina cada partido.
import json, os, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone
from actualizar import gana

API = "https://v3.football.api-sports.io"
KEY = os.environ.get("API_KEY", "")
BOGOTA = timezone(timedelta(hours=-5))
FINAL = ("FT", "AET", "PEN")
ANULADO = ("PST", "CANC", "ABD", "AWD", "WO")

def cargar(nombre, defecto):
    try:
        return json.load(open(nombre, encoding="utf-8"))
    except Exception:
        return defecto

def main():
    ahora = datetime.now(BOGOTA)
    hoy = cargar("hoy.json", {})
    partidos = hoy.get("partidos", [])
    vivo = cargar("en_vivo.json", {})
    if vivo.get("fecha") != hoy.get("fecha"):
        vivo = {"fecha": hoy.get("fecha"), "partidos": {}}

    # partidos que ya empezaron (o estan por empezar) y todavia no terminan
    revisar = []
    for p in partidos:
        try:
            inicio = datetime.strptime(hoy["fecha"] + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
        except Exception:
            continue
        ya = vivo["partidos"].get(str(p["id"]), {})
        if ya.get("estado") in FINAL + ANULADO:
            continue
        if inicio - timedelta(minutes=5) <= ahora <= inicio + timedelta(hours=3):
            revisar.append(str(p["id"]))
    if not revisar:
        print("No hay partidos en juego ahora. No se gasto ninguna consulta.")
        return

    # proteger las consultas que necesita el robot de la manana (5:30 a. m.)
    hora_utc = datetime.now(timezone.utc).hour
    minimo = 70 if hora_utc < 11 else 3
    if vivo.get("quedan") is not None and vivo.get("quedan_dia") == datetime.now(timezone.utc).strftime("%F") \
            and vivo["quedan"] <= minimo:
        print("Se guardan las consultas que quedan. No se actualiza ahora.")
        return

    # el plan gratis no permite pedir por ids: se piden todos los partidos del dia (1 consulta)
    url = API + "/fixtures?" + urllib.parse.urlencode({"date": hoy["fecha"], "timezone": "America/Bogota"})
    req = urllib.request.Request(url, headers={"x-apisports-key": KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        quedan = r.headers.get("x-ratelimit-requests-remaining")
        datos = json.loads(r.read().decode("utf-8"))
    if datos.get("errors"):
        print("Aviso API:", datos["errors"])
    if quedan is not None:
        vivo["quedan"] = int(quedan)
        vivo["quedan_dia"] = datetime.now(timezone.utc).strftime("%F")

    hist = cargar("historial.json", {"picks": [], "resumen": {}})
    cambio_hist = False
    nuestros = set(revisar)
    respuesta = [f for f in datos.get("response", []) if str(f["fixture"]["id"]) in nuestros]
    for f in respuesta:
        fid = str(f["fixture"]["id"])
        est = f["fixture"]["status"]["short"]
        gl, gv = f["goals"]["home"], f["goals"]["away"]
        vivo["partidos"][fid] = {"estado": est, "minuto": f["fixture"]["status"].get("elapsed"),
                                 "gl": gl, "gv": gv}
        # marcar el acierto apenas termina el partido
        for h in hist["picks"]:
            if str(h["id"]) == fid and h["estado"] == "pendiente":
                if est in FINAL and gl is not None:
                    h["marcador"] = f"{gl}-{gv}"
                    h["estado"] = "ganado" if gana(h["mercado"], gl, gv) else "perdido"
                    cambio_hist = True
                elif est in ANULADO:
                    h["estado"] = "anulado"
                    cambio_hist = True

    if cambio_hist:
        cerrados = [h for h in hist["picks"] if h["estado"] in ("ganado", "perdido")]
        g = sum(1 for h in cerrados if h["estado"] == "ganado")
        hist["resumen"] = {"ganados": g, "perdidos": len(cerrados) - g,
                           "acierto": round(g / len(cerrados), 3) if cerrados else 0}
        json.dump(hist, open("historial.json", "w", encoding="utf-8"), ensure_ascii=True, indent=1)

    vivo["actualizado"] = ahora.strftime("%H:%M")
    json.dump(vivo, open("en_vivo.json", "w", encoding="utf-8"), ensure_ascii=True, indent=1)
    print(f"Listo: {len(respuesta)} marcadores. Consultas que quedan hoy: {quedan}")

if __name__ == "__main__":
    main()
