# Radar de Partidos - partidos de respaldo desde ESPN (sin cuota ni cuenta)
# Se usa cuando API-Football no responde (cuenta suspendida o sin cuota). Cubre las ligas de ESPN_LIGAS.
import json, urllib.request
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor

BOGOTA = timezone(timedelta(hours=-5))
ESPN_ID_BASE = 80000000
URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/scoreboard?dates={}"
ESTADOS = {"STATUS_SCHEDULED": "NS", "STATUS_FULL_TIME": "FT", "STATUS_FINAL": "FT", "STATUS_FINAL_AET": "AET",
           "STATUS_FINAL_PEN": "PEN", "STATUS_POSTPONED": "PST", "STATUS_CANCELED": "CANC",
           "STATUS_ABANDONED": "ABD", "STATUS_HALFTIME": "HT", "STATUS_IN_PROGRESS": "1H",
           "STATUS_FIRST_HALF": "1H", "STATUS_SECOND_HALF": "2H"}


def _pedir(args):
    codigo, dia = args
    try:
        req = urllib.request.Request(URL.format(codigo, dia), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return codigo, json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print("Aviso ESPN", codigo, e)
        return codigo, None


def partidos(fechas, ligas, nombres_liga, logo_liga, principales):
    """fechas: lista 'YYYY-MM-DD' (hora Bogota). ligas: {liga_id_apifootball: codigo_espn}.
    Devuelve {fecha: [registro, ...]} con el mismo formato que usa actualizar.base()."""
    por_codigo = {}
    for liga_id, cod in ligas.items():
        por_codigo.setdefault(cod, liga_id)                  # un codigo ESPN -> una liga
    d0 = (datetime.strptime(min(fechas), "%Y-%m-%d") - timedelta(days=1)).strftime("%Y%m%d")
    d1 = (datetime.strptime(max(fechas), "%Y-%m-%d") + timedelta(days=1)).strftime("%Y%m%d")
    dias, d = [], datetime.strptime(d0, "%Y%m%d")
    while d.strftime("%Y%m%d") <= d1:
        dias.append(d.strftime("%Y%m%d")); d += timedelta(days=1)
    with ThreadPoolExecutor(12) as ex:
        respuestas = list(ex.map(_pedir, [(c, dia) for c in por_codigo for dia in dias]))
    salida = {f: [] for f in fechas}
    vistos = set()
    for codigo, datos in respuestas:
        if not datos:
            continue
        liga_id = por_codigo[codigo]
        nombre_espn = ((datos.get("leagues") or [{}])[0]).get("name", "")
        for ev in datos.get("events", []):
            try:
                if ev["id"] in vistos:
                    continue
                vistos.add(ev["id"])
                utc = datetime.strptime(ev["date"][:16], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
                local = utc.astimezone(BOGOTA)
                fecha = local.strftime("%Y-%m-%d")
                if fecha not in salida:
                    continue
                comp = ev["competitions"][0]
                eq = {c["homeAway"]: c for c in comp["competitors"]}
                h, a = eq["home"], eq["away"]
                est = ESTADOS.get(((ev.get("status") or {}).get("type") or {}).get("name", ""), "NS")
                if est not in ("NS", "FT", "AET", "PEN", "PST", "CANC", "ABD"):
                    est = "NS" if est in ("1H", "HT", "2H") and False else est
                def goles(c):
                    try: return int(c.get("score"))
                    except Exception: return None
                venue = comp.get("venue") or {}
                salida[fecha].append({
                    "id": ESPN_ID_BASE + int(ev["id"]), "liga": nombres_liga.get(liga_id) or nombre_espn,
                    "pais": "", "liga_id": liga_id, "temporada": (ev.get("season") or {}).get("year") or utc.year,
                    "principal": liga_id in principales, "hora": local.strftime("%H:%M"),
                    "local": h["team"].get("displayName") or h["team"].get("name", ""),
                    "visita": a["team"].get("displayName") or a["team"].get("name", ""),
                    "id_local": None, "id_visita": None, "estado_partido": est,
                    "goles_local": goles(h) if est not in ("NS", "PST", "CANC") else None,
                    "goles_visita": goles(a) if est not in ("NS", "PST", "CANC") else None,
                    "escudo_local": h["team"].get("logo") or "", "escudo_visita": a["team"].get("logo") or "",
                    "logo_liga": logo_liga(liga_id), "fuente": "espn",
                    "estadio": venue.get("fullName") or "", "ciudad": (venue.get("address") or {}).get("city") or ""})
            except Exception as e:
                print("Aviso ESPN evento", codigo, ev.get("id"), e)
    return salida
