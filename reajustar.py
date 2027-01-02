# Autoanalisis continuo (corre en cada vuelta del robot en vivo, cada ~10 min):
#   1. Recalcula lo que la app aprendio de sus picks ya cerrados -> autoanalisis.json
#   2. Con eso, vuelve a elegir el pick de los partidos que TODAVIA NO EMPIEZAN (hoy y proximos dias),
#      asi no hay que esperar a la medianoche para corregir lo que se ve que falla.
#      Los partidos ya empezados o terminados no se tocan.
import glob, os
from datetime import datetime
import actualizar as fb


def main():
    ahora = datetime.now(fb.BOGOTA)
    hoy = ahora.strftime("%Y-%m-%d")
    hist = fb.cargar("historial.json", {"picks": [], "resumen": {}})
    fb.AUTO = fb.autoanalisis(hist, ahora)
    try:
        import cerebro
        cerebro.construir(fb.AUTO["salida"])
    except Exception as e:
        print("Aviso cerebro:", e)
    fb.guardar("autoanalisis.json", fb.AUTO["salida"])
    print("Autoanalisis:", fb.AUTO["salida"]["muestras"], "picks cerrados |", " | ".join(fb.AUTO["salida"]["consejos"]))

    cambios_hist = False
    for ruta in sorted(glob.glob("dias/*.json")):
        fecha = os.path.basename(ruta)[:-5]
        if fecha < hoy:
            continue
        dia = fb.cargar(ruta, None)
        if not dia:
            continue
        cambio = 0
        for p in dia.get("partidos", []):
            pk, mk = p.get("pick"), p.get("mercados")
            if not mk or p.get("estado_partido") not in fb.SIN_EMPEZAR:
                continue
            if fecha == hoy and (p.get("hora") or "99:99") <= ahora.strftime("%H:%M"):
                continue                      # ya paso su hora: aunque el marcador tarde, no se toca el pick
            base = p.get("mercados_modelo") or mk
            try:
                import forma_equipos
                mk2, usado = forma_equipos.ajustar(base, p["local"], p["visita"], p.get("liga_id"), fecha,
                                           xg=(p.get("xg_local"), p.get("xg_visita")) if p.get("xg_local") else None, fn_mercados=fb.mercados)
            except Exception:
                mk2, usado = base, False
            if usado:
                p["mercados_modelo"], p["mercados"], mk = base, mk2, mk2
                p["p1"], p["px"], p["p2"] = round(mk2["1"] * 100), round(mk2["X"] * 100), round(mk2["2"] * 100)
            nuevo = fb.mejor_pick(mk, p["local"], p["visita"], p.get("liga", ""))
            if nuevo is None and not pk:
                continue
            if nuevo is None:                     # ya no hay pick claro: se quita del dia y del historial pendiente
                p["pick"] = None
                cambio += 1
                print(f'  {fecha} {p["local"]} vs {p["visita"]}: {pk.get("mercado")} -> sin pick')
                n0 = len(hist["picks"])
                hist["picks"] = [h for h in hist["picks"] if not (h["fecha"] == fecha and h["id"] == p["id"] and h["estado"] == "pendiente")]
                if len(hist["picks"]) != n0: cambios_hist = True
                continue
            if pk and nuevo["mercado"] == pk.get("mercado"):
                if pk.get("prob_aj") != nuevo["prob_aj"]:
                    pk["prob_aj"] = nuevo["prob_aj"]
                    cambio += 1
                continue
            p["pick"] = nuevo
            cambio += 1
            print(f'  {fecha} {p["local"]} vs {p["visita"]}: {(pk or {}).get("mercado")} -> {nuevo["mercado"]}')
            for h in hist["picks"]:            # el historial de hoy sigue al pick mientras no empiece el partido
                if h["fecha"] == fecha and h["id"] == p["id"] and h["estado"] == "pendiente":
                    h.update({"mercado": nuevo["mercado"], "texto": nuevo["texto"], "prob": nuevo["prob"]})
                    cambios_hist = True
        if cambio:
            # el pick del dia no se borra ni se cambia cuando su partido ya empezo (antes quedaba en None al empezar todos)
            actual = dia.get("pick_dia")
            empezo = False
            if actual:
                pp = next((x for x in dia["partidos"] if x.get("id") == actual.get("id")), None)
                empezo = bool(pp) and pp.get("estado_partido") not in fb.SIN_EMPEZAR
            if not empezo:
                nuevo_pd, nueva_comb = fb.destacados(dia["partidos"])
                if nuevo_pd or not actual:
                    dia["pick_dia"] = nuevo_pd
                if nueva_comb or not dia.get("combinada"):
                    dia["combinada"] = nueva_comb
            fb.guardar(ruta, dia)
            print(f"{fecha}: {cambio} picks reajustados")
    if cambios_hist:
        fb.guardar("historial.json", hist)


if __name__ == "__main__":
    main()
