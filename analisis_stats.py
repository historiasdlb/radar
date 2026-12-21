# Radar de Partidos - analisis de corners, tiros al arco, porteros y jugadores
# Usa los promedios de estadisticas.py (equipos_stats.json / jugadores_stats.json) para cada partido del dia:
#   p["stats"] = {corners, tiros_arco, pick, jugadores, portero_l, portero_v}
# y lleva su propio historial + autoanalisis (historial_stats.json / autoanalisis_stats.json).
import json, math, os, sys
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) or ".")
from en_vivo import parecido, ESPN_LIGAS

BOGOTA = timezone(timedelta(hours=-5))
MIN_PJ = 8                      # partidos minimos por equipo para opinar
LINEAS = {"COR": [7.5, 8.5, 9.5, 10.5, 11.5], "SOT": [6.5, 7.5, 8.5, 9.5, 10.5]}
NOMBRE = {"COR": "córners", "SOT": "tiros al arco"}

def cargar(n, d):
    try:
        with open(n, encoding="utf-8") as f: return json.load(f)
    except Exception: return d

def guardar(n, d):
    with open(n + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(n + ".tmp", n)

def p_mas(media, linea):
    """P(X > linea) con Poisson algo mas abierta (corners y tiros varian mas que los goles)."""
    if media <= 0.05:
        return 0.0
    k = int(linea)                                  # "mas de 8.5" = 9 o mas
    var = 1.25                                       # dispersion
    # binomial negativa con varianza = var * media
    r = media / (var - 1)
    p = r / (r + media)
    acum = 0.0
    c = p ** r
    for i in range(k + 1):
        acum += c
        c *= (1 - p) * (r + i) / (i + 1)
    return max(0.0, min(1.0, 1 - acum))

def buscar(nombre, equipos, codigo):
    """Solo se compara con equipos que han jugado esa liga (evita Al Ahli de Siria vs Al Ahli de Arabia)."""
    mejor, nota = None, 0
    for n, e in equipos.items():
        if codigo not in e.get("ligas", []): continue
        v = parecido(nombre, n)
        if v > nota: mejor, nota = n, v
    return mejor if nota >= 0.7 else None

def factor(auto, k):
    a = auto.get(k)
    if not a or a["n"] < 15: return 1.0
    return a["factor"]

def jugadores_de(jug, equipo):
    return [v for v in jug if v["e"] == equipo]

def analizar_partido(p, equipos, jug_por_eq, auto):
    codigo = ESPN_LIGAS.get(p.get("liga_id"))
    if not codigo: return None
    ln, vn = buscar(p["local"], equipos, codigo), buscar(p["visita"], equipos, codigo)
    if not ln or not vn or ln == vn: return None
    L, V = equipos[ln], equipos[vn]
    if L["n"] < MIN_PJ or V["n"] < MIN_PJ: return None
    out = {}
    cand = []
    for clave, f, c in (("COR", "c", "c"), ("SOT", "a", "a")):
        try:
            el = (L["f_" + f] + V["c_" + c]) / 2
            ev = (V["f_" + f] + L["c_" + c]) / 2
        except KeyError:
            continue
        tot = el + ev
        probs = {}
        for ln_ in LINEAS[clave]:
            po = p_mas(tot, ln_)
            probs["O" + str(ln_)] = round(po, 3)
            probs["U" + str(ln_)] = round(1 - po, 3)
            cand.append((clave + "_O_" + str(ln_), po, "Más de %s %s" % (ln_, NOMBRE[clave])))
            cand.append((clave + "_U_" + str(ln_), 1 - po, "Menos de %s %s" % (ln_, NOMBRE[clave])))
        out["corners" if clave == "COR" else "tiros_arco"] = {"l": round(el, 1), "v": round(ev, 1), "total": round(tot, 1), "p": probs}
    # tarjetas amarillas esperadas (dato extra; todavia no es un pick porque aun no se puede comprobar contra el resultado)
    try:
        tl = (L["f_am"] + V["c_am"]) / 2
        tv = (V["f_am"] + L["c_am"]) / 2
        tt = tl + tv
        pt = {}
        for ln_ in (2.5, 3.5, 4.5, 5.5):
            po = p_mas(tt, ln_)
            pt["O" + str(ln_)] = round(po, 3); pt["U" + str(ln_)] = round(1 - po, 3)
        out["tarjetas"] = {"l": round(tl, 1), "v": round(tv, 1), "total": round(tt, 1), "p": pt}
    except KeyError:
        pass
    if not cand: return None
    cand = [(k, pr, tx) for k, pr, tx in cand if 0.55 <= pr <= 0.84]
    if cand:
        k, pr, tx = max(cand, key=lambda c: c[1] * factor(auto, c[0].split("_")[0] + "_" + c[0].split("_")[1]))
        out["pick"] = {"mercado": k, "texto": tx, "prob": round(pr, 3), "cuota": round(1 / pr, 2)}
    # jugadores que mas disparan al arco y porteros (si juegan)
    tiradores = []
    for lado, eq in (("L", ln), ("V", vn)):
        for j in jug_por_eq.get(eq, []):
            if j["n"] >= 5 and j["a"] >= 0.8 and j["p"] != "G":
                tiradores.append({"j": j["j"], "e": "L" if lado == "L" else "V", "tiros": j["t"], "arco": j["a"],
                                  "p1": round(1 - math.exp(-j["a"]), 2)})
    tiradores.sort(key=lambda x: -x["arco"])
    out["jugadores"] = tiradores[:4]
    for lado, eq in (("portero_l", ln), ("portero_v", vn)):
        g = [j for j in jug_por_eq.get(eq, []) if j["p"] == "G" and j["n"] >= 5]
        if g:
            g = max(g, key=lambda j: j["n"])
            out[lado] = {"j": g["j"], "atajadas": g["s"], "p3": round(p_mas(max(g["s"], 0.1), 2.5), 2)}
    return out

def total_final(p, clave):
    fila = next((f for f in ((p.get("detalle") or {}).get("stats") or [])
                 if f.get("nombre") == ("Tiros de esquina" if clave == "COR" else "Tiros al arco")), None)
    if not fila: return None
    try: return float(fila["l"]) + float(fila["v"])
    except Exception: return None

def cerrar(dia, hist):
    n = 0
    for p in dia["partidos"]:
        sp = (p.get("stats") or {}).get("pick")
        if not sp or p.get("estado_partido") not in ("FT", "AET", "PEN") or "acierto" in sp: continue
        clave, lado, linea = sp["mercado"].split("_")
        t = total_final(p, clave)
        if t is None: continue
        gano = t > float(linea) if lado == "O" else t < float(linea)
        sp["acierto"] = gano
        for h in hist["picks"]:
            if h["id"] == p["id"] and h["fecha"] == dia["fecha"] and h["estado"] == "pendiente":
                h["estado"] = "ganado" if gano else "perdido"; h["total"] = t
        n += 1
    return n

def autoanalisis(hist):
    por = {}
    for h in hist["picks"]:
        if h["estado"] not in ("ganado", "perdido"): continue
        c, l, _ = h["mercado"].split("_")
        a = por.setdefault(c + "_" + l, {"n": 0, "g": 0, "pm": 0.0})
        a["n"] += 1; a["g"] += h["estado"] == "ganado"; a["pm"] += h["prob"]
    out = {}
    for k, a in por.items():
        acc, pm = (a["g"] + 1) / (a["n"] + 2), a["pm"] / a["n"]
        out[k] = {"n": a["n"], "g": a["g"], "acierto": round(acc, 3), "prob_media": round(pm, 3),
                  "factor": round(max(0.5, min(1.15, acc / pm)), 3)}
    return out

def main():
    equipos = cargar("equipos_stats.json", {})
    if not equipos:
        print("Sin equipos_stats.json todavia"); return
    jug_por_eq = {}
    for v in cargar("jugadores_stats.json", {}).values():
        jug_por_eq.setdefault(v["e"], []).append(v)
    hist = cargar("historial_stats.json", {"picks": []})
    auto = cargar("autoanalisis_stats.json", {})
    hoy = datetime.now(BOGOTA)
    nuevos = cerrados = 0
    for d in (hoy - timedelta(days=1), hoy, hoy + timedelta(days=1)):
        fecha = d.strftime("%Y-%m-%d")
        ruta = "dias/%s.json" % fecha
        dia = cargar(ruta, None)
        if not dia: continue
        dia.setdefault("fecha", fecha)
        cambio = False
        for p in dia["partidos"]:
            if p.get("estado_partido") not in ("NS", None, ""): continue
            if "stats" in p:
                if "tarjetas" not in p["stats"]:          # partidos ya analizados: solo se les agrega el dato de tarjetas
                    r0 = analizar_partido(p, equipos, jug_por_eq, auto)
                    if r0 and "tarjetas" in r0:
                        p["stats"]["tarjetas"] = r0["tarjetas"]; cambio = True
                continue
            r = analizar_partido(p, equipos, jug_por_eq, auto)
            if r is None: continue
            p["stats"] = r; cambio = True
            sp = r.get("pick")
            if sp and not any(h["id"] == p["id"] and h["fecha"] == fecha for h in hist["picks"]):
                hist["picks"].append({"fecha": fecha, "id": p["id"], "partido": p["local"] + " vs " + p["visita"], "liga": p.get("liga", ""),
                                      "mercado": sp["mercado"], "texto": sp["texto"], "prob": sp["prob"], "cuota": sp["cuota"], "estado": "pendiente"})
            nuevos += 1
        c = cerrar(dia, hist)
        if c: cambio = True; cerrados += c
        if cambio: guardar(ruta, dia)
    hist["picks"] = hist["picks"][-3000:]
    guardar("historial_stats.json", hist)
    guardar("autoanalisis_stats.json", autoanalisis(hist))
    print("Analisis de stats: %d partidos nuevos, %d picks cerrados, %d en historial." % (nuevos, cerrados, len(hist["picks"])))

if __name__ == "__main__":
    main()
