# Radar de Partidos - picks de BALONCESTO (NBA) con datos de ESPN (gratis, sin key).
# Va aparte del futbol: su propio historial y su propio autoanalisis.
#   baloncesto.json                 -> picks de hoy (pestana Baloncesto)
#   historial_baloncesto.json       -> picks con su resultado
#   autoanalisis_baloncesto.json    -> lo que la app aprendio de sus picks de baloncesto
import json, math, os, urllib.request
from datetime import datetime, timedelta
import actualizar as fb          # reutiliza cargar/guardar/autoanalisis y la hora de Bogota

BASE = "https://site.api.espn.com/apis"
LIGA = "NBA"
VENTAJA_LOCAL = 2.0              # puntos de ventaja por jugar en casa
SD_MARGEN, SD_TOTAL = 12.0, 18.0 # desviacion tipica de un partido NBA
PESO_MERCADO = 0.6               # cuanto pesa la linea de las casas frente al modelo de promedios
MAX_PROB = 0.84                  # igual que futbol: no se ofrecen "casi seguros"
ETIQ = {"ML_L": "Gana local", "ML_V": "Gana visita", "H_L": "Hándicap local", "H_V": "Hándicap visita",
        "O": "Más de (total)", "U": "Menos de (total)"}
fb.ETIQUETA.update(ETIQ)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def cdf(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def tabla():
    d = get(BASE + "/v2/sports/basketball/nba/standings")
    out = {}
    for ch in d.get("children", []):
        for e in ch.get("standings", {}).get("entries", []):
            st = {x["name"]: x.get("value") for x in e.get("stats", [])}
            out[str(e["team"]["id"])] = st
    return out


def linea_casas(c, abr_local):
    """(handicap del local, total) segun las casas; None si no hay."""
    for o in c.get("odds") or []:
        det, tot = o.get("details") or "", o.get("overUnder")
        hl = None
        try:
            if det.upper().startswith("EVEN"):
                hl = 0.0
            else:
                ab, n = det.rsplit(" ", 1)
                n = float(n)                     # negativo = favorito
                hl = n if ab.strip() == abr_local else -n
        except Exception:
            pass
        return hl, (float(tot) if tot else None)
    return None, None


def prom(st, clave, defecto):
    try:
        v = float(st.get(clave))
        return v if v > 0 else defecto
    except Exception:
        return defecto


def evaluar(e, tab):
    c = e["competitions"][0]
    loc = next(t for t in c["competitors"] if t["homeAway"] == "home")
    vis = next(t for t in c["competitors"] if t["homeAway"] == "away")
    sl, sv = tab.get(str(loc["team"]["id"]), {}), tab.get(str(vis["team"]["id"]), {})
    pf_l, pc_l = prom(sl, "avgPointsFor", 112), prom(sl, "avgPointsAgainst", 112)
    pf_v, pc_v = prom(sv, "avgPointsFor", 112), prom(sv, "avgPointsAgainst", 112)
    el = (pf_l + pc_v) / 2 + VENTAJA_LOCAL / 2
    ev = (pf_v + pc_l) / 2 - VENTAJA_LOCAL / 2
    margen, total = el - ev, el + ev                 # margen > 0 gana el local
    hl, tot = linea_casas(c, loc["team"].get("abbreviation"))
    if hl is not None:
        margen = (1 - PESO_MERCADO) * margen + PESO_MERCADO * (-hl)
    if tot:
        total = (1 - PESO_MERCADO) * total + PESO_MERCADO * tot
    mk = {"ML_L": cdf(margen / SD_MARGEN), "ML_V": 1 - cdf(margen / SD_MARGEN)}
    nl, nv = loc["team"]["displayName"], vis["team"]["displayName"]
    txt = {"ML_L": f"Gana {nl}", "ML_V": f"Gana {nv}"}
    if hl is not None:                                # hándicap: la linea de las casas
        mk["H_L"] = cdf((margen + hl) / SD_MARGEN)
        mk["H_V"] = 1 - mk["H_L"]
        txt["H_L"] = f"{nl} {hl:+g}".replace("+-", "-")
        txt["H_V"] = f"{nv} {-hl:+g}"
    if tot:
        mk["O"] = 1 - cdf((tot - total) / SD_TOTAL)
        mk["U"] = 1 - mk["O"]
        txt["O"], txt["U"] = f"Más de {tot:g} puntos", f"Menos de {tot:g} puntos"
    return {"id": str(e["id"]), "partido": f"{nl} vs {nv}", "fecha_utc": e["date"],
            "mk": {k: round(v, 3) for k, v in mk.items()}, "txt": txt,
            "estado": e["status"]["type"]["name"]}


def mejor(ev):
    cand = [(k, v) for k, v in ev["mk"].items() if v <= MAX_PROB] or sorted(ev["mk"].items(), key=lambda x: x[1])[:1]
    f = lambda k: max(0.4, min(1.15, fb.AUTO["f_m"].get(k, fb.AUTO["g0"])))
    k, v = max(cand, key=lambda kv: kv[1] * f(kv[0]))
    return {"mercado": k, "texto": ev["txt"][k], "prob": v, "prob_aj": round(min(0.95, v * f(k)), 3)}



def congelar(picks, hist):
    """Si el partido ya tiene pick en el historial, se muestra ese mismo: el pick no cambia una vez publicado."""
    viejo = {h["id"]: h for h in hist["picks"]}
    libres = {str(x) for x in fb.cargar("descongelar.json", [])}
    for p in picks:
        h = viejo.get(p["id"])
        if h and str(p["id"]) in libres and h.get("estado") == "pendiente":
            for k in ("mercado", "texto", "prob", "prob_aj", "mercados", "linea", "total"):      # caso extraordinario: se actualiza el pick
                if p.get(k) is not None:
                    h[k] = p[k]
        elif h:
            for k in ("mercado", "texto", "prob", "prob_aj", "mercados", "linea", "total"):
                if h.get(k) is not None:
                    p[k] = h[k]


def revisar(hist, hoy):
    for h in hist["picks"]:
        if h["estado"] != "pendiente" or h["fecha"] >= hoy:
            continue
        try:
            d = get(BASE + "/site/v2/sports/basketball/nba/scoreboard?dates=" + h["fecha"].replace("-", "")
                    + "&limit=100")
        except Exception:
            break
        e = next((x for x in d.get("events", []) if str(x["id"]) == h["id"]), None)
        if not e:
            if h["fecha"] < (datetime.strptime(hoy, "%Y-%m-%d") - timedelta(days=3)).strftime("%Y-%m-%d"):
                h["estado"] = "anulado"
            continue
        c = e["competitions"][0]
        if not e["status"]["type"].get("completed"):
            continue
        loc = next(t for t in c["competitors"] if t["homeAway"] == "home")
        vis = next(t for t in c["competitors"] if t["homeAway"] == "away")
        try:
            pl, pv = int(float(loc["score"])), int(float(vis["score"]))
        except Exception:
            continue
        h["marcador"] = f"{pl}-{pv}"
        m, ln, tot = h["mercado"], h.get("linea"), h.get("total")
        if m == "ML_L": ok = pl > pv
        elif m == "ML_V": ok = pv > pl
        elif m == "H_L" and ln is not None: ok = (pl - pv + ln) > 0
        elif m == "H_V" and ln is not None: ok = (pv - pl - ln) > 0
        elif m == "O" and tot: ok = (pl + pv) > tot
        elif m == "U" and tot: ok = (pl + pv) < tot
        else:
            continue
        h["estado"] = "ganado" if ok else "perdido"
    return hist


def main():
    ahora = datetime.now(fb.BOGOTA)
    hoy = ahora.strftime("%Y-%m-%d")
    hist = fb.cargar("historial_baloncesto.json", {"picks": [], "resumen": {}})
    hist = revisar(hist, hoy)
    try:
        fb.AUTO = fb.autoanalisis(hist, ahora, por_liga=False)
        fb.guardar("autoanalisis_baloncesto.json", fb.AUTO["salida"])
        print("Autoanalisis baloncesto:", " | ".join(fb.AUTO["salida"]["consejos"]))
    except Exception as e:
        print("Aviso autoanalisis baloncesto:", e)

    # partidos de hoy (hora de Bogota; ESPN agrupa por fecha de EE.UU., se pide hoy y manana y se filtra)
    tab = tabla()
    eventos = []
    for dd in (ahora, ahora + timedelta(days=1)):
        d = get(BASE + "/site/v2/sports/basketball/nba/scoreboard?dates=" + dd.strftime("%Y%m%d") + "&limit=100")
        eventos += d.get("events", [])
    vistos, picks = set(), []
    for e in eventos:
        if e["id"] in vistos:
            continue
        vistos.add(e["id"])
        ini = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(fb.BOGOTA)
        if ini.strftime("%Y-%m-%d") != hoy or e["status"]["type"]["name"] != "STATUS_SCHEDULED":
            continue
        ev = evaluar(e, tab)
        p = mejor(ev)
        c = e["competitions"][0]
        loc = next(t for t in c["competitors"] if t["homeAway"] == "home")
        hl, tot = linea_casas(c, loc["team"].get("abbreviation"))
        p.update({"id": ev["id"], "partido": ev["partido"], "hora": ini.strftime("%H:%M"), "liga": LIGA,
                  "linea": hl, "total": tot})
        picks.append(p)
    picks.sort(key=lambda x: -x["prob_aj"])
    congelar(picks, hist)
    ya = {h["id"] for h in hist["picks"]}
    for p in picks:                      # congela y anota en el historial (una sola vez por partido)
        if p["id"] not in ya:
            hist["picks"].append({"fecha": hoy, "id": p["id"], "partido": p["partido"], "liga": LIGA,
                                  "mercado": p["mercado"], "texto": p["texto"], "prob": p["prob"], "hora": p["hora"],
                                  "estado": "pendiente", "marcador": "", "linea": p["linea"], "total": p["total"],
                                  "prob_aj": p["prob_aj"], "mercados": p.get("mercados")})
    g = sum(1 for h in hist["picks"] if h["estado"] == "ganado")
    c_ = sum(1 for h in hist["picks"] if h["estado"] in ("ganado", "perdido"))
    hist["resumen"] = {"ganados": g, "perdidos": c_ - g, "acierto": round(g / c_, 3) if c_ else 0}
    hist["picks"] = hist["picks"][-1000:]
    fb.guardar("historial_baloncesto.json", hist)
    fb.guardar("baloncesto.json", {"fecha": hoy, "actualizado": ahora.strftime("%Y-%m-%d %H:%M"),
                                   "pick_dia": picks[0] if picks else None, "picks": picks})
    print(f"Baloncesto: {len(picks)} picks para hoy")


if __name__ == "__main__":
    main()
