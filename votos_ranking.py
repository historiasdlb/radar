#!/usr/bin/env python3
"""Ranking "la gente vs la app".

Lee los votos 1/X/2 que los usuarios dejaron en Firebase (solo lectura, por partido) y,
con los partidos ya terminados, compara quien acerto mas el resultado (1/X/2):
la mayoria de los votantes o el modelo de la app.
No se afirma nada con menos de 30 partidos votados: antes de eso solo se cuentan los votos.
Salida: votos_ranking.json (+ votos_cache.json para no repetir peticiones).
"""
import json, os, glob, datetime, urllib.request, concurrent.futures

RAIZ = os.path.dirname(os.path.abspath(__file__))
FB = "https://radar-votos-default-rtdb.firebaseio.com"
BOG = datetime.timezone(datetime.timedelta(hours=-5))
MIN_PARTIDOS = 30
DIAS_ATRAS = 14
MAX_PETICIONES = 400


def cargar(ruta, defecto):
    try:
        with open(os.path.join(RAIZ, ruta), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def guardar(ruta, datos):
    with open(os.path.join(RAIZ, ruta), "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))


def bajar(id_):
    """Votos de un partido: {'1': n, 'X': n, '2': n}. None si falla la red."""
    try:
        with urllib.request.urlopen(f"{FB}/votos/{id_}.json", timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None
    c = {"1": 0, "X": 0, "2": 0}
    if isinstance(d, dict):
        for v in d.values():
            if v in c:
                c[v] += 1
    return c


def resultado(p):
    gl, gv = p.get("goles_local"), p.get("goles_visita")
    if gl is None or gv is None:
        return None
    return "1" if gl > gv else "2" if gl < gv else "X"


def eleccion_app(p):
    m = p.get("mercados") or {}
    t = {k: m.get(k) for k in ("1", "X", "2")}
    if any(v is None for v in t.values()):
        t = {"1": (p.get("p1") or 0) / 100, "X": (p.get("px") or 0) / 100, "2": (p.get("p2") or 0) / 100}
    if not any(t.values()):
        return None
    return max(t, key=lambda k: t[k])


def main(fetch=bajar):
    hoy = datetime.datetime.now(BOG).date()
    cache = cargar("votos_cache.json", {})
    partidos = []
    for i in range(DIAS_ATRAS + 1):
        d = hoy - datetime.timedelta(days=i)
        dia = cargar(f"dias/{d.isoformat()}.json", None)
        if not dia:
            continue
        for p in dia.get("partidos", []):
            if p.get("estado_partido") in ("FT", "AET", "PEN") and resultado(p):
                partidos.append(p)

    # que ids hay que pedir: los que no estan en cache, o los de hace menos de 3 dias (aun pueden recibir votos)
    reciente = (hoy - datetime.timedelta(days=3)).isoformat()
    pedir = []
    for p in partidos:
        k = str(p["id"])
        if k not in cache or (p.get("_f") or "") >= reciente:
            pedir.append(p)
    # prioridad a ligas principales y limite de peticiones por corrida
    pedir.sort(key=lambda p: (not p.get("principal"), -(p.get("imp") or 0)))
    pedir = pedir[:MAX_PETICIONES]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for p, r in zip(pedir, ex.map(lambda q: fetch(q["id"]), pedir)):
            if r is not None:
                cache[str(p["id"])] = r

    total_votos = 0
    comparables = []
    for p in partidos:
        c = cache.get(str(p["id"]))
        if not c:
            continue
        n = sum(c.values())
        total_votos += n
        if n == 0:
            continue
        mx = max(c.values())
        lideres = [k for k, v in c.items() if v == mx]
        res = resultado(p)
        app = eleccion_app(p)
        if len(lideres) != 1 or app is None:
            continue
        comparables.append({"id": p["id"], "partido": f"{p['local']} vs {p['visita']}",
                            "votos": n, "gente": lideres[0], "app": app, "real": res,
                            "marcador": f"{p['goles_local']}-{p['goles_visita']}"})

    n = len(comparables)
    out = {"actualizado": datetime.datetime.now(BOG).strftime("%Y-%m-%d %H:%M"),
           "partidos_con_votos": sum(1 for p in partidos if sum((cache.get(str(p['id'])) or {}).values()) > 0),
           "votos_totales": total_votos, "comparables": n, "minimo": MIN_PARTIDOS}
    if n >= MIN_PARTIDOS:
        g = sum(1 for x in comparables if x["gente"] == x["real"])
        a = sum(1 for x in comparables if x["app"] == x["real"])
        out["gente"] = round(g / n, 3)
        out["app"] = round(a / n, 3)
        out["mensaje"] = ("La gente le ganó a la app" if g > a else
                          "La app le ganó a la gente" if a > g else "Empate entre la gente y la app")
    else:
        out["mensaje"] = f"Aún no hay suficientes votos para comparar ({n} de {MIN_PARTIDOS} partidos)."
    out["ultimos"] = comparables[-5:]
    guardar("votos_ranking.json", out)
    # el cache solo guarda ids de los dias que aun se revisan, para que no crezca sin fin
    vivos = {str(p["id"]) for p in partidos}
    guardar("votos_cache.json", {k: v for k, v in cache.items() if k in vivos})
    print(out["mensaje"], "| votos:", total_votos, "| peticiones:", len(pedir))


if __name__ == "__main__":
    main()
