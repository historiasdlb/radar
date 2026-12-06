# Radar de Partidos - tablas de posiciones EN VIVO
# Para cada liga con partidos en juego: pide la tabla de nuevo (la fuente a veces ya cuenta el partido en juego, a veces no),
# la compara con la foto de la manana (tablas_dia.json) y, si el partido aun no esta contado, le suma el marcador actual.
# Cada equipo en juego lleva: antes (posicion de la manana), marc (marcador) y res (g/e/p).
# Salida: tablas_vivo.json
import json, time
from datetime import datetime, timedelta, timezone
import actualizar as fb
import tablas as tb

BOGOTA = timezone(timedelta(hours=-5))
ahora = datetime.now(BOGOTA)
hoy = ahora.strftime("%Y-%m-%d")
EN_JUEGO = ("LIVE", "HT", "1H", "2H", "ET", "P", "BT", "INT")


def fuente_de(liga_id):
    for lid, nombre, pais, fuente, codigo in tb.LIGAS:
        if lid == liga_id:
            return fuente, codigo
    for lid, nombre, codigo in tb.LIGAS_EXTRA:
        if lid == liga_id:
            return "espn", codigo
    return None, None


def tabla_fresca(liga):
    fuente, codigo = fuente_de(liga["liga"])
    if not fuente or (fuente == "fd" and not tb.FD_TOKEN):
        return None
    try:
        _, grupos = tb.tabla_fd(codigo) if fuente == "fd" else tb.tabla_espn(codigo)
        if fuente == "fd":
            time.sleep(7)                       # limite gratis: 10 consultas por minuto
        return grupos or None
    except Exception as e:
        print("Aviso tabla fresca", liga["nombre"], e)
        return None


def main():
    ligas = {l["liga"]: l for l in fb.cargar("ligas.json", {"ligas": []})["ligas"]}
    foto = fb.cargar("tablas_dia.json", {})
    foto = {l["liga"]: l for l in foto.get("ligas", [])} if foto.get("fecha") == hoy else {}
    dia = fb.cargar(f"dias/{hoy}.json", None)
    previo = fb.cargar("tablas_vivo.json", {})
    if not dia:
        return
    vivos = {}
    for p in dia["partidos"]:
        if p.get("estado_partido") in EN_JUEGO and p.get("liga_id") in ligas \
                and p.get("goles_local") is not None and p.get("goles_visita") is not None:
            vivos.setdefault(p["liga_id"], []).append(p)
    salida = []
    for liga_id, plist in vivos.items():
        base = ligas[liga_id]
        grupos = tabla_fresca(base) or base["grupos"]
        grupos = json.loads(json.dumps(grupos))
        t = {"filas": [r for g in grupos for r in g], "media": 1}
        ini = {str(r["id"]): r for g in (foto.get(liga_id) or {}).get("grupos", []) for r in g}
        tocados, usados = set(), 0
        for p in plist:
            h, a = fb.buscar_equipo(t, p["local"]), fb.buscar_equipo(t, p["visita"])
            if not h or not a or h is a:
                continue
            gl, gv = p["goles_local"], p["goles_visita"]
            ok = False
            for r, gf, gc in ((h, gl, gv), (a, gv, gl)):
                f = ini.get(str(r["id"]))
                if f:
                    r["antes"] = f["pos"]
                    if r["pj"] == f["pj"]:           # la tabla aun no cuenta este partido: se suma el marcador actual
                        r["pj"] += 1; r["gf"] += gf; r["gc"] += gc; r["dg"] = r["gf"] - r["gc"]
                        r["pg"] += gf > gc; r["pp"] += gf < gc; r["pe"] += gf == gc
                        r["pts"] += 3 if gf > gc else (1 if gf == gc else 0)
                        tocados.add(id(r))
                    ok = True
                r["vivo"] = True
                r["marc"] = f"{gf}:{gc}"
                r["res"] = "g" if gf > gc else ("p" if gf < gc else "e")
            usados += ok or 1
        if not usados:
            continue
        for g in grupos:
            if any(id(r) in tocados for r in g):     # solo se reordena un grupo si se le sumo algo
                g.sort(key=lambda r: (-r["pts"], -r["dg"], -r["gf"], r["pos"]))
                for i, r in enumerate(g, 1):
                    r["pos"] = i
            for r in g:
                if r.get("vivo") and "antes" not in r:
                    r["antes"] = r["pos"]            # sin foto de la manana: no se muestra flecha
        out = {k: v for k, v in base.items() if k != "grupos"}
        out["grupos"] = grupos
        out["partidos_vivos"] = usados
        salida.append(out)
    nuevo = {"fecha": hoy, "actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "ligas": salida}
    if salida != previo.get("ligas") or not salida:
        fb.guardar("tablas_vivo.json", nuevo, ascii_=False)
        print(f"Tablas en vivo: {len(salida)} ligas")


main()
