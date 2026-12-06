# Radar de Partidos - tablas de posiciones EN VIVO
# Toma las tablas oficiales (ligas.json) y les suma el resultado provisional de los partidos de hoy que estan en juego
# (y de los que ya terminaron pero la tabla oficial aun no cuenta). Solo se guardan las ligas que tienen algo en juego.
# Salida: tablas_vivo.json
import json
from datetime import datetime, timedelta, timezone
import actualizar as fb

BOGOTA = timezone(timedelta(hours=-5))
ahora = datetime.now(BOGOTA)
hoy = ahora.strftime("%Y-%m-%d")
EN_JUEGO = ("LIVE", "HT", "1H", "2H", "ET", "P", "BT", "INT")
FIN = ("FT", "AET", "PEN")


def f_ts(s):
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def main():
    ligas = fb.cargar("ligas.json", {"ligas": []})
    tabla_ts = f_ts((ligas.get("actualizado") or "").replace(" ", "T") + ":00") if ligas.get("actualizado") else None
    if tabla_ts and tabla_ts.tzinfo is None:
        tabla_ts = tabla_ts.replace(tzinfo=BOGOTA)
    dia = fb.cargar(f"dias/{hoy}.json", None)
    previo = fb.cargar("tablas_vivo.json", {})
    vistos = previo.get("vistos", {}) if previo.get("fecha") == hoy else {}
    if not dia or not tabla_ts:
        return
    por_liga = {l["liga"]: l for l in ligas["ligas"]}
    contar = {}                                       # liga_id -> [partidos a sumar]
    for p in dia["partidos"]:
        e, gl, gv = p.get("estado_partido"), p.get("goles_local"), p.get("goles_visita")
        if p.get("liga_id") not in por_liga or gl is None or gv is None:
            continue
        if e in EN_JUEGO:
            contar.setdefault(p["liga_id"], []).append(p)
        elif e in FIN:
            ts = f_ts(vistos.get(str(p["id"])) or "")
            if ts is None:                            # primera vez que se ve terminado
                try:
                    ini = datetime.strptime(hoy + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
                except Exception:
                    ini = ahora
                ts = min(ahora, ini + timedelta(hours=2))
                vistos[str(p["id"])] = ts.isoformat()
            if ts > tabla_ts:                          # la tabla oficial aun no lo cuenta
                contar.setdefault(p["liga_id"], []).append(p)
    salida = []
    for liga_id, plist in contar.items():
        l = json.loads(json.dumps(por_liga[liga_id]))
        t = {"filas": [r for g in l["grupos"] for r in g], "media": 1}
        antes = {}
        for g in l["grupos"]:
            for r in g:
                antes[id(r)] = r["pos"]
        tocadas, usados = set(), 0
        for p in plist:
            h, a = fb.buscar_equipo(t, p["local"]), fb.buscar_equipo(t, p["visita"])
            if not h or not a or h is a:
                continue
            gl, gv = p["goles_local"], p["goles_visita"]
            for r, gf, gc in ((h, gl, gv), (a, gv, gl)):
                r["pj"] += 1; r["gf"] += gf; r["gc"] += gc; r["dg"] = r["gf"] - r["gc"]
                r["pg"] += gf > gc; r["pp"] += gf < gc; r["pe"] += gf == gc
                r["pts"] += 3 if gf > gc else (1 if gf == gc else 0)
                r["vivo"] = True
                r["marc"] = f"{gf}:{gc}"                         # marcador del partido que esta jugando
                r["res"] = "g" if gf > gc else ("p" if gf < gc else "e")   # ganando / perdiendo / empatando
                tocadas.add(id(r))
            usados += 1
        if not usados:
            continue
        for g in l["grupos"]:
            g.sort(key=lambda r: (-r["pts"], -r["dg"], -r["gf"], r["pos"]))
            for i, r in enumerate(g, 1):
                r["antes"] = r["pos"]
                r["pos"] = i
        l["partidos_vivos"] = usados
        salida.append(l)
    guardar = {"fecha": hoy, "actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "vistos": vistos, "ligas": salida}
    if guardar["ligas"] != previo.get("ligas") or vistos != previo.get("vistos"):
        fb.guardar("tablas_vivo.json", guardar, ascii_=False)
        print(f"Tablas en vivo: {len(salida)} ligas")


main()
