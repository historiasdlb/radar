# Radar de Partidos - plantillas y noticias de fichajes por equipo (la app solo lee los archivos)
#   plantillas/<liga_id>.json  {"equipos": {nombre: {"id", "jug": [[nombre, pos, edad, numero, pais], ...]}}}   (ESPN, gratis)
#   noticias/<liga_id>.json    {"equipos": {nombre: [[titular, medio, fecha, enlace], ...]}}               (Google Noticias, gratis)
import glob, json, os, re, time, unicodedata, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor

BOGOTA = timezone(timedelta(hours=-5))
B = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
COPAS = ("cup", "copa", "fa", "league_cup", "conmebol", "uefa", "pokal", "coppa", "libertadores", "sudamericana")
MAX_NOTICIAS = 450


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]", "", t).strip()


def get(u, raw=False, intentos=2):
    for i in range(intentos):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
                t = r.read().decode("utf-8", "ignore")
                return t if raw else json.loads(t)
        except Exception:
            time.sleep(1)
    return None


def plantilla(a):
    cod, tid = a
    d = get(f"{B}{cod}/teams/{tid}/roster")
    jug = []
    for x in (d or {}).get("athletes", []) or []:
        if isinstance(x, dict) and x.get("items"):          # algunas ligas agrupan por posicion
            for y in x["items"]:
                jug.append(y)
        elif isinstance(x, dict):
            jug.append(x)
    out = []
    for y in jug:
        pos = (y.get("position") or {}).get("abbreviation") or ""
        out.append([y.get("displayName") or y.get("fullName") or "", pos, y.get("age") or 0, y.get("jersey") or "",
                    (y.get("citizenship") or "")[:3].upper() if isinstance(y.get("citizenship"), str) else ""])
    orden = {"G": 0, "GK": 0, "D": 1, "CD": 1, "LB": 1, "RB": 1, "M": 2, "CM": 2, "AM": 2, "DM": 2, "F": 3, "FW": 3, "ST": 3, "LW": 3, "RW": 3}
    out.sort(key=lambda j: (orden.get(j[1].split("-")[0], 4), j[0]))
    return tid, [j for j in out if j[0]]


def noticias(nombre):
    q = f'"{nombre}" (fichaje OR fichajes OR traspaso OR refuerzo OR salida OR cedido OR renovación)'
    t = get("https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=es-419&gl=CO&ceid=CO:es-419", raw=True)
    out = []
    if not t:
        return nombre, None
    try:
        raiz = ET.fromstring(t)
    except Exception:
        return nombre, None
    lim = datetime.now(timezone.utc) - timedelta(days=60)
    vistos = set()
    for it in raiz.iter("item"):
        tit = (it.findtext("title") or "").strip()
        fuente = (it.findtext("source") or "").strip()
        if fuente and tit.endswith(" - " + fuente):
            tit = tit[: -len(fuente) - 3]
        try:
            f = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:
            continue
        k = norm(tit)[:50]
        if f < lim or k in vistos or norm(nombre).split(" ")[0] not in norm(tit):
            continue
        vistos.add(k)
        out.append([tit, fuente, f.astimezone(BOGOTA).strftime("%Y-%m-%d"), it.findtext("link") or ""])
    out.sort(key=lambda x: x[2], reverse=True)
    return nombre, out[:6]


def main():
    from en_vivo import ESPN_LIGAS
    ahora = datetime.now(BOGOTA)
    hoy = ahora.strftime("%Y-%m-%d")
    # equipos por liga_id segun los dias guardados
    por_liga, proximos = {}, {}
    for ruta in sorted(glob.glob("dias/*.json")):
        try:
            d = json.load(open(ruta, encoding="utf-8"))
        except Exception:
            continue
        for p in d.get("partidos", []):
            lid = p.get("liga_id")
            if lid in ESPN_LIGAS and p.get("fuente") == "espn":
                for n in (p["local"], p["visita"]):
                    por_liga.setdefault(lid, set()).add(n)
                    if hoy <= ruta[5:15] <= (ahora + timedelta(days=7)).strftime("%Y-%m-%d"):
                        proximos.setdefault(lid, set()).add(n)
    # ---- plantillas: equipos de las ligas nacionales ----
    nacionales = sorted({c for c in ESPN_LIGAS.values() if not any(w in c for w in COPAS)})
    mapa = {}                                              # nombre normalizado -> (codigo, id, nombre)
    def equipos(cod):
        d = get(f"{B}{cod}/teams?limit=100") or {}
        out = []
        for l in ((d.get("sports") or [{}])[0].get("leagues") or [{}])[0].get("teams", []) or []:
            t = l.get("team") or {}
            if t.get("id"): out.append((cod, t["id"], t.get("displayName", "")))
        return out
    with ThreadPoolExecutor(6) as ex:
        for lista in ex.map(equipos, nacionales):
            for cod, tid, nom in lista:
                mapa[norm(nom)] = (cod, tid, nom)
    pedir = {}
    for lid, noms in por_liga.items():
        for n in noms:
            m = mapa.get(norm(n))
            if m: pedir[m[1]] = m
    datos = {}
    with ThreadPoolExecutor(8) as ex:
        for tid, jug in ex.map(plantilla, [(m[0], m[1]) for m in pedir.values()]):
            if jug: datos[tid] = jug
    os.makedirs("plantillas", exist_ok=True)
    n_arch = 0
    for lid, noms in por_liga.items():
        eq = {}
        for n in sorted(noms):
            m = mapa.get(norm(n))
            if m and m[1] in datos:
                eq[n] = {"id": m[1], "jug": datos[m[1]]}
        if eq:
            json.dump({"actualizado": hoy, "equipos": eq}, open(f"plantillas/{lid}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            n_arch += 1
    print(f"Plantillas: {len(datos)} equipos con plantilla, {n_arch} archivos de liga")

    # ---- noticias de fichajes: equipos con partidos en los proximos 7 dias ----
    os.makedirs("noticias", exist_ok=True)
    cola = sorted({n for s in proximos.values() for n in s})[:MAX_NOTICIAS]
    res = {}
    with ThreadPoolExecutor(5) as ex:
        for nom, lista in ex.map(noticias, cola):
            if lista is not None: res[nom] = lista
    nn = 0
    for lid, noms in por_liga.items():
        ruta = f"noticias/{lid}.json"
        try: viejo = json.load(open(ruta, encoding="utf-8")).get("equipos", {})
        except Exception: viejo = {}
        eq = {n: res.get(n, viejo.get(n, [])) for n in noms}
        eq = {n: v for n, v in eq.items() if v}
        if eq:
            json.dump({"actualizado": hoy, "equipos": eq}, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            nn += len(eq)
    print(f"Noticias: {len(res)} equipos consultados, {nn} equipos con noticias")


if __name__ == "__main__":
    main()
