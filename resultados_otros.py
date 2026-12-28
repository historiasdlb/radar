# Radar de Partidos - resultado de los picks de NBA, NFL, NHL y MLB apenas termina el partido.
# Corre cada 10 min (en_vivo.yml). Antes solo se revisaba al dia siguiente y el pick desaparecia al empezar el partido.
#   - marca ganado/perdido en historial_<dep>.json
#   - deja en <dep>.json los picks de hoy con estado, marcador y en_juego, aunque el partido ya haya empezado
import json, urllib.request
from datetime import datetime, timedelta
import actualizar as fb

BASE = "https://site.api.espn.com/apis"
DEPS = {
    "baloncesto": dict(ruta="basketball/nba", picks="baloncesto.json", hist="historial_baloncesto.json"),
    "nfl": dict(ruta="football/nfl", picks="nfl.json", hist="historial_nfl.json"),
    "nhl": dict(ruta="hockey/nhl", picks="nhl.json", hist="historial_nhl.json"),
    "mlb": dict(ruta="baseball/mlb", picks="mlb.json", hist="historial_mlb.json"),
}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def acierto(h, pl, pv):
    m, ln, tot = h["mercado"], h.get("linea"), h.get("total")
    if m == "ML_L": return pl > pv
    if m == "ML_V": return pv > pl
    if m == "H_L" and ln is not None: return (pl - pv + ln) > 0
    if m == "H_V" and ln is not None: return (pv - pl - ln) > 0
    if m == "O" and tot: return (pl + pv) > tot
    if m == "U" and tot: return (pl + pv) < tot
    return None


def correr(dep, c, ahora):
    hoy = ahora.strftime("%Y-%m-%d")
    ayer = (ahora - timedelta(days=1)).strftime("%Y-%m-%d")
    hist = fb.cargar(c["hist"], None)
    if not hist:
        return
    activos = [h for h in hist["picks"] if h["fecha"] >= ayer]
    if not activos:
        return
    eventos = {}
    for f in sorted({h["fecha"] for h in activos} | {hoy}):
        f0 = datetime.strptime(f, "%Y-%m-%d")
        for dd in (f0, f0 + timedelta(days=1)):
            try:
                d = get(f'{BASE}/site/v2/sports/{c["ruta"]}/scoreboard?dates={dd.strftime("%Y%m%d")}&limit=100')
            except Exception as e:
                print(dep, "sin datos ESPN:", e)
                return
            for x in d.get("events", []):
                eventos[str(x["id"])] = x
    print(dep, "picks activos:", len(activos), "partidos ESPN:", len(eventos))
    en_juego, cambios = set(), 0
    for h in activos:
        e = eventos.get(str(h["id"]))
        if not e:
            continue
        ini = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(fb.BOGOTA)
        if not h.get("hora"):
            h["hora"] = ini.strftime("%H:%M"); cambios += 1
        tipo = e["status"]["type"]
        if tipo.get("state") == "in":
            en_juego.add(str(h["id"]))
        if h["estado"] != "pendiente" or not tipo.get("completed"):
            continue
        comp = e["competitions"][0]
        loc = next(t for t in comp["competitors"] if t["homeAway"] == "home")
        vis = next(t for t in comp["competitors"] if t["homeAway"] == "away")
        try:
            pl, pv = int(float(loc["score"])), int(float(vis["score"]))
        except Exception:
            continue
        ok = acierto(h, pl, pv)
        if ok is None:
            continue
        h["marcador"] = f"{pl}-{pv}"
        h["estado"] = "anulado" if pl == pv else ("ganado" if ok else "perdido")
        cambios += 1
        print(f'{dep}: {h["partido"]} {h["marcador"]} -> {h["estado"]}')
    g = sum(1 for h in hist["picks"] if h["estado"] == "ganado")
    cer = sum(1 for h in hist["picks"] if h["estado"] in ("ganado", "perdido"))
    hist["resumen"] = {"ganados": g, "perdidos": cer - g, "acierto": round(g / cer, 3) if cer else 0}
    if cambios:
        fb.guardar(c["hist"], hist)

    # picks del dia con su resultado (los que ya empezaron dejan de venir como 'programados')
    pj = fb.cargar(c["picks"], None) or {"fecha": hoy, "pick_dia": None, "picks": []}
    por_hist = {str(h["id"]): h for h in hist["picks"]}
    visibles = {str(p["id"]) for p in pj.get("picks", [])}
    antes = json.dumps(pj.get("picks", []), sort_keys=True)
    nuevos = list(pj.get("picks", []))
    for h in hist["picks"]:
        if str(h["id"]) in visibles:
            continue
        if h["fecha"] >= hoy or (h["fecha"] == ayer and h["estado"] == "pendiente"):
            nuevos.append({k: h[k] for k in ("mercado", "texto", "prob", "id", "partido", "fecha", "hora", "liga", "linea", "total") if k in h})
    for p in nuevos:
        h = por_hist.get(str(p["id"]))
        if h:
            p["estado"] = h["estado"]
            p["marcador"] = h.get("marcador", "")
        p["en_juego"] = str(p["id"]) in en_juego
    nuevos.sort(key=lambda x: (x.get("fecha", ""), x.get("hora", "")))
    if json.dumps(nuevos, sort_keys=True) != antes:
        pj["picks"] = nuevos
        pj["actualizado"] = ahora.strftime("%Y-%m-%d %H:%M")
        fb.guardar(c["picks"], pj)
        print(dep, "picks guardados:", len(nuevos))


def main():
    ahora = datetime.now(fb.BOGOTA)
    for dep, c in DEPS.items():
        try:
            correr(dep, c, ahora)
        except Exception as e:
            print(f"{dep}: error {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
