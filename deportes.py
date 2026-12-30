# Radar de Partidos - picks de NFL, NHL y MLB con datos de ESPN (gratis, sin key).
# Mismo esquema que baloncesto.py, un archivo por deporte:
#   nfl.json / nhl.json / mlb.json                       -> picks de los proximos dias
#   historial_<dep>.json                                 -> picks con su resultado
#   autoanalisis_<dep>.json                              -> lo aprendido de sus picks
# Uso: python deportes.py            (todos)   |   python deportes.py nfl nhl
import json, math, sys, urllib.request
from datetime import datetime, timedelta
import actualizar as fb          # reutiliza cargar/guardar/autoanalisis y la hora de Bogota

BASE = "https://site.api.espn.com/apis"
PESO_MERCADO = 0.6               # cuanto pesa la cuota de las casas frente al modelo de promedios
MAX_PROB = 0.84                  # no se ofrecen "casi seguros"
ETIQ = {"ML_L": "Gana local", "ML_V": "Gana visita", "H_L": "Hándicap local", "H_V": "Hándicap visita",
        "O": "Más de (total)", "U": "Menos de (total)"}
fb.ETIQUETA.update(ETIQ)

CFG = {
    "nfl": dict(ruta="football/nfl", liga="NFL", defecto=22.0, ventaja=2.0, sd_m=13.5, sd_t=13.0,
                handicap=True, dias=3, unidad="puntos"),
    "nhl": dict(ruta="hockey/nhl", liga="NHL", defecto=3.0, ventaja=0.15, sd_m=2.3, sd_t=2.4,
                handicap=False, dias=1, unidad="goles"),
    "mlb": dict(ruta="baseball/mlb", liga="MLB", defecto=4.5, ventaja=0.2, sd_m=4.4, sd_t=4.5,
                handicap=False, dias=1, unidad="carreras"),
}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def cdf(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def entradas(nodo):
    """Todas las filas de la tabla, vengan o no anidadas en 'children'."""
    out = list((nodo.get("standings") or {}).get("entries") or [])
    for ch in nodo.get("children") or []:
        out += entradas(ch)
    return out


def tabla(c):
    out = {}
    for e in entradas(get(f'{BASE}/v2/sports/{c["ruta"]}/standings')):
        st = {x["name"]: x.get("value") for x in e.get("stats", [])}
        out[str(e["team"]["id"])] = st
    return out


def num(x):
    try:
        return float(x)
    except Exception:
        return None


def promedios(st, defecto):
    """(a favor, en contra) por partido, de los datos de la tabla."""
    pf, pc = num(st.get("avgPointsFor")), num(st.get("avgPointsAgainst"))
    if not pf or not pc:
        n = None
        for k in ("gamesPlayed",):
            n = num(st.get(k)) or n
        if not n:
            n = sum(num(st.get(k)) or 0 for k in ("wins", "losses", "ties", "otLosses"))
        tf, tc = num(st.get("pointsFor")), num(st.get("pointsAgainst"))
        if n and tf and tc:
            pf, pc = tf / n, tc / n
    return (pf if pf and pf > 0 else defecto), (pc if pc and pc > 0 else defecto)


def am_prob(m):
    """Probabilidad implicita de una cuota americana (+150 / -200)."""
    m = num(m)
    if m is None or m == 0:
        return None
    return 100 / (m + 100) if m > 0 else -m / (-m + 100)


def hl_es_spread_valido(hl, det):
    """En NFL/NBA 'details' es un hándicap (-7); en NHL/MLB es la cuota del favorito (-238)."""
    try:
        return hl is not None and abs(float(det.rsplit(" ", 1)[1])) < 50
    except Exception:
        return True


def cuotas(comp, abr_local):
    """handicap del local, total y prob. del local por cuota (sin margen de la casa) segun las casas."""
    for o in comp.get("odds") or []:
        tot = num(o.get("overUnder"))
        hl = None
        det = o.get("details") or ""
        try:
            if det.upper().startswith("EVEN"):
                hl = 0.0
            else:
                ab, n = det.rsplit(" ", 1)
                n = float(n)
                hl = n if ab.strip() == abr_local else -n
        except Exception:
            pass
        pl = None
        try:
            ml_l = am_prob((o.get("homeTeamOdds") or {}).get("moneyLine"))
            ml_v = am_prob((o.get("awayTeamOdds") or {}).get("moneyLine"))
            if not (ml_l and ml_v):                    # formato nuevo de ESPN
                m = o.get("moneyline") or {}
                f = lambda lado: am_prob(((m.get(lado) or {}).get("close") or (m.get(lado) or {}).get("open") or {}).get("odds"))
                ml_l, ml_v = f("home"), f("away")
            if ml_l and ml_v:
                pl = ml_l / (ml_l + ml_v)
            elif not hl_es_spread_valido(hl, det):      # NHL/MLB: 'details' trae la cuota del favorito, ej. 'TB -238'
                n = float(det.rsplit(" ", 1)[1])
                pf = am_prob(n) / 1.045                  # quita el margen tipico de la casa
                pl = pf if det.rsplit(" ", 1)[0].strip() == abr_local else 1 - pf
        except Exception:
            pass
        return hl, tot, pl
    return None, None, None


def evaluar(e, tab, c):
    comp = e["competitions"][0]
    loc = next(t for t in comp["competitors"] if t["homeAway"] == "home")
    vis = next(t for t in comp["competitors"] if t["homeAway"] == "away")
    sl, sv = tab.get(str(loc["team"]["id"]), {}), tab.get(str(vis["team"]["id"]), {})
    pf_l, pc_l = promedios(sl, c["defecto"])
    pf_v, pc_v = promedios(sv, c["defecto"])
    el = (pf_l + pc_v) / 2 + c["ventaja"] / 2
    ev = (pf_v + pc_l) / 2 - c["ventaja"] / 2
    margen, total = el - ev, el + ev                  # margen > 0 gana el local
    hl, tot, pml = cuotas(comp, loc["team"].get("abbreviation"))
    if c["handicap"] and hl is not None:
        margen = (1 - PESO_MERCADO) * margen + PESO_MERCADO * (-hl)
    if tot:
        total = (1 - PESO_MERCADO) * total + PESO_MERCADO * tot
    p_loc = cdf(margen / c["sd_m"])
    if pml:                                            # moneyline de las casas (sin su margen)
        p_loc = (1 - PESO_MERCADO) * p_loc + PESO_MERCADO * pml
    mk = {"ML_L": p_loc, "ML_V": 1 - p_loc}
    nl, nv = loc["team"]["displayName"], vis["team"]["displayName"]
    txt = {"ML_L": f"Gana {nl}", "ML_V": f"Gana {nv}"}
    if c["handicap"] and hl is not None:
        mk["H_L"] = cdf((margen + hl) / c["sd_m"])
        mk["H_V"] = 1 - mk["H_L"]
        txt["H_L"] = f"{nl} {hl:+g}".replace("+-", "-")
        txt["H_V"] = f"{nv} {-hl:+g}"
    if tot:
        mk["O"] = 1 - cdf((tot - total) / c["sd_t"])
        mk["U"] = 1 - mk["O"]
        un = c["unidad"]
        txt["O"], txt["U"] = f"Más de {tot:g} {un}", f"Menos de {tot:g} {un}"
    return {"id": str(e["id"]), "partido": f"{nl} vs {nv}", "mk": {k: round(v, 3) for k, v in mk.items()},
            "txt": txt, "linea": hl if c["handicap"] else None, "total": tot}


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


def revisar(hist, hoy, c):
    for h in hist["picks"]:
        if h["estado"] != "pendiente" or h["fecha"] >= hoy:
            continue
        e = None
        try:
            f0 = datetime.strptime(h["fecha"], "%Y-%m-%d")
            for dd in (f0, f0 + timedelta(days=1)):
                d = get(f'{BASE}/site/v2/sports/{c["ruta"]}/scoreboard?dates={dd.strftime("%Y%m%d")}&limit=100')
                e = next((x for x in d.get("events", []) if str(x["id"]) == h["id"]), None)
                if e:
                    break
        except Exception:
            break
        if not e:
            if h["fecha"] < (datetime.strptime(hoy, "%Y-%m-%d") - timedelta(days=5)).strftime("%Y-%m-%d"):
                h["estado"] = "anulado"
            continue
        comp = e["competitions"][0]
        if not e["status"]["type"].get("completed"):
            continue
        loc = next(t for t in comp["competitors"] if t["homeAway"] == "home")
        vis = next(t for t in comp["competitors"] if t["homeAway"] == "away")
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
        if pl == pv:
            h["estado"] = "anulado"
            continue
        h["estado"] = "ganado" if ok else "perdido"
    return hist


def correr(dep):
    c = CFG[dep]
    ahora = datetime.now(fb.BOGOTA)
    hoy = ahora.strftime("%Y-%m-%d")
    limite = (ahora + timedelta(days=c["dias"] - 1)).strftime("%Y-%m-%d")
    arch_h = f"historial_{dep}.json"
    hist = fb.cargar(arch_h, {"picks": [], "resumen": {}})
    hist = revisar(hist, hoy, c)
    try:
        fb.AUTO = fb.autoanalisis(hist, ahora, por_liga=False)
        fb.guardar(f"autoanalisis_{dep}.json", fb.AUTO["salida"])
    except Exception as e:
        print(f"Aviso autoanalisis {dep}:", e)
        return

    tab = tabla(c)
    eventos = []
    for i in range(c["dias"] + 1):
        d = get(f'{BASE}/site/v2/sports/{c["ruta"]}/scoreboard?dates='
                + (ahora + timedelta(days=i)).strftime("%Y%m%d") + "&limit=100")
        eventos += d.get("events", [])
    vistos, picks = set(), []
    for e in eventos:
        if e["id"] in vistos:
            continue
        vistos.add(e["id"])
        ini = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(fb.BOGOTA)
        dia = ini.strftime("%Y-%m-%d")
        if not (hoy <= dia <= limite) or e["status"]["type"]["name"] != "STATUS_SCHEDULED":
            continue
        try:
            ev = evaluar(e, tab, c)
        except Exception as ex:
            print("  partido omitido:", e.get("name"), ex)
            continue
        p = mejor(ev)
        p.update({"id": ev["id"], "partido": ev["partido"], "fecha": dia, "hora": ini.strftime("%H:%M"),
                  "liga": c["liga"], "linea": ev["linea"], "total": ev["total"], "mercados": ev["mk"]})
        picks.append(p)
    picks.sort(key=lambda x: (x["fecha"], x["hora"]))
    congelar(picks, hist)
    ya = {h["id"] for h in hist["picks"]}
    for p in picks:                      # anota en el historial (una sola vez por partido)
        if p["id"] not in ya:
            hist["picks"].append({"fecha": p["fecha"], "id": p["id"], "partido": p["partido"], "liga": c["liga"],
                                  "mercado": p["mercado"], "texto": p["texto"], "prob": p["prob"], "hora": p["hora"],
                                  "estado": "pendiente", "marcador": "", "linea": p["linea"], "total": p["total"],
                                  "prob_aj": p["prob_aj"], "mercados": p.get("mercados")})
    g = sum(1 for h in hist["picks"] if h["estado"] == "ganado")
    cer = sum(1 for h in hist["picks"] if h["estado"] in ("ganado", "perdido"))
    hist["resumen"] = {"ganados": g, "perdidos": cer - g, "acierto": round(g / cer, 3) if cer else 0}
    hist["picks"] = hist["picks"][-1000:]
    fb.guardar(arch_h, hist)
    del_dia = sorted(picks, key=lambda x: -x["prob_aj"])
    fb.guardar(f"{dep}.json", {"fecha": hoy, "actualizado": ahora.strftime("%Y-%m-%d %H:%M"),
                               "pick_dia": del_dia[0] if del_dia else None, "picks": picks})
    print(f'{c["liga"]}: {len(picks)} picks ({hoy} a {limite}) | historial cerrado: {cer}')


def main():
    deps = [a for a in sys.argv[1:] if a in CFG] or list(CFG)
    for dep in deps:
        try:
            correr(dep)
        except Exception as e:           # un deporte que falla no frena a los demas
            print(f"{dep}: error {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
