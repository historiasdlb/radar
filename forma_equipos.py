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
        for nom, gf, gc in ((m["l"], m["gl"], m["gv"]), (m["v"], m["gv"], m["gl"])):
            _hist.setdefault(nom, []).append((m["f"], gf, gc, m["liga"]))
        for i, v in enumerate((t > 1.5, t > 2.5, t > 3.5, m["gl"] > 0 and m["gv"] > 0)): tot[i] += v
        tot[6] += 1
    n = max(tot[6], 1)
    _base = {"o15": tot[0] / n, "o25": tot[1] / n, "o35": tot[2] / n, "btts": tot[3] / n, "win": 0.40, "loss": 0.40}
    for v in _hist.values(): v.sort()

def _tasas(nombre, fecha):
    h = [x for x in _hist.get(nombre, []) if x[0] < fecha][-VENTANA:]
    n = len(h)
    if n < MIN_PJ: return None
    k = SUAVIZADO
    def sm(cuenta, base): return (cuenta + k * base) / (n + k)
    return {"n": n,
            "o15": sm(sum(g + c > 1.5 for _, g, c, _ in h), _base["o15"]),
            "o25": sm(sum(g + c > 2.5 for _, g, c, _ in h), _base["o25"]),
            "o35": sm(sum(g + c > 3.5 for _, g, c, _ in h), _base["o35"]),
            "btts": sm(sum(g > 0 and c > 0 for _, g, c, _ in h), _base["btts"]),
            "win": sm(sum(g > c for _, g, c, _ in h), _base["win"]),
            "loss": sm(sum(g < c for _, g, c, _ in h), _base["loss"])}

def _nombre(nombre, codigo):
    from en_vivo import parecido
    mejor, nota = None, 0
    for n, e in _eq.items():
        if codigo not in e.get("ligas", []): continue
        v = parecido(nombre, n)
        if v > nota: mejor, nota = n, v
    return mejor if nota >= 0.7 else None

def ajustar(mk, local, visita, liga_id, fecha=None):
    """Devuelve (mk_ajustado, equipos_usados). Si no hay datos de los dos equipos devuelve el mismo mk."""
    try:
        _cargar()
        from en_vivo import ESPN_LIGAS
        cod = ESPN_LIGAS.get(liga_id)
        if not _hist or not cod: return mk, False
        fecha = fecha or (datetime.now(timezone(timedelta(hours=-5))) + timedelta(days=0)).strftime("%Y-%m-%d")
        ln, vn = _nombre(local, cod), _nombre(visita, cod)
        if not ln or not vn or ln == vn: return mk, False
        a, b = _tasas(ln, fecha), _tasas(vn, fecha)
        if not a or not b: return mk, False
    except Exception:
        return mk, False
    emp = {"O15": (a["o15"] + b["o15"]) / 2, "O25": (a["o25"] + b["o25"]) / 2,
           "U25": 1 - (a["o25"] + b["o25"]) / 2, "U35": 1 - (a["o35"] + b["o35"]) / 2,
           "BTTS_SI": (a["btts"] + b["btts"]) / 2, "BTTS_NO": 1 - (a["btts"] + b["btts"]) / 2,
           "1X": ((1 - a["loss"]) + (1 - b["win"])) / 2, "X2": ((1 - b["loss"]) + (1 - a["win"])) / 2}
    nuevo = dict(mk)
    for k, q in emp.items():
        if k in mk: nuevo[k] = round(min(0.99, max(0.01, (1 - PESO) * mk[k] + PESO * q)), 3)
    return nuevo, True
