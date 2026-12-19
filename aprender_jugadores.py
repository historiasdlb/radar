# Radar de Partidos - jugadores clave y bajas probables (ESPN no publica lesiones de futbol, asi que se deducen)
# 1) guarda la alineacion real de cada partido terminado de ESPN (alineaciones.json)
# 2) mide cuanto pesa cada jugador: goles+asistencias del equipo, y como le va al equipo CON y SIN el (jugadores.json)
# 3) marca "bajas probables" en los partidos que vienen: titular habitual que no fue convocado en los ultimos 2 partidos
import glob, json, os, re, unicodedata
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
import urllib.request

BOGOTA = timezone(timedelta(hours=-5))
FIN = ("FT", "AET", "PEN")
MAX_NUEVOS = 400
URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/summary?event={}"


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]", "", t).strip()


def pedir(a):
    codigo, eid = a
    try:
        req = urllib.request.Request(URL.format(codigo, eid), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return eid, json.loads(r.read().decode("utf-8"))
    except Exception:
        return eid, None


def estat(x, *claves):
    for s in x.get("stats") or []:
        if s.get("name") in claves:
            return s.get("value") or 0
    return 0


def resumir(fecha, codigo, s):
    eqs = []
    for r in s.get("rosters") or []:
        ini, ban, g, a = [], [], {}, {}
        for x in r.get("roster") or []:
            at = x.get("athlete") or {}
            pid = str(at.get("id") or "")
            if not pid:
                continue
            fila = [pid, at.get("displayName", ""), (x.get("position") or {}).get("abbreviation", "")]
            (ini if x.get("starter") else ban).append(fila)
            if estat(x, "totalGoals", "goals"): g[pid] = int(estat(x, "totalGoals", "goals"))
            if estat(x, "goalAssists", "assists"): a[pid] = int(estat(x, "goalAssists", "assists"))
        t = r.get("team") or {}
        eqs.append({"id": str(t.get("id")), "n": t.get("displayName", ""), "h": r.get("homeAway"), "s": ini, "b": ban, "g": g, "a": a})
    comp = ((s.get("header") or {}).get("competitions") or [{}])[0]
    marc = {c.get("homeAway"): c.get("score") for c in comp.get("competitors", [])}
    try:
        gl, gv = int(marc.get("home")), int(marc.get("away"))
    except Exception:
        return None
    if len(eqs) != 2 or not eqs[0]["s"] or not eqs[1]["s"]:
        return None
    return {"f": fecha, "c": codigo, "eq": eqs, "gl": gl, "gv": gv}


def main():
    from en_vivo import ESPN_LIGAS
    ahora = datetime.now(BOGOTA)
    cache = json.load(open("alineaciones.json", encoding="utf-8")) if os.path.exists("alineaciones.json") else {}
    pend = []
    for ruta in sorted(glob.glob("dias/*.json"), reverse=True):
        d = json.load(open(ruta, encoding="utf-8"))
        for p in d.get("partidos", []):
            if p.get("fuente") == "espn" and p.get("estado_partido") in FIN and p.get("id", 0) >= 80000000:
                eid = str(p["id"] - 80000000)
                if eid not in cache and ESPN_LIGAS.get(p.get("liga_id")):
                    pend.append((ESPN_LIGAS[p["liga_id"]], eid, ruta[5:15]))
    # historial: marcadores de los ultimos 75 dias de las ligas que aparecen en los dias guardados
    codigos = sorted({c for c, _, _ in pend} | {ESPN_LIGAS[p["liga_id"]] for ruta in glob.glob("dias/*.json")
                      for p in json.load(open(ruta, encoding="utf-8")).get("partidos", []) if p.get("fuente") == "espn" and p.get("liga_id") in ESPN_LIGAS})
    hechos = set(json.load(open("alineaciones_dias.json"))) if os.path.exists("alineaciones_dias.json") else set()
    faltan = [(ahora - timedelta(days=k)).strftime("%Y%m%d") for k in range(1, 76)]
    faltan = [d for d in faltan if d not in hechos][:3]
    def tabla(a):
        cod, dia = a
        try:
            req = urllib.request.Request(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{cod}/scoreboard?dates={dia}", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return cod, json.loads(r.read().decode("utf-8")).get("events", [])
        except Exception as ex:
            return cod, None
    vistos = {e for _, e, _ in pend}
    for dia in faltan:
        bien = 0
        with ThreadPoolExecutor(5) as ex:
            for cod, evs in ex.map(tabla, [(c, dia) for c in codigos]):
                if evs is None: continue
                bien += 1
                for e in evs:
                    if e.get("status", {}).get("type", {}).get("completed") and str(e["id"]) not in cache and str(e["id"]) not in vistos:
                        pend.append((cod, str(e["id"]), (e.get("date") or "")[:10])); vistos.add(str(e["id"]))
        print('dia', dia, 'ligas ok', bien, 'de', len(codigos), 'pend', len(pend))
        if bien >= len(codigos) * 0.8: hechos.add(dia)
    json.dump(sorted(hechos), open("alineaciones_dias.json", "w"))
    pend.sort(key=lambda x: x[2], reverse=True)
    pend = pend[:MAX_NUEVOS]
    with ThreadPoolExecutor(8) as ex:
        for (cod, eid, f), (_, s) in zip(pend, ex.map(pedir, [(c, e) for c, e, _ in pend])):
            if s:
                r = resumir(f, cod, s)
                cache[eid] = r if r else {"vacio": 1, "f": f}
    lim = (ahora - timedelta(days=150)).strftime("%Y-%m-%d")
    cache = {k: v for k, v in cache.items() if v.get("f", "9") >= lim}
    json.dump(cache, open("alineaciones.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Alineaciones: {len(cache)} partidos guardados, {len(pend)} nuevos")

    if "--solo-alineaciones" in __import__("sys").argv:
        return
    # historial por equipo (orden cronologico)
    por_eq = {}
    for eid, m in sorted(cache.items(), key=lambda kv: kv[1].get("f", "")):
        if m.get("vacio"):
            continue
        for i, e in enumerate(m["eq"]):
            gf, gc = (m["gl"], m["gv"]) if i == 0 else (m["gv"], m["gl"])
            por_eq.setdefault(e["id"], {"n": e["n"], "m": []})["m"].append(
                {"f": m["f"], "gf": gf, "gc": gc, "pts": 3 if gf > gc else 1 if gf == gc else 0, "s": e["s"], "b": e["b"], "g": e["g"], "a": e["a"]})

    equipos, efecto = {}, {"con": [], "sin": []}
    for tid, info in por_eq.items():
        ms = info["m"]
        n = len(ms)
        if n < 6:
            continue
        gtot = sum(sum(m["g"].values()) for m in ms) or 1
        atot = sum(sum(m["a"].values()) for m in ms) or 1
        jug = {}
        for m in ms:
            for pid, nom, pos in m["s"]:
                j = jug.setdefault(pid, {"nombre": nom, "pos": pos, "ini": 0, "g": 0, "a": 0})
                j["ini"] += 1
            for pid, nom, pos in m["s"] + m["b"]:
                j = jug.setdefault(pid, {"nombre": nom, "pos": pos, "ini": 0, "g": 0, "a": 0})
            for pid, v in m["g"].items():
                if pid in jug: jug[pid]["g"] += v
            for pid, v in m["a"].items():
                if pid in jug: jug[pid]["a"] += v
        clave = []
        for pid, j in jug.items():
            if j["ini"] < n * 0.5:
                continue
            con = [m for m in ms if any(x[0] == pid for x in m["s"])]
            sin = [m for m in ms if not any(x[0] == pid for x in m["s"] + m["b"])]    # ni convocado = baja probable
            peso = (j["g"] / gtot + 0.5 * j["a"] / atot) / 1.5 if gtot > 1 else 0
            d = {"id": pid, "nombre": j["nombre"], "pos": j["pos"], "ini": j["ini"], "goles": j["g"], "asist": j["a"], "peso": round(peso, 3)}
            if len(con) >= 4 and len(sin) >= 2:
                f = lambda L, k: sum(x[k] for x in L) / len(L)
                d["con"] = {"n": len(con), "pts": round(f(con, "pts"), 2), "gf": round(f(con, "gf"), 2), "gc": round(f(con, "gc"), 2)}
                d["sin"] = {"n": len(sin), "pts": round(f(sin, "pts"), 2), "gf": round(f(sin, "gf"), 2), "gc": round(f(sin, "gc"), 2)}
                d["delta_pts"] = round(d["con"]["pts"] - d["sin"]["pts"], 2)
                if peso >= 0.18:
                    efecto["con"].append(d["con"]["gf"]); efecto["sin"].append(d["sin"]["gf"])
            clave.append(d)
        clave.sort(key=lambda x: -x["peso"])
        equipos[tid] = {"nombre": info["n"], "partidos": n, "clave": clave[:6]}

    resumen = {}
    if len(efecto["con"]) >= 10:
        resumen = {"jugadores": len(efecto["con"]), "gf_con": round(sum(efecto["con"]) / len(efecto["con"]), 2),
                   "gf_sin": round(sum(efecto["sin"]) / len(efecto["sin"]), 2)}

    # bajas probables en partidos que vienen
    nombres = {norm(v["n"]): k for k, v in por_eq.items()}
    def equipo_de(nom):
        k = nombres.get(norm(nom))
        if k: return k
        for nn, kk in nombres.items():
            if len(nn) > 4 and (nn in norm(nom) or norm(nom) in nn): return kk
        return None
    def bajas(tid):
        ms = por_eq.get(tid, {}).get("m", [])
        if len(ms) < 6: return []
        ult2, ult8 = ms[-2:], ms[-8:]
        out = []
        for c in equipos.get(tid, {}).get("clave", []):
            ini8 = sum(1 for m in ult8 if any(x[0] == c["id"] for x in m["s"]))
            fuera2 = all(not any(x[0] == c["id"] for x in m["s"] + m["b"]) for m in ult2)
            if ini8 >= 4 and fuera2:
                out.append({"nombre": c["nombre"], "pos": c["pos"], "peso": c["peso"], "goles": c["goles"], "asist": c["asist"],
                            "delta": c.get("delta_pts")})
        return out[:3]
    marcados = 0
    for ruta in sorted(glob.glob("dias/*.json")):
        if ruta[5:15] < ahora.strftime("%Y-%m-%d"): continue
        d = json.load(open(ruta, encoding="utf-8")); cambio = False
        for p in d.get("partidos", []):
            if p.get("estado_partido") not in ("NS", "TBD", None, ""): continue
            b = {}
            for lado, nom in (("local", p.get("local")), ("visita", p.get("visita"))):
                tid = equipo_de(nom)
                if tid and bajas(tid): b[lado] = bajas(tid)
            if b: p["bajas"] = b; marcados += 1; cambio = True
            elif "bajas" in p: del p["bajas"]; cambio = True
        if cambio: json.dump(d, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "equipos": len(equipos), "efecto": resumen, "ejemplos": sorted(
        [dict(e, equipo=v["nombre"]) for v in equipos.values() for e in v["clave"] if e.get("delta_pts") is not None and e["peso"] >= 0.18],
        key=lambda x: -abs(x["delta_pts"]))[:12], "equipos_detalle": equipos}, open("jugadores.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    ligero = {tid: [[c["nombre"], c["peso"], c.get("delta_pts")] for c in v["clave"][:3] if c["peso"] >= 0.1] for tid, v in equipos.items()}
    json.dump({"actualizado": ahora.strftime("%Y-%m-%d"), "equipos": {k: v for k, v in ligero.items() if v}}, open("jugadores_clave.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Jugadores: {len(equipos)} equipos, partidos con bajas probables: {marcados}, efecto: {resumen}")


if __name__ == "__main__":
    main()
