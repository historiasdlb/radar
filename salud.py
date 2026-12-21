#!/usr/bin/env python3
"""Vigilante de salud del robot.

Revisa que los datos esten frescos y completos y escribe salud.json con un estado
("ok", "atencion" o "falla") y la lista de avisos. No cambia ningun pick ni dato:
solo vigila. Si algo falla, el aviso queda a la vista (y en el resumen de GitHub Actions).
"""
import json, os, glob, datetime, collections

RAIZ = os.path.dirname(os.path.abspath(__file__))
BOG = datetime.timezone(datetime.timedelta(hours=-5))


def cargar(ruta, defecto=None):
    try:
        with open(os.path.join(RAIZ, ruta), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def edad_horas(texto, ahora):
    """'2026-12-20 21:40' (hora Bogota) -> horas desde entonces."""
    try:
        t = datetime.datetime.strptime(texto, "%Y-%m-%d %H:%M").replace(tzinfo=BOG)
        return (ahora - t).total_seconds() / 3600
    except Exception:
        return None


def main():
    ahora = datetime.datetime.now(BOG)
    hoy = ahora.date()
    av = []          # (gravedad, texto)  gravedad: 2 falla, 1 atencion
    m = {}

    # 1) datos frescos
    tv = cargar("tablas_vivo.json", {}) or {}
    e = edad_horas(tv.get("actualizado", ""), ahora)
    m["vivo_horas"] = None if e is None else round(e, 1)
    if e is None:
        av.append((1, "No se pudo leer cuándo se actualizó el vivo."))
    elif e > 3:
        av.append((2, f"El flujo en vivo lleva {e:.1f} horas sin actualizarse."))
    elif e > 1:
        av.append((1, f"El flujo en vivo lleva {e:.1f} horas sin actualizarse."))

    h = cargar("hoy.json", {}) or {}
    e = edad_horas(h.get("actualizado", ""), ahora)
    m["diario_horas"] = None if e is None else round(e, 1)
    if e is not None and e > 30:
        av.append((2, f"El análisis diario lleva {e:.0f} horas sin correr."))
    elif e is not None and e > 26:
        av.append((1, f"El análisis diario se está retrasando ({e:.0f} horas)."))

    # 2) hay dias por delante
    futuros = 0
    for i in range(0, 4):
        d = hoy + datetime.timedelta(days=i)
        if os.path.exists(os.path.join(RAIZ, "dias", d.isoformat() + ".json")):
            futuros += 1
    m["dias_adelante"] = futuros
    if futuros < 2:
        av.append((2, f"Solo hay {futuros} día(s) con pronósticos por delante."))
    elif futuros < 3:
        av.append((1, "Faltan días por delante en el calendario."))

    # 3) hoy: fuentes y completitud
    d0 = cargar(f"dias/{hoy.isoformat()}.json", {}) or {}
    ps = d0.get("partidos", [])
    m["partidos_hoy"] = len(ps)
    if ps:
        fu = collections.Counter(p.get("fuente", "?") for p in ps)
        m["fuentes"] = dict(fu)
        sin_pick = sum(1 for p in ps if not p.get("pick"))
        m["sin_pick_pct"] = round(100 * sin_pick / len(ps))
        if m["sin_pick_pct"] > 40:
            av.append((1, f"{m['sin_pick_pct']} % de los partidos de hoy no tienen pick."))
        if "espn" not in fu or fu.get("espn", 0) < 0.15 * len(ps):
            av.append((1, "ESPN aporta muy pocos partidos hoy; revisar que no esté fallando."))
        if "ss" not in fu:
            av.append((1, "SportScore no aportó ningún partido hoy."))
    else:
        av.append((1, "Hoy no hay partidos cargados."))

    # 4) ayer: partidos que no cerraron
    ay = hoy - datetime.timedelta(days=1)
    d1 = cargar(f"dias/{ay.isoformat()}.json", {}) or {}
    p1 = d1.get("partidos", [])
    if p1:
        sin = [p for p in p1 if p.get("estado_partido") in ("NS", "1H", "2H", "HT", None)]
        m["ayer_sin_cerrar"] = len(sin)
        if len(sin) > 0.15 * len(p1):
            av.append((1, f"{len(sin)} partidos de ayer siguen sin resultado final."))

    # 5) picks pendientes viejos
    hist = (cargar("historial.json", {}) or {}).get("picks", [])
    viejos = [x for x in hist if x.get("estado") == "pendiente"
              and x.get("fecha", "9999") < (hoy - datetime.timedelta(days=2)).isoformat()]
    m["pendientes_viejos"] = len(viejos)
    if len(viejos) > 25:
        av.append((1, f"{len(viejos)} picks de hace más de 2 días siguen sin resultado."))

    grave = max([g for g, _ in av], default=0)
    estado = "falla" if grave == 2 else "atencion" if grave == 1 else "ok"
    out = {"actualizado": ahora.strftime("%Y-%m-%d %H:%M"), "estado": estado,
           "avisos": [t for _, t in sorted(av, key=lambda z: -z[0])], "metricas": m}
    with open(os.path.join(RAIZ, "salud.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("salud:", estado, out["avisos"] or "sin avisos")
    print(m)
    resumen = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumen and av:
        with open(resumen, "a", encoding="utf-8") as f:
            f.write("### Salud del robot: " + estado + "\n" + "\n".join("- " + t for _, t in av) + "\n")


if __name__ == "__main__":
    main()
