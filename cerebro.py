"""Cerebro de Radar de Partidos: aprende de TODOS los partidos jugados desde que existe la app.
- cerebro_partidos.json : archivo permanente de partidos terminados (se sigue llenando, nunca se borra)
- cerebro_equipos.json  : perfil de cada equipo (goles, mas de 1.5/2.5, ambos marcan, local/visita, racha)
- autoanalisis.json     : se completa con lo aprendido de todos los partidos (no solo de los picks)
- proyectar(local, visita): que se espera entre dos equipos segun su rendimiento
"""
import glob, json, math, os

RUTA_P, RUTA_E = "cerebro_partidos.json", "cerebro_equipos.json"
FIN = ("FT", "AET", "PEN")
MERC = ("1", "X", "2", "1X", "X2", "O15", "O25", "O35", "U25", "U35", "BTTS_SI", "BTTS_NO")
NOM = {"1": "Gana el local", "X": "Empate", "2": "Gana el visitante", "1X": "Doble oportunidad (local)", "X2": "Doble oportunidad (visita)",
       "O15": "Más de 1.5 goles", "O25": "Más de 2.5 goles", "O35": "Más de 3.5 goles", "U25": "Menos de 2.5 goles",
       "U35": "Menos de 3.5 goles", "BTTS_SI": "Ambos marcan: sí", "BTTS_NO": "Ambos marcan: no"}


def _cargar(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def _guardar(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, ruta)


def gana(m, gl, gv):
    t = gl + gv
    return {"1": gl > gv, "X": gl == gv, "2": gl < gv, "1X": gl >= gv, "X2": gl <= gv, "O15": t > 1, "O25": t > 2,
            "O35": t > 3, "U25": t < 3, "U35": t < 4, "BTTS_SI": gl > 0 and gv > 0, "BTTS_NO": not (gl > 0 and gv > 0)}[m]


# ---------------------------------------------------------------- archivo
def archivar():
    """Suma al archivo los partidos terminados de dias/*.json. Formato: [fecha, id, liga, local, visita, gl, gv, mercados]."""
    arch = _cargar(RUTA_P, [])
    visto = {(a[0], a[1]) for a in arch}
    nuevos = 0
    for ruta in sorted(glob.glob("dias/*.json")):
        d = _cargar(ruta, {})
        f = d.get("fecha") or os.path.basename(ruta)[:-5]
        for p in d.get("partidos", []):
            if p.get("estado_partido") not in FIN or p.get("goles_local") is None or p.get("goles_visita") is None:
                continue
            k = (f, p["id"])
            if k in visto:
                continue
            visto.add(k)
            mk = {m: round(v, 3) for m, v in (p.get("mercados") or {}).items() if m in MERC}
            arch.append([f, p["id"], p.get("liga", ""), p["local"], p["visita"], p["goles_local"], p["goles_visita"], mk or None])
            nuevos += 1
    arch.sort(key=lambda a: (a[0], a[1]))
    _guardar(RUTA_P, arch)
    return arch, nuevos


# ---------------------------------------------------------------- perfiles
def _perfiles(arch):
    eq = {}
    for f, _id, liga, loc, vis, gl, gv, _m in arch:
        for nom, gf, gc, casa in ((loc, gl, gv, 1), (vis, gv, gl, 0)):
            e = eq.setdefault(nom, {"liga": liga, "j": []})
            e["liga"] = liga
            e["j"].append((f, gf, gc, casa))
    out = {}
    for nom, e in eq.items():
        j = sorted(e["j"])
        n = len(j)
        if n < 3:
            continue
        def tasa(fn, lista=j):
            return round(sum(1 for x in lista if fn(x)) / len(lista), 3) if lista else None
        def prom(i, lista=j):
            return round(sum(x[i] for x in lista) / len(lista), 2) if lista else None
        casa = [x for x in j if x[3] == 1]
        fuera = [x for x in j if x[3] == 0]
        out[nom] = {"liga": e["liga"], "n": n, "gf": prom(1), "gc": prom(2),
                    "o15": tasa(lambda x: x[1] + x[2] > 1), "o25": tasa(lambda x: x[1] + x[2] > 2), "o35": tasa(lambda x: x[1] + x[2] > 3),
                    "btts": tasa(lambda x: x[1] > 0 and x[2] > 0), "g": tasa(lambda x: x[1] > x[2]), "e": tasa(lambda x: x[1] == x[2]),
                    "p": tasa(lambda x: x[1] < x[2]), "cs": tasa(lambda x: x[2] == 0), "fts": tasa(lambda x: x[1] == 0),
                    "casa": {"n": len(casa), "gf": prom(1, casa), "gc": prom(2, casa), "g": tasa(lambda x: x[1] > x[2], casa)},
                    "fuera": {"n": len(fuera), "gf": prom(1, fuera), "gc": prom(2, fuera), "g": tasa(lambda x: x[1] > x[2], fuera)},
                    "forma": "".join("G" if x[1] > x[2] else "E" if x[1] == x[2] else "P" for x in j[-5:])}
    return out


_EQ = None
_LIGAS = {}


_BASE = {"gl": 1.4, "gv": 1.15}


def _eq():
    global _EQ, _BASE
    if _EQ is None:
        d = _cargar(RUTA_E, {})
        _EQ = d.get("eq", {})
        _BASE = d.get("base", _BASE)
    return _EQ


def _pois(l, k):
    return math.exp(-l) * l ** k / math.factorial(k)


def proyectar(local, visita):
    """Que se espera entre dos equipos segun todo lo que han jugado. None si hay pocos partidos."""
    e = _eq()
    gl_liga, gv_liga = _BASE["gl"], _BASE["gv"]
    a, b = e.get(local), e.get(visita)
    if not a or not b or a["n"] < 5 or b["n"] < 5:
        return None
    k = 5.0
    def sm(x, n, base):       # los pocos partidos se acercan al promedio
        return (x * n + base * k) / (n + k)
    prom = (gl_liga + gv_liga) / 2
    ataque_l = sm(a["casa"]["gf"] if a["casa"]["n"] >= 3 else a["gf"], max(a["casa"]["n"], 1), prom) / prom
    defensa_v = sm(b["fuera"]["gc"] if b["fuera"]["n"] >= 3 else b["gc"], max(b["fuera"]["n"], 1), prom) / prom
    ataque_v = sm(b["fuera"]["gf"] if b["fuera"]["n"] >= 3 else b["gf"], max(b["fuera"]["n"], 1), prom) / prom
    defensa_l = sm(a["casa"]["gc"] if a["casa"]["n"] >= 3 else a["gc"], max(a["casa"]["n"], 1), prom) / prom
    lh, la = gl_liga * ataque_l * defensa_v, gv_liga * ataque_v * defensa_l
    M = 9
    pm = [[_pois(lh, i) * _pois(la, j) for j in range(M)] for i in range(M)]
    def s(fn):
        return round(sum(pm[i][j] for i in range(M) for j in range(M) if fn(i, j)), 3)
    return {"lh": round(lh, 2), "la": round(la, 2), "nl": a["n"], "nv": b["n"],
            "1": s(lambda i, j: i > j), "X": s(lambda i, j: i == j), "2": s(lambda i, j: i < j),
            "O15": s(lambda i, j: i + j > 1), "O25": s(lambda i, j: i + j > 2), "O35": s(lambda i, j: i + j > 3),
            "BTTS_SI": s(lambda i, j: i > 0 and j > 0)}


def frase(local, visita):
    """Frase para 'por que': como suele jugar cada equipo y que se espera entre los dos."""
    pr = proyectar(local, visita)
    if not pr:
        return None
    e = _eq()
    a, b = e[local], e[visita]
    def c(x): return f"{x:.1f}".replace(".", ",")
    return (f"Según {a['n']} partidos de {local} y {b['n']} de {visita} que ha analizado el robot: "
            f"{local} pasa de 2,5 goles en el {round(a['o25']*100)} % de sus partidos y {visita} en el {round(b['o25']*100)} %. "
            f"Se esperan unos {c(pr['lh'])} goles del local y {c(pr['la'])} del visitante.")


# ---------------------------------------------------------------- autoanalisis con todos los partidos
def aprender(arch, salida):
    con = [a for a in arch if a[7]]
    if not con:
        return salida
    cal = {}
    por_m, por_liga = {}, {}
    rl, re_ = {}, {}      # aciertos por liga y por equipo (pronostico mas fuerte de cada partido)
    for f, _id, liga, loc, vis, gl, gv, mk in con:
        mtop = max(mk, key=mk.get)          # el pronostico mas fuerte de ese partido
        if mk[mtop] >= 0.5:
            pr = mk[mtop]
            rango = "50-65%" if pr < .65 else "65-75%" if pr < .75 else "75-85%" if pr < .85 else "85%+"
            acierto = gana(mtop, gl, gv)
            c = cal.setdefault(rango, [0, 0, 0.0]); c[0] += 1; c[1] += acierto; c[2] += pr
            for ent, tabla in ((liga, rl), (loc, re_), (vis, re_)):
                z = tabla.setdefault(ent, [0, 0]); z[0] += 1; z[1] += acierto
        for m, pr in mk.items():
            ok = gana(m, gl, gv)
            if pr >= 0.65:
                x = por_m.setdefault(m, [0, 0, 0.0]); x[0] += 1; x[1] += ok; x[2] += pr
                y = por_liga.setdefault(liga, [0, 0]); y[0] += 1; y[1] += ok
    salida["calibracion"] = [{"rango": r, "n": c[0], "dicho": round(c[2] / c[0], 3), "real": round(c[1] / c[0], 3)}
                             for r, c in sorted(cal.items()) if c[0] >= 10]
    salida["partidos"] = len(arch)
    salida["desde"] = arch[0][0]
    tot = sum(c[0] for c in cal.values())
    ok = sum(c[1] for c in cal.values())
    lineas = []
    lineas.append(f"Con todos los partidos jugados desde {arch[0][0]} ({len(arch)} partidos, {len(con)} con análisis): "
                  f"su pronóstico más fuerte de cada partido acierta el {round(100*ok/tot)} % de las veces.")
    mm = sorted(((m, v) for m, v in por_m.items() if v[0] >= 30), key=lambda kv: kv[1][1] / kv[1][0], reverse=True)
    if mm:
        lineas.append("Mejor mercado (prob. 65 % o más): " + ", ".join(f"{NOM[m]} {round(100*v[1]/v[0])}%" for m, v in mm[:3]) + ".")
        lineas.append("Mercado más débil: " + ", ".join(f"{NOM[m]} {round(100*v[1]/v[0])}%" for m, v in mm[-2:][::-1]) + ".")
    e = _eq()
    gol = sorted(((n, p) for n, p in e.items() if p["n"] >= 8), key=lambda kv: kv[1]["o25"], reverse=True)
    if gol:
        lineas.append("Equipos de más goles (más de 2.5): " + ", ".join(f"{n} {round(100*p['o25'])}%" for n, p in gol[:3]) +
                      ". De menos goles: " + ", ".join(f"{n} {round(100*p['o25'])}%" for n, p in gol[-3:][::-1]) + ".")
        emp = sorted(((n, p) for n, p in e.items() if p["n"] >= 8), key=lambda kv: kv[1]["e"], reverse=True)[:3]
        lineas.append("Los que más empatan: " + ", ".join(f"{n} {round(100*p['e'])}%" for n, p in emp) + ".")
    # ranking real: se ordena con el limite bajo de Wilson, asi 40/45 (89 %) pesa mas que 3/3 y no importa cuantos picks tenga
    def w(g, n):
        z = 1.64
        p = g / n
        return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)
    def top(tabla, minimo, mejor=True, k=5):
        lst = [(n, v) for n, v in tabla.items() if v[0] >= minimo]
        lst.sort(key=lambda kv: w(kv[1][1], kv[1][0]), reverse=mejor)
        return ", ".join(f"{n} ({round(100*v[1]/v[0])}%, {v[1]}/{v[0]})" for n, v in lst[:k])
    previas = [c for c in salida.get("consejos", []) if not c.startswith(("Donde mejor", "Donde más falla", "Equipos donde", "Equipos que más"))]
    nuevas = []
    t = top(rl, 5)
    if t: nuevas.append("Donde mejor le va (ligas, con todos los partidos): " + t + ".")
    t = top(rl, 5, False, 4)
    if t: nuevas.append("Donde más falla (ligas): " + t + ".")
    t = top(re_, 5)
    if t: nuevas.append("Equipos donde más acierta: " + t + ".")
    t = top(re_, 5, False, 4)
    if t: nuevas.append("Equipos que más le cuestan: " + t + ".")
    salida["consejos"] = nuevas + previas + lineas
    return salida


def construir(salida=None):
    """Se llama desde actualizar.py (una vez al dia): archiva, perfila y completa el autoanalisis."""
    global _EQ
    arch, nuevos = archivar()
    global _BASE
    _EQ = _perfiles(arch)
    _BASE = {"gl": round(sum(a[5] for a in arch) / len(arch), 3), "gv": round(sum(a[6] for a in arch) / len(arch), 3)}
    _guardar(RUTA_E, {"base": _BASE, "eq": _EQ})
    print(f"Cerebro: {len(arch)} partidos archivados (+{nuevos}), {len(_EQ)} equipos con perfil")
    if salida is not None:
        salida = aprender(arch, salida)
    return salida


if __name__ == "__main__":
    s = construir({"consejos": []})
    print("\n".join(s["consejos"]))
    print(s["calibracion"])
