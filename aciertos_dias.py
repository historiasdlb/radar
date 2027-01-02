"""Aciertos por dia, permanentes (el historial solo guarda los ultimos 1000 picks).
aciertos_dias.json = {"2026-12-26": {"g": 70, "p": 20}, ...}
Un dia se reescribe solo si el historial tiene al menos tantos picks cerrados como ya guardados."""
import json, os

RUTA = "aciertos_dias.json"


def registrar(hist):
    try:
        try:
            with open(RUTA, encoding="utf-8") as f:
                dias = json.load(f)
        except Exception:
            dias = {}
        ahora = {}
        for h in hist.get("picks", []):
            if h.get("estado") in ("ganado", "perdido"):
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
        g = sum(d["g"] for d in dias.values())
        p = sum(d["p"] for d in dias.values())
        hist["resumen"] = {"ganados": g, "perdidos": p,
                           "acierto": round(g / (g + p), 3) if g + p else 0}
    except Exception as e:
        print("Aviso aciertos_dias:", e)
    return hist
