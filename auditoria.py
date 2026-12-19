# Radar de Partidos - AUDITORIA: el sistema evalua sus propios pronosticos con datos historicos.
# Lee solo partidos ya terminados (las probabilidades guardadas antes del partido no se modifican) y escribe:
#   auditoria.json          informe diario (precision, Brier, LogLoss, calibracion, por mercado/liga/modelo, causas de error, alertas)
#   modelo_versiones.json   historial de versiones de calibracion; una nueva solo se APRUEBA si mejora en datos de prueba no usados al entrenar
# No cambia ningun pick: las alertas solo se aplican (baja confianza) si su efecto se comprobo con datos.
import glob, json, math, os
from datetime import datetime, timedelta, timezone

BOGOTA = timezone(timedelta(hours=-5))
FIN = ("FT", "AET", "PEN")
MIN_N = 30
MERCADOS = {  # nombre en 'mercados' -> (etiqueta, funcion de resultado)
    "1": ("Gana local", lambda a, b: a > b), "X": ("Empate", lambda a, b: a == b), "2": ("Gana visita", lambda a, b: a < b),
    "1X": ("Local o empate", lambda a, b: a >= b), "X2": ("Empate o visita", lambda a, b: a <= b),
    "O15": ("Más de 1.5 goles", lambda a, b: a + b >= 2), "O25": ("Más de 2.5 goles", lambda a, b: a + b >= 3),
    "U25": ("Menos de 2.5 goles", lambda a, b: a + b <= 2), "U35": ("Menos de 3.5 goles", lambda a, b: a + b <= 3),
    "BTTS_SI": ("Ambos marcan", lambda a, b: a > 0 and b > 0), "BTTS_NO": ("No marcan ambos", lambda a, b: a == 0 or b == 0),
}
EPS = 1e-4


def cargar(n, d):
    try:
        return json.load(open(n, encoding="utf-8"))
    except Exception:
        return d


def metricas(pares):
    """pares: [(prob, resultado0/1)]"""
    n = len(pares)
    if not n:
        return None
    br = sum((p - y) ** 2 for p, y in pares) / n
    ll = -sum(math.log(max(EPS, p if y else 1 - p)) for p, y in pares) / n
    ac = sum(1 for p, y in pares if (p >= 0.5) == bool(y)) / n
    r0 = sum(y for _, y in pares) / n
    ref = r0 * (1 - r0)                                   # Brier de decir siempre la tasa media
    return {"n": n, "habilidad": round(1 - br / ref, 3) if ref > 0 else 0, "brier": round(br, 4), "logloss": round(ll, 4), "acierto": round(ac, 3),
            "prob_media": round(sum(p for p, _ in pares) / n, 3), "real": round(sum(y for _, y in pares) / n, 3)}


def calibracion(pares, cortes=(0, .2, .35, .5, .65, .8, 1.01)):
    out = []
    for a, b in zip(cortes, cortes[1:]):
        s = [(p, y) for p, y in pares if a <= p < b]
        if len(s) >= 15:
            out.append({"rango": f"{round(a * 100)}-{min(100, round(b * 100))}%", "n": len(s), "dicho": round(sum(p for p, _ in s) / len(s), 3),
                        "real": round(sum(y for _, y in s) / len(s), 3)})
    return out


def main():
    ahora = datetime.now(BOGOTA)
    part = []
    for ruta in sorted(glob.glob("dias/*.json")):
        fecha = ruta[5:15]
        for p in cargar(ruta, {}).get("partidos", []):
            if p.get("estado_partido") in FIN and p.get("goles_local") is not None and p.get("mercados"):
                part.append((fecha, p))
    if len(part) < 50:
        return
    fechas = sorted({f for f, _ in part})
    corte = fechas[int(len(fechas) * 0.7)]                      # 70 % mas antiguo = entrenamiento, 30 % reciente = prueba

    # ---- 1. precision por mercado (fútbol) ----
    por_m, por_liga, por_fuente = {}, {}, {}
    for f, p in part:
        a, b = p["goles_local"], p["goles_visita"]
        for k, (et, fn) in MERCADOS.items():
            if k in p["mercados"]:
                por_m.setdefault(k, []).append((p["mercados"][k], 1 if fn(a, b) else 0, f))
        # liga y fuente: sobre el mercado principal de 1X2 (prob del resultado que ocurrio, para Brier multiclase)
        res = "1" if a > b else "X" if a == b else "2"
        mk = p["mercados"]
        if all(x in mk for x in ("1", "X", "2")):
            br3 = sum((mk[x] - (1 if x == res else 0)) ** 2 for x in ("1", "X", "2"))
            por_liga.setdefault(p.get("liga", "?"), []).append(br3)
            por_fuente.setdefault(p.get("fuente") or "api", []).append(br3)
    mercados = {}
    for k, L in por_m.items():
        m = metricas([(p, y) for p, y, _ in L])
        m["nombre"] = MERCADOS[k][0]
        m["calibracion"] = calibracion([(p, y) for p, y, _ in L])
        # tendencia: ultimos 14 dias contra el resto
        lim = (ahora - timedelta(days=14)).strftime("%Y-%m-%d")
        rec, ant = [(p, y) for p, y, f in L if f >= lim], [(p, y) for p, y, f in L if f < lim]
        if len(rec) >= 30 and len(ant) >= 30:
            d = metricas(rec)["brier"] - metricas(ant)["brier"]
            m["tendencia"] = "mejorando" if d < -0.01 else "empeorando" if d > 0.01 else "estable"
        mercados[k] = m
    ligas = sorted([{"liga": l, "n": len(v), "brier_1x2": round(sum(v) / len(v), 3)} for l, v in por_liga.items() if len(v) >= MIN_N], key=lambda x: x["brier_1x2"])
    base_br3 = sum(sum(v) for v in por_fuente.values()) / max(1, sum(len(v) for v in por_fuente.values()))

    # ---- 2. comparacion de modelos: modelo base vs ajustado con historial de equipos (donde ambos existen) ----
    comp = {"base": [], "ajustado": [], "azar": []}
    tasas = {"1": 0, "X": 0, "2": 0}
    for f, p in part:
        a, b = p["goles_local"], p["goles_visita"]
        res = "1" if a > b else "X" if a == b else "2"
        tasas[res] += 1
    tot = sum(tasas.values())
    for f, p in part:
        base = p.get("mercados_modelo")
        if not base or not all(x in base for x in ("1", "X", "2")): continue
        a, b = p["goles_local"], p["goles_visita"]
        res = "1" if a > b else "X" if a == b else "2"
        for nombre, mk in (("base", base), ("ajustado", p["mercados"]), ("azar", {x: tasas[x] / tot for x in tasas})):
            comp[nombre].append((f, sum((mk[x] - (1 if x == res else 0)) ** 2 for x in ("1", "X", "2")),
                                 -math.log(max(EPS, mk[res])), 1 if max(mk, key=mk.get) == res else 0))
    modelos = {}
    for nombre, L in comp.items():
        if len(L) >= MIN_N:
            modelos[nombre] = {"n": len(L), "brier_1x2": round(sum(x[1] for x in L) / len(L), 4), "logloss": round(sum(x[2] for x in L) / len(L), 4),
                               "acierto_1x2": round(sum(x[3] for x in L) / len(L), 3)}
    if "base" in modelos and "ajustado" in modelos:
        modelos["veredicto"] = ("El ajuste con historial de equipos mejora" if modelos["ajustado"]["brier_1x2"] < modelos["base"]["brier_1x2"] - 0.002
                                else "El ajuste con historial de equipos empeora" if modelos["ajustado"]["brier_1x2"] > modelos["base"]["brier_1x2"] + 0.002
                                else "El ajuste con historial de equipos no cambia la precision")

    # ---- 3. investigacion de errores sobre los picks cerrados ----
    hist = cargar("historial.json", {"picks": []})["picks"]
    idx = {(f, p["id"]): p for f, p in part}
    filas = []
    for h in hist:
        if h.get("estado") not in ("ganado", "perdido"): continue
        p = idx.get((h["fecha"], h["id"]))
        if not p: continue
        etq = []
        etq.append("Liga: " + str(p.get("liga")))
        etq.append("Mercado: " + str(h.get("texto", "").split(" ")[0] if h.get("mercado") in ("1", "2") else h.get("mercado")))
        etq.append("Datos: " + ("ESPN/SportScore" if p.get("fuente") in ("espn", "ss") else "API principal"))
        pr = h.get("prob") or 0
        etq.append("Probabilidad " + ("muy alta (85%+)" if pr >= .85 else "alta (75-85%)" if pr >= .75 else "media (65-75%)" if pr >= .65 else "baja (<65%)"))
        try:
            hh = int(p["hora"][:2]); etq.append("Hora: " + ("noche" if hh >= 18 else "tarde" if hh >= 12 else "mañana"))
        except Exception: pass
        if p.get("mercados_modelo"):
            dif = abs(p["mercados"].get(h["mercado"], 0) - p["mercados_modelo"].get(h["mercado"], 0))
            if dif >= 0.08: etq.append("Ajuste por historial grande (8+ puntos)")
        filas.append((etq, h["estado"] == "ganado"))
    base_ok = sum(1 for _, g in filas if g) / max(1, len(filas))
    causas = []
    for et in sorted({e for x, _ in filas for e in x}):
        sub = [g for x, g in filas if et in x]
        if len(sub) < MIN_N: continue
        r = sum(sub) / len(sub)
        err = 1.96 * math.sqrt(max(base_ok * (1 - base_ok), 0.05) / len(sub))
        if r < base_ok - max(0.08, err):
            causas.append({"factor": et, "n": len(sub), "acierto": round(r, 3), "normal": round(base_ok, 3),
                           "texto": f"{et}: acierta {round(r * 100)}% ({len(sub)} picks) contra {round(base_ok * 100)}% normal"})
    causas.sort(key=lambda c: c["acierto"] - c["normal"])

    # ---- 4. alertas (anomalias) y comprobacion de si de verdad bajan la precision ----
    def alertas(p, pr):
        a = []
        if pr >= 0.88: a.append("Probabilidad excesivamente alta (88%+)")
        mm = p.get("mercados_modelo")
        if mm and p.get("pick") and abs(p["mercados"].get(p["pick"]["mercado"], 0) - mm.get(p["pick"]["mercado"], 0)) >= 0.12:
            a.append("Los dos modelos se contradicen (12+ puntos)")
        if p.get("fuente") == "ss": a.append("Datos de una fuente con menos cobertura")
        return a
    reglas = {}
    for h in hist:
        if h.get("estado") not in ("ganado", "perdido"): continue
        p = idx.get((h["fecha"], h["id"]))
        if not p: continue
        al = alertas({**p, "pick": {"mercado": h["mercado"]}}, h.get("prob") or 0)
        for r in al: reglas.setdefault(r, []).append(h["estado"] == "ganado")
        reglas.setdefault("_sin_alerta", []).append(h["estado"] == "ganado") if not al else None
    sin = reglas.pop("_sin_alerta", [])
    ref = sum(sin) / len(sin) if sin else base_ok
    validadas = []
    alertas_out = []
    for r, L in reglas.items():
        a = sum(L) / len(L)
        ok = len(L) >= MIN_N and a < ref - 0.05
        alertas_out.append({"regla": r, "n": len(L), "acierto": round(a, 3), "sin_alerta": round(ref, 3), "validada": ok})
        if ok: validadas.append(r)
    marcadas = 0
    for ruta in sorted(glob.glob("dias/*.json")):
        if ruta[5:15] < ahora.strftime("%Y-%m-%d"): continue
        d = cargar(ruta, None)
        if not d: continue
        cambio = False
        for p in d.get("partidos", []):
            pk = p.get("pick")
            if not pk or p.get("estado_partido") not in ("NS", "TBD", None, ""): continue
            al = [x for x in alertas(p, pk.get("prob") or 0) if x in validadas]
            if al and (pk.get("confianza") != "baja" or pk.get("alertas") != al):
                pk["confianza"], pk["alertas"] = "baja", al; cambio = True; marcadas += 1
            elif not al and pk.get("confianza") == "baja":
                pk.pop("confianza", None); pk.pop("alertas", None); cambio = True
        if cambio:
            json.dump(d, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---- 5. version de calibracion: se entrena con lo antiguo y solo se aprueba si mejora en lo reciente ----
    # 1-5 dic: xG sin sentido (limites 0.2/0.75/0.85 de la API en copas, ya corregido): no se usa para entrenar
    entr = [(p["mercados"], p) for f, p in part if f < corte and f > "2026-12-05"]
    prueba = [(p["mercados"], p) for f, p in part if f >= corte]
    cal = {}
    for k in ("O15", "O25", "U25", "U35", "BTTS_SI", "BTTS_NO", "1X", "X2"):
        L = [(mk[k], 1 if MERCADOS[k][1](p["goles_local"], p["goles_visita"]) else 0) for mk, p in entr if k in mk]
        if len(L) < 120: continue
        cal[k] = []
        for a, b in zip((0, .3, .45, .6, .75), (.3, .45, .6, .75, 1.01)):
            s = [(x, y) for x, y in L if a <= x < b]
            if len(s) >= 25: cal[k].append([a, b, round(sum(y for _, y in s) / len(s) - sum(x for x, _ in s) / len(s), 4)])  # correccion media del tramo
    def corregir(k, x):
        for a, b, d in cal.get(k, []):
            if a <= x < b: return min(.98, max(.02, x + d))
        return x
    mejor = peor = 0; antes = despues = 0; nprueba = 0
    for k in cal:
        L = [(mk[k], 1 if MERCADOS[k][1](p["goles_local"], p["goles_visita"]) else 0) for mk, p in prueba if k in mk]
        if len(L) < 30: continue
        b0 = sum((x - y) ** 2 for x, y in L) / len(L); b1 = sum((corregir(k, x) - y) ** 2 for x, y in L) / len(L)
        antes += b0 * len(L); despues += b1 * len(L); nprueba += len(L)
    ver = cargar("modelo_versiones.json", {"versiones": [], "activa": None})
    if nprueba:
        b0, b1 = antes / nprueba, despues / nprueba
        aprobada = b1 < b0 - 0.002
        v = {"version": len(ver["versiones"]) + 1, "fecha": ahora.strftime("%Y-%m-%d %H:%M"), "entrenada_hasta": corte, "n_prueba": nprueba,
             "brier_actual": round(b0, 4), "brier_nueva": round(b1, 4), "estado": "aprobada" if aprobada else "rechazada", "calibracion": cal}
        if not ver["versiones"] or ver["versiones"][-1]["fecha"][:10] != v["fecha"][:10]:
            ver["versiones"].append(v); ver["versiones"] = ver["versiones"][-30:]
            if aprobada: ver["activa"] = v["version"]
        ver["ultima_prueba"] = {k: v[k] for k in ("fecha", "n_prueba", "brier_actual", "brier_nueva", "estado")}
        json.dump(ver, open("modelo_versiones.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    # ---- 6. baloncesto (historial propio) ----
    bal = cargar("historial_baloncesto.json", {"picks": []})["picks"]
    cerr = [h for h in bal if h.get("estado") in ("ganado", "perdido")]
    pm = {}
    for h in cerr: pm.setdefault(h.get("mercado"), []).append((h.get("prob") or 0.5, 1 if h["estado"] == "ganado" else 0))
    baloncesto = {"picks": len(cerr), "mercados": {k: metricas(v) for k, v in pm.items() if len(v) >= 5},
                  "aviso": "Pocos picks aun (menos de 100): no se entrena un modelo propio hasta tener suficientes." if len(cerr) < 100 else ""}

    # ---- informe ----
    conc = []
    peor_m = sorted([(-v["habilidad"], k) for k, v in mercados.items() if v["n"] >= MIN_N])
    if peor_m:
        conc.append(f'Mercado donde más aporta el modelo: {mercados[peor_m[0][1]]["nombre"]} ({round(-peor_m[0][0] * 100)}% mejor que decir siempre la tasa media). Donde menos: {mercados[peor_m[-1][1]]["nombre"]} ({round(-peor_m[-1][0] * 100)}%).')
    if "veredicto" in modelos: conc.append(modelos["veredicto"] + f' ({modelos["base"]["n"]} partidos).')
    if causas: conc.append("Causa probable de errores: " + causas[0]["texto"] + ".")
    for k, v in mercados.items():
        if v.get("tendencia") == "empeorando": conc.append(f'{v["nombre"]} está empeorando en los últimos 14 días.')
    if validadas: conc.append("Alertas comprobadas que bajan la confianza: " + "; ".join(validadas) + ".")
    if nprueba: conc.append(f'Calibración nueva {"APROBADA" if aprobada else "rechazada"}: Brier {round(b0, 4)} → {round(b1, 4)} en {nprueba} datos de prueba no usados al entrenar.')
    informe = {"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "evaluados": len(part), "desde": fechas[0], "hasta": fechas[-1],
               "futbol": {"mercados": mercados, "ligas_mejor": ligas[:5], "ligas_peor": ligas[-5:][::-1], "brier_1x2_medio": round(base_br3, 3)},
               "modelos": modelos, "causas_error": causas[:8], "alertas": alertas_out, "alertas_activas": marcadas,
               "version": ver.get("ultima_prueba"), "version_activa": ver.get("activa"), "baloncesto": baloncesto, "conclusiones": conc}
    json.dump(informe, open("auditoria.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Auditoria: {len(part)} partidos | " + " | ".join(conc))


if __name__ == "__main__":
    main()
