# Radar de Partidos - recupera marcadores con SportScore (gratis, sin clave) para cualquier liga.
# SportScore devuelve maximo 200 partidos por consulta y por dia (los mas tempranos), asi que:
#   1) primero se piden los 200 del dia, 2) lo que falte se pide POR COMPETICION (competition=<slug>),
#   3) el slug de cada liga se aprende solo y queda en ss_ligas.json.
import json, re, unicodedata, urllib.request
from datetime import datetime, timedelta, timezone

SS = "https://sportscore.com/api/v1/fixtures/"
FINAL = ("FT", "AET", "PEN")
ANULADO = ("PST", "CANC", "ABD", "AWD", "WO")
MAX_CONSULTAS = 70
HORAS_MAX = 24   # pasado este tiempo sin resultado en ninguna fuente, el partido se marca sin resultado (ya no queda 'pendiente')


def _slug(t):
    s = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return "-".join(w for w in re.split(r"[^a-z0-9]+", s) if w)


def _variantes(nombre):
    b = _slug(nombre)
    out = [b]
    for pre in ("fc-", "sc-", "cf-", "fk-", "ac-", "as-", "us-", "sv-"):
        if b.startswith(pre):
            out.append(b[len(pre):])
    for suf in ("-fc", "-sc", "-cf", "-fk"):
        if b.endswith(suf):
            out.append(b[: -len(suf)])
    return [x for x in dict.fromkeys(out) if x][:3]


def _get(q):
    req = urllib.request.Request(f"{SS}?sport=football&limit=200&{q}", headers={"User-Agent": "Mozilla/5.0 RadarDePartidos"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8")).get("matches") or []


def _estado(m):
    tx = (m.get("status_text") or "").lower()
    if (m.get("status") or "").lower() != "finished":
        return None
    if "postpon" in tx: return "PST"
    if "cancel" in tx: return "CANC"
    if "abandon" in tx: return "ABD"
    if "pen" in tx: return "PEN"
    if "extra" in tx or "aet" in tx: return "AET"
    return "FT"


def recuperar(ahora, cargar, guardar, parecido, gana, BOGOTA, dias=6):
    slugs = cargar("ss_ligas.json", {})
    hist = cargar("historial.json", {"picks": [], "resumen": {}})
    consultas = [0]
    cache = {}

    def pedir(q):
        if q in cache:
            return cache[q]
        if consultas[0] >= MAX_CONSULTAS:
            return []
        consultas[0] += 1
        try:
            cache[q] = _get(q)
        except Exception as e:
            print("Aviso SportScore recuperar", q, e)
            cache[q] = []
        return cache[q]

    total = 0
    for atras in range(0, dias + 1):          # 0 = hoy: partidos de hoy que empezaron hace mas de 3 h
        fecha = (ahora - timedelta(days=atras)).strftime("%Y-%m-%d")
        ruta = f"dias/{fecha}.json"
        dia = cargar(ruta, None)
        if not dia:
            continue
        pend = []
        for p in dia["partidos"]:
            if p.get("estado_partido") in FINAL or p.get("estado_partido") in ANULADO:
                continue
            try:
                ini = datetime.strptime(fecha + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
            except Exception:
                continue
            if ahora - ini < timedelta(hours=3):
                continue
            pend.append((p, ini.astimezone(timezone.utc)))
        if not pend:
            continue
        utc = sorted({i.strftime("%Y-%m-%d") for _, i in pend} | {(i + timedelta(hours=2)).strftime("%Y-%m-%d") for _, i in pend})

        def buscar(p, ini, ms):
            mejor, nota = None, 0
            for m in ms:
                try:
                    t = datetime.fromisoformat(m["time"].replace("Z", "+00:00"))
                except Exception:
                    continue
                if abs((t - ini).total_seconds()) > 1800:
                    continue
                n = min(parecido(p.get("local"), m.get("home")), parecido(p.get("visita"), m.get("away")))
                if n > nota:
                    mejor, nota = m, n
            return mejor if nota >= 0.6 else None

        hechos = {}
        marcar = False
        base = [m for d in utc for m in pedir(f"status=finished&date={d}")]
        for p, ini in pend:
            m = buscar(p, ini, base)
            if m:
                hechos[p["id"]] = m
        for p, ini in pend:                                  # lo que no estaba en los 200 del dia
            if p["id"] in hechos:
                continue
            ms = []
            lig = slugs.get(str(p.get("liga_id")))
            if lig:                                          # liga ya conocida: todos sus partidos del dia
                ms = [m for d in utc for m in pedir(f"competition={lig}&date={d}")]
            m = buscar(p, ini, ms)
            if not m:                                        # por equipo (el slug suele ser el nombre en minusculas)
                dd = sorted({ini.strftime("%Y-%m-%d"), (ini + timedelta(hours=3)).strftime("%Y-%m-%d")})
                for nombre in (p.get("local"), p.get("visita")):
                    for c in _variantes(nombre)[:2]:
                        ms = [x for d in dd for x in pedir(f"team={c}&date={d}")]
                        m = buscar(p, ini, ms)
                        if m:
                            break
                    if m:
                        break
            if m:
                hechos[p["id"]] = m
            else:
                p["ss_intentos"] = p.get("ss_intentos", 0) + 1
                marcar = True
                if ahora - ini >= timedelta(hours=HORAS_MAX):      # nadie tiene el resultado: no dejarlo "pendiente" para siempre
                    p["estado_partido"], p["minuto"], p["sin_resultado"] = "PST", None, True
                    for h in hist["picks"]:
                        if h["id"] == p["id"] and h["fecha"] == fecha and h["estado"] == "pendiente":
                            h["estado"] = "anulado"
                            total += 1
        if not hechos and not marcar:
            continue
        por_id = {p["id"]: p for p in dia["partidos"]}
        cambios = 0
        if marcar and not hechos:
            guardar(ruta, dia, ascii_=False)
        for pid, m in hechos.items():
            p = por_id[pid]
            est = _estado(m)
            try:
                gl, gv = int(m["home_score"]), int(m["away_score"])
            except Exception:
                continue
            if not est:
                continue
            if m.get("competition_slug"):
                slugs[str(p.get("liga_id"))] = m["competition_slug"]
            p["estado_partido"], p["minuto"] = est, None
            if est in FINAL:
                p["goles_local"], p["goles_visita"] = gl, gv
                if p.get("pick"):
                    p["acierto"] = gana(p["pick"]["mercado"], gl, gv)
            p["verif_ss"] = True
            cambios += 1
            for h in hist["picks"]:
                if h["id"] == pid and h["fecha"] == fecha and h["estado"] in ("pendiente", "anulado"):
                    if est in FINAL:
                        h["marcador"] = f"{gl}-{gv}"
                        h["estado"] = "ganado" if gana(h["mercado"], gl, gv) else "perdido"
                    elif est in ANULADO:
                        h["estado"] = "anulado"
        if cambios or marcar:
            if dia.get("pick_dia"):
                dia["pick_dia"]["acierto"] = por_id.get(dia["pick_dia"].get("id"), {}).get("acierto")
            if dia.get("combinada"):
                ac = [por_id.get(c.get("id"), {}).get("acierto") for c in dia["combinada"]["picks"]]
                dia["combinada"]["acierto"] = False if False in ac else (True if all(a is True for a in ac) else None)
            if dia.get("estado") == "cerrado":
                g = sum(1 for p in dia["partidos"] if p.get("acierto") is True)
                pe = sum(1 for p in dia["partidos"] if p.get("acierto") is False)
                dia["resumen"] = {"ganados": g, "perdidos": pe}
            guardar(ruta, dia, ascii_=False)
            total += cambios
            if cambios: print(f"SportScore recuperar {fecha}: {cambios} marcadores")
    if total:
        cerr = [h for h in hist["picks"] if h["estado"] in ("ganado", "perdido")]
        g = sum(1 for h in cerr if h["estado"] == "ganado")
        hist["resumen"] = {"ganados": g, "perdidos": len(cerr) - g, "acierto": round(g / len(cerr), 3) if cerr else 0}
        guardar("historial.json", hist)
        guardar("ss_ligas.json", slugs)
    print(f"SportScore recuperar: {total} partidos recuperados ({consultas[0]} consultas)")
    return total
