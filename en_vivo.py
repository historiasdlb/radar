# Radar de Partidos - marcadores en vivo (ESPN)
# Corre cada 10 minutos. Usa la API publica de ESPN: gratis, sin key y sin gastar
# ninguna de las 100 consultas diarias de API-Football.
#
# Que hace:
#   1. Mira en dias/HOY.json que partidos de las ligas principales estan en juego.
#   2. Pide a ESPN el marcador de esas ligas (1 consulta por liga, solo las que juegan).
#   3. Empareja cada partido de ESPN con el nuestro por nombres de equipos y hora.
#   4. Escribe el marcador en dias/HOY.json (la app lo muestra sin cambios),
#      en en_vivo.json y marca los aciertos apenas termina cada partido.
#
# OJO: la API de ESPN no es oficial. Si un dia cambia, este script deja de encontrar
# partidos pero no dana nada: el robot de la manana igual cierra el dia con API-Football.
import json, os, re, unicodedata, urllib.request
from difflib import SequenceMatcher
from datetime import datetime, timedelta, timezone
from actualizar import gana, sin_picks_repetidos, sin_repetidos
from cuotas import cuotas
from extras import extras

ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/scoreboard?dates={}"
ESPN_RESUMEN = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/summary?event={}"

# estadisticas que se muestran en la app (nombre ESPN -> etiqueta)
STATS = [("possessionPct", "Posesión %"), ("totalShots", "Tiros"), ("shotsOnTarget", "Tiros al arco"),
         ("wonCorners", "Tiros de esquina"), ("foulsCommitted", "Faltas"), ("offsides", "Fueras de juego"),
         ("yellowCards", "Amarillas"), ("redCards", "Rojas"), ("saves", "Atajadas")]
BOGOTA = timezone(timedelta(hours=-5))
FINAL = ("FT", "AET", "PEN")
ANULADO = ("PST", "CANC", "ABD", "AWD", "WO")

# id de liga en API-Football -> codigo de ESPN
ESPN_LIGAS = {
    239: "col.1", 241: "col.copa", 13: "conmebol.libertadores", 11: "conmebol.sudamericana",
    262: "mex.1", 71: "bra.1", 128: "arg.1", 265: "chi.1", 281: "per.1", 242: "ecu.1",
    268: "uru.1", 250: "par.1", 299: "ven.1", 344: "bol.1", 253: "usa.1",
    39: "eng.1", 40: "eng.2", 140: "esp.1", 135: "ita.1", 78: "ger.1", 61: "fra.1",
    2: "uefa.champions", 3: "uefa.europa", 848: "uefa.europa.conf", 94: "por.1", 88: "ned.1",
    # ligas y copas completas en ESPN (probado desde GitHub Actions)
    41: "eng.3", 42: "eng.4", 45: "eng.fa", 48: "eng.league_cup", 143: "esp.copa_del_rey",
    137: "ita.coppa_italia", 81: "ger.dfb_pokal", 90: "ned.cup", 141: "esp.2", 136: "ita.2",
    79: "ger.2", 62: "fra.2", 89: "ned.2", 203: "tur.1", 179: "sco.1", 307: "ksa.1",
    144: "bel.1", 98: "jpn.1", 129: "arg.2", 547: "ita.super_cup",
    130: "arg.copa", 73: "bra.copa_do_brazil", 185: "sco.cis", 181: "sco.tennents",
    526: "fra.super_cup", 529: "ger.super_cup",
}
RUIDO = {"fc", "cf", "cd", "sc", "ac", "afc", "club", "de", "deportivo", "atletico", "the",
         "ca", "cs", "sd", "ud", "rc", "fk", "sk", "ss", "us", "as", "if", "bk", "real", "sporting"}


def cargar(nombre, defecto):
    try:
        with open(nombre, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def guardar(nombre, datos, ascii_=True, indent=None):
    if nombre == "historial.json" and isinstance(datos, dict):
        import aciertos_dias; datos = aciertos_dias.registrar(datos)
    tmp = nombre + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=ascii_, indent=indent, separators=None if indent else (",", ":"))
    os.replace(tmp, nombre)


def limpiar(nombre):
    s = unicodedata.normalize("NFKD", nombre or "").encode("ascii", "ignore").decode().lower()
    palabras = [w for w in re.split(r"[^a-z0-9]+", s) if w]
    utiles = [w for w in palabras if w not in RUIDO]
    return " ".join(utiles or palabras)


def parecido(a, b):
    a, b = limpiar(a), limpiar(b)
    if not a or not b:
        return 0.0
    if a == b or a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def estado_espn(ev):
    st = (ev.get("status") or {}).get("type") or {}
    nombre, fase = st.get("name", ""), st.get("state", "")
    reloj = (ev.get("status") or {}).get("displayClock", "") or ""
    minuto = None
    m = re.match(r"(\d+)", reloj)
    if m:
        minuto = int(m.group(1))
    if "POSTPONED" in nombre: return "PST", None
    if "CANCELED" in nombre or "CANCELLED" in nombre: return "CANC", None
    if "ABANDONED" in nombre: return "ABD", None
    if fase == "post":
        if "PEN" in nombre: return "PEN", 120
        if "AET" in nombre: return "AET", 120
        return "FT", 90
    if fase == "in":
        if "HALFTIME" in nombre: return "HT", 45
        return "LIVE", minuto
    return "NS", None


# ---------- estadisticas y goleadores (ESPN, gratis) ----------
def _num(v):
    v = str(v if v is not None else "").replace("%", "").strip()
    try:
        f = float(v)
        return str(int(f)) if f == int(f) else str(round(f, 1))
    except ValueError:
        return ""


def stats_de(lista):
    """[{name, displayValue}] -> {name: valor}"""
    out = {}
    for st in lista or []:
        if isinstance(st, dict) and st.get("name"):
            val = _num(st.get("displayValue", st.get("value")))
            if val != "":
                out[st["name"]] = val
    return out


def tabla_stats(sl, sv):
    filas = []
    for clave, etiqueta in STATS:
        if clave in sl or clave in sv:
            filas.append({"nombre": etiqueta, "l": sl.get(clave, "0"), "v": sv.get(clave, "0")})
    return filas


def tipo_evento(d, texto=""):
    t = (texto or "").lower()
    t = t.replace("-", " ")
    if d.get("ownGoal") or "own goal" in t: return "autogol"
    if "missed" in t or "saved" in t: return ""
    if d.get("scoringPlay") or "goal" in t or "penalty   scored" in t or "penalty scored" in t:
        return "penal" if (d.get("penaltyKick") or "penalty" in t) else "gol"
    if d.get("redCard") or "red card" in t: return "roja"
    if d.get("yellowCard") or "yellow card" in t: return "amarilla"
    return ""


def eventos_scoreboard(comp, id_local):
    salida = []
    for d in comp.get("details") or []:
        if d.get("shootout"):
            continue
        tipo = tipo_evento(d, ((d.get("type") or {}).get("text") or ""))
        if not tipo:
            continue
        atletas = d.get("athletesInvolved") or []
        jugador = (atletas[0].get("displayName") or atletas[0].get("shortName") or "") if atletas else ""
        equipo = str((d.get("team") or {}).get("id", ""))
        salida.append({"min": (d.get("clock") or {}).get("displayValue", ""), "tipo": tipo,
                       "lado": "L" if equipo == id_local else "V", "jugador": jugador or ""})
    return salida


def detalle_scoreboard(comp, casa, fuera):
    id_local = str((casa.get("team") or {}).get("id", ""))
    return {"eventos": eventos_scoreboard(comp, id_local),
            "stats": tabla_stats(stats_de(casa.get("statistics")), stats_de(fuera.get("statistics")))}


def detalle_resumen(codigo, evento_id):
    """Plan B cuando el scoreboard no trae estadisticas: endpoint summary (1 llamada por partido)."""
    req = urllib.request.Request(ESPN_RESUMEN.format(codigo, evento_id), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        js = json.loads(r.read().decode("utf-8"))
    comp = ((js.get("header") or {}).get("competitions") or [{}])[0]
    lado = {str((c.get("team") or {}).get("id", "")): c.get("homeAway") for c in comp.get("competitors") or []}
    sl, sv = {}, {}
    for t in (js.get("boxscore") or {}).get("teams") or []:
        st = stats_de(t.get("statistics"))
        if lado.get(str((t.get("team") or {}).get("id", ""))) == "away" or t.get("homeAway") == "away":
            sv = st
        else:
            sl = st
    eventos = []
    for k in js.get("keyEvents") or []:
        ty = k.get("type") or {}
        tipo = tipo_evento({"scoringPlay": k.get("scoringPlay")}, (ty.get("type") or "") + " " + (ty.get("text") or ""))
        if not tipo or k.get("shootout"):
            continue
        part = k.get("participants") or []
        jugador = ((part[0].get("athlete") or {}).get("displayName", "")) if part else ""
        equipo = str((k.get("team") or {}).get("id", ""))
        eventos.append({"min": (k.get("clock") or {}).get("displayValue", ""), "tipo": tipo,
                        "lado": "V" if lado.get(equipo) == "away" else "L", "jugador": jugador})
    return {"eventos": eventos, "stats": tabla_stats(sl, sv)}


def remates_resumen(codigo, evento_id):
    """Remates por jugador (summary de ESPN): {'L': [[nombre, al_arco, tiros]], 'V': [...]} solo con quien tiro al arco."""
    req = urllib.request.Request(ESPN_RESUMEN.format(codigo, evento_id), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        js = json.loads(r.read().decode("utf-8"))
    rem = {"L": [], "V": []}
    visto = False
    for ro in js.get("rosters") or []:
        lado = "V" if ro.get("homeAway") == "away" else "L"
        for x in ro.get("roster") or []:
            st = {s.get("name"): s.get("value") for s in (x.get("stats") or []) if isinstance(s, dict)}
            if "shotsOnTarget" in st or "totalShots" in st:
                visto = True
            try:
                a = int(float(st.get("shotsOnTarget") or 0))
                t = int(float(st.get("totalShots") or 0))
            except Exception:
                continue
            nombre = (x.get("athlete") or {}).get("displayName", "")
            if a > 0 and nombre:
                rem[lado].append([nombre, a, max(t, a)])
    for k in rem:
        rem[k].sort(key=lambda z: (-z[1], -z[2]))
    return rem, visto


def _remates_dia(dia, maximo):
    """Agrega 'remates' al detalle de los partidos terminados de ESPN. Devuelve cuantos cambiaron."""
    n = 0
    for p in dia.get("partidos", []):
        if n >= maximo:
            break
        det = p.get("detalle")
        esp = p.get("espn")
        vivo = p.get("estado_partido") == "LIVE"
        if not isinstance(det, dict) or not esp:
            continue
        if vivo:
            pass                                   # en vivo: se refresca en cada corrida
        elif p.get("estado_partido") not in FINAL or "remates" in det or p.get("rem_int", 0) >= 3:
            continue
        try:
            rem, visto = remates_resumen(esp["liga"], esp["id"])
        except Exception as ex:
            p["rem_int"] = p.get("rem_int", 0) + 1
            print("Aviso remates", esp, ex)
            n += 1
            continue
        if vivo:
            det["remates"] = rem
        elif rem["L"] or rem["V"]:
            det["remates"] = rem
        else:
            p["rem_int"] = p.get("rem_int", 0) + 1
            if p["rem_int"] >= 3 or visto:        # sin remates al arco (0-0 o sin datos): no volver a preguntar
                det["remates"] = rem
        n += 1
    return n


def agregar_remates(dia, ahora):
    """Quien remata al arco: hoy y ayer. Maximo 25 consultas a ESPN por corrida."""
    total = _remates_dia(dia, 25)
    ayer = (ahora - timedelta(days=1)).strftime("%Y-%m-%d")
    ruta = f"dias/{ayer}.json"
    d2 = cargar(ruta, None)
    if d2 and total < 25:
        c = _remates_dia(d2, 25 - total)
        if c:
            guardar(ruta, d2, ascii_=False)
    if total:
        print(f"Remates: {total} partidos revisados hoy")
    return total


def pedir_liga(codigo, fechas):
    eventos = []
    for f in fechas:
        req = urllib.request.Request(ESPN.format(codigo, f), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            eventos += json.loads(r.read().decode("utf-8")).get("events", [])
    salida = []
    for ev in eventos:
        try:
            comp = ev["competitions"][0]
            equipos = {c["homeAway"]: c for c in comp["competitors"]}
            casa, fuera = equipos["home"], equipos["away"]
            inicio = datetime.strptime(ev["date"][:16], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
            est, minuto = estado_espn(ev)
            gl = int(casa["score"]) if est != "NS" and str(casa.get("score", "")).isdigit() else None
            gv = int(fuera["score"]) if est != "NS" and str(fuera.get("score", "")).isdigit() else None
            nombres = lambda c: [c["team"].get(k, "") for k in ("displayName", "shortDisplayName", "name") if c["team"].get(k)]
            try:
                detalle = detalle_scoreboard(comp, casa, fuera)
            except Exception:
                detalle = {"eventos": [], "stats": []}
            salida.append({"inicio": inicio, "local": nombres(casa), "visita": nombres(fuera),
                           "estado": est, "minuto": minuto, "gl": gl, "gv": gv,
                           "espn_id": ev.get("id"), "detalle": detalle})
        except Exception:
            continue
    return salida


def emparejar(p, inicio, eventos):
    mejor, puntos = None, 0.0
    for e in eventos:
        if abs((e["inicio"] - inicio).total_seconds()) > 3 * 3600:
            continue
        a = max(parecido(p["local"], n) for n in e["local"])
        b = max(parecido(p["visita"], n) for n in e["visita"])
        total = (a + b) / 2
        if min(a, b) >= 0.45 and total > puntos:
            mejor, puntos = e, total
    return mejor if puntos >= 0.7 else None


def marcar_dia(dia, ruta_dia):
    """Pone acierto (✅/❌) en los picks de HOY que ya terminaron y aun no lo tienen."""
    cambio = False
    for p in dia["partidos"]:
        if p.get("pick") and p.get("acierto") is None and p.get("estado_partido") in FINAL \
                and p.get("goles_local") is not None:
            p["acierto"] = gana(p["pick"]["mercado"], p["goles_local"], p["goles_visita"])
            cambio = True
    if cambio:
        por_id = {p["id"]: p for p in dia["partidos"]}
        if dia.get("pick_dia"):
            dia["pick_dia"]["acierto"] = por_id.get(dia["pick_dia"].get("id"), {}).get("acierto")
        if dia.get("combinada"):
            ac = [por_id.get(c.get("id"), {}).get("acierto") for c in dia["combinada"]["picks"]]
            dia["combinada"]["acierto"] = False if False in ac else (True if all(a is True for a in ac) else None)
        guardar(ruta_dia, dia, ascii_=False)


def cerrar_historial(dia, hoy):
    """Marca ganado/perdido en la pestana Aciertos los picks de HOY que ya terminaron."""
    por_id = {p["id"]: p for p in dia["partidos"]}
    hist = cargar("historial.json", {"picks": [], "resumen": {}})
    cambio = False
    for h in hist["picks"]:
        if h["estado"] != "pendiente" or h["fecha"] != hoy:
            continue
        p = por_id.get(h["id"])
        if not p:
            continue
        if p.get("estado_partido") in FINAL and p.get("goles_local") is not None:
            h["marcador"] = f'{p["goles_local"]}-{p["goles_visita"]}'
            h["estado"] = "ganado" if gana(h["mercado"], p["goles_local"], p["goles_visita"]) else "perdido"
            cambio = True
        elif p.get("estado_partido") in ANULADO:
            h["estado"] = "anulado"
            cambio = True
    if cambio:
        cerrados = [h for h in hist["picks"] if h["estado"] in ("ganado", "perdido")]
        g = sum(1 for h in cerrados if h["estado"] == "ganado")
        hist["resumen"] = {"ganados": g, "perdidos": len(cerrados) - g,
                           "acierto": round(g / len(cerrados), 3) if cerrados else 0}
        hist["picks"] = sin_picks_repetidos(hist["picks"]); guardar("historial.json", hist)
        print("Aciertos actualizados en historial.json")


# ---------- marcadores de las ligas que ESPN no cubre (API-Football, 1 consulta trae todo el dia) ----------
SS_CUBRE = set()           # partidos que SportScore ya sigue: no se gasta cuota de las otras en ellos
API_FUTBOL = "https://v3.football.api-sports.io/fixtures"
API_TOPE_DIA = 85          # maximo al dia desde aqui (el plan gratis da 100 y el robot diario usa unas 10)
API_RESERVA = 12           # nunca se baja de esto: queda para el robot de medianoche
API_MIN_MIN = 5            # lo mas seguido que se pregunta (si hay cuota de sobra)
API_MAX_MIN = 20           # lo mas espaciado (si queda poca cuota)
API_HORAS_ATRAS = 6        # se sigue preguntando por partidos que empezaron hasta hace 6 h
EN_JUEGO_API = ("1H", "HT", "2H", "ET", "BT", "P", "LIVE", "INT", "SUSP")


def api_futbol(dia, vivo, ahora):
    """Pone estado y goles a los partidos que no salen en ESPN. Devuelve cuantos cambiaron."""
    key = os.environ.get("API_KEY", "")
    if not key:
        return 0
    hoy = ahora.strftime("%Y-%m-%d")
    pendientes, viejos = [], []
    for p in dia["partidos"]:
        if p.get("estado_partido") in FINAL or p.get("estado_partido") in ANULADO:
            continue
        if p.get("espn") or ESPN_LIGAS.get(p.get("liga_id")) or p.get("id") in SS_CUBRE:
            continue                                  # de esos se encarga ESPN
        try:
            inicio = datetime.strptime(hoy + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
        except Exception:
            continue
        if inicio <= ahora <= inicio + timedelta(hours=API_HORAS_ATRAS):
            pendientes.append(p)
        elif inicio + timedelta(hours=API_HORAS_ATRAS) < ahora <= inicio + timedelta(hours=30):
            viejos.append(p)                          # se quedaron sin resultado: se recuperan con la misma consulta
    if not pendientes and not viejos:
        return 0
    if 23 <= ahora.hour or ahora.hour < 1:          # se deja libre la cuota para el robot de medianoche
        return 0
    ctl = vivo.get("api") or {}
    dia_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if ctl.get("dia") != dia_utc:
        ctl = {"dia": dia_utc, "usadas": 0, "ultima": ""}
    try:
        ultima = datetime.fromisoformat(ctl["ultima"]) if ctl.get("ultima") else None
    except Exception:
        ultima = None
    # la cuota que queda se reparte en lo que falta del dia: con mucha cuota se pregunta seguido
    libres = API_TOPE_DIA - ctl["usadas"]
    if str(ctl.get("quedan", "")).isdigit():
        libres = min(libres, int(ctl["quedan"]) - API_RESERVA)
    if libres <= 0:
        # el dato de "quedan" puede ser viejo (la cuota se renueva a medianoche UTC): una consulta de prueba cada 90 min
        if ultima and ahora - ultima >= timedelta(minutes=90):
            libres = 1
        else:
            print("API-Football: tope del dia alcanzado")
            return 0
    if not pendientes and ultima and ahora - ultima < timedelta(minutes=60):
        return 0                                      # solo hay partidos viejos por recuperar: con calma
    fin_dia = ahora.replace(hour=23, minute=0, second=0, microsecond=0)
    minutos_restantes = max(30, (fin_dia - ahora).total_seconds() / 60)
    cada = min(API_MAX_MIN, max(API_MIN_MIN, minutos_restantes / libres))
    if ultima and ahora - ultima < timedelta(minutes=cada - 1):
        print(f"API-Football: siguiente consulta en {cada:.0f} min (quedan {libres} para hoy)")
        return 0
    try:
        req = urllib.request.Request(f"{API_FUTBOL}?date={hoy}&timezone=America/Bogota",
                                     headers={"x-apisports-key": key})
        ctl["usadas"] += 1
        ctl["ultima"] = ahora.isoformat()
        vivo["api"] = ctl
        with urllib.request.urlopen(req, timeout=30) as r:
            quedan = r.headers.get("x-ratelimit-requests-remaining")
            datos = json.loads(r.read().decode("utf-8"))
        if quedan is not None and quedan.isdigit():
            ctl["quedan"] = int(quedan)
        if datos.get("errors"):
            print("API-Football:", datos["errors"])
            return 0
    except Exception as e:
        print("Aviso API-Football", e)
        return 0
    por_id = {f["fixture"]["id"]: f for f in datos.get("response", [])}
    cambios = 0
    for p in pendientes + viejos:
        f = por_id.get(p.get("id"))
        if not f:
            continue
        est = f["fixture"]["status"]["short"]
        gl, gv = f["goals"]["home"], f["goals"]["away"]
        if est in ("NS", "TBD") or (est == p.get("estado_partido") and gl == p.get("goles_local")
                                    and gv == p.get("goles_visita")):
            continue
        p["estado_partido"] = "LIVE" if est in EN_JUEGO_API and est != "HT" else est
        p["minuto"] = f["fixture"]["status"].get("elapsed")
        p["goles_local"], p["goles_visita"] = gl, gv
        if p.get("pick") and est in FINAL and gl is not None:
            p["acierto"] = gana(p["pick"]["mercado"], gl, gv)
        vivo["partidos"][str(p["id"])] = {"estado": p["estado_partido"], "minuto": p["minuto"], "gl": gl, "gv": gv}
        cambios += 1
    print(f"API-Football: {cambios} marcadores de otras ligas (quedan {quedan} consultas hoy)")
    return cambios


# ---------- segunda fuente: Highlightly (100 consultas/dia gratis, datos cada minuto) ----------
HL_URL = "https://soccer.highlightly.net/matches"
HL_RESERVA = 3                 # se deja un poquito de margen
HL_VIDEOS = 25                 # consultas del dia guardadas para buscar videos de goles
HL_VIDEOS_CADA = 180           # minutos entre busquedas de videos de hoy
HL_ESTADOS = {
    "First half": "LIVE", "Second half": "LIVE", "Extra time": "LIVE", "Break time": "LIVE",
    "Penalties": "LIVE", "In progress": "LIVE", "Half time": "HT",
    "Finished": "FT", "Finished after penalties": "PEN", "Finished after extra time": "AET",
    "Postponed": "PST", "Cancelled": "CANC", "Abandoned": "ABD", "Awarded": "AWD",
}


def highlightly(dia, vivo, ahora):
    """Igual que api_futbol pero con Highlightly, con su propia cuota. Devuelve cuantos cambiaron."""
    key = os.environ.get("HL_KEY", "")
    if not key:
        return 0
    hoy = ahora.strftime("%Y-%m-%d")
    pendientes = []
    for p in dia["partidos"]:
        if p.get("estado_partido") in FINAL or p.get("estado_partido") in ANULADO:
            continue
        if p.get("espn") or ESPN_LIGAS.get(p.get("liga_id")) or p.get("id") in SS_CUBRE:
            continue
        try:
            inicio = datetime.strptime(hoy + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
        except Exception:
            continue
        if inicio <= ahora <= inicio + timedelta(hours=API_HORAS_ATRAS):
            pendientes.append((p, inicio))
    if not pendientes:
        return 0
    ctl = vivo.get("hl") or {}
    dia_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if ctl.get("dia") != dia_utc:
        ctl = {"dia": dia_utc, "usadas": 0, "ultima": "", "paginas": 3}
    libres = 100 - HL_RESERVA - HL_VIDEOS - ctl["usadas"]
    if str(ctl.get("quedan", "")).isdigit():
        libres = min(libres, int(ctl["quedan"]) - HL_RESERVA - HL_VIDEOS)
    paginas = max(1, int(ctl.get("paginas", 3)))
    vueltas = libres // paginas                     # cuantas veces mas se puede bajar el dia completo
    if vueltas <= 0:
        print("Highlightly: tope del dia alcanzado")
        return 0
    fin_dia = ahora.replace(hour=23, minute=0, second=0, microsecond=0)
    minutos_restantes = max(30, (fin_dia - ahora).total_seconds() / 60)
    cada = min(API_MAX_MIN, max(API_MIN_MIN, minutos_restantes / vueltas))
    try:
        ultima = datetime.fromisoformat(ctl["ultima"]) if ctl.get("ultima") else None
    except Exception:
        ultima = None
    if ultima and ahora - ultima < timedelta(minutes=cada - 1):
        print(f"Highlightly: siguiente consulta en {cada:.0f} min")
        return 0
    partidos, offset, total = [], 0, None
    ctl["ultima"] = ahora.isoformat()
    vivo["hl"] = ctl
    try:
        while total is None or offset < total:
            req = urllib.request.Request(f"{HL_URL}?date={hoy}&timezone=America/Bogota&limit=100&offset={offset}",
                                         headers={"x-rapidapi-key": key, "User-Agent": "RadarDePartidos"})
            ctl["usadas"] += 1
            with urllib.request.urlopen(req, timeout=40) as r:
                quedan = r.headers.get("x-ratelimit-requests-remaining")
                datos = json.loads(r.read().decode("utf-8"))
            if quedan and quedan.isdigit():
                ctl["quedan"] = int(quedan)
            lote = datos.get("data") or []
            partidos += lote
            total = (datos.get("pagination") or {}).get("totalCount", 0)
            if not lote or ctl.get("quedan", 99) <= HL_RESERVA:
                break
            offset += 100
        ctl["paginas"] = max(1, -(-(total or 0) // 100))
    except Exception as e:
        print("Aviso Highlightly", e)
        if not partidos:
            return 0

    cambios = 0
    for p, inicio in pendientes:
        mejor, nota = None, 0
        for m in partidos:
            try:
                ini = datetime.fromisoformat(m["date"].replace("Z", "+00:00"))
            except Exception:
                continue
            if abs((ini - inicio).total_seconds()) > 1800:
                continue
            n = min(parecido(p.get("local"), m["homeTeam"]["name"]), parecido(p.get("visita"), m["awayTeam"]["name"]))
            if n > nota:
                mejor, nota = m, n
        if not mejor or nota < 0.6:
            continue
        st = mejor.get("state") or {}
        est = HL_ESTADOS.get(st.get("description"))
        if not est:
            continue                                  # todavia no empieza
        gl = gv = None
        try:
            gl, gv = [int(x) for x in ((st.get("score") or {}).get("current") or "").split("-")]
        except Exception:
            pass
        minuto = st.get("clock")
        if est == p.get("estado_partido") and gl == p.get("goles_local") and gv == p.get("goles_visita") \
                and minuto == p.get("minuto"):
            continue
        p["estado_partido"] = est
        if minuto is not None:
            p["minuto"] = minuto
        if gl is not None:
            p["goles_local"], p["goles_visita"] = gl, gv
        if p.get("pick") and est in FINAL and gl is not None:
            p["acierto"] = gana(p["pick"]["mercado"], gl, gv)
        vivo["partidos"][str(p["id"])] = {"estado": est, "minuto": p.get("minuto"), "gl": gl, "gv": gv}
        cambios += 1
    print(f"Highlightly: {cambios} marcadores ({len(partidos)} partidos leidos, quedan {ctl.get('quedan')} consultas)")
    return cambios


SS_URL = "https://sportscore.com/api/v1/fixtures/"   # gratis, sin clave (pide el enlace "Powered by SportScore" en la app)


def _ss_estado(m):
    st, tx = (m.get("status") or "").lower(), (m.get("status_text") or "").lower()
    if "postpon" in tx: return "PST"
    if "cancel" in tx: return "CANC"
    if "abandon" in tx or "interrupt" in tx: return "ABD"
    if st == "live":
        return "HT" if ("half-time" in tx or "halftime" in tx or "half time" in tx or tx == "ht") else "LIVE"
    if st == "finished":
        if "pen" in tx: return "PEN"
        if "extra" in tx or "aet" in tx: return "AET"
        return "FT"
    return None


def sportscore(dia, vivo, ahora):
    """Tercera fuente: SportScore (sin cuota diaria fija). Una consulta de los que estan en vivo
    y, si hace falta cerrar partidos, otra de los terminados del dia. Devuelve cuantos cambiaron."""
    hoy = ahora.strftime("%Y-%m-%d")
    pendientes = []
    for p in dia["partidos"]:
        if p.get("estado_partido") in FINAL or p.get("estado_partido") in ANULADO:
            continue
        if p.get("espn") or ESPN_LIGAS.get(p.get("liga_id")) or p.get("id") in SS_CUBRE:
            continue
        try:
            inicio = datetime.strptime(hoy + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
        except Exception:
            continue
        if inicio <= ahora <= inicio + timedelta(hours=API_HORAS_ATRAS):
            pendientes.append((p, inicio))
    if not pendientes:
        return 0
    consultas = ["status=live"]
    fechas = sorted({(i + timedelta(minutes=85)).astimezone(timezone.utc).strftime("%Y-%m-%d")
                     for p, i in pendientes if ahora - i > timedelta(minutes=85)})
    consultas += [f"status=finished&date={f}" for f in fechas]
    partidos = []
    for q in consultas:
        try:
            req = urllib.request.Request(f"{SS_URL}?sport=football&limit=200&{q}",
                                         headers={"User-Agent": "Mozilla/5.0 RadarDePartidos"})
            with urllib.request.urlopen(req, timeout=40) as r:
                partidos += json.loads(r.read().decode("utf-8")).get("matches") or []
        except Exception as e:
            print("Aviso SportScore", q, e)
    if not partidos:
        return 0
    vivo["ss"] = {"ultima": ahora.isoformat(), "leidos": len(partidos)}

    cambios = 0
    for p, inicio in pendientes:
        mejor, nota = None, 0
        for m in partidos:
            try:
                ini = datetime.fromisoformat(m["time"].replace("Z", "+00:00"))
            except Exception:
                continue
            if abs((ini - inicio).total_seconds()) > 1800:
                continue
            n = min(parecido(p.get("local"), m.get("home")), parecido(p.get("visita"), m.get("away")))
            if n > nota:
                mejor, nota = m, n
        if not mejor or nota < 0.6:
            continue
        est = _ss_estado(mejor)
        if not est:
            continue
        SS_CUBRE.add(p.get("id"))
        gl = gv = None
        try:
            gl, gv = int(mejor["home_score"]), int(mejor["away_score"])
        except Exception:
            pass
        tx = (mejor.get("status_text") or "").lower()
        if "pen" in tx or str(mejor.get("live_minute") or "").lower().startswith("p"):
            print("SportScore penales:", json.dumps(mejor, ensure_ascii=False)[:600])      # para ver como llega el dato
        # la tanda de penales no son goles del partido: si el marcador salta 4+ goles de golpe, se ignora
        if gl is not None and p.get("goles_local") is not None and p.get("goles_visita") is not None \
                and (gl + gv) - (p["goles_local"] + p["goles_visita"]) >= 4:
            gl, gv = p["goles_local"], p["goles_visita"]
        minuto = mejor.get("live_minute") if est == "LIVE" else None
        if isinstance(minuto, str) and minuto.isdigit():
            minuto = int(minuto)
        if est == p.get("estado_partido") and gl == p.get("goles_local") and gv == p.get("goles_visita") \
                and (minuto is None or minuto == p.get("minuto")):
            continue
        p["estado_partido"] = est
        if minuto is not None:
            p["minuto"] = minuto
        if gl is not None:
            p["goles_local"], p["goles_visita"] = gl, gv
        if p.get("pick") and est in FINAL and gl is not None:
            p["acierto"] = gana(p["pick"]["mercado"], gl, gv)
        vivo["partidos"][str(p["id"])] = {"estado": est, "minuto": p.get("minuto"), "gl": gl, "gv": gv}
        cambios += 1
    print(f"SportScore: {cambios} marcadores ({len(partidos)} partidos leidos)")
    return cambios


def _hl_ctl(vivo):
    ctl = vivo.get("hl") or {}
    dia_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if ctl.get("dia") != dia_utc:
        ctl = {"dia": dia_utc, "usadas": 0, "ultima": "", "paginas": 3}
    vivo["hl"] = ctl
    return ctl


def _bajar_videos(fecha, ctl, key):
    """Todos los videos de una fecha (paginas de 40). Solo YouTube o verificados."""
    vids, offset, total = [], 0, None
    while (total is None or offset < total) and offset < 160:
        if str(ctl.get("quedan", "")).isdigit() and int(ctl["quedan"]) <= HL_RESERVA:
            break
        req = urllib.request.Request(f"https://soccer.highlightly.net/highlights?date={fecha}&timezone=America/Bogota&limit=40&offset={offset}",
                                     headers={"x-rapidapi-key": key, "User-Agent": "RadarDePartidos"})
        ctl["usadas"] = ctl.get("usadas", 0) + 1
        with urllib.request.urlopen(req, timeout=40) as r:
            quedan = r.headers.get("x-ratelimit-requests-remaining")
            datos = json.loads(r.read().decode("utf-8"))
        if quedan and quedan.isdigit():
            ctl["quedan"] = int(quedan)
        lote = datos.get("data") or []
        vids += lote
        total = (datos.get("pagination") or {}).get("totalCount", 0)
        if not lote:
            break
        offset += 40
    buenos = []
    for x in vids:
        url = x.get("url") or ""
        if not url.startswith("https://"):
            continue
        if x.get("type") != "VERIFIED" and "youtube.com" not in url and "youtu.be" not in url:
            continue
        buenos.append(x)
    return buenos


def _poner_videos(partidos, fecha, vids):
    cambios = 0
    for p in partidos:
        if p.get("estado_partido") not in FINAL or p.get("videos"):
            continue
        try:
            inicio = datetime.strptime(fecha + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
        except Exception:
            continue
        lista = []
        for x in vids:
            m = x.get("match") or {}
            try:
                ini = datetime.fromisoformat(m["date"].replace("Z", "+00:00"))
            except Exception:
                continue
            if abs((ini - inicio).total_seconds()) > 5400:
                continue
            n = min(parecido(p.get("local"), (m.get("homeTeam") or {}).get("name")),
                    parecido(p.get("visita"), (m.get("awayTeam") or {}).get("name")))
            if n >= 0.6:
                lista.append(x)
        if not lista:
            continue
        lista.sort(key=lambda x: (x.get("category") != "match-highlights", x.get("type") != "VERIFIED"))
        p["videos"] = [{"titulo": x.get("title") or "Ver video", "url": x["url"], "canal": x.get("channel") or ""}
                       for x in lista[:3]]
        cambios += 1
    return cambios


def videos(dia, vivo, ahora):
    """Videos de goles/resumen de Highlightly para los partidos terminados de hoy (cada 3 h)
    y de ayer (una vez al dia, que es cuando ya estan casi todos). Devuelve cuantos de HOY cambiaron."""
    key = os.environ.get("HL_KEY", "")
    if not key:
        return 0
    ctl = _hl_ctl(vivo)
    vc = vivo.get("videos") or {}
    vivo["videos"] = vc
    hoy = ahora.strftime("%Y-%m-%d")
    ayer = (ahora - timedelta(days=1)).strftime("%Y-%m-%d")
    cambios = 0
    try:
        if not vc.get("ayer") and ahora.hour >= 6:
            ruta = f"dias/{ayer}.json"
            d_ayer = cargar(ruta, None)
            vc["ayer"] = True
            if d_ayer and any(p.get("estado_partido") in FINAL and not p.get("videos") for p in d_ayer.get("partidos", [])):
                n = _poner_videos(d_ayer["partidos"], ayer, _bajar_videos(ayer, ctl, key))
                if n:
                    guardar(ruta, d_ayer, ascii_=False)
                print(f"Videos de ayer: {n} partidos")
        try:
            ult = datetime.fromisoformat(vc["hoy"]) if vc.get("hoy") else None
        except Exception:
            ult = None
        faltan = [p for p in dia["partidos"] if p.get("estado_partido") in FINAL and not p.get("videos")]
        if faltan and (not ult or ahora - ult >= timedelta(minutes=HL_VIDEOS_CADA)):
            vc["hoy"] = ahora.isoformat()
            cambios = _poner_videos(dia["partidos"], hoy, _bajar_videos(hoy, ctl, key))
            print(f"Videos de hoy: {cambios} partidos (quedan {ctl.get('quedan')} consultas)")
    except Exception as e:
        print("Aviso videos", e)
    return cambios


def cerrar_atascados(dia, hoy, ahora):
    """Un partido no dura mas de ~4 h 30 min (con prorroga y penales). Si sigue 'en vivo' pasado ese tiempo,
    es que ninguna fuente lo volvio a reportar: se cierra con el ultimo marcador conocido."""
    n = 0
    for p in dia["partidos"]:
        if p.get("estado_partido") not in ("LIVE", "HT"):
            continue
        try:
            inicio = datetime.strptime(hoy + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
        except Exception:
            continue
        if ahora - inicio < timedelta(hours=4, minutes=30):
            continue
        p["estado_partido"] = "FT"
        p["minuto"] = None
        if p.get("pick") and p.get("goles_local") is not None and p.get("goles_visita") is not None:
            p["acierto"] = gana(p["pick"]["mercado"], p["goles_local"], p["goles_visita"])
        print(f'Cerrado por tiempo: {p.get("local")} vs {p.get("visita")} ({p.get("goles_local")}-{p.get("goles_visita")})')
        n += 1
    return n


def corregir_ayer(ahora, atras=1):
    """Partidos de AYER que se cerraron por tiempo sin que ESPN los confirmara (ESPN a veces tarda horas en
    poner el final). Se vuelven a pedir a ESPN y, si el marcador final es otro, se corrige el dia, el acierto y el historial."""
    ayer = (ahora - timedelta(days=atras)).strftime("%Y-%m-%d")
    ruta = f"dias/{ayer}.json"
    dia = cargar(ruta, None)
    if not dia or ahora.hour >= 14:
        return 0
    pend = {}
    for p in dia["partidos"]:
        codigo = ESPN_LIGAS.get(p.get("liga_id"))
        if codigo and (p.get("estado_partido") in FINAL or p.get("estado_partido") in ("NS", "LIVE", "HT", None)) and not p.get("verif_espn"):
            try:
                ini = datetime.strptime(ayer + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
            except Exception:
                continue
            if p.get("estado_partido") not in FINAL and ahora - ini < timedelta(hours=3):
                continue
            pend.setdefault(codigo, []).append((p, ini.astimezone(timezone.utc)))
    if not pend:
        return 0
    fechas = [ayer.replace("-", ""), (datetime.strptime(ayer, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y%m%d")]
    por_id = {p["id"]: p for p in dia["partidos"]}
    hist = cargar("historial.json", {"picks": [], "resumen": {}})
    cambios = 0
    for codigo, lista in pend.items():
        try:
            eventos = pedir_liga(codigo, fechas)
        except Exception as e:
            print("Aviso ESPN ayer", codigo, e)
            continue
        for p, ini in lista:
            e = emparejar(p, ini, eventos)
            if not e or e["estado"] not in FINAL or e["gl"] is None:
                continue
            p["verif_espn"] = True
            cambios += 1
            if (e["gl"], e["gv"]) != (p.get("goles_local"), p.get("goles_visita")) or e["estado"] != p.get("estado_partido"):
                print(f'Corregido: {p["local"]} {p.get("goles_local")}-{p.get("goles_visita")} -> {e["gl"]}-{e["gv"]}')
            p["estado_partido"], p["goles_local"], p["goles_visita"], p["minuto"] = e["estado"], e["gl"], e["gv"], None
            if e.get("espn_id"):
                p["espn"] = {"liga": codigo, "id": str(e["espn_id"])}
            det = e.get("detalle") or {"eventos": [], "stats": []}
            if not det["stats"] and e.get("espn_id"):
                try:
                    det = detalle_resumen(codigo, e["espn_id"])
                except Exception:
                    pass
            if det["eventos"] or det["stats"]:
                ant = p.get("detalle")
                if isinstance(ant, dict) and "remates" in ant and "remates" not in det:
                    det["remates"] = ant["remates"]
                p["detalle"] = det
            if p.get("pick"):
                p["acierto"] = gana(p["pick"]["mercado"], e["gl"], e["gv"])
            for h in hist["picks"]:
                if h["id"] == p["id"] and h["fecha"] == ayer and h["estado"] in ("ganado", "perdido"):
                    h["marcador"] = f'{e["gl"]}-{e["gv"]}'
                    h["estado"] = "ganado" if gana(h["mercado"], e["gl"], e["gv"]) else "perdido"
    if cambios:
        if dia.get("pick_dia"):
            dia["pick_dia"]["acierto"] = por_id.get(dia["pick_dia"].get("id"), {}).get("acierto")
        if dia.get("combinada"):
            ac = [por_id.get(c.get("id"), {}).get("acierto") for c in dia["combinada"]["picks"]]
            dia["combinada"]["acierto"] = False if False in ac else (True if all(a is True for a in ac) else None)
        guardar(ruta, dia, ascii_=False)
        cerr = [h for h in hist["picks"] if h["estado"] in ("ganado", "perdido")]
        g = sum(1 for h in cerr if h["estado"] == "ganado")
        hist["resumen"] = {"ganados": g, "perdidos": len(cerr) - g, "acierto": round(g / len(cerr), 3) if cerr else 0}
        hist["picks"] = sin_picks_repetidos(hist["picks"]); guardar("historial.json", hist)
        print(f"Ayer: {cambios} partidos verificados con ESPN")
    return 0


def main():
    ahora = datetime.now(BOGOTA)
    hoy = ahora.strftime("%Y-%m-%d")
    ruta_dia = f"dias/{hoy}.json"
    # primero se recuperan los resultados viejos (hoy y los 6 dias anteriores) y despues se carga el dia,
    # para que lo recuperado no se pise al guardar mas abajo
    if ahora.minute % 30 < 10 or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":        # SportScore: marcadores de cualquier liga que ESPN no cubre (cada 30 minutos)
        try:
            import ss_resultados
            ss_resultados.recuperar(ahora, cargar, guardar, parecido, gana, BOGOTA)
        except Exception as e:
            print("Aviso SportScore recuperar", e)
    dia = cargar(ruta_dia, None)
    if not dia:
        print("Todavia no existe", ruta_dia)
        return
    vivo = cargar("en_vivo.json", {})
    if vivo.get("fecha") != hoy:
        vivo = {"fecha": hoy, "partidos": {}}

    otros = cuotas(dia, vivo, ahora, parecido, cargar, guardar, BOGOTA)   # cuotas reales, 1 vez al dia
    otros += extras(dia, vivo, ahora, parecido, cargar, guardar, BOGOTA)   # slugs SportScore + clima, cada 3 h
    otros += sportscore(dia, vivo, ahora)            # gratis y sin cuota: cada 5 min
    otros += api_futbol(dia, vivo, ahora)
    otros += videos(dia, vivo, ahora)              # goles y resumen en video
    otros += highlightly(dia, vivo, ahora)        # segunda fuente: las dos se turnan
    otros += cerrar_atascados(dia, hoy, ahora)
    try:
        otros += agregar_remates(dia, ahora)       # quien remata al arco (por jugador)
    except Exception as ex:
        print("Aviso remates", ex)
    try:
        corregir_ayer(ahora)
        corregir_ayer(ahora, 2)
    except Exception as e:
        print("Aviso corregir ayer", e)

    # partidos de ligas conocidas que ya empezaron y no han terminado
    revisar = {}
    for p in dia["partidos"]:
        codigo = ESPN_LIGAS.get(p.get("liga_id"))
        if not codigo or p.get("estado_partido") in ANULADO:
            continue
        falta_detalle = p.get("estado_partido") in FINAL and "detalle" not in p
        if p.get("estado_partido") in FINAL and not falta_detalle:
            continue
        try:
            inicio = datetime.strptime(hoy + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
        except Exception:
            continue
        if inicio - timedelta(minutes=5) <= ahora <= inicio + timedelta(hours=14 if falta_detalle else 4):
            revisar.setdefault(codigo, []).append((p, inicio.astimezone(timezone.utc)))
    if not revisar:
        if otros:
            guardar(ruta_dia, dia, ascii_=False)
            vivo["actualizado"] = ahora.strftime("%H:%M")
        if vivo.get("api") or vivo.get("hl") or vivo.get("ss") or vivo.get("videos") or vivo.get("cuotas") or vivo.get("extras"):
            guardar("en_vivo.json", vivo, indent=1)
        marcar_dia(dia, ruta_dia)
        cerrar_historial(dia, hoy)          # por si hay picks de partidos ya terminados sin marcar
        print("No hay partidos de ESPN en juego ahora.")
        return

    fechas = [ahora.strftime("%Y%m%d")]
    if ahora.hour >= 19:                     # partidos de la noche: ESPN puede ponerlos en el dia siguiente
        fechas.append((ahora + timedelta(days=1)).strftime("%Y%m%d"))

    cambios = 0
    for codigo, lista in revisar.items():
        try:
            eventos = pedir_liga(codigo, fechas)
        except Exception as e:
            print("Aviso ESPN", codigo, e)
            continue
        for p, inicio in lista:
            e = emparejar(p, inicio, eventos)
            if not e or e["estado"] == "NS":
                continue
            p["estado_partido"] = e["estado"]
            p["minuto"] = e["minuto"]
            p["goles_local"], p["goles_visita"] = e["gl"], e["gv"]
            if e.get("espn_id"):              # la app lo usa para la cancha 2D en vivo
                p["espn"] = {"liga": codigo, "id": str(e["espn_id"])}
            det = e.get("detalle") or {"eventos": [], "stats": []}
            if e["estado"] in FINAL and not det["stats"] and e.get("espn_id"):
                try:
                    det = detalle_resumen(codigo, e["espn_id"])
                except Exception as ex:
                    print("Aviso resumen ESPN", codigo, ex)
            if det["eventos"] or det["stats"] or e["estado"] in FINAL:
                ant = p.get("detalle")
                if isinstance(ant, dict) and "remates" in ant and "remates" not in det:
                    det["remates"] = ant["remates"]        # no perder los remates por jugador
                p["detalle"] = det
            if p.get("pick") and e["estado"] in FINAL and e["gl"] is not None:
                p["acierto"] = gana(p["pick"]["mercado"], e["gl"], e["gv"])
            vivo["partidos"][str(p["id"])] = {"estado": e["estado"], "minuto": e["minuto"],
                                              "gl": e["gl"], "gv": e["gv"]}
            cambios += 1
        print(f"{codigo}: {len(lista)} en juego, {len(eventos)} partidos en ESPN")

    if not cambios and not otros:
        if vivo.get("api") or vivo.get("hl") or vivo.get("ss") or vivo.get("videos") or vivo.get("cuotas") or vivo.get("extras"):
            guardar("en_vivo.json", vivo, indent=1)
        marcar_dia(dia, ruta_dia)
        cerrar_historial(dia, hoy)
        print("ESPN no devolvio marcadores para nuestros partidos.")
        return

    # pick del dia y combinada
    por_id = {p["id"]: p for p in dia["partidos"]}
    if dia.get("pick_dia"):
        dia["pick_dia"]["acierto"] = por_id.get(dia["pick_dia"].get("id"), {}).get("acierto")
    if dia.get("combinada"):
        ac = [por_id.get(c.get("id"), {}).get("acierto") for c in dia["combinada"]["picks"]]
        dia["combinada"]["acierto"] = False if False in ac else (True if all(a is True for a in ac) else None)
    guardar(ruta_dia, dia, ascii_=False)

    cerrar_historial(dia, hoy)

    vivo["actualizado"] = ahora.strftime("%H:%M")
    guardar("en_vivo.json", vivo, indent=1)
    print(f"Listo: {cambios} marcadores de ESPN y {otros} de SportScore/API-Football/Highlightly.")


if __name__ == "__main__":
    main()
