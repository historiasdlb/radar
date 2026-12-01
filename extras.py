# Radar de Partidos - datos extra gratis (sin clave), cada 3 horas:
#   - SportScore: el "slug" de cada equipo y competicion (la app lo usa para el historial
#     entre los dos equipos, tablas y goleadores de ligas pequenas).
#   - Open-Meteo: clima a la hora del partido en la ciudad del estadio (hoy y manana).
import json, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

SS = "https://sportscore.com/api/v1/fixtures/"
GEO = "https://geocoding-api.open-meteo.com/v1/search"
METEO = "https://api.open-meteo.com/v1/forecast"
CADA_MIN = 180
GEO_CACHE = "clima_geo.json"


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 RadarDePartidos"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def _inicio(fecha, p, BOGOTA):
    return datetime.strptime(fecha + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)


def _slugs(dias, parecido, BOGOTA):
    """dias = [(fecha, dia)]. Pone p['ss'] = {'l','v','c'} donde se pueda. Devuelve cuantos."""
    fechas_utc = set()
    for fecha, _ in dias:
        d = datetime.strptime(fecha, "%Y-%m-%d")
        fechas_utc |= {fecha, (d + timedelta(days=1)).strftime("%Y-%m-%d")}
    ms = []
    for f in sorted(fechas_utc):
        for st in ("upcoming", "live", "finished"):
            try:
                ms += _get(f"{SS}?sport=football&limit=200&status={st}&date={f}").get("matches") or []
            except Exception as e:
                print("Aviso SportScore extras", f, st, e)
    n = 0
    for fecha, dia in dias:
        for p in dia["partidos"]:
            if p.get("ss"):
                continue
            try:
                ini = _inicio(fecha, p, BOGOTA)
            except Exception:
                continue
            mejor, nota = None, 0
            for m in ms:
                try:
                    t = datetime.fromisoformat(m["time"].replace("Z", "+00:00"))
                except Exception:
                    continue
                if abs((t - ini).total_seconds()) > 1800:
                    continue
                x = min(parecido(p.get("local"), m.get("home")), parecido(p.get("visita"), m.get("away")))
                if x > nota:
                    mejor, nota = m, x
            if mejor and nota >= 0.6 and mejor.get("home_slug") and mejor.get("away_slug"):
                p["ss"] = {"l": mejor["home_slug"], "v": mejor["away_slug"], "c": mejor.get("competition_slug") or ""}
                n += 1
    return n


def _clima(dias, cargar, guardar, BOGOTA):
    geo = cargar(GEO_CACHE, {})
    nuevos_geo = False
    pedir = []          # (fecha, p, clave)
    for fecha, dia in dias:
        for p in dia["partidos"]:
            if p.get("estado_partido") not in (None, "NS", "TBD") or not p.get("ciudad"):
                continue
            ciudad = p["ciudad"].split(",")[0].split("(")[0].strip()
            clave = f'{ciudad}|{p.get("pais", "")}'
            if clave not in geo:
                try:
                    r = _get(f"{GEO}?" + urllib.parse.urlencode({"name": ciudad, "count": 10, "language": "en", "format": "json"}))
                    res = r.get("results") or []
                    pais = (p.get("pais") or "").lower()
                    elegido = next((x for x in res if (x.get("country") or "").lower() == pais), None) or (res[0] if res else None)
                    geo[clave] = [round(elegido["latitude"], 3), round(elegido["longitude"], 3)] if elegido else None
                except Exception as e:
                    print("Aviso geocoding", ciudad, e)
                    continue
                nuevos_geo = True
            if geo.get(clave):
                pedir.append((fecha, p, clave))
    if nuevos_geo:
        guardar(GEO_CACHE, geo, ascii_=False)
    if not pedir:
        return 0
    claves = sorted({c for _, _, c in pedir})
    f0 = min(f for f, _, _ in pedir)
    f1 = max(f for f, _, _ in pedir)
    pron = {}
    for i in range(0, len(claves), 50):
        lote = claves[i:i + 50]
        q = {"latitude": ",".join(str(geo[c][0]) for c in lote), "longitude": ",".join(str(geo[c][1]) for c in lote),
             "hourly": "temperature_2m,precipitation_probability,precipitation,wind_speed_10m,weather_code",
             "timezone": "America/Bogota", "start_date": f0, "end_date": f1}
        try:
            r = _get(f"{METEO}?" + urllib.parse.urlencode(q))
            if isinstance(r, dict):
                r = [r]
            for c, x in zip(lote, r):
                pron[c] = x.get("hourly") or {}
        except Exception as e:
            print("Aviso Open-Meteo", e)
    n = 0
    for fecha, p, clave in pedir:
        h = pron.get(clave)
        if not h:
            continue
        hora = f'{fecha}T{p["hora"][:2]}:00'
        try:
            i = h["time"].index(hora)
        except (ValueError, KeyError):
            continue
        val = lambda k: (h.get(k) or [None] * (i + 1))[i]
        cl = {"t": val("temperature_2m"), "prob": val("precipitation_probability"), "mm": val("precipitation"),
              "viento": val("wind_speed_10m"), "cod": val("weather_code")}
        if cl["t"] is None:
            continue
        aviso = ""
        mm, pr, vi = cl["mm"] or 0, cl["prob"] or 0, cl["viento"] or 0
        if mm >= 2 or (pr >= 70 and mm >= 1):
            aviso = "🌧️ Lluvia fuerte prevista: con la cancha pesada suelen salir menos goles."
        elif vi >= 35:
            aviso = "💨 Mucho viento previsto: los partidos con viento fuerte suelen ser más cerrados."
        if p.get("clima") != cl or p.get("clima_aviso", "") != aviso:
            p["clima"] = cl
            if aviso:
                p["clima_aviso"] = aviso
            else:
                p.pop("clima_aviso", None)
            n += 1
    return n


def extras(dia, vivo, ahora, parecido, cargar, guardar, BOGOTA):
    """Slugs de SportScore y clima, para hoy y manana. Devuelve cuantos partidos de HOY cambiaron."""
    ve = vivo.get("extras") or {}
    vivo["extras"] = ve
    try:
        ult = datetime.fromisoformat(ve["ultima"]) if ve.get("ultima") else None
    except Exception:
        ult = None
    if ult and ahora - ult < timedelta(minutes=CADA_MIN):
        return 0
    ve["ultima"] = ahora.isoformat()
    hoy = ahora.strftime("%Y-%m-%d")
    manana = (ahora + timedelta(days=1)).strftime("%Y-%m-%d")
    ruta_m = f"dias/{manana}.json"
    dia_m = cargar(ruta_m, None)
    dias = [(hoy, dia)] + ([(manana, dia_m)] if dia_m else [])
    antes_m = json.dumps(dia_m, sort_keys=True) if dia_m else ""
    antes_h = json.dumps(dia, sort_keys=True)
    try:
        a = _slugs(dias, parecido, BOGOTA)
        b = _clima(dias, cargar, guardar, BOGOTA)
        print(f"Extras: {a} partidos con SportScore, {b} con clima")
    except Exception as e:
        print("Aviso extras", e)
    if dia_m and json.dumps(dia_m, sort_keys=True) != antes_m:
        guardar(ruta_m, dia_m, ascii_=False)
    return 1 if json.dumps(dia, sort_keys=True) != antes_h else 0
