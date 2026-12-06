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


# Ligas extra: salen en la pestana Ligas y tambien sirven para calcular picks.
# (id de liga en API-Football, nombre, codigo ESPN). Si ESPN no tiene una, se salta sola.
LIGAS_EXTRA = [
    (41, "League One", "eng.3"), (42, "League Two", "eng.4"), (43, "National League", "eng.5"),
    (79, "2. Bundesliga", "ger.2"), (80, "3. Liga", "ger.3"), (141, "Segunda Division", "esp.2"),
    (136, "Serie B", "ita.2"), (62, "Ligue 2", "fra.2"), (203, "Super Lig", "tur.1"),
    (179, "Scottish Premiership", "sco.1"), (144, "Pro League", "bel.1"), (197, "Super League", "gre.1"),
    (207, "Super League", "sui.1"), (218, "Bundesliga", "aut.1"), (119, "Superliga", "den.1"),
    (103, "Eliteserien", "nor.1"), (113, "Allsvenskan", "swe.1"), (235, "Premier League", "rus.1"),
    (98, "J1 League", "jpn.1"), (292, "K League 1", "kor.1"), (169, "Super League", "chn.1"),
    (188, "A-League", "aus.1"), (72, "Serie B Brasil", "bra.2"), (307, "Saudi Pro League", "sau.1"),
    (89, "Eerste Divisie", "ned.2"), (95, "Liga Portugal 2", "por.2"), (3, "Europa League", "uefa.europa"),
    (848, "Conference League", "uefa.europa.conf"), (13, "Libertadores", "conmebol.libertadores"),
    (11, "Sudamericana", "conmebol.sudamericana"), (240, "Torneo BetPlay", "col.2"),
    (129, "Primera Nacional", "arg.2"), (106, "Ekstraklasa", "pol.1"), (345, "Czech Liga", "cze.1"),
    (210, "HNL", "cro.1"), (286, "Super Liga", "srb.1"), (283, "Liga I", "rou.1"),
    (333, "Premier League Ucrania", "ukr.1"), (233, "Egyptian Premier League", "egy.1"),
    (288, "Premier Soccer League", "rsa.1"), (255, "USL Championship", "usa.usl.1"),
    (323, "Indian Super League", "ind.1"), (274, "Liga 1 Indonesia", "idn.1"),
    (296, "Thai League", "tha.1"), (305, "Qatar Stars League", "qat.1"),
]


PAIS_EXTRA = {'eng.3': 'Inglaterra', 'eng.4': 'Inglaterra', 'eng.5': 'Inglaterra', 'ger.2': 'Alemania', 'ger.3': 'Alemania', 'esp.2': 'España', 'ita.2': 'Italia', 'fra.2': 'Francia', 'tur.1': 'Turquía', 'sco.1': 'Escocia', 'bel.1': 'Bélgica', 'gre.1': 'Grecia', 'sui.1': 'Suiza', 'aut.1': 'Austria', 'den.1': 'Dinamarca', 'nor.1': 'Noruega', 'swe.1': 'Suecia', 'rus.1': 'Rusia', 'jpn.1': 'Japón', 'kor.1': 'Corea del Sur', 'chn.1': 'China', 'aus.1': 'Australia', 'bra.2': 'Brasil', 'sau.1': 'Arabia Saudita', 'ned.2': 'Países Bajos', 'por.2': 'Portugal', 'uefa.europa': 'Europa', 'uefa.europa.conf': 'Europa', 'conmebol.libertadores': 'Sudamérica', 'conmebol.sudamericana': 'Sudamérica', 'col.2': 'Colombia', 'arg.2': 'Argentina', 'pol.1': 'Polonia', 'cze.1': 'Chequia', 'cro.1': 'Croacia', 'srb.1': 'Serbia', 'rou.1': 'Rumania', 'ukr.1': 'Ucrania', 'egy.1': 'Egipto', 'rsa.1': 'Sudáfrica', 'usa.usl.1': 'Estados Unidos', 'ind.1': 'India', 'idn.1': 'Indonesia', 'tha.1': 'Tailandia', 'qat.1': 'Catar'}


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
    # ligas extra (ESPN, gratis)
    try:
        ant_x = anterior
    except Exception:
        ant_x = {}
    extra = []
    for liga_id, nombre, codigo in LIGAS_EXTRA:
        try:
            temporada, grupos = tabla_espn(codigo)
            time.sleep(0.5)
            if not grupos:
                raise RuntimeError("tabla vacia")
            extra.append({"liga": liga_id, "nombre": nombre, "pais": PAIS_EXTRA.get(codigo, ""), "temporada": temporada or ahora.year,
                          "actualizado": hoy, "fuente": "espn", "grupos": grupos})
            print(f"[extra] {nombre}: {sum(len(g) for g in grupos)} equipos")
        except Exception as e:
            print(f"Aviso extra {nombre} ({codigo}): {e}")
            if liga_id in ant_x and ant_x[liga_id].get("grupos"):
                extra.append(ant_x[liga_id])
    salida.extend(x for x in extra if x["liga"] not in {l["liga"] for l in salida})
    print(f"Extra: {len(extra)} ligas")


    if not salida:
        print("No se obtuvo ninguna tabla; se deja ligas.json como estaba.")
    else:
        tmp = "ligas.json.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "ligas": salida}, f,
                      ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, "ligas.json")
        # foto de las tablas ANTES de los partidos del dia (la primera corrida de cada dia): sirve para la tabla en vivo
        try:
            dia = json.load(open("tablas_dia.json", encoding="utf-8")) if os.path.exists("tablas_dia.json") else {}
            if dia.get("fecha") != hoy:
                with open("tablas_dia.json", "w", encoding="utf-8") as f:
                    json.dump({"fecha": hoy, "ligas": salida}, f, ensure_ascii=False, separators=(",", ":"))
        except Exception as e:
            print("Aviso foto del dia:", e)
        print(f"Listo: {len(salida)} ligas en ligas.json")


if __name__ == "__main__":
    main()
