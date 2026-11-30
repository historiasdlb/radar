# Radar de Partidos - servidor diario
# Pide los partidos del dia a API-Football, calcula probabilidades y picks,
# y guarda todo en hoy.json. Tambien revisa los picks de ayer (historial.json).
import json, math, os, time, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone

API = "https://v3.football.api-sports.io"
KEY = os.environ.get("API_KEY", "")
# Ligas que analiza la app (id de API-Football: nombre que se muestra)
LIGAS = {
    # Colombia y Latinoamerica
    239: "Liga BetPlay", 241: "Copa Colombia",
    13: "Copa Libertadores", 11: "Copa Sudamericana",
    262: "Liga MX", 71: "Brasileirao", 128: "Liga Argentina",
    265: "Liga de Chile", 281: "Liga 1 Peru", 242: "Liga Pro Ecuador",
    268: "Liga Uruguay", 250: "Liga Paraguay", 299: "Liga Venezuela", 344: "Liga Bolivia",
    253: "MLS",
    # Europa
    39: "Premier League", 140: "La Liga", 135: "Serie A", 78: "Bundesliga", 61: "Ligue 1",
    2: "Champions League", 3: "Europa League",
}
MAX_PARTIDOS = 120         # maximo de partidos que se muestran por dia
MAX_PREDICCIONES = 30      # consultas de respaldo (solo si la liga no tiene tabla)
DIAS_PROXIMOS = 6          # dias siguientes que se muestran en el calendario
PAUSA = 7                  # segundos entre consultas (limite por minuto)
BOGOTA = timezone(timedelta(hours=-5))

def api(ruta, **params):
    url = API + ruta + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-apisports-key": KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        datos = json.loads(r.read().decode("utf-8"))
    time.sleep(PAUSA)
    if datos.get("errors"):
        print("Aviso API:", datos["errors"])
    return datos.get("response", [])

# ---------- modelo de Poisson ----------
N = 9
def pmf(l):
    return [math.exp(-l) * l ** k / math.factorial(k) for k in range(N)]
LAMBDAS = [round(0.1 + 0.05 * i, 2) for i in range(79)]
TABLA = {l: pmf(l) for l in LAMBDAS}

def resultado(ph, pa):
    H = D = A = 0.0
    for i in range(N):
        for j in range(N):
            p = ph[i] * pa[j]
            if i > j: H += p
            elif i == j: D += p
            else: A += p
    return H, D, A

def ajustar(p1, px, p2):
    s = (p1 + px + p2) or 1
    p1, px, p2 = p1 / s, px / s, p2 / s
    mejor, err = (1.3, 1.1), 9
    for a in LAMBDAS:
        for b in LAMBDAS:
            H, D, A = resultado(TABLA[a], TABLA[b])
            e = (H - p1) ** 2 + (D - px) ** 2 + (A - p2) ** 2
            if e < err:
                err, mejor = e, (a, b)
    return mejor

def num(v):
    try: return float(v)
    except: return 0.0

def goles_esperados(pred, p1, px, p2):
    # goles esperados con los promedios reales de la temporada:
    # ataque del local en casa + defensa del visitante fuera (y al reves)
    try:
        th = pred["teams"]["home"]["league"]["goals"]
        ta = pred["teams"]["away"]["league"]["goals"]
        hf, ha = num(th["for"]["average"]["home"]), num(th["against"]["average"]["home"])
        af, aa = num(ta["for"]["average"]["away"]), num(ta["against"]["average"]["away"])
        if min(hf + ha, af + aa) > 0:
            xl = 0.8 * (hf + aa) / 2 + 0.2 * 1.45   # un poco hacia la media de liga
            xv = 0.8 * (af + ha) / 2 + 0.2 * 1.15
            return round(min(max(xl, 0.2), 4.0), 2), round(min(max(xv, 0.2), 4.0), 2)
    except Exception:
        pass
    return ajustar(p1, px, p2)   # sin estadisticas: usar los porcentajes 1X2

# ---------- tablas de posiciones: 1 consulta por liga en vez de 1 por partido ----------
def tabla_liga(liga, temporada, cache):
    clave = (liga, temporada)
    if clave not in cache:
        filas = {}
        try:
            r = api("/standings", league=liga, season=temporada)
            for grupo in (r[0]["league"]["standings"] if r else []):
                for t in grupo:
                    tid = t["team"]["id"]
                    if tid not in filas or t["all"]["played"] > filas[tid]["all"]["played"]:
                        filas[tid] = t
        except Exception as e:
            print("Aviso tabla:", liga, e)
        cache[clave] = filas
    return cache[clave]

def goles_tabla(filas, id_local, id_visita):
    h, a = filas.get(id_local), filas.get(id_visita)
    if not h or not a:
        return None
    hp, ap = num(h["home"]["played"]), num(a["away"]["played"])
    if hp < 2 or ap < 2:
        return None
    hf, ha = num(h["home"]["goals"]["for"]) / hp, num(h["home"]["goals"]["against"]) / hp
    af, aa = num(a["away"]["goals"]["for"]) / ap, num(a["away"]["goals"]["against"]) / ap
    xl = 0.8 * (hf + aa) / 2 + 0.2 * 1.45
    xv = 0.8 * (af + ha) / 2 + 0.2 * 1.15
    return round(min(max(xl, 0.2), 4.0), 2), round(min(max(xv, 0.2), 4.0), 2)

def mercados(xl, xv):
    ph, pa = pmf(xl), pmf(xv)
    m = dict.fromkeys(["1", "X", "2", "O15", "O25", "O35", "BTTS_SI"], 0.0)
    marcadores = []
    for i in range(N):
        for j in range(N):
            p = ph[i] * pa[j]
            m["1" if i > j else "X" if i == j else "2"] += p
            if i + j > 1: m["O15"] += p
            if i + j > 2: m["O25"] += p
            if i + j > 3: m["O35"] += p
            if i and j: m["BTTS_SI"] += p
            marcadores.append((f"{i}-{j}", p))
    m["1X"] = m["1"] + m["X"]; m["X2"] = m["X"] + m["2"]
    m["U25"] = 1 - m["O25"]; m["U35"] = 1 - m["O35"]; m["BTTS_NO"] = 1 - m["BTTS_SI"]
    del m["O35"]
    marcadores.sort(key=lambda x: -x[1])
    return xl, xv, {k: round(v, 3) for k, v in m.items()}, [[s, round(p, 3)] for s, p in marcadores[:5]]

def texto(clave, local, visita):
    return {"1": f"Gana {local}", "X": "Empate", "2": f"Gana {visita}",
            "1X": f"{local} o empate", "X2": f"{visita} o empate",
            "O15": "Más de 1.5 goles", "O25": "Más de 2.5 goles",
            "U25": "Menos de 2.5 goles", "U35": "Menos de 3.5 goles",
            "BTTS_SI": "Ambos marcan: sí", "BTTS_NO": "Ambos marcan: no"}[clave]

def mejor_pick(mk, local, visita):
    # el mercado mas probable con cuota justa de al menos 1.20
    cand = sorted([(k, v) for k, v in mk.items() if v <= 0.84], key=lambda x: -x[1])
    if not cand: cand = sorted(mk.items(), key=lambda x: x[1])
    k, v = cand[0]
    return {"mercado": k, "texto": texto(k, local, visita), "prob": v, "cuota": round(1 / v, 2)}

def gana(clave, gl, gv):
    t = gl + gv
    return {"1": gl > gv, "X": gl == gv, "2": gl < gv, "1X": gl >= gv, "X2": gl <= gv,
            "O15": t > 1, "O25": t > 2, "U25": t < 3, "U35": t < 4,
            "BTTS_SI": gl > 0 and gv > 0, "BTTS_NO": not (gl > 0 and gv > 0)}[clave]

def porcentaje(s):
    try: return float(str(s).replace("%", ""))
    except: return 0.0

# ---------- historial: revisar los picks de dias anteriores ----------
def revisar_historial(hist):
    pendientes = {}
    for h in hist["picks"]:
        if h["estado"] == "pendiente":
            pendientes.setdefault(h["fecha"], []).append(h)
    for fecha, picks in pendientes.items():
        resultados = {f["fixture"]["id"]: f for f in api("/fixtures", date=fecha, timezone="America/Bogota")}
        for h in picks:
            f = resultados.get(h["id"])
            if not f: continue
            est = f["fixture"]["status"]["short"]
            if est in ("FT", "AET", "PEN"):
                gl, gv = f["goals"]["home"], f["goals"]["away"]
                h["marcador"] = f"{gl}-{gv}"
                h["estado"] = "ganado" if gana(h["mercado"], gl, gv) else "perdido"
            elif est in ("PST", "CANC", "ABD", "AWD", "WO"):
                h["estado"] = "anulado"
    cerrados = [h for h in hist["picks"] if h["estado"] in ("ganado", "perdido")]
    g = sum(1 for h in cerrados if h["estado"] == "ganado")
    hist["resumen"] = {"ganados": g, "perdidos": len(cerrados) - g,
                       "acierto": round(g / len(cerrados), 3) if cerrados else 0}
    hist["picks"] = hist["picks"][-300:]
    return hist

# ---------- calendario: partidos de los proximos dias (sin analisis, 1 consulta por dia) ----------
def proximos(ahora):
    try:
        viejo = json.load(open("proximos.json", encoding="utf-8")).get("dias", {})
    except Exception:
        viejo = {}
    dias = {}
    for i in range(1, DIAS_PROXIMOS + 1):
        fecha = (ahora + timedelta(days=i)).strftime("%Y-%m-%d")
        # ahorro: solo se piden manana y el dia nuevo; los demas se reusan
        if fecha in viejo and 1 < i < DIAS_PROXIMOS:
            dias[fecha] = viejo[fecha]
            continue
        lista = []
        try:
            for f in api("/fixtures", date=fecha, timezone="America/Bogota"):
                if f["league"]["id"] in LIGAS and f["fixture"]["status"]["short"] in ("NS", "TBD"):
                    lista.append({"id": f["fixture"]["id"], "liga": LIGAS[f["league"]["id"]],
                                  "hora": f["fixture"]["date"][11:16],
                                  "local": f["teams"]["home"]["name"], "visita": f["teams"]["away"]["name"]})
        except Exception as e:
            print("Aviso proximos:", fecha, e)
        lista.sort(key=lambda p: p["hora"])
        dias[fecha] = lista
    json.dump({"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "dias": dias},
              open("proximos.json", "w", encoding="utf-8"), ensure_ascii=True, indent=1)
    print("Proximos dias guardados:", {k: len(v) for k, v in dias.items()})

def main():
    ahora = datetime.now(BOGOTA)
    hoy = ahora.strftime("%Y-%m-%d")
    try:
        hist = json.load(open("historial.json", encoding="utf-8"))
    except Exception:
        hist = {"picks": [], "resumen": {}}
    hist = revisar_historial(hist)

    fixtures = [f for f in api("/fixtures", date=hoy, timezone="America/Bogota")
                if f["league"]["id"] in LIGAS and f["fixture"]["status"]["short"] == "NS"]
    fixtures = fixtures[:MAX_PARTIDOS]
    partidos, tablas, predicciones = [], {}, 0
    for f in fixtures:
        fid = f["fixture"]["id"]
        local, visita = f["teams"]["home"]["name"], f["teams"]["away"]["name"]
        filas = tabla_liga(f["league"]["id"], f["league"]["season"], tablas)
        xg = goles_tabla(filas, f["teams"]["home"]["id"], f["teams"]["away"]["id"])
        consejo = ""
        if xg is None:
            # respaldo: copas o inicio de temporada sin tabla -> prediccion del partido
            if predicciones >= MAX_PREDICCIONES: continue
            predicciones += 1
            pred = api("/predictions", fixture=fid)
            if not pred: continue
            pc = pred[0]["predictions"]["percent"]
            p1, px, p2 = porcentaje(pc.get("home")), porcentaje(pc.get("draw")), porcentaje(pc.get("away"))
            xg = goles_esperados(pred[0], p1, px, p2)
            consejo = pred[0]["predictions"].get("advice") or ""
        xl, xv, mk, marc = mercados(*xg)
        partidos.append({
            "id": fid, "liga": LIGAS[f["league"]["id"]], "hora": f["fixture"]["date"][11:16],
            "local": local, "visita": visita,
            "p1": round(mk["1"] * 100), "px": round(mk["X"] * 100), "p2": round(mk["2"] * 100),
            "xg_local": xl, "xg_visita": xv, "mercados": mk, "marcadores": marc,
            "pick": mejor_pick(mk, local, visita), "consejo": consejo})
    print(f"Consultas usadas: {len(tablas)} tablas + {predicciones} predicciones")
    partidos.sort(key=lambda p: p["hora"])

    ordenados = sorted(partidos, key=lambda p: -p["pick"]["prob"])
    pick_dia = dict(ordenados[0]["pick"], partido=f'{ordenados[0]["local"]} vs {ordenados[0]["visita"]}',
                    hora=ordenados[0]["hora"], liga=ordenados[0]["liga"]) if ordenados else None
    combinada = None
    if len(ordenados) >= 3:
        tres = ordenados[:3]
        prob = round(tres[0]["pick"]["prob"] * tres[1]["pick"]["prob"] * tres[2]["pick"]["prob"], 3)
        combinada = {"picks": [dict(p["pick"], partido=f'{p["local"]} vs {p["visita"]}') for p in tres],
                     "prob": prob, "cuota": round(1 / prob, 2)}

    # guardar los picks de hoy en el historial (para la pestana Aciertos)
    # si el robot corre dos veces el mismo dia, los picks de hoy se reemplazan
    hist["picks"] = [h for h in hist["picks"] if not (h["fecha"] == hoy and h["estado"] == "pendiente")]
    ya = {(h["fecha"], h["id"]) for h in hist["picks"]}
    for p in partidos:
        if (hoy, p["id"]) not in ya:
            hist["picks"].append({"fecha": hoy, "id": p["id"], "partido": f'{p["local"]} vs {p["visita"]}',
                                  "liga": p["liga"], "mercado": p["pick"]["mercado"],
                                  "texto": p["pick"]["texto"], "prob": p["pick"]["prob"],
                                  "estado": "pendiente"})

    salida = {"fecha": hoy, "actualizado": ahora.strftime("%Y-%m-%d %H:%M"),
              "pick_dia": pick_dia, "combinada": combinada, "partidos": partidos}
    json.dump(salida, open("hoy.json", "w", encoding="utf-8"), ensure_ascii=True, indent=1)
    json.dump(hist, open("historial.json", "w", encoding="utf-8"), ensure_ascii=True, indent=1)
    print(f"Listo: {len(partidos)} partidos guardados para {hoy}")
    proximos(ahora)

if __name__ == "__main__":
    main()
