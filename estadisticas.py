# Radar de Partidos - historico de estadisticas (ESPN, gratis y sin clave)
# Baja los partidos terminados de las ligas de ESPN y guarda corners, tiros, tiros al arco y atajadas por equipo,
# y tiros / tiros al arco / atajadas por jugador. De ahi salen los promedios que usa el analisis.
#   stats_partidos.json  -> una fila por partido terminado
#   equipos_stats.json   -> promedios por equipo (a favor y en contra)
#   jugadores_stats.json -> promedios por jugador
import json, os, sys, time, urllib.request
from datetime import datetime, timezone, timedelta

BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
UA = {"User-Agent": "Mozilla/5.0 (compatible; RadarDePartidos)"}
DIAS = int(os.environ.get("DIAS", "120"))          # cuantos dias hacia atras
MAX_NUEVOS = int(os.environ.get("MAX_NUEVOS", "6000"))
DEBUG = os.environ.get("DEBUG_ROSTER", "")

def pedir(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))

def cargar(n, d):
    try:
        with open(n, encoding="utf-8") as f: return json.load(f)
    except Exception: return d

def num(v):
    try: return float(str(v).replace("%", ""))
    except Exception: return None

def stats(lista):
    out = {}
    for s in lista or []:
        if isinstance(s, dict) and s.get("name"):
            v = num(s.get("value", s.get("displayValue")))
            if v is not None: out[s["name"]] = v
    return out

def liga_codigos():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) or ".")
    from en_vivo import ESPN_LIGAS
    return sorted(set(ESPN_LIGAS.values()))

def resumen(cod, eid):
    js = pedir("%s%s/summary?event=%s" % (BASE, cod, eid))
    comp = ((js.get("header") or {}).get("competitions") or [{}])[0]
    lados = {}
    for c in comp.get("competitors") or []:
        t = c.get("team") or {}
        lados[str(t.get("id", ""))] = (c.get("homeAway"), t.get("displayName", ""))
    equipos = {}
    for t in (js.get("boxscore") or {}).get("teams") or []:
        tid = str((t.get("team") or {}).get("id", ""))
        st = stats(t.get("statistics"))
        equipos[tid] = {"c": st.get("wonCorners"), "t": st.get("totalShots"), "a": st.get("shotsOnTarget"),
                        "s": st.get("saves"), "f": st.get("foulsCommitted"), "am": st.get("yellowCards")}
    jug = []
    for r in js.get("rosters") or []:
        tid = str((r.get("team") or {}).get("id", ""))
        for j in r.get("roster") or []:
            a = j.get("athlete") or {}
            st = stats(j.get("stats"))
            if DEBUG and not jug:
                print("MUESTRA_ROSTER", json.dumps(j, ensure_ascii=False)[:900])
            if not st or not a.get("displayName"): continue
            pos = (j.get("position") or {}).get("abbreviation", "")
            jug.append({"n": a["displayName"], "e": tid, "p": pos, "g": st.get("totalGoals", st.get("goals", 0)),
                        "t": st.get("totalShots", 0), "a": st.get("shotsOnTarget", 0),
                        "s": st.get("saves", 0), "tit": 1 if j.get("starter") else 0})
    return lados, equipos, jug

def main():
    hoy = datetime.now(timezone.utc)
    desde = (hoy - timedelta(days=DIAS)).strftime("%Y-%m-%d")
    partidos = cargar("stats_partidos.json", {})
    acum_j = cargar("jugadores_acum.json", {})            # sumas por jugador (se va sumando partido a partido)
    nuevos = errores = 0
    for cod in liga_codigos():
        try:
            evs = []
            for anio in {(hoy - timedelta(days=DIAS)).year, hoy.year}:
                evs += pedir("%s%s/scoreboard?limit=1000&dates=%d" % (BASE, cod, anio)).get("events", [])
        except Exception as e:
            print("Aviso", cod, e); continue
        for e in evs:
            f = e.get("date", "")[:10]
            if f < desde or ((e.get("status") or {}).get("type") or {}).get("state") != "post": continue
            k = "%s:%s" % (cod, e.get("id"))
            if k in partidos: continue
            if nuevos >= MAX_NUEVOS: break
            try:
                lados, eq, jug = resumen(cod, e.get("id"))
                loc = next((v for v in lados.items() if v[1][0] == "home"), None)
                vis = next((v for v in lados.items() if v[1][0] == "away"), None)
                if not loc or not vis or loc[0] not in eq or vis[0] not in eq: continue
                co = (e.get("competitions") or [{}])[0]
                gol = {c.get("homeAway"): num(c.get("score")) for c in co.get("competitors") or []}
                partidos[k] = {"f": f, "liga": cod, "l": loc[1][1], "v": vis[1][1], "gl": gol.get("home"), "gv": gol.get("away"),
                               "L": eq[loc[0]], "V": eq[vis[0]]}
                for j in jug:
                    nom_eq = loc[1][1] if j["e"] == loc[0] else vis[1][1] if j["e"] == vis[0] else ""
                    if not nom_eq: continue
                    d = acum_j.setdefault(j["n"] + "|" + nom_eq, {"j": j["n"], "e": nom_eq, "p": j["p"], "n": 0, "g": 0, "t": 0, "a": 0, "s": 0})
                    d["n"] += 1; d["p"] = j["p"] or d["p"]
                    d["g"] += j["g"] or 0; d["t"] += j["t"] or 0; d["a"] += j["a"] or 0; d["s"] += j["s"] or 0
                nuevos += 1
            except Exception as ex:
                errores += 1
                if errores < 8: print("Aviso resumen", k, ex)
            time.sleep(0.12)
        print(cod, "nuevos hasta ahora:", nuevos)
        if nuevos >= MAX_NUEVOS: break

    # --- promedios por equipo ---
    acum = {}
    for p in partidos.values():
        for lado, rival, loc in (("L", "V", 1), ("V", "L", 0)):
            nom = p["l"] if lado == "L" else p["v"]
            a = acum.setdefault(nom, {"n": 0, "liga": p["liga"], "ligas": set()})
            a["n"] += 1; a["liga"] = p["liga"]; a["ligas"].add(p["liga"])
            for c in ("c", "t", "a", "s", "f", "am"):
                x, y = p[lado].get(c), p[rival].get(c)
                if x is not None: a["f_" + c] = a.get("f_" + c, 0) + x; a["nf_" + c] = a.get("nf_" + c, 0) + 1
                if y is not None: a["c_" + c] = a.get("c_" + c, 0) + y; a["nc_" + c] = a.get("nc_" + c, 0) + 1
    equipos = {}
    for nom, a in acum.items():
        d = {"n": a["n"], "liga": a["liga"], "ligas": sorted(a["ligas"])}
        for c in ("c", "t", "a", "s", "f", "am"):
            if a.get("nf_" + c): d["f_" + c] = round(a["f_" + c] / a["nf_" + c], 2)
            if a.get("nc_" + c): d["c_" + c] = round(a["c_" + c] / a["nc_" + c], 2)
        equipos[nom] = d
    # --- promedios por jugador (solo los que ya jugaron 3 partidos o mas) ---
    jugadores = {}
    for k, d in acum_j.items():
        if d["n"] >= 3:
            jugadores[k] = {"j": d["j"], "e": d["e"], "p": d["p"], "n": d["n"], "g": round(d["g"] / d["n"], 2),
                            "t": round(d["t"] / d["n"], 2), "a": round(d["a"] / d["n"], 2), "s": round(d["s"] / d["n"], 2)}
    for nombre, dato in (("stats_partidos.json", partidos), ("jugadores_acum.json", acum_j),
                         ("equipos_stats.json", equipos), ("jugadores_stats.json", jugadores)):
        with open(nombre, "w", encoding="utf-8") as fh:
            json.dump(dato, fh, ensure_ascii=False, separators=(",", ":"))
    print("Listo: %d partidos nuevos (%d errores). Total %d partidos, %d equipos, %d jugadores." %
          (nuevos, errores, len(partidos), len(equipos), len(jugadores)))

if __name__ == "__main__":
    main()
