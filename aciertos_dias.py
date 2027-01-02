"""Aciertos por dia, permanentes (el historial solo guarda los ultimos 1000 picks).
aciertos_dias.json = {"2026-12-26": {"g": 70, "p": 20}, ...}
Un dia se reescribe solo si el historial tiene al menos tantos picks cerrados como ya guardados."""
import json, os

RUTA = "aciertos_dias.json"
DESDE = "2026-11-29"     # primer dia recuperado del historial del repositorio
OTROS = ("historial_baloncesto.json", "historial_nfl.json", "historial_nhl.json", "historial_mlb.json")


def registrar(hist):
    try:
        try:
            with open(RUTA, encoding="utf-8") as f:
                dias = json.load(f)
        except Exception:
            dias = {}
        ahora = {}
        picks = list(hist.get("picks", []))
        for n in OTROS:      # todos los deportes juntos (el cerebro completo de la app)
            try:
                with open(n, encoding="utf-8") as f:
                    picks += json.load(f).get("picks", [])
            except Exception:
                pass
        for h in picks:
            if h.get("fecha", "") >= DESDE and h.get("estado") in ("ganado", "perdido"):
                d = ahora.setdefault(h["fecha"], {"g": 0, "p": 0})
                d["g" if h["estado"] == "ganado" else "p"] += 1
        for f, d in ahora.items():
            o = dias.get(f)
            if not o or d["g"] + d["p"] >= o["g"] + o["p"]:
                dias[f] = d
        dias = dict(sorted(dias.items()))
        tmp = RUTA + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dias, f, separators=(",", ":"))
        os.replace(tmp, RUTA)
    except Exception as e:
        print("Aviso aciertos_dias:", e)
    return hist
