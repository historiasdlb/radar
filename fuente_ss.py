# Radar de Partidos - respaldo con SportScore (gratis, sin clave) para las ligas que ESPN no cubre.
# Cuando API-Football esta caida: trae los partidos de cualquier liga y su tabla de posiciones, y solo se
# queda con las ligas que tienen tabla (sin tabla no hay pronostico confiable). Las tablas van a tablas_ss.json.
import json, urllib.request, zlib
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor

BOGOTA = timezone(timedelta(hours=-5))
BASE = "https://sportscore.com/api/v1/"
MAX_CONSULTAS = 220


PRINCIPALES_SS = {"Turkish Super League", "Greek Super League", "Turkish Cup", "Greek Cup"}      # ligas de SportScore que cuentan como principales
COPAS_SS = {"turkish-cup", "greek-cup"}      # copas sin tabla: se toman igual (el pronostico usa el nivel de cada equipo en su liga)


def id_liga_ss(slug):
    return 900000 + zlib.crc32(slug.encode()) % 90000


def _get(ruta):
    req = urllib.request.Request(BASE + ruta, headers={"User-Agent": "Mozilla/5.0 RadarDePartidos"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def _seguro(ruta):
    try:
        return _get(ruta)
    except Exception:
        return None


def _estado(m):
    st, tx = (m.get("status") or "").lower(), (m.get("status_text") or "").lower()
    if "postpon" in tx: return "PST"
    if "cancel" in tx: return "CANC"
    if "abandon" in tx: return "ABD"
    if st == "live": return "HT" if ("half" in tx and "time" in tx) else "LIVE"
    if st == "finished":
        if "pen" in tx: return "PEN"
        if "extra" in tx or "aet" in tx: return "AET"
        return "FT"
    return "NS"


def _filas(js):
    grupos = []
    for t in js.get("tables") or []:
        g = []
        for r in t.get("rows") or []:
            g.append({"pos": r.get("pos"), "id": r.get("team_slug"), "equipo": r.get("team") or "",
                      "nombres": [r.get("team") or ""], "escudo": r.get("team_logo") or "",
                      "pj": r.get("p") or 0, "pg": r.get("w") or 0, "pe": r.get("d") or 0, "pp": r.get("l") or 0,
                      "gf": r.get("gf") or 0, "gc": r.get("ga") or 0, "pts": r.get("pts") or 0,
                      "dg": r.get("gd") or 0, "forma": r.get("form") or "", "grupo": t.get("group") or ""})
        if g:
            grupos.append(g)
    return grupos


def _sirve(grupos):
    filas = [r for g in grupos for r in g]
    return len(filas) >= 6 and sum(1 for r in filas if (r["pj"] or 0) >= 5) >= 6 and sum(r["gf"] for r in filas) > 0


def partidos(fechas, excluir_slugs=()):
    """fechas: 'YYYY-MM-DD' (hora Bogota). Devuelve ({fecha: [registro]}, [tablas], {liga_id: slug})."""
    hoy = fechas[0]
    utc = set()
    for f in fechas:
        d = datetime.strptime(f, "%Y-%m-%d")
        utc |= {f, (d + timedelta(days=1)).strftime("%Y-%m-%d")}
    utc = sorted(utc)
    n = [0]

    def pedir(ruta):
        n[0] += 1
        return _seguro(ruta)

    consultas = []
    for d in utc:
        for st in (("upcoming", "live", "finished") if d <= (datetime.strptime(hoy, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d") else ("upcoming",)):
            consultas.append(f"fixtures/?sport=football&limit=200&status={st}&date={d}")
    with ThreadPoolExecutor(6) as ex:
        resp = list(ex.map(pedir, consultas))
    por_slug = {}
    for js in resp:
        for m in (js or {}).get("matches") or []:
            if m.get("competition_slug"):
                por_slug.setdefault(m["competition_slug"], m)
    print(f"SportScore respaldo: {len(por_slug)} competiciones vistas")

    slugs = [s for s in por_slug if s not in excluir_slugs]
    slugs = slugs[: max(0, MAX_CONSULTAS - n[0]) // 2]
    with ThreadPoolExecutor(6) as ex:
        tablas_js = list(ex.map(lambda s: pedir(f"standings/?slug={s}"), slugs))
    buenas = {}
    for s, js in zip(slugs, tablas_js):
        if not js or "tables" not in js:
            continue
        g = _filas(js)
        if _sirve(g):
            buenas[s] = (js, g)
    print(f"SportScore respaldo: {len(buenas)} competiciones con tabla")

    # partidos completos de las competiciones con tabla (cada consulta devuelve maximo 200 en total)
    comp = []
    for s in list(buenas) + [c for c in COPAS_SS if c in por_slug]:
        for d in utc:
            for st in (("upcoming", "live", "finished") if d <= (datetime.strptime(hoy, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d") else ("upcoming",)):
                comp.append(f"fixtures/?sport=football&limit=200&competition={s}&status={st}&date={d}")
    comp = comp[: max(0, MAX_CONSULTAS + 120 - n[0])]
    with ThreadPoolExecutor(6) as ex:
        resp2 = list(ex.map(pedir, comp))
    vistos, salida = set(), {f: [] for f in fechas}
    tablas, mapa = [], {}
    for js in resp + resp2:
        for m in (js or {}).get("matches") or []:
            s = m.get("competition_slug")
            if (s not in buenas and s not in COPAS_SS) or not m.get("url") or m["url"] in vistos:
                continue
            vistos.add(m["url"])
            try:
                utc_t = datetime.fromisoformat(m["time"].replace("Z", "+00:00"))
            except Exception:
                continue
            local = utc_t.astimezone(BOGOTA)
            fecha = local.strftime("%Y-%m-%d")
            if fecha not in salida:
                continue
            liga_id = 900000 + zlib.crc32(s.encode()) % 90000
            est = _estado(m)
            try:
                gl, gv = int(m["home_score"]), int(m["away_score"])
            except Exception:
                gl = gv = None
            if est in ("NS", "PST", "CANC"):
                gl = gv = None
            salida[fecha].append({
                "id": 900000000 + zlib.crc32(m["url"].encode()) % 90000000, "liga": m.get("competition") or s,
                "pais": m.get("country") or "", "liga_id": liga_id, "temporada": utc_t.year, "principal": (m.get("competition") or s) in PRINCIPALES_SS,
                "hora": local.strftime("%H:%M"), "local": m.get("home") or "", "visita": m.get("away") or "",
                "id_local": None, "id_visita": None, "estado_partido": est, "goles_local": gl, "goles_visita": gv,
                "escudo_local": m.get("home_logo") or "", "escudo_visita": m.get("away_logo") or "",
                "logo_liga": m.get("competition_logo") or "", "fuente": "ss", "estadio": "", "ciudad": ""})
            mapa[str(liga_id)] = s
    for s, (js, g) in buenas.items():
        liga_id = 900000 + zlib.crc32(s.encode()) % 90000
        if str(liga_id) in mapa:
            tablas.append({"liga": liga_id, "nombre": js.get("competition") or s, "pais": "", "temporada": hoy[:4],
                           "actualizado": hoy, "fuente": "ss", "grupos": g})
    print(f"SportScore respaldo: {sum(len(v) for v in salida.values())} partidos en {len(tablas)} ligas ({n[0]} consultas)")
    return salida, tablas, mapa
