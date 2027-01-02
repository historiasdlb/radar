# Radar de Partidos - servidor diario (v2)
#
# Cada dia (0:05 Colombia) hace esto, gastando la menor cantidad de creditos:
#   1. Cierra el dia de AYER: marcadores finales y si cada pick acerto (va al calendario).
#   2. Revisa el historial de picks pendientes (pestana Aciertos).
#   3. Pide los partidos de HOY (refresco) y del DIA NUEVO (hoy + 5). Los otros dias
#      de la barra ya estan guardados en la nube (carpeta dias/) y no se vuelven a pedir.
#   4. Actualiza las tablas de posiciones SOLO de las ligas que jugaron ayer
#      (o que no tenemos, o con mas de 7 dias sin actualizar).
#   5. Recalcula los pronosticos de los 6 dias con el modelo de Poisson (sin gastar creditos).
#   6. Congela los picks de HOY (ya no cambian) y los anota en el historial.
#
# Archivos que genera:
#   dias/AAAA-MM-DD.json  -> un archivo por dia (barra de 6 dias + calendario de dias pasados)
#   indice.json           -> que dias van en la barra y cuales en el calendario
#   ligas.json            -> tablas de posiciones de las ligas principales (pestana Ligas)
#   historial.json        -> picks con su resultado (pestana Aciertos)
#   hoy.json, proximos.json -> igual que antes, para que la version vieja de la app siga funcionando
#   tablas.json, predicciones.json -> memoria interna para no repetir consultas
import importancia
import json, math, os, glob, re, time, unicodedata, urllib.request, urllib.parse
from difflib import SequenceMatcher
from datetime import datetime, timedelta, timezone

API = "https://v3.football.api-sports.io"
KEY = os.environ.get("API_KEY", "")

# Ligas principales: se analizan (pronostico) y salen en el filtro "Principales".
# Los partidos de TODAS las demas ligas del mundo se muestran en "Todas" (sin pronostico).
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
    2: "Champions League", 3: "Europa League", 848: "Conference League",
    94: "Primeira Liga", 88: "Eredivisie", 203: "Super Lig Turquia", 197: "Super League Grecia",
    # Copas de las grandes ligas (populares)
    143: "Copa del Rey", 45: "FA Cup", 48: "EFL Cup", 81: "DFB Pokal",
    137: "Coppa Italia", 66: "Coupe de France", 90: "KNVB Beker", 96: "Taca de Portugal",
    206: "Turkiye Kupasi", 130: "Copa Argentina", 73: "Copa do Brasil", 181: "Scottish Cup", 185: "Scottish League Cup",
    147: "Copa de Belgica", 199: "Copa de Grecia", 97: "Taca da Liga", 526: "Trophee des Champions", 529: "DFL-Supercup", 543: "Johan Cruijff Schaal", 556: "Supercopa de Espana", 528: "Community Shield", 547: "Supercoppa Italiana",
}
DIAS_BARRA = 6            # hoy + 5 dias
PLAN_DIAS = 2             # plan GRATIS de API-Football: solo deja pedir ayer, hoy y manana.
                          # Si algun dia pasas a un plan pago, cambia esto a 6.
DIAS_GUARDAR = 45         # dias pasados que quedan en el calendario
DIAS_TABLA_VIEJA = 7      # refrescar una tabla si tiene mas de 7 dias
MAX_PREDICCIONES = 25     # consultas /predictions por corrida (copas sin tabla)
MAX_CONSULTAS = 90        # tope de seguridad por corrida (el plan da 100 al dia)
PAUSA = 7                 # segundos entre consultas (limite por minuto)
PEDIR_TABLAS = False      # el plan gratis NO da las tablas de la temporada actual (llegaban vacias).
                          # Las tablas de la pestana Ligas ahora salen de tablas.py (football-data.org + ESPN).
BOGOTA = timezone(timedelta(hours=-5))
TERMINADOS = ("FT", "AET", "PEN")
ANULADOS = ("PST", "CANC", "ABD", "AWD", "WO")
SIN_EMPEZAR = ("NS", "TBD")

consultas = 0
API_CAIDA = False         # True si API-Football no responde (cuenta suspendida, sin cuota): se usa ESPN de respaldo

# ---------- football-data.org (gratis, sin tope diario) ----------
# API-Football gratis solo deja pedir hoy y manana. Los dias 3 a 6 de la barra se llenan
# con football-data.org (12 ligas grandes). Esos partidos salen SIN pronostico; al dia
# siguiente, cuando entran a "manana", API-Football los reemplaza con el analisis completo.
FD_API = "https://api.football-data.org/v4"
FD_TOKEN = os.environ.get("FD_TOKEN", "")
FD_ID_BASE = 90000000     # para que sus ids no choquen con los de API-Football
FD_LIGAS = {              # codigo football-data.org -> id de liga en API-Football
    "PL": 39, "PD": 140, "SA": 135, "BL1": 78, "FL1": 61, "DED": 88, "PPL": 94,
    "CL": 2, "BSA": 71, "ELC": 40, "EC": 4, "WC": 1,
}


def fd_partidos(fechas):
    """Una sola consulta trae los partidos programados de todas las fechas pedidas."""
    if not FD_TOKEN or not fechas:
        return {}
    d0 = datetime.strptime(min(fechas), "%Y-%m-%d") - timedelta(days=1)   # la hora llega en UTC:
    d1 = datetime.strptime(max(fechas), "%Y-%m-%d") + timedelta(days=1)   # se pide un dia de margen
    url = FD_API + "/matches?" + urllib.parse.urlencode(
        {"dateFrom": d0.strftime("%Y-%m-%d"), "dateTo": d1.strftime("%Y-%m-%d")})
    req = urllib.request.Request(url, headers={"X-Auth-Token": FD_TOKEN})
    with urllib.request.urlopen(req, timeout=30) as r:
        datos = json.loads(r.read().decode("utf-8"))
    por_dia = {f: [] for f in fechas}
    for m in datos.get("matches", []):
        if m.get("status") not in ("SCHEDULED", "TIMED"):
            continue
        utc = datetime.strptime(m["utcDate"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        local = utc.astimezone(BOGOTA)
        fecha = local.strftime("%Y-%m-%d")
        if fecha not in por_dia:
            continue
        comp = m.get("competition") or {}
        liga_id = FD_LIGAS.get(comp.get("code"), FD_ID_BASE + (comp.get("id") or 0))
        area = (m.get("area") or {}).get("name", "")
        home, away = m["homeTeam"], m["awayTeam"]
        por_dia[fecha].append({
            "id": FD_ID_BASE + m["id"], "liga": LIGAS.get(liga_id, comp.get("name", "")), "pais": area,
            "liga_id": liga_id, "temporada": None, "principal": liga_id in LIGAS,
            "hora": local.strftime("%H:%M"),
            "local": home.get("shortName") or home.get("name") or "",
            "visita": away.get("shortName") or away.get("name") or "",
            "id_local": None, "id_visita": None, "estado_partido": "NS",
            "goles_local": None, "goles_visita": None, "fuente": "fd",
            "escudo_local": home.get("crest") or "", "escudo_visita": away.get("crest") or "",
            "logo_liga": logo_liga(liga_id)})
    return por_dia


class ErrorAPI(Exception):
    pass


class SinCuota(ErrorAPI):
    pass


def api(ruta, **params):
    global consultas, API_CAIDA
    if API_CAIDA:
        raise SinCuota("API-Football no disponible")
    if consultas >= MAX_CONSULTAS:
        raise SinCuota("tope interno de consultas")
    consultas += 1
    url = API + ruta + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-apisports-key": KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        datos = json.loads(r.read().decode("utf-8"))
    time.sleep(PAUSA)
    err = datos.get("errors")
    if err:
        print("Aviso API:", ruta, params, err)
        if isinstance(err, dict) and any(k in err for k in ("requests", "rateLimit", "token", "access")):
            API_CAIDA = True
            raise SinCuota(str(err))
        raise ErrorAPI(str(err))     # nunca guardar una respuesta con error como si estuviera vacia
    return datos.get("response", [])


_fixtures = {}
def fixtures_de(fecha):
    # 1 consulta trae TODOS los partidos del mundo de ese dia
    if fecha not in _fixtures:
        _fixtures[fecha] = api("/fixtures", date=fecha, timezone="America/Bogota")
    return _fixtures[fecha]


# ---------- archivos ----------
def cargar(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def guardar(ruta, datos, ascii_=False):
    if ruta == "historial.json" and isinstance(datos, dict):
        import aciertos_dias; datos = aciertos_dias.registrar(datos)
    carpeta = os.path.dirname(ruta)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=ascii_, separators=(",", ":"))
    os.replace(tmp, ruta)


def ruta_dia(fecha):
    return f"dias/{fecha}.json"


# ---------- modelo de Poisson ----------
N = 9
def pmf(l):
    return [math.exp(-l) * l ** k / math.factorial(k) for k in range(N)]
LAMBDAS = [round(0.1 + 0.05 * i, 2) for i in range(79)]
TABLA_PMF = {l: pmf(l) for l in LAMBDAS}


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
            H, D, A = resultado(TABLA_PMF[a], TABLA_PMF[b])
            e = (H - p1) ** 2 + (D - px) ** 2 + (A - p2) ** 2
            if e < err:
                err, mejor = e, (a, b)
    return mejor


def num(v):
    try: return float(v)
    except Exception: return 0.0


def porcentaje(s):
    try: return float(str(s).replace("%", ""))
    except Exception: return 0.0


def goles_esperados(pred, p1, px, p2):
    try:
        th = pred["teams"]["home"]["league"]["goals"]
        ta = pred["teams"]["away"]["league"]["goals"]
        hf, ha = num(th["for"]["average"]["home"]), num(th["against"]["average"]["home"])
        af, aa = num(ta["for"]["average"]["away"]), num(ta["against"]["average"]["away"])
        if min(hf + ha, af + aa) > 0:
            xl = 0.8 * (hf + aa) / 2 + 0.2 * 1.45
            xv = 0.8 * (af + ha) / 2 + 0.2 * 1.15
            return round(min(max(xl, 0.2), 4.0), 2), round(min(max(xv, 0.2), 4.0), 2)
    except Exception:
        pass
    return ajustar(p1, px, p2)


def goles_tabla(tabla, id_local, id_visita):
    if not tabla:
        return None
    filas = tabla.get("filas", {})
    h, a = filas.get(str(id_local)), filas.get(str(id_visita))
    if not h or not a:
        return None
    hp, ap = num(h["h"][0]), num(a["a"][0])
    if hp < 2 or ap < 2:
        return None
    hf, ha = num(h["h"][1]) / hp, num(h["h"][2]) / hp
    af, aa = num(a["a"][1]) / ap, num(a["a"][2]) / ap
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


AUTO = {"f_m": {}, "f_l": {}, "g0": 1.0}      # factores de autoanalisis (se llenan en main con el historial)
ETIQUETA = {"1": "Gana local", "X": "Empate", "2": "Gana visita", "1X": "Local o empate", "X2": "Visita o empate",
            "O15": "Más de 1.5 goles", "O25": "Más de 2.5 goles", "U25": "Menos de 2.5 goles",
            "U35": "Menos de 3.5 goles", "BTTS_SI": "Ambos marcan: sí", "BTTS_NO": "Ambos marcan: no"}


def factor_historial(mercado, liga, local="", visita=""):
    """Cuanto se confia en este tipo de pick y en esta liga segun lo que ya acerto (1 = sin cambio)."""
    g0 = AUTO["g0"]           # lo desconocido se trata como el promedio general, no como "perfecto"
    f = AUTO["f_m"].get(mercado, g0) * AUTO["f_l"].get(liga, g0) / g0
    fe = AUTO.get("f_e", {})
    fl, fv = fe.get(local, g0), fe.get(visita, g0)      # cuanto han acertado los picks de estos dos equipos
    f = f * ((fl + fv) / 2) / g0
    return max(0.4, min(1.15, f))


def mejor_pick(mk, local, visita, liga=""):
    # el mercado mas probable con cuota justa de al menos 1.20, ajustado por lo que el historial dice que si acierta.
    # No se recomienda "equipo o empate" si ese equipo casi no tiene opciones (seria apostar al empate) y
    # si nada llega a 55% no hay pick claro (devuelve None).
    cand = [(k, v) for k, v in mk.items() if v <= 0.84]
    if mk.get("1", 0) < 0.15: cand = [(k, v) for k, v in cand if k != "1X"]
    if mk.get("2", 0) < 0.15: cand = [(k, v) for k, v in cand if k != "X2"]
    cand = [(k, v) for k, v in cand if v >= 0.55]
    if not cand:                       # no hay uno de cuota decente: se recomienda el mas seguro (hasta 97%)
        cand = [(k, v) for k, v in mk.items() if 0.84 < v <= 0.97
                and not (k == "1X" and mk.get("1", 0) < 0.15) and not (k == "X2" and mk.get("2", 0) < 0.15)]
    if not cand: return None
    k, v = max(cand, key=lambda kv: kv[1] * factor_historial(kv[0], liga, local, visita))
    aj = min(0.95, v * factor_historial(k, liga, local, visita))
    return {"mercado": k, "texto": texto(k, local, visita), "prob": v, "prob_aj": round(aj, 3), "cuota": round(1 / v, 2)}


# ---------- autoanalisis: donde acierta y donde falla la app ----------
def autoanalisis(hist, ahora, por_liga=True):
    cerr = [h for h in hist["picks"] if h["estado"] in ("ganado", "perdido")]

    def grupo(clave):
        d = {}
        for h in cerr:
            g = d.setdefault(clave(h), {"n": 0, "g": 0, "esp": 0.0})
            g["n"] += 1; g["g"] += h["estado"] == "ganado"; g["esp"] += h["prob"]
        return d

    def factor(g, k):                    # real vs esperado, suavizado para pocas muestras
        esp = g["esp"] / g["n"]
        return max(0.6, min(1.1, ((g["g"] + k * esp) / (g["n"] + k)) / esp))

    pm, pl = grupo(lambda h: h["mercado"]), grupo(lambda h: h["liga"])
    f_m = {k: round(factor(g, 8), 3) for k, g in pm.items()}
    f_l = {k: round(factor(g, 6), 3) for k, g in pl.items()}
    pe = {}
    for h in cerr:
        for eq in (h.get("partido") or "").split(" vs "):
            if eq.strip():
                g = pe.setdefault(eq.strip(), {"n": 0, "g": 0, "esp": 0.0})
                g["n"] += 1; g["g"] += h["estado"] == "ganado"; g["esp"] += h["prob"]
    f_e = {k: round(factor(g, 4), 3) for k, g in pe.items() if g["n"] >= 2}
    n = len(cerr)
    ganados = sum(1 for h in cerr if h["estado"] == "ganado")
    esperado = sum(h["prob"] for h in cerr) / n if n else 0
    g0 = max(0.6, min(1.0, (ganados / n) / esperado)) if n >= 10 else 1.0

    def fila(tipo, nombre, g):
        return {"tipo": tipo, "nombre": ETIQUETA.get(nombre, nombre), "n": g["n"], "g": g["g"],
                "real": round(g["g"] / g["n"], 3), "esperado": round(g["esp"] / g["n"], 3)}

    filas = [fila("tipo", k, g) for k, g in pm.items()] + ([fila("liga", k, g) for k, g in pl.items()] if por_liga else [])
    filas_eq = [fila("equipo", k, g) for k, g in pe.items()]
    fuertes = sorted([f for f in filas if f["n"] >= 4 and f["real"] >= 0.65], key=lambda f: (-f["real"], -f["n"]))[:5]
    debiles = sorted([f for f in filas if f["n"] >= 5 and f["real"] <= 0.5], key=lambda f: (f["real"], -f["n"]))[:5]
    # calibracion: lo que la app dice vs lo que pasa
    cal = []
    for lo, hi in ((0.5, 0.65), (0.65, 0.75), (0.75, 0.85), (0.85, 1.01)):
        b = [h for h in cerr if lo <= h["prob"] < hi]
        if len(b) >= 3:
            cal.append({"rango": f"{round(lo * 100)}-{min(100, round(hi * 100))}%", "n": len(b),
                        "dicho": round(sum(h["prob"] for h in b) / len(b), 3),
                        "real": round(sum(h["estado"] == "ganado" for h in b) / len(b), 3)})

    def etiqueta(f): return f'{f["nombre"]} ({round(f["real"] * 100)}%, {f["g"]}/{f["n"]})'
    consejos = []
    if n >= 10 and esperado - ganados / n > 0.08:
        consejos.append(f"La app es demasiado optimista: promete {round(esperado * 100)}% y acierta {round(ganados / n * 100)}%. "
                        "Por eso ahora baja la confianza en lo que más falla.")
    if fuertes: consejos.append("Donde mejor le va: " + ", ".join(etiqueta(f) for f in fuertes) + ".")
    if debiles: consejos.append("Donde más falla: " + ", ".join(etiqueta(f) for f in debiles) + ". Se eligen menos.")
    eq_f = sorted([f for f in filas_eq if f["n"] >= 3 and f["real"] >= 0.8], key=lambda f: (-f["real"], -f["n"]))[:4]
    eq_d = sorted([f for f in filas_eq if f["n"] >= 3 and f["real"] <= 0.34], key=lambda f: (f["real"], -f["n"]))[:4]
    if eq_f: consejos.append("Equipos donde más acierta: " + ", ".join(etiqueta(f) for f in eq_f) + ".")
    if eq_d: consejos.append("Equipos que más le cuestan: " + ", ".join(etiqueta(f) for f in eq_d) + ". Se eligen menos.")
    if n < 30: consejos.append("Todavía hay pocos picks cerrados; las conclusiones mejoran con los días.")
    salida = {"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "muestras": n,
              "acierto": round(ganados / n, 3) if n else 0, "esperado": round(esperado, 3),
              "fuertes": fuertes, "debiles": debiles, "calibracion": cal, "consejos": consejos}
    return {"f_m": f_m, "f_l": f_l, "f_e": f_e, "g0": round(g0, 3), "salida": salida}


def gana(clave, gl, gv):
    t = gl + gv
    return {"1": gl > gv, "X": gl == gv, "2": gl < gv, "1X": gl >= gv, "X2": gl <= gv,
            "O15": t > 1, "O25": t > 2, "U25": t < 3, "U35": t < 4,
            "BTTS_SI": gl > 0 and gv > 0, "BTTS_NO": not (gl > 0 and gv > 0)}[clave]


# ---------- tablas de posiciones ----------
def actualizar_tabla(tablas, liga, temporada, hoy):
    r = api("/standings", league=liga, season=temporada)
    if not r:
        tablas[f"{liga}-{temporada}"] = {"actualizado": hoy, "liga": liga, "temporada": temporada,
                                         "nombre": LIGAS.get(liga, ""), "pais": "", "grupos": [], "filas": {}}
        return
    info = r[0]["league"]
    grupos, filas = [], {}
    for grupo in info.get("standings") or []:
        g = []
        for t in grupo:
            tid = str(t["team"]["id"])
            g.append({"pos": t.get("rank"), "id": t["team"]["id"], "equipo": t["team"]["name"],
                      "pj": t["all"]["played"], "pts": t.get("points"), "dg": t.get("goalsDiff"),
                      "forma": t.get("form") or "", "grupo": t.get("group") or ""})
            if tid not in filas or (t["all"]["played"] or 0) > filas[tid]["pj"]:
                filas[tid] = {"pj": t["all"]["played"] or 0,
                              "h": [t["home"]["played"], t["home"]["goals"]["for"], t["home"]["goals"]["against"]],
                              "a": [t["away"]["played"], t["away"]["goals"]["for"], t["away"]["goals"]["against"]]}
        grupos.append(g)
    tablas[f"{liga}-{temporada}"] = {"actualizado": hoy, "liga": liga, "temporada": temporada,
                                     "nombre": LIGAS.get(liga, info.get("name", "")),
                                     "pais": info.get("country", ""), "grupos": grupos, "filas": filas}


def tabla_vieja(tabla, hoy):
    try:
        f = datetime.strptime(tabla["actualizado"], "%Y-%m-%d").date()
        return (datetime.strptime(hoy, "%Y-%m-%d").date() - f).days >= DIAS_TABLA_VIEJA
    except Exception:
        return True


# ---------- tablas gratis (ligas.json de tablas.py) ----------
# Si los dos equipos se encuentran en la tabla de su liga, los goles esperados salen de ahi
# (ataque y defensa de cada equipo frente al promedio de la liga). Asi no se gasta /predictions.
RUIDO = {"fc", "cf", "cd", "sc", "ac", "afc", "club", "de", "deportivo", "atletico", "atl", "the",
         "ca", "cs", "sd", "ud", "rc", "fk", "sk", "ss", "us", "as", "if", "bk", "sporting", "ind"}
PJ_MINIMO = 4             # partidos jugados minimos para confiar en la tabla
LOCALIA = 1.10            # ventaja de jugar en casa


def limpiar(nombre):
    s = unicodedata.normalize("NFKD", nombre or "").encode("ascii", "ignore").decode().lower()
    palabras = [w for w in re.split(r"[^a-z0-9]+", s) if w]
    utiles = [w for w in palabras if w not in RUIDO]
    return " ".join(utiles or palabras)


def parecido(a, b):
    a, b = limpiar(a), limpiar(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if (a in b or b in a) and min(len(a), len(b)) >= 4:
        return 0.92
    ta, tb = set(a.split()), set(b.split())
    if min(len(a), len(b)) >= 3 and (ta <= tb or tb <= ta):
        return 0.9                         # "AEK" dentro de "AEK Athens": una palabra completa
    return SequenceMatcher(None, a, b).ratio()


def cargar_ligas():
    datos = cargar("ligas.json", {"ligas": []})
    extra = cargar("ligas_extra.json", {"ligas": []})      # ligas solo para calcular picks (tablas.py)
    ss = cargar("tablas_ss.json", {"ligas": []})           # tablas de SportScore (fuente_ss.py), solo para picks
    salida = {}
    for l in datos.get("ligas", []) + extra.get("ligas", []) + ss.get("ligas", []):
        filas = [r for g in l.get("grupos", []) for r in g]
        jug = sum(r.get("pj") or 0 for r in filas)
        goles = sum(r.get("gf") or 0 for r in filas)
        if filas and jug > 0 and goles > 0:
            salida[l["liga"]] = {"filas": filas, "media": goles / jug}
    return salida


def buscar_equipo(tabla, nombre, minimo=0.75):
    puntos = []
    for r in tabla["filas"]:
        nombres = (r.get("nombres") or []) + [r.get("equipo", "")]
        puntos.append((max(parecido(nombre, n) for n in nombres), r))
    puntos.sort(key=lambda x: -x[0])
    if not puntos or puntos[0][0] < minimo:
        return None
    if len(puntos) > 1 and puntos[1][0] >= puntos[0][0] - 0.03 and puntos[1][1] is not puntos[0][1]:
        return None                       # dos equipos parecidos: mejor no adivinar
    return puntos[0][1]


def goles_ligas(ligas_t, p):
    t = ligas_t.get(p["liga_id"])
    if not t:
        return None
    h, a = buscar_equipo(t, p["local"]), buscar_equipo(t, p["visita"])
    if not h or not a or h is a or (h.get("pj") or 0) < PJ_MINIMO or (a.get("pj") or 0) < PJ_MINIMO:
        return None
    L = t["media"]
    def fuerza(r, campo):
        pj = r["pj"]
        f = ((r.get(campo) or 0) / pj) / L
        return (pj * f + 5 * 1.0) / (pj + 5)      # se acerca al promedio cuando hay pocos partidos
    xl = L * fuerza(h, "gf") * fuerza(a, "gc") * LOCALIA
    xv = L * fuerza(a, "gf") * fuerza(h, "gc") / LOCALIA
    return round(min(max(xl, 0.2), 4.0), 2), round(min(max(xv, 0.2), 4.0), 2)


def goles_copa(ligas_t, p):
    """Copas (sin tabla propia): cada equipo se mide con su rendimiento en SU liga. Ataque y defensa de cada uno
    se comparan con el promedio de su liga; si juegan ligas distintas se acerca mas al promedio (no son comparables).
    Si un equipo no esta en ninguna tabla (division menor) se supone flojo: ataque 0.7 y defensa 1.3 del promedio."""
    def en_liga(nombre):
        mejor = None
        for lid, t in ligas_t.items():
            if lid >= 900000:
                continue
            r = buscar_equipo(t, nombre, 0.88)         # estricto: "Zamora" no es "Amadora"
            if r and (r.get("pj") or 0) >= PJ_MINIMO and (mejor is None or r["pj"] > mejor[1]["pj"]):
                mejor = (lid, r, t)
        return mejor
    h, a = en_liga(p["local"]), en_liga(p["visita"])
    if not h and not a:
        return None
    mixto = (h is None) or (a is None) or h[0] != a[0]
    def fuerza(x, campo):
        if x is None:
            return 0.7 if campo == "gf" else 1.3
        lid, r, t = x
        pj = r["pj"]
        f = ((r.get(campo) or 0) / pj) / t["media"]
        k = 9 if mixto else 5
        return (pj * f + k * 1.0) / (pj + k)
    base = [x[2]["media"] for x in (h, a) if x]
    L = sum(base) / len(base)
    xl = L * fuerza(h, "gf") * fuerza(a, "gc") * LOCALIA
    xv = L * fuerza(a, "gf") * fuerza(h, "gc") / LOCALIA
    return round(min(max(xl, 0.2), 4.0), 2), round(min(max(xv, 0.2), 4.0), 2)


def enriquecer(p, ligas_t):
    """Posicion y escudo de cada equipo (para la app), si se encuentran en la tabla."""
    t = ligas_t.get(p.get("liga_id"))
    if not t:
        return
    for lado in ("local", "visita"):
        r = buscar_equipo(t, p.get(lado, ""))
        if r:
            p["pos_" + lado] = r.get("pos")
            p["stats_" + lado] = {k: r.get(k, 0) for k in ("pos", "pj", "pg", "pe", "pp", "gf", "gc", "pts")}
            actual = p.get("escudo_" + lado) or ""
            if r.get("escudo") and (not actual or actual.endswith(".svg")):
                p["escudo_" + lado] = r["escudo"]


# ---------- partidos ----------
MEDIA = "https://media.api-sports.io/football/"


def logo_liga(liga_id):
    """Logo PNG de la liga (el CDN de imágenes no gasta peticiones de la API)."""
    return MEDIA + f"leagues/{liga_id}.png" if liga_id and liga_id < FD_ID_BASE else ""


CAMPOS_ANALISIS = ("mercados_modelo", "p1", "px", "p2", "xg_local", "xg_visita", "mercados", "marcadores", "pick", "consejo")


def base(f):
    lg, fx, tm = f["league"], f["fixture"], f["teams"]
    return {"id": fx["id"], "liga": LIGAS.get(lg["id"], lg.get("name", "")), "pais": lg.get("country", ""),
            "liga_id": lg["id"], "temporada": lg.get("season"), "principal": lg["id"] in LIGAS,
            "hora": fx["date"][11:16], "local": tm["home"]["name"], "visita": tm["away"]["name"],
            "id_local": tm["home"]["id"], "id_visita": tm["away"]["id"],
            "estado_partido": fx["status"]["short"],
            "goles_local": f["goals"]["home"], "goles_visita": f["goals"]["away"],
            "escudo_local": tm["home"].get("logo") or MEDIA + f'teams/{tm["home"]["id"]}.png',
            "escudo_visita": tm["away"].get("logo") or MEDIA + f'teams/{tm["away"]["id"]}.png',
            "logo_liga": lg.get("logo") or logo_liga(lg["id"]),
            "estadio": (fx.get("venue") or {}).get("name") or "", "ciudad": (fx.get("venue") or {}).get("city") or ""}


def sin_analisis(p):
    return {k: v for k, v in p.items() if k not in CAMPOS_ANALISIS and k != "acierto"}


import zlib as _zlib
COPAS_IDS = {900000 + _zlib.crc32(b"turkish-cup") % 90000, 900000 + _zlib.crc32(b"greek-cup") % 90000, 143, 45, 48, 137, 81, 66, 241, 90, 1, 5, 547, 130, 73, 181, 185, 147, 199, 97, 526, 529, 543, 206, 96}   # copas nacionales (sin tabla propia)
LIGAS_T = {}              # se llena en main() con cargar_ligas()


def analizar(p, tablas, preds, presu):
    xg = goles_tabla(tablas.get(f'{p["liga_id"]}-{p["temporada"]}'), p["id_local"], p["id_visita"])
    if xg is None:
        xg = goles_ligas(LIGAS_T, p)         # tablas gratis: 0 consultas
    if xg is None and p["liga_id"] in COPAS_IDS:
        xg = goles_copa(LIGAS_T, p)          # copas: se usa el rendimiento de cada equipo en su liga
    consejo = ""
    if xg is None:
        fid = str(p["id"])
        if fid not in preds:
            if presu["pred"] <= 0:
                return None
            presu["pred"] -= 1
            pred = api("/predictions", fixture=p["id"])
            if pred:
                pc = pred[0]["predictions"]["percent"]
                xgp = goles_esperados(pred[0], porcentaje(pc.get("home")), porcentaje(pc.get("draw")),
                                      porcentaje(pc.get("away")))
                preds[fid] = {"xg": list(xgp), "consejo": pred[0]["predictions"].get("advice") or ""}
            else:
                preds[fid] = {"xg": None, "consejo": ""}
        if not preds[fid]["xg"]:
            return None
        xg, consejo = tuple(preds[fid]["xg"]), preds[fid]["consejo"]
    xl, xv, mk, marc = mercados(*xg)
    crudo = mk
    try:
        import forma_equipos
        mk, usado = forma_equipos.ajustar(mk, p["local"], p["visita"], p["liga_id"], p.get("fecha"), xg=(xl, xv), fn_mercados=mercados)
    except Exception:
        usado = False
    if not usado:
        crudo = None
    else:
        pass
    return {"mercados_modelo": crudo, "p1": round(mk["1"] * 100), "px": round(mk["X"] * 100), "p2": round(mk["2"] * 100),
            "xg_local": xl, "xg_visita": xv, "mercados": mk, "marcadores": marc,
            "pick": mejor_pick(mk, p["local"], p["visita"], p["liga"]), "consejo": consejo}


PAISES_RESPALDO = {"Scotland", "Thailand", "United Arab Emirates", "Saudi Arabia", "Egypt", "Turkey", "Türkiye", "Portugal",
                   "Colombia", "Brazil", "Argentina", "Mexico", "Netherlands", "Belgium", "Greece", "Japan", "South Korea",
                   "Australia", "Chile", "Uruguay", "Peru", "Ecuador", "Paraguay", "Bolivia", "Denmark", "Sweden", "Norway",
                   "Switzerland", "Austria", "Poland", "Czech Republic", "Croatia", "Israel", "Qatar", "China", "Indonesia"}


def destacados(partidos):
    con_pick = [p for p in partidos if p.get("pick") and p.get("principal") and p.get("estado_partido") in SIN_EMPEZAR]
    orden = sorted(con_pick, key=lambda p: -p["pick"].get("prob_aj", p["pick"]["prob"]))
    menor = False
    if not orden:
        # dia sin ligas principales: pick de respaldo entre partidos con tabla de ambos equipos (nunca se queda sin pick)
        def con_datos(p):
            a, b = p.get("stats_local") or {}, p.get("stats_visita") or {}
            return (a.get("pj") or 0) >= 8 and (b.get("pj") or 0) >= 8
        resp = [p for p in partidos if p.get("pick") and p.get("estado_partido") in SIN_EMPEZAR]
        buenos = [p for p in resp if con_datos(p) and p.get("pais") in PAISES_RESPALDO] or [p for p in resp if con_datos(p)] or resp
        orden = sorted(buenos, key=lambda p: -p["pick"].get("prob_aj", p["pick"]["prob"]))
        menor = bool(orden)
    pick_dia = None
    if orden:
        p = orden[0]
        pick_dia = dict(p["pick"], id=p["id"], partido=f'{p["local"]} vs {p["visita"]}', hora=p["hora"], liga=p["liga"])
        if menor:
            pick_dia["menor"] = True
    combinada = None
    if len(orden) >= 3:
        tres = orden[:3]
        prob = round(tres[0]["pick"]["prob"] * tres[1]["pick"]["prob"] * tres[2]["pick"]["prob"], 3)
        combinada = {"picks": [dict(p["pick"], id=p["id"], partido=f'{p["local"]} vs {p["visita"]}') for p in tres],
                     "prob": prob, "cuota": round(1 / prob, 2)}
    return pick_dia, combinada


def sin_repetidos(lista):
    """Un mismo partido (mismo id) puede llegar dos veces con horas distintas: se deja una sola copia.
    Gana la que ya empezo o termino; si ninguna, la de hora mas tarde (la reprogramada)."""
    mejor, orden = {}, []
    for p in lista:
        pid = p.get("id")
        if pid not in mejor:
            mejor[pid] = p
            orden.append(pid)
            continue
        o = mejor[pid]
        pe, oe = p.get("estado_partido") not in SIN_EMPEZAR, o.get("estado_partido") not in SIN_EMPEZAR
        if (pe, p.get("hora", "")) > (oe, o.get("hora", "")):
            mejor[pid] = p
    return [mejor[i] for i in orden]


def sin_picks_repetidos(picks):
    """Historial: un solo pick por (fecha, id). Se queda el ya resuelto; si hay varios, el de hora mas tarde."""
    mejor, orden = {}, []
    for h in picks:
        k = (h["fecha"], h["id"])
        if k not in mejor:
            mejor[k] = h
            orden.append(k)
            continue
        o = mejor[k]
        if ((h["estado"] != "pendiente"), h.get("hora", "")) > ((o["estado"] != "pendiente"), o.get("hora", "")):
            mejor[k] = h
    return [mejor[k] for k in orden]


def ids_descongelados():
    """Partidos cuyo pick se puede cambiar por un caso extraordinario (baja clave, etc.). Lista en descongelar.json."""
    try:
        return {str(x) for x in cargar("descongelar.json", [])}
    except Exception:
        return set()


def armar_dia(fecha, registros, anterior, tablas, preds, presu, es_hoy, ahora):
    libres = ids_descongelados()
    congelado = bool(anterior and (anterior.get("congelado") or anterior.get("partidos")))   # el pick de cada partido se fija la primera vez y ya no cambia
    previos = {p["id"]: p for p in (anterior or {}).get("partidos", [])}
    partidos = []
    registros = sin_repetidos(registros)
    for p in registros:
        enriquecer(p, LIGAS_T)
        viejo = previos.get(p["id"]) or {}
        for k in ("ss", "clima", "clima_aviso", "cuotas", "videos"):     # datos que pone en_vivo.py
            if k in viejo and k not in p:
                p[k] = viejo[k]
        if (p["principal"] or p.get("fuente") in ("espn", "ss")) and p.get("fuente") != "fd":    # los de football-data.org van sin pronostico
            viejo = previos.get(p["id"])
            if congelado and viejo and viejo.get("pick") and str(p["id"]) not in libres:
                for k in CAMPOS_ANALISIS:
                    if k in viejo: p[k] = viejo[k]
            else:
                if p.get("fuente") == "ss" and p.get("estado_partido") not in SIN_EMPEZAR:
                    partidos.append(p)       # ya empezo o termino: un pick de ahora seria con el resultado a la vista
                    continue
                try:
                    a = analizar(p, tablas, preds, presu)
                except ErrorAPI:
                    a = None
                if a:
                    if viejo and viejo.get("pick") and str(p["id"]) in libres and a.get("pick") and a["pick"].get("texto") != viejo["pick"].get("texto"):
                        p["pick_anterior"] = viejo["pick"].get("texto")      # el pick cambio por un caso extraordinario
                        p["pick_cambiado"] = True
                    p.update(a)
        partidos.append(p)
    importancia.poner(partidos)            # 'imp': que tan importante es el partido por el nivel de los equipos
    partidos.sort(key=lambda p: (p["hora"], not p["principal"]))
    ant_pd = (anterior or {}).get("pick_dia")
    ids_con_pick = {p["id"] for p in partidos if p.get("pick")}
    if congelado and ant_pd and ant_pd.get("id") in ids_con_pick and str(ant_pd.get("id")) not in libres:
        pick_dia, combinada = ant_pd, anterior.get("combinada")      # el pick del dia queda fijo
    elif congelado and not ant_pd and not any(p.get("pick") for p in partidos):
        pick_dia, combinada = None, anterior.get("combinada")
    else:
        pick_dia, combinada = destacados(partidos)
    return {"fecha": fecha, "estado": "hoy" if es_hoy else "proximo",
            "congelado": congelado or es_hoy,     # los picks de HOY quedan fijos desde la primera corrida
            "actualizado": ahora.strftime("%Y-%m-%d %H:%M"),
            "pick_dia": pick_dia, "combinada": combinada, "partidos": partidos}


def cerrar_dia(fecha, crudos, ahora):
    ant = cargar(ruta_dia(fecha), None)
    if not ant:
        return
    res = {f["fixture"]["id"]: f for f in crudos}
    g = pe = 0
    for p in ant["partidos"]:
        f = res.get(p["id"])
        if f:
            p["estado_partido"] = f["fixture"]["status"]["short"]
            p["goles_local"], p["goles_visita"] = f["goals"]["home"], f["goals"]["away"]
        if p.get("pick"):
            gl, gv = p.get("goles_local"), p.get("goles_visita")
            if p["estado_partido"] in TERMINADOS and gl is not None and gv is not None:
                p["acierto"] = gana(p["pick"]["mercado"], gl, gv)
                if p["acierto"]: g += 1
                else: pe += 1
            else:
                p["acierto"] = None
    por_id = {p["id"]: p for p in ant["partidos"]}
    if ant.get("pick_dia"):
        ant["pick_dia"]["acierto"] = por_id.get(ant["pick_dia"].get("id"), {}).get("acierto")
    if ant.get("combinada"):
        aciertos = [por_id.get(c.get("id"), {}).get("acierto") for c in ant["combinada"]["picks"]]
        ant["combinada"]["acierto"] = False if False in aciertos else (True if all(a is True for a in aciertos) else None)
    ant["estado"] = "cerrado"
    ant["resumen"] = {"ganados": g, "perdidos": pe}
    ant["actualizado"] = ahora.strftime("%Y-%m-%d %H:%M")
    guardar(ruta_dia(fecha), ant)
    print(f"Dia cerrado {fecha}: {g} ganados, {pe} perdidos")


# ---------- historial (pestana Aciertos) ----------
def revisar_historial(hist, hoy):
    limite = (datetime.strptime(hoy, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")  # el plan gratis solo deja ver desde ayer
    for h in hist["picks"]:
        if h["estado"] != "pendiente" or h["fecha"] >= hoy:
            continue
        if h["fecha"] < limite:
            h["estado"] = "anulado"     # nunca se pudo verificar
            continue
        try:
            res = {f["fixture"]["id"]: f for f in fixtures_de(h["fecha"])}
        except ErrorAPI:
            break
        f = res.get(h["id"])
        if not f:
            continue
        est = f["fixture"]["status"]["short"]
        if est in TERMINADOS and f["goals"]["home"] is not None:
            gl, gv = f["goals"]["home"], f["goals"]["away"]
            h["marcador"] = f"{gl}-{gv}"
            h["estado"] = "ganado" if gana(h["mercado"], gl, gv) else "perdido"
        elif est in ANULADOS:
            h["estado"] = "anulado"
    return hist


def resumir_historial(hist):
    cerrados = [h for h in hist["picks"] if h["estado"] in ("ganado", "perdido")]
    g = sum(1 for h in cerrados if h["estado"] == "ganado")
    hist["resumen"] = {"ganados": g, "perdidos": len(cerrados) - g,
                       "acierto": round(g / len(cerrados), 3) if cerrados else 0}
    hist["picks"] = sin_picks_repetidos(hist["picks"])[-1000:]
    return hist


# ---------- principal ----------
def main():
    ahora = datetime.now(BOGOTA)
    hoy = ahora.strftime("%Y-%m-%d")
    ayer = (ahora - timedelta(days=1)).strftime("%Y-%m-%d")
    fechas = [(ahora + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(DIAS_BARRA)]

    global LIGAS_T
    LIGAS_T = cargar_ligas()
    print(f"Tablas gratis disponibles: {len(LIGAS_T)} ligas")
    tablas = cargar("tablas.json", {})
    preds = cargar("predicciones.json", {})
    hist = cargar("historial.json", {"picks": [], "resumen": {}})
    presu = {"pred": MAX_PREDICCIONES}

    # 1. cerrar ayer (resultados para el calendario)
    crudos_ayer = []
    try:
        crudos_ayer = fixtures_de(ayer)
        cerrar_dia(ayer, crudos_ayer, ahora)
    except ErrorAPI as e:
        print("No se pudo cerrar ayer:", e)

    # 2. historial
    hist = revisar_historial(hist, hoy)
    global AUTO
    try:
        AUTO = autoanalisis(hist, ahora)
        try:
            import cerebro      # aprende de TODOS los partidos jugados desde que existe la app
            cerebro.construir(AUTO["salida"])
        except Exception as e:
            print("Aviso cerebro:", e)
        guardar("autoanalisis.json", AUTO["salida"])
        print("Autoanalisis:", " | ".join(AUTO["salida"]["consejos"]))
    except Exception as e:
        print("Aviso autoanalisis:", e)

    # 3. partidos de la barra: se pide HOY (refresco) y el DIA NUEVO (el ultimo que permite el plan).
    #    Los dias ya guardados en la nube no se vuelven a pedir.
    registros, anteriores = {}, {}
    for i, fecha in enumerate(fechas):
        ant = cargar(ruta_dia(fecha), None)
        if ant is not None and not ant.get("partidos") and i > 0:
            ant = None                       # archivo vacio de una corrida con error: se descarta
            if os.path.exists(ruta_dia(fecha)):
                os.remove(ruta_dia(fecha))
        anteriores[fecha] = ant
        pedir = i < PLAN_DIAS and (i == 0 or i == PLAN_DIAS - 1 or ant is None)
        if pedir:
            try:
                crudos = fixtures_de(fecha)
                estados = None if i == 0 else SIN_EMPEZAR
                registros[fecha] = [base(f) for f in crudos
                                    if estados is None or f["fixture"]["status"]["short"] in estados]
                continue
            except ErrorAPI as e:
                print("No se pudo pedir", fecha, e)
        if ant and not (i >= PLAN_DIAS and FD_TOKEN):
            registros[fecha] = [sin_analisis(p) for p in ant["partidos"]]

    # 3b. dias que API-Football gratis no deja pedir (3 a 6): football-data.org, 1 sola consulta.
    #     Se refrescan cada dia porque las ligas cambian horarios por la TV.
    lejanos = [f for i, f in enumerate(fechas) if i >= PLAN_DIAS]
    try:
        for fecha, lista in fd_partidos(lejanos).items():
            registros[fecha] = lista
            print(f"football-data.org {fecha}: {len(lista)} partidos")
    except Exception as e:
        print("Aviso football-data.org:", e)
        for i, fecha in enumerate(fechas):        # si falla, se dejan los datos que ya habia
            if i >= PLAN_DIAS and fecha not in registros and anteriores.get(fecha):
                registros[fecha] = [sin_analisis(p) for p in anteriores[fecha]["partidos"]]

    # 3c. respaldo: si API-Football no responde, los partidos de las ligas de ESPN se piden a ESPN
    if API_CAIDA:
        try:
            import fuente_espn
            from en_vivo import ESPN_LIGAS, parecido as par
            lista = fuente_espn.partidos(fechas, ESPN_LIGAS, LIGAS, logo_liga, set(LIGAS))
            for i, fecha in enumerate(fechas):
                actual = [x for x in registros.get(fecha, [])
                          if not (x.get("fuente") == "fd" and x.get("liga_id") in ESPN_LIGAS)]
                nuevos = 0
                for e in lista.get(fecha, []):
                    if i > 0 and e["estado_partido"] not in SIN_EMPEZAR:
                        continue
                    if any(x["liga_id"] == e["liga_id"] and par(x["local"], e["local"]) >= 0.7
                           and par(x["visita"], e["visita"]) >= 0.7 for x in actual):
                        continue
                    actual.append(e); nuevos += 1
                registros[fecha] = actual
                print(f"ESPN respaldo {fecha}: {nuevos} partidos nuevos, {len(actual)} en total")
        except Exception as e:
            print("Aviso respaldo ESPN:", e)

    # 3d. respaldo SportScore: ligas que ESPN no cubre (solo las que tienen tabla)
    if API_CAIDA:
        try:
            import fuente_ss
            from en_vivo import parecido as par
            lista, tablas_ss, mapa = fuente_ss.partidos(fechas)
            for i, fecha in enumerate(fechas):
                actual = registros.get(fecha, [])
                nuevos = 0
                for e in lista.get(fecha, []):
                    if i > 0 and e["estado_partido"] not in SIN_EMPEZAR:
                        continue
                    if any(x.get("hora") == e["hora"] and par(x["local"], e["local"]) >= 0.7
                           and par(x["visita"], e["visita"]) >= 0.7 for x in actual):
                        continue                  # ya viene de ESPN u otra fuente
                    actual.append(e); nuevos += 1
                registros[fecha] = actual
                print(f"SportScore respaldo {fecha}: {nuevos} partidos nuevos")
            if tablas_ss:
                guardar("tablas_ss.json", {"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "ligas": tablas_ss}, ascii_=True)
                prev = cargar("ss_ligas.json", {})
                prev.update(mapa)
                guardar("ss_ligas.json", prev)
                LIGAS_T = cargar_ligas()
                print(f"Tablas gratis disponibles: {len(LIGAS_T)} ligas")
        except Exception as e:
            print("Aviso respaldo SportScore:", e)

    # 4. tablas: solo ligas que jugaron ayer, que faltan o que estan viejas (prioridad: hoy primero)
    jugaron = {f'{f["league"]["id"]}-{f["league"]["season"]}' for f in crudos_ayer
               if f["league"]["id"] in LIGAS and f["fixture"]["status"]["short"] in TERMINADOS}
    pendientes = []
    for fecha in fechas:
        for p in registros.get(fecha, []):
            clave = f'{p["liga_id"]}-{p["temporada"]}'
            if p["principal"] and p.get("fuente") != "fd" and clave not in pendientes:
                if clave not in tablas or clave in jugaron or tabla_vieja(tablas[clave], hoy):
                    pendientes.append(clave)
    for clave in (pendientes if PEDIR_TABLAS else []):
        liga, temporada = clave.split("-")
        try:
            actualizar_tabla(tablas, int(liga), int(temporada), hoy)
        except SinCuota as e:
            print("Sin cuota para tablas:", e)
            break
        except Exception as e:
            print("Aviso tabla", clave, e)

    # 5. armar y guardar los 6 dias de la barra
    for i, fecha in enumerate(fechas):
        if fecha not in registros:
            continue
        dia = armar_dia(fecha, registros[fecha], anteriores[fecha], tablas, preds, presu, i == 0, ahora)
        guardar(ruta_dia(fecha), dia)
        n = sum(1 for p in dia["partidos"] if p.get("pick"))
        print(f"{fecha}: {len(dia['partidos'])} partidos, {n} con pronostico")

    # 6. picks de hoy al historial (congelados: solo se agregan una vez)
    dia_hoy = cargar(ruta_dia(hoy), None)
    if dia_hoy:
        ya = {(h["fecha"], h["id"]) for h in hist["picks"]}
        for p in dia_hoy["partidos"]:
            if p.get("pick") and (hoy, p["id"]) not in ya:
                hist["picks"].append({"fecha": hoy, "id": p["id"], "partido": f'{p["local"]} vs {p["visita"]}',
                                      "liga": p["liga"], "mercado": p["pick"]["mercado"],
                                      "texto": p["pick"]["texto"], "prob": p["pick"]["prob"],
                                      "hora": p.get("hora", ""), "estado": "pendiente"})
    hist = resumir_historial(hist)
    guardar("historial.json", hist, ascii_=True)

    # 7. limpiar dias viejos e indice
    corte = (ahora - timedelta(days=DIAS_GUARDAR)).strftime("%Y-%m-%d")
    pasados = []
    for ruta in glob.glob("dias/*.json"):
        f = os.path.basename(ruta)[:-5]
        if f < corte:
            os.remove(ruta)
        elif f < hoy:
            pasados.append(f)
    guardar("indice.json", {"hoy": hoy, "actualizado": ahora.strftime("%Y-%m-%d %H:%M"),
                            "barra": fechas,
                            "con_datos": [f for f in fechas if os.path.exists(ruta_dia(f))],
                            "calendario": sorted(pasados, reverse=True)})

    # 8. ligas.json ahora lo genera tablas.py (football-data.org + ESPN)

    # 9. compatibilidad con la version vieja de la app
    if dia_hoy:
        compat = {"fecha": hoy, "actualizado": dia_hoy["actualizado"], "pick_dia": dia_hoy["pick_dia"],
                  "combinada": dia_hoy["combinada"], "partidos": [p for p in dia_hoy["partidos"] if p.get("pick")]}
        guardar("hoy.json", compat, ascii_=True)
    prox = {}
    for fecha in fechas[1:]:
        d = cargar(ruta_dia(fecha), None)
        if d:
            prox[fecha] = [{k: p[k] for k in ("id", "liga", "hora", "local", "visita")}
                           for p in d["partidos"] if p["principal"]]
    guardar("proximos.json", {"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "dias": prox}, ascii_=True)

    # 10. memoria interna (se borran predicciones de partidos que ya no estan en la barra)
    vivos = {str(p["id"]) for fecha in fechas for p in (cargar(ruta_dia(fecha), {}) or {}).get("partidos", [])}
    guardar("predicciones.json", {k: v for k, v in preds.items() if k in vivos})
    guardar("tablas.json", tablas)
    try:
        importancia.poner_en_todos()
    except Exception as e:
        print("Aviso importancia:", e)
    print(f"Listo. Consultas usadas en esta corrida: {consultas}")


if __name__ == "__main__":
    main()
