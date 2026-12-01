# Radar de Partidos - cuotas reales de casas de apuestas (OddsPapi, plan gratis)
# El plan gratis da pocas consultas al mes, asi que:
#   - una sola vuelta al dia (desde las 7:00 de Bogota), con maximo CUOTAS_DIA consultas;
#   - cada consulta trae TODA una tanda de hasta 5 torneos (odds-by-tournaments);
#   - la lista de torneos, mercados y equipos se guarda en op_cache.json y se renueva cada semana.
# La clave va en el secreto ODDS_KEY de GitHub. Nunca dentro de la app.
import json, os, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

OP = "https://api.oddspapi.io/v4/"
CASA = "bet365"
CUOTAS_DIA = 5            # consultas por dia (5 x 30 = 150 al mes + cache)
TOPE_MES = 190            # nunca se pasa de esto en el mes
CACHE = "op_cache.json"

# nuestro mercado -> (marketType, handicap, nombre de la salida en OddsPapi)
MERCADOS = {
    "1": ("1x2", 0.0, "1"), "X": ("1x2", 0.0, "X"), "2": ("1x2", 0.0, "2"),
    "1X": ("doublechance", 0.0, "1X"), "X2": ("doublechance", 0.0, "2X"), "12": ("doublechance", 0.0, "12"),
    "O15": ("totals", 1.5, "Over"), "U15": ("totals", 1.5, "Under"),
    "O25": ("totals", 2.5, "Over"), "U25": ("totals", 2.5, "Under"),
    "O35": ("totals", 3.5, "Over"), "U35": ("totals", 3.5, "Under"),
    "BTTS_SI": ("bothteamsscore", 0.0, "Yes"), "BTTS_NO": ("bothteamsscore", 0.0, "No"),
}
PAISES = {"World": "International", "USA": "USA", "South-Korea": "Republic of Korea"}


def _get(path, uso, **q):
    q["apiKey"] = os.environ["ODDS_KEY"]
    time.sleep(2.5)                     # OddsPapi pide esperar entre consultas (si no, error 429)
    uso["usadas"] = uso.get("usadas", 0) + 1
    with urllib.request.urlopen(OP + path + "?" + urllib.parse.urlencode(q), timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))


def _cache(uso, ahora, cargar, guardar):
    c = cargar(CACHE, {})
    try:
        viejo = not c.get("fecha") or ahora - datetime.fromisoformat(c["fecha"]) > timedelta(days=7)
    except Exception:
        viejo = True
    if viejo or not c.get("salidas") or not c.get("torneos") or not c.get("equipos"):
        ms = _get("markets", uso, sportId=10)
        salidas = {}
        for m in ms:
            if m.get("period") != "fulltime" or m.get("playerProp"):
                continue
            for k, (tipo, hc, nombre) in MERCADOS.items():
                if m.get("marketType") == tipo and float(m.get("handicap") or 0) == hc:
                    for o in m.get("outcomes", []):
                        if o.get("outcomeName") == nombre:
                            salidas[k] = [str(m["marketId"]), str(o["outcomeId"])]
        ts = _get("tournaments", uso, sportId=10)
        torneos = [{"id": t["tournamentId"], "n": t.get("tournamentName", ""), "c": t.get("categoryName", "")}
                   for t in ts]
        equipos = _get("participants", uso, sportId=10)
        c = {"fecha": ahora.isoformat(), "salidas": salidas, "torneos": torneos, "equipos": equipos}
        guardar(CACHE, c, ascii_=False)
        print(f"OddsPapi: cache renovada ({len(salidas)} mercados, {len(torneos)} torneos, {len(equipos)} equipos)")
    return c


def _torneo(p, torneos, parecido):
    pais = PAISES.get(p.get("pais"), p.get("pais") or "")
    mejor, nota = None, 0
    for t in torneos:
        cat = t["c"]
        if not (cat == pais or (pais == "International" and cat.startswith("International"))):
            continue
        n = parecido(p.get("liga"), t["n"])
        if n > nota:
            mejor, nota = t, n
    return mejor["id"] if mejor and nota >= 0.75 else None


def cuotas(dia, vivo, ahora, parecido, cargar, guardar, BOGOTA):
    """Pone cuotas reales de bet365 en los partidos de hoy (una vez al dia). Devuelve cuantos cambiaron."""
    if not os.environ.get("ODDS_KEY") or ahora.hour < 7:
        return 0
    hoy = ahora.strftime("%Y-%m-%d")
    vc = vivo.get("cuotas") or {}
    if vc.get("dia") == hoy:
        return 0
    uso = cargar("op_uso.json", {})
    mes = datetime.now(timezone.utc).strftime("%Y-%m")
    if uso.get("mes") != mes:
        uso = {"mes": mes, "usadas": 0}
    vivo["cuotas"] = {"dia": hoy}
    cambios = 0
    try:
        if uso["usadas"] + CUOTAS_DIA + 3 > TOPE_MES:
            print("OddsPapi: tope del mes alcanzado")
            return 0
        c = _cache(uso, ahora, cargar, guardar)
        # torneos de hoy, primero los que tienen picks (pick del dia y combinada pesan mas)
        importantes = {dia.get("pick_dia", {}).get("id")} | {x.get("id") for x in (dia.get("combinada") or {}).get("picks", [])}
        peso, por_torneo = {}, {}
        for p in dia["partidos"]:
            if p.get("estado_partido") not in (None, "NS", "TBD"):
                continue
            tid = _torneo(p, c["torneos"], parecido)
            if not tid:
                continue
            por_torneo.setdefault(tid, []).append(p)
            peso[tid] = peso.get(tid, 0) + (10 if p.get("id") in importantes else 3 if p.get("pick") else 0) + 0.01
        orden = sorted(peso, key=lambda t: -peso[t])[:CUOTAS_DIA * 5]
        fixtures = []
        for i in range(0, len(orden), 5):
            tanda = orden[i:i + 5]
            try:
                fixtures += _get("odds-by-tournaments", uso, tournamentIds=",".join(map(str, tanda)), bookmaker=CASA)
            except Exception as e:
                print("Aviso OddsPapi", tanda, e)
                if "429" in str(e):
                    time.sleep(8)
                    try:
                        fixtures += _get("odds-by-tournaments", uso, tournamentIds=",".join(map(str, tanda)), bookmaker=CASA)
                    except Exception as e2:
                        print("Aviso OddsPapi reintento", e2)
        eq = c["equipos"]
        for tid in orden:
            for p in por_torneo[tid]:
                try:
                    inicio = datetime.strptime(hoy + " " + p["hora"], "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
                except Exception:
                    continue
                mejor, nota = None, 0
                for f in fixtures:
                    if f.get("tournamentId") != tid:
                        continue
                    try:
                        ini = datetime.fromisoformat(f["startTime"].replace("Z", "+00:00"))
                    except Exception:
                        continue
                    if abs((ini - inicio).total_seconds()) > 1800:
                        continue
                    n = min(parecido(p.get("local"), eq.get(str(f.get("participant1Id")), "")),
                            parecido(p.get("visita"), eq.get(str(f.get("participant2Id")), "")))
                    if n > nota:
                        mejor, nota = f, n
                if not mejor or nota < 0.55:
                    continue
                bk = (mejor.get("bookmakerOdds") or {}).get(CASA) or {}
                if bk.get("suspended"):
                    continue
                mk = bk.get("markets") or {}
                cu = {}
                for k, (mid, oid) in c["salidas"].items():
                    try:
                        precio = mk[mid]["outcomes"][oid]["players"]["0"]["price"]
                        if precio and float(precio) > 1.01:          # 1.01 = mercado cerrado
                            cu[k] = round(float(precio), 2)
                    except Exception:
                        pass
                if not cu:
                    continue
                cu["casa"] = "bet365"
                p["cuotas"] = cu
                if p.get("pick") and p["pick"].get("mercado") in cu:
                    p["pick"]["cuota_real"] = cu[p["pick"]["mercado"]]
                cambios += 1
        # pick del dia y combinada con su cuota real
        por_id = {p["id"]: p for p in dia["partidos"]}
        pd = dia.get("pick_dia")
        if pd and por_id.get(pd.get("id"), {}).get("pick", {}).get("cuota_real"):
            pd["cuota_real"] = por_id[pd["id"]]["pick"]["cuota_real"]
        cb = dia.get("combinada")
        if cb and cb.get("picks"):
            total = 1.0
            for x in cb["picks"]:
                cr = por_id.get(x.get("id"), {}).get("pick", {}).get("cuota_real")
                if cr:
                    x["cuota_real"] = cr
                    total *= cr
                else:
                    total = None
                    break
            if total:
                cb["cuota_real"] = round(total, 2)
        print(f"OddsPapi: cuotas en {cambios} partidos ({len(fixtures)} partidos con cuota, {uso['usadas']} consultas este mes)")
    except Exception as e:
        print("Aviso cuotas", e)
    finally:
        guardar("op_uso.json", uso, indent=1)
    return cambios
