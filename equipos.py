# Radar de Partidos - ficha de cada equipo: partidos (jugados y proximos), tabla, forma y promedios.
# Genera equipos/<liga_id>.json (equipos de esa liga) y equipos/indice.json (para el buscador).
import json, os, re, glob, unicodedata, collections

def cargar(n, d):
    try:
        with open(n, encoding="utf-8") as f: return json.load(f)
    except Exception: return d

def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c)).lower()).strip()

BONITO = {"uefa.champions": "Champions League", "uefa.europa": "Europa League", "uefa.europa.conf": "Conference League",
 "eng.1": "Premier League", "eng.2": "Championship", "eng.3": "League One", "eng.4": "League Two", "eng.fa": "FA Cup", "eng.league_cup": "Copa de la Liga",
 "esp.1": "LaLiga", "esp.2": "LaLiga 2", "esp.copa_del_rey": "Copa del Rey", "ita.1": "Serie A", "ita.2": "Serie B", "ita.coppa_italia": "Coppa Italia",
 "ita.super_cup": "Supercopa de Italia", "ger.1": "Bundesliga", "ger.2": "2. Bundesliga", "ger.dfb_pokal": "DFB-Pokal", "ger.super_cup": "Supercopa de Alemania",
 "fra.1": "Ligue 1", "fra.2": "Ligue 2", "fra.super_cup": "Supercopa de Francia", "por.1": "Primeira Liga", "ned.1": "Eredivisie", "ned.2": "Eerste Divisie", "ned.cup": "KNVB Beker",
 "tur.1": "Super Lig", "sco.1": "Premiership Escocia", "sco.cis": "Copa de la Liga Escocia", "sco.tennents": "Copa de Escocia", "bel.1": "Liga de Bélgica", "jpn.1": "J1 League", "ksa.1": "Liga Saudí",
 "col.1": "Liga BetPlay", "col.copa": "Copa Colombia", "conmebol.libertadores": "Libertadores", "conmebol.sudamericana": "Sudamericana",
 "mex.1": "Liga MX", "bra.1": "Brasileirão", "arg.1": "Liga Argentina", "arg.2": "Primera Nacional", "arg.copa": "Copa Argentina", "bra.copa_do_brazil": "Copa do Brasil",
 "chi.1": "Liga de Chile", "per.1": "Liga 1 Perú", "ecu.1": "LigaPro Ecuador", "uru.1": "Liga Uruguaya", "par.1": "Liga Paraguaya", "ven.1": "Liga Venezolana", "bol.1": "Liga Boliviana", "usa.1": "MLS"}
# slug de ESPN -> liga_id (se lee de en_vivo.py sin importarlo)
slug2id = {}
try:
    txt = open("en_vivo.py", encoding="utf-8").read()
    bloque = txt[txt.index("ESPN_LIGAS = {"):]
    bloque = bloque[:bloque.index("}")]
    for i, s in re.findall(r'(\d+):\s*"([^"]+)"', bloque): slug2id[s] = int(i)
except Exception: pass


# ---- alias de nombres dentro de una misma liga (Coventry -> Coventry City) ----
RUIDO = {"fc", "afc", "cf", "sc", "ac", "club", "the", "de", "cd", "ud", "sd", "fk", "sk"}
def toks(n): return {t for t in norm(n).split() if t not in RUIDO}
nombres = collections.defaultdict(collections.Counter)
for k, m in cargar("stats_partidos.json", {}).items():
    lid = slug2id.get(m.get("liga"))
    if lid and m.get("gl") is not None: nombres[lid][m["l"]] += 1; nombres[lid][m["v"]] += 1
for f in glob.glob("dias/*.json"):
    for p in cargar(f, {}).get("partidos", []):
        if p.get("liga_id"): nombres[p["liga_id"]][p["local"]] += 1; nombres[p["liga_id"]][p["visita"]] += 1
alias = {}
for lid, cnt in nombres.items():
    ns = list(cnt)
    for a in ns:
        ta = toks(a)
        if not ta: continue
        mayores = [b for b in ns if b != a and (ta < toks(b) or (ta == toks(b) and len(b) > len(a)))]
        if len(mayores) == 1: alias[(lid, a)] = mayores[0]
def canon(lid, n): return alias.get((lid, n), n)

CONT = {2, 3, 848, 13, 11, 4, 5, 9, 1, 10, 960, 32, 33, 34, 35, 36}  # copas continentales y selecciones: no cuentan como liga principal
eq = {}   # (liga_id, nombre) -> datos
comps = {}  # liga_id -> [nombre, pais, logo]
vistos = set()

def equipo(lid, nombre):
    k = (lid, nombre)
    if k not in eq:
        eq[k] = {"par": {}, "n": collections.Counter()}
    return eq[k]

def anota(lid, lname, pais, logo, fecha, hora, loc, vis, gl, gv, est, pick, esc_l, esc_v, estadio, ciudad, stl, stv, principal):
    loc, vis = canon(lid, loc), canon(lid, vis)
    if lid not in comps: comps[lid] = [lname, pais or "", logo or "", 0]
    if lname and not comps[lid][0]: comps[lid][0] = lname
    if logo and not comps[lid][2]: comps[lid][2] = logo
    if pais and not comps[lid][1]: comps[lid][1] = pais
    if principal: comps[lid][3] = 1
    clave = (fecha, norm(loc), norm(vis))
    for side, (nom, riv, gf, gc, esc, st, casa) in enumerate((
            (loc, vis, gl, gv, esc_l, stl, 1), (vis, loc, gv, gl, esc_v, stv, 0))):
        e = equipo(lid, nom)
        e["n"][lid] += 1
        if esc and not e.get("esc"): e["esc"] = esc
        if casa and estadio and not e.get("est"): e["est"] = estadio; e["ciu"] = ciudad or ""
        if st and lid not in CONT and (not e.get("tab") or fecha >= e.get("tab_f", "")):
            e["tab"] = st; e["tab_f"] = fecha; e["tab_l"] = lid
        fin = est in ("FT", "AET", "PEN") and gf is not None and gc is not None
        reg = [fecha, hora or "", riv, casa, gf if fin else None, gc if fin else None, est or "", lid]
        if not fin and pick and casa is not None and side == 0: reg.append(pick)
        elif not fin and pick: reg.append(pick)
        e["par"][clave] = reg

# 1) resultados historicos de ligas con ESPN (stats_partidos)
sp = cargar("stats_partidos.json", {})
for k, m in sp.items():
    lid = slug2id.get(m.get("liga"))
    if not lid or m.get("gl") is None: continue
    anota(lid, None, None, None, m["f"], "", m["l"], m["v"], int(m["gl"]), int(m["gv"]), "FT", None, None, None, None, None, None, None, False)

# 2) dias (jugados, en juego y proximos)
for f in sorted(glob.glob("dias/*.json")):
    d = cargar(f, {})
    for p in d.get("partidos", []):
        lid = p.get("liga_id")
        if not lid: continue
        pk = p.get("pick") or {}
        txt = pk.get("texto") if isinstance(pk, dict) else None
        anota(lid, p.get("liga"), p.get("pais"), p.get("logo_liga"), d.get("fecha") or os.path.basename(f)[:10], p.get("hora"),
              p["local"], p["visita"], p.get("goles_local"), p.get("goles_visita"), p.get("estado_partido"), txt,
              p.get("escudo_local"), p.get("escudo_visita"), p.get("estadio"), p.get("ciudad"),
              p.get("stats_local"), p.get("stats_visita"), p.get("principal"))

# 3) proximos (dias futuros que aun no tienen archivo)
prox = cargar("proximos.json", {}).get("dias", {})
for fecha, lst in prox.items():
    for p in lst:
        anota(p.get("liga_id") or 0, p.get("liga"), "", "", fecha, p.get("hora"), p["local"], p["visita"], None, None, "NS", None, None, None, None, None, None, None, False)

# nombres de ligas para las que solo hay slug
for s, lid in slug2id.items():
    if lid in comps and (not comps[lid][0] or comps[lid][0] == s): comps[lid][0] = BONITO.get(s, s)
for lid in comps:
    if comps[lid][0] in BONITO: comps[lid][0] = BONITO[comps[lid][0]]
    if not comps[lid][0]: comps[lid][0] = "Liga " + str(lid)
for lid in list(comps):
    pass

est_prom = cargar("equipos_stats.json", {})
est_norm = {norm(k): v for k, v in est_prom.items()}

# agrupa entradas: cada entrada con tabla es un equipo; las de copas se pegan a la que comparte rivales
por_nombre = collections.defaultdict(list)
for (lid, nom), e in eq.items(): por_nombre[norm(nom)].append((lid, nom, e))
grupos = []
for nn, lst in por_nombre.items():
    con = [x for x in lst if x[2].get("tab")]
    sin = [x for x in lst if not x[2].get("tab")]
    if not con:
        sin.sort(key=lambda x: len(x[2]["par"]), reverse=True)
        grupos.append((nn, sin)); continue
    gs = [[x] for x in con]
    for x in sin:
        riv = {norm(r[2]) for r in x[2]["par"].values()}
        mejor, mp = 0, -1
        for i, g in enumerate(gs):
            lid_g = g[0][0]
            companeros = {norm(n) for (l, n) in eq if l == lid_g}
            pt = len(riv & companeros) * 1000 + len(g[0][2]["par"])
            if pt > mp: mp, mejor = pt, i
        if mp >= 1000 or x[0] in CONT: gs[mejor].append(x)
        else: gs.append([x])
    for g in gs: grupos.append((nn, g))

salida = collections.defaultdict(dict)
for nn, lst in grupos:
    lid0, nom0, base = lst[0]
    par = {}
    esc = base.get("esc"); est = base.get("est"); ciu = base.get("ciu", "")
    for lid, nom, e in lst:
        for kk, r in e["par"].items(): par.setdefault(kk, r)
        esc = esc or e.get("esc")
        if not est and e.get("est"): est, ciu = e["est"], e.get("ciu", "")
    reg = sorted(par.values(), key=lambda r: (r[0], r[1]))
    # competencias usadas por este equipo
    usados = sorted({r[7] for r in reg})
    cl = {lid: i for i, lid in enumerate(usados)}
    jug = [r for r in reg if r[4] is not None]
    ult = jug[-12:]
    pj = len(jug)
    g = sum(1 for r in jug if r[4] > r[5]); e_ = sum(1 for r in jug if r[4] == r[5]); pe = len(jug) - g - e_
    rs = {
        "pj": pj, "g": g, "e": e_, "p": pe,
        "gf": sum(r[4] for r in jug), "gc": sum(r[5] for r in jug),
        "o25": sum(1 for r in jug if r[4] + r[5] >= 3), "btts": sum(1 for r in jug if r[4] > 0 and r[5] > 0),
        "cs": sum(1 for r in jug if r[5] == 0), "fts": sum(1 for r in jug if r[4] == 0),
    }
    forma = "".join("G" if r[4] > r[5] else "E" if r[4] == r[5] else "P" for r in jug[-6:])
    d = {"n": nom0, "c": [[r[0], r[1], r[2], 1 if r[3] else 0, r[4], r[5], r[6], cl[r[7]]] + ([r[8]] if len(r) > 8 else []) for r in reg],
         "k": usados, "rs": rs, "fm": forma}
    if esc: d["esc"] = esc
    if est: d["est"] = est
    if ciu: d["ciu"] = ciu
    if base.get("tab"): d["tab"] = base["tab"]; d["tl"] = base["tab_l"]
    pr = est_norm.get(nn)
    if pr: d["pr"] = {k: v for k, v in pr.items() if k not in ("liga", "ligas")}
    # liga principal: la de la tabla o la mas jugada
    liga_p = base.get("tab_l") or max(usados, key=lambda l: sum(1 for r in reg if r[7] == l))
    d["lp"] = liga_p
    salida[liga_p][nom0] = d

os.makedirs("equipos", exist_ok=True)
for fch in glob.glob("equipos/*.json"): os.remove(fch)
indice = {"l": {}, "e": []}
for lid, mapa in salida.items():
    usadas = sorted({l for t in mapa.values() for l in t["k"]})
    cc = {str(l): comps.get(l, ["", "", "", 0])[:3] for l in usadas}
    with open("equipos/%d.json" % lid, "w", encoding="utf-8") as f:
        json.dump({"liga": lid, "comps": cc, "equipos": mapa}, f, ensure_ascii=False, separators=(",", ":"))
    indice["l"][str(lid)] = comps.get(lid, ["", "", "", 0])[:3]
    for nom, t in mapa.items(): indice["e"].append([nom, lid, len(t["c"])])
indice["e"].sort(key=lambda x: -x[2])
with open("equipos/indice.json", "w", encoding="utf-8") as f:
    json.dump(indice, f, ensure_ascii=False, separators=(",", ":"))
print("equipos:", len(indice["e"]), "ligas:", len(salida))
