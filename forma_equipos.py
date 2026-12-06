# Radar de Partidos - rendimiento reciente de cada equipo en su liga
# Corrige las probabilidades del modelo de goles con lo que el equipo hace de verdad:
# sus ultimos 12 partidos (goles a favor / en contra, mas de 1.5/2.5/3.5, ambos marcan, victorias y derrotas).
# Los pocos partidos se acercan al promedio de todas las ligas, asi un equipo con 6 partidos no manda tanto.
import json, os
from datetime import datetime, timezone, timedelta

PESO = 0.7            # cuanto pesa la forma del equipo frente al modelo (la prueba con 976 mercados favorecia 0.6 a 1.0)
VENTANA = 12
SUAVIZADO = 6
MIN_PJ = 6
_hist = None
_base = None
_eq = None
_mg = 1.3
_conv = 0.3

def _cargar():
    global _hist, _base, _eq
    if _hist is not None: return
    _hist, _base = {}, {}
    try:
        with open("stats_partidos.json", encoding="utf-8") as f: sp = json.load(f)
        with open("equipos_stats.json", encoding="utf-8") as f: _eq = json.load(f)
    except Exception:
        _eq = {}; return
    tot = [0, 0, 0, 0, 0, 0, 0]
    for m in sp.values():
        if m.get("gl") is None or m.get("gv") is None: continue
        t = m["gl"] + m["gv"]
        for nom, gf, gc, sf, sa, ho in ((m["l"], m["gl"], m["gv"], m["L"].get("a"), m["V"].get("a"), 1),
                                        (m["v"], m["gv"], m["gl"], m["V"].get("a"), m["L"].get("a"), 0)):
            _hist.setdefault(nom, []).append((m["f"], gf, gc, m["liga"], sf, sa, ho))
        for i, v in enumerate((t > 1.5, t > 2.5, t > 3.5, m["gl"] > 0 and m["gv"] > 0)): tot[i] += v
        tot[6] += 1
    global _mg, _conv
    n = max(tot[6], 1)
    ng = sum(len(v) for v in _hist.values())
    _mg = sum(x[1] for v in _hist.values() for x in v) / max(ng, 1)
    ss = [x for v in _hist.values() for x in v if x[4] is not None]
    _conv = sum(x[1] for x in ss) / max(1, sum(x[4] for x in ss))
    _base = {"o15": tot[0] / n, "o25": tot[1] / n, "o35": tot[2] / n, "btts": tot[3] / n, "win": 0.40, "loss": 0.40}
    for v in _hist.values(): v.sort()

def _tasas(nombre, fecha, ho=None):
    h = [x for x in _hist.get(nombre, []) if x[0] < fecha][-VENTANA:]
    n = len(h)
    if n < MIN_PJ: return None
    k = SUAVIZADO
    def sm(cuenta, base): return (cuenta + k * base) / (n + k)
    hs = [x for x in h if x[4] is not None and x[5] is not None]
    gf = (sum(x[1] for x in h) + k * _mg) / (n + k)
    gc = (sum(x[2] for x in h) + k * _mg) / (n + k)
    sf = sa = None
    if len(hs) >= 5:
        sf = (sum(x[4] for x in hs) / len(hs) * _conv * len(hs) + k * _mg) / (len(hs) + k)
        sa = (sum(x[5] for x in hs) / len(hs) * _conv * len(hs) + k * _mg) / (len(hs) + k)
    if ho is not None:                      # como le va en casa (o de visita): ultimos 8 en esa condicion
        hh = [x for x in _hist.get(nombre, []) if x[0] < fecha and x[6] == ho][-8:]
        kk = 4
        gf = 0.7 * gf + 0.3 * (sum(x[1] for x in hh) + kk * gf) / (len(hh) + kk)
        gc = 0.7 * gc + 0.3 * (sum(x[2] for x in hh) + kk * gc) / (len(hh) + kk)
    return {"n": n, "gf": gf, "gc": gc, "sf": sf, "sa": sa,
            "o15": sm(sum(g + c > 1.5 for _, g, c, *_r in h), _base["o15"]),
            "o25": sm(sum(g + c > 2.5 for _, g, c, *_r in h), _base["o25"]),
            "o35": sm(sum(g + c > 3.5 for _, g, c, *_r in h), _base["o35"]),
            "btts": sm(sum(g > 0 and c > 0 for _, g, c, *_r in h), _base["btts"]),
            "win": sm(sum(g > c for _, g, c, *_r in h), _base["win"]),
            "loss": sm(sum(g < c for _, g, c, *_r in h), _base["loss"])}

def _nombre(nombre, codigo):
    from en_vivo import parecido
    mejor, nota = None, 0
    for n, e in _eq.items():
        if codigo not in e.get("ligas", []): continue
        v = parecido(nombre, n)
        if v > nota: mejor, nota = n, v
    return mejor if nota >= 0.7 else None

def _goles_esperados(a, b):
    """Mezcla goles a favor/en contra y tiros al arco de los dos equipos (con ventaja de local)."""
    gl = (a["gf"] + b["gc"]) / 2 * 1.1
    gv = (b["gf"] + a["gc"]) / 2 * 0.9
    if a.get("sf") is not None and b.get("sf") is not None:
        sl = (a["sf"] + b["sa"]) / 2 * 1.1
        sv = (b["sf"] + a["sa"]) / 2 * 0.9
    else:
        sl, sv = gl, gv
    return gl, gv, sl, sv

def ajustar(mk, local, visita, liga_id, fecha=None, xg=None, fn_mercados=None):
    """Devuelve (mk_ajustado, equipos_usados). Si no hay datos de los dos equipos devuelve el mismo mk."""
    try:
        _cargar()
        from en_vivo import ESPN_LIGAS
        cod = ESPN_LIGAS.get(liga_id)
        if not _hist or not cod: return mk, False
        fecha = fecha or (datetime.now(timezone(timedelta(hours=-5))) + timedelta(days=0)).strftime("%Y-%m-%d")
        ln, vn = _nombre(local, cod), _nombre(visita, cod)
        if not ln or not vn or ln == vn: return mk, False
        a, b = _tasas(ln, fecha, 1), _tasas(vn, fecha, 0)
        if not a or not b: return mk, False
    except Exception:
        return mk, False
    if xg and fn_mercados:
        try:
            gl, gv, sl, sv = _goles_esperados(a, b)
            xl = max(0.2, 0.25 * xg[0] + 0.55 * gl + 0.20 * sl)
            xv = max(0.2, 0.25 * xg[1] + 0.55 * gv + 0.20 * sv)
            mk = fn_mercados(xl, xv)[2]
        except Exception:
            pass
    emp = {"O15": (a["o15"] + b["o15"]) / 2, "O25": (a["o25"] + b["o25"]) / 2,
           "U25": 1 - (a["o25"] + b["o25"]) / 2, "U35": 1 - (a["o35"] + b["o35"]) / 2,
           "BTTS_SI": (a["btts"] + b["btts"]) / 2, "BTTS_NO": 1 - (a["btts"] + b["btts"]) / 2,
           "1X": ((1 - a["loss"]) + (1 - b["win"])) / 2, "X2": ((1 - b["loss"]) + (1 - a["win"])) / 2}
    nuevo = dict(mk)
    for k, q in emp.items():
        if k in mk: nuevo[k] = round(min(0.99, max(0.01, (1 - PESO) * mk[k] + PESO * q)), 3)
    return nuevo, True
