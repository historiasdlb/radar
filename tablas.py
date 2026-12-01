# Radar de Partidos - tablas de posiciones (pestana Ligas)
# Corre despues de actualizar.py, una vez al dia. No gasta consultas de API-Football.
#   - football-data.org: las 12 ligas grandes (oficial, gratis, 10 consultas por minuto)
#   - ESPN: Liga BetPlay y el resto de Latinoamerica (gratis, sin key, no oficial)
# Genera ligas.json con el mismo formato que ya lee la app.
import json, os, time, urllib.request
from datetime import datetime, timedelta, timezone

BOGOTA = timezone(timedelta(hours=-5))
FD_TOKEN = os.environ.get("FD_TOKEN", "")

# (id de liga en API-Football, nombre en la app, pais, fuente, codigo)
LIGAS = [
    (239, "Liga BetPlay", "Colombia", "espn", "col.1"),
    (39, "Premier League", "Inglaterra", "fd", "PL"),
    (140, "La Liga", "España", "fd", "PD"),
    (135, "Serie A", "Italia", "fd", "SA"),
    (78, "Bundesliga", "Alemania", "fd", "BL1"),
    (61, "Ligue 1", "Francia", "fd", "FL1"),
    (2, "Champions League", "Europa", "fd", "CL"),
    (94, "Primeira Liga", "Portugal", "fd", "PPL"),
    (88, "Eredivisie", "Países Bajos", "fd", "DED"),
    (40, "Championship", "Inglaterra", "fd", "ELC"),
    (71, "Brasileirao", "Brasil", "fd", "BSA"),
    (128, "Liga Argentina", "Argentina", "espn", "arg.1"),
    (262, "Liga MX", "México", "espn", "mex.1"),
    (265, "Liga de Chile", "Chile", "espn", "chi.1"),
    (281, "Liga 1 Peru", "Perú", "espn", "per.1"),
    (242, "Liga Pro Ecuador", "Ecuador", "espn", "ecu.1"),
    (268, "Liga Uruguay", "Uruguay", "espn", "uru.1"),
    (250, "Liga Paraguay", "Paraguay", "espn", "par.1"),
    (299, "Liga Venezuela", "Venezuela", "espn", "ven.1"),
    (344, "Liga Bolivia", "Bolivia", "espn", "bol.1"),
    (253, "MLS", "Estados Unidos", "espn", "usa.1"),
]


def bajar(url, headers=None):
    h = {"User-Agent": "Mozilla/5.0"}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------- football-data.org ----------
def tabla_fd(codigo):
    datos = bajar(f"https://api.football-data.org/v4/competitions/{codigo}/standings",
                  {"X-Auth-Token": FD_TOKEN})
    temporada = int(((datos.get("season") or {}).get("startDate") or "0")[:4] or 0)
    grupos = []
    for st in datos.get("standings", []):
        if st.get("type") != "TOTAL":
            continue
        g = []
        for t in st.get("table", []):
            eq = t.get("team") or {}
            g.append({"pos": t.get("position"), "id": eq.get("id"),
                      "equipo": eq.get("shortName") or eq.get("name") or "",
                      "nombres": [n for n in (eq.get("name"), eq.get("shortName"), eq.get("tla")) if n],
                      "escudo": eq.get("crest") or "",
                      "pj": t.get("playedGames"), "pg": t.get("won"), "pe": t.get("draw"), "pp": t.get("lost"),
                      "gf": t.get("goalsFor"), "gc": t.get("goalsAgainst"),
                      "pts": t.get("points"), "dg": t.get("goalDifference"),
                      "forma": (t.get("form") or "").replace(",", ""),
                      "grupo": (st.get("group") or "").replace("_", " ").title() if st.get("group") else ""})
        if g:
            grupos.append(g)
    return temporada, grupos


# ---------- ESPN ----------
def _num(stats, *nombres):
    for n in nombres:
        if n in stats:
            try:
                return int(round(float(stats[n])))
            except Exception:
                pass
    return None


def tabla_espn(codigo):
    datos = bajar(f"https://site.api.espn.com/apis/v2/sports/soccer/{codigo}/standings")
    bloques = datos.get("children") or [datos]
    temporada = 0
    grupos = []
    for b in bloques:
        st = b.get("standings") or {}
        temporada = temporada or st.get("season") or (b.get("season") or {}).get("year") or 0
        filas = []
        for e in st.get("entries", []):
            eq = e.get("team") or {}
            stats = {}
            for s in e.get("stats", []):
                if s.get("name") is not None and s.get("value") is not None:
                    stats[s["name"]] = s["value"]
            logos = eq.get("logos") or []
            filas.append({"pos": _num(stats, "rank"), "id": eq.get("id"),
                          "equipo": eq.get("shortDisplayName") or eq.get("displayName") or eq.get("name") or "",
                          "nombres": [n for n in (eq.get("displayName"), eq.get("shortDisplayName"), eq.get("name"),
                                                  eq.get("location"), eq.get("abbreviation")) if n],
                          "escudo": (logos[0].get("href") if logos and isinstance(logos[0], dict) else "") or "",
                          "pj": _num(stats, "gamesPlayed"), "pg": _num(stats, "wins"),
                          "pe": _num(stats, "ties"), "pp": _num(stats, "losses"),
                          "gf": _num(stats, "pointsFor"), "gc": _num(stats, "pointsAgainst"),
                          "pts": _num(stats, "points"), "dg": _num(stats, "pointDifferential"),
                          "forma": "", "grupo": b.get("name", "") if len(bloques) > 1 else ""})
        if not filas:
            continue
        for f in filas:                      # la app espera numeros, nunca null
            for k in ("pj", "pg", "pe", "pp", "gf", "gc", "pts", "dg"):
                if f[k] is None:
                    f[k] = 0
        # ordenar por posicion (ESPN no siempre las entrega en orden)
        filas.sort(key=lambda f: (f["pos"] is None, f["pos"] or 0, -(f["pts"] or 0)))
        for i, f in enumerate(filas):
            if f["pos"] is None:
                f["pos"] = i + 1
        grupos.append(filas)
    return int(temporada or 0), grupos


def main():
    ahora = datetime.now(BOGOTA)
    hoy = ahora.strftime("%Y-%m-%d")
    anterior = {l["liga"]: l for l in (json.load(open("ligas.json", encoding="utf-8")) if os.path.exists("ligas.json")
                                        else {"ligas": []}).get("ligas", [])}
    salida = []
    for liga_id, nombre, pais, fuente, codigo in LIGAS:
        try:
            if fuente == "fd":
                if not FD_TOKEN:
                    raise RuntimeError("falta FD_TOKEN")
                temporada, grupos = tabla_fd(codigo)
                time.sleep(7)                 # limite gratis: 10 consultas por minuto
            else:
                temporada, grupos = tabla_espn(codigo)
                time.sleep(1)
            if not grupos:
                raise RuntimeError("tabla vacia")
            salida.append({"liga": liga_id, "nombre": nombre, "pais": pais,
                           "temporada": temporada or ahora.year, "actualizado": hoy,
                           "fuente": fuente, "grupos": grupos})
            print(f"{nombre}: {sum(len(g) for g in grupos)} equipos")
        except Exception as e:
            print(f"Aviso {nombre} ({codigo}): {e}")
            if liga_id in anterior and anterior[liga_id].get("grupos"):
                salida.append(anterior[liga_id])      # se deja la tabla de ayer
    if not salida:
        print("No se obtuvo ninguna tabla; se deja ligas.json como estaba.")
        return
    tmp = "ligas.json.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "ligas": salida}, f,
                  ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, "ligas.json")
    print(f"Listo: {len(salida)} ligas en ligas.json")


if __name__ == "__main__":
    main()
