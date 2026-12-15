# Radar de Partidos - aprende del ENTORNO de cada partido ya terminado: hora, dia, clima, descanso de los equipos,
# importancia, diferencia en la tabla, tarjetas, penales... y busca patrones que se repitan de verdad
# (con suficientes partidos y una diferencia mayor que el azar). Escribe entorno.json. No cambia ningun pick:
# los patrones salen en la pantalla Cerebro y se usan cuando sean solidos.
import glob, json, math
from datetime import datetime, timedelta, timezone

MIN_N = 25
FIN = ("FT", "AET", "PEN")


def main():
    partidos = []
    ultimo = {}                              # equipo -> fecha de su partido anterior (para el descanso)
    for ruta in sorted(glob.glob("dias/*.json")):
        fecha = ruta[5:15]
        try:
            dia = json.load(open(ruta, encoding="utf-8"))
        except Exception:
            continue
        for p in sorted(dia.get("partidos", []), key=lambda x: x.get("hora", "")):
            if p.get("estado_partido") not in FIN or p.get("goles_local") is None:
                continue
            f = datetime.strptime(fecha, "%Y-%m-%d")
            desc = []
            for eq in (p["local"], p["visita"]):
                u = ultimo.get((p.get("liga_id"), eq)) or ultimo.get(eq)
                desc.append((f - u).days if u else None)
                ultimo[eq] = f
            partidos.append((fecha, p, desc))

    if not partidos:
        return
    filas = []
    for fecha, p, desc in partidos:
        gl, gv = p["goles_local"], p["goles_visita"]
        try:
            h = int(p["hora"][:2])
        except Exception:
            h = 12
        clima = p.get("clima") or {}
        det = (p.get("detalle") or {}).get("eventos") or []
        tipos = [e.get("tipo") for e in det]
        pl, pv = p.get("pos_local"), p.get("pos_visita")
        etq = []
        etq.append("Partido de mañana (antes de las 12:00)" if h < 12 else "Partido de tarde (12:00 a 17:59)" if h < 18 else "Partido de noche (18:00 o más)")
        etq.append("Fin de semana" if datetime.strptime(fecha, "%Y-%m-%d").weekday() >= 5 else "Entre semana")
        if clima:
            if (clima.get("mm") or 0) >= 0.5: etq.append("Con lluvia")
            if (clima.get("viento") or 0) >= 25: etq.append("Con viento fuerte")
            if clima.get("t") is not None and clima["t"] < 8: etq.append("Frío (menos de 8°)")
            if clima.get("t") is not None and clima["t"] >= 28: etq.append("Calor (28° o más)")
        imp = p.get("imp") or 0
        etq.append("Partido importante (equipos de alto nivel)" if imp >= 120 else "Partido de poca importancia")
        if isinstance(pl, int) and isinstance(pv, int):
            etq.append("Equipos muy distintos en la tabla (10+ puestos)" if abs(pl - pv) >= 10 else "Equipos parejos en la tabla")
            etq.append("Local de arriba contra visita de abajo" if pl + 8 <= pv else "Visita de arriba contra local de abajo" if pv + 8 <= pl else "")
        if any(d is not None and d <= 3 for d in desc): etq.append("Algún equipo con poco descanso (3 días o menos)")
        if "roja" in tipos: etq.append("Con tarjeta roja")
        if "penal" in tipos: etq.append("Con penal")
        if p.get("fuente") == "ss": etq.append("Ligas menores (SportScore)")
        filas.append(([e for e in etq if e], gl + gv, gl > 0 and gv > 0, gl > gv, gl == gv))

    n0 = len(filas)

    def tasas(sub):
        n = len(sub)
        return {"n": n, "goles": round(sum(x[1] for x in sub) / n, 2), "o25": round(sum(1 for x in sub if x[1] >= 3) / n, 3),
                "btts": round(sum(1 for x in sub if x[2]) / n, 3), "gana_local": round(sum(1 for x in sub if x[3]) / n, 3),
                "empate": round(sum(1 for x in sub if x[4]) / n, 3)}

    base = tasas(filas)
    factores, hallazgos = [], []
    nombres = sorted({e for x in filas for e in x[0]})
    for nom in nombres:
        sub = [x for x in filas if nom in x[0]]
        if len(sub) < MIN_N:
            continue
        t = tasas(sub)
        t["nombre"] = nom
        factores.append(t)
        for clave, etiqueta, frase in (("o25", "más de 2.5 goles", "Se ven MÁS goles"), ("btts", "ambos marcan", "Marcan ambos más seguido"),
                                       ("gana_local", "gana el local", "Gana más el local")):
            pb, p1 = base[clave], t[clave]
            err = 1.96 * math.sqrt(max(pb * (1 - pb), 0.01) / t["n"])
            if abs(p1 - pb) >= max(0.08, err):
                mas = p1 > pb
                durante = nom in ("Con tarjeta roja", "Con penal")
                hallazgos.append({"factor": nom, "mercado": etiqueta, "n": t["n"], "real": p1, "base": pb, "dif": round(p1 - pb, 3),
                                  "texto": f'{nom}: {etiqueta} {round(p1 * 100)}% (normal {round(pb * 100)}%, {t["n"]} partidos)'
                                           + (" ↑" if mas else " ↓") + (" (se sabe durante el partido)" if durante else "")})
    hallazgos.sort(key=lambda h: -abs(h["dif"]))
    salida = {"actualizado": (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"),
              "partidos": n0, "base": base, "hallazgos": hallazgos[:12], "factores": factores}
    json.dump(salida, open("entorno.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"Entorno: {n0} partidos, {len(factores)} factores, {len(hallazgos)} hallazgos")
    for h in hallazgos[:6]:
        print("  ", h["texto"])


if __name__ == "__main__":
    main()
