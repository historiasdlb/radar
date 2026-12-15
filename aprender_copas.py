# Radar de Partidos - aprende cada dia de las copas: que pasa cuando un equipo de liga juega contra uno de division menor
# (o contra otro equipo de liga). Lee todos los dias guardados (dias/*.json) y escribe aprendizaje_copas.json.
# Cuando haya suficientes partidos (MIN_N) el modelo de copas (actualizar.goles_copa) puede usar estas tasas.
import glob, json
from datetime import datetime, timedelta, timezone

COPAS = {143, 45, 48, 137, 81, 66, 241, 90}
MIN_N = 30


def main():
    import actualizar as a
    ligas_t = a.cargar_ligas()

    def en_liga(nombre):
        for lid, t in ligas_t.items():
            if lid >= 900000 or lid in COPAS:
                continue
            if a.buscar_equipo(t, nombre, 0.88):
                return lid
        return None

    grupos = {"mayor_vs_menor": [], "mayor_vs_mayor": []}
    for ruta in sorted(glob.glob("dias/*.json")):
        try:
            dia = json.load(open(ruta, encoding="utf-8"))
        except Exception:
            continue
        for p in dia.get("partidos", []):
            if p.get("liga_id") not in COPAS or p.get("estado_partido") not in ("FT", "AET", "PEN"):
                continue
            gl, gv = p.get("goles_local"), p.get("goles_visita")
            if gl is None or gv is None:
                continue
            h, v = en_liga(p["local"]), en_liga(p["visita"])
            if h and v:
                g, fav = "mayor_vs_mayor", None
            elif h or v:
                g, fav = "mayor_vs_menor", "local" if h else "visita"
            else:
                continue
            marg = (gl - gv) if fav in (None, "local") else (gv - gl)      # margen visto desde el equipo de liga
            grupos[g].append((gl + gv, marg))

    salida = {"actualizado": (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"), "min_n": MIN_N}
    for g, filas in grupos.items():
        n = len(filas)
        if not n:
            salida[g] = {"n": 0}
            continue
        pct = lambda f: round(sum(1 for x in filas if f(x)) / n, 3)
        salida[g] = {"n": n, "goles_prom": round(sum(x[0] for x in filas) / n, 2),
                     "o15": pct(lambda x: x[0] >= 2), "o25": pct(lambda x: x[0] >= 3), "o35": pct(lambda x: x[0] >= 4),
                     "gana_mayor": pct(lambda x: x[1] > 0), "no_gana_mayor": pct(lambda x: x[1] <= 0),
                     "margen2": pct(lambda x: x[1] >= 2), "margen4": pct(lambda x: x[1] >= 4),
                     "usable": n >= MIN_N}
    json.dump(salida, open("aprendizaje_copas.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Aprendizaje de copas:", json.dumps(salida, ensure_ascii=False))


if __name__ == "__main__":
    main()
