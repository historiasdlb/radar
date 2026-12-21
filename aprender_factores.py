#!/usr/bin/env python3
"""Factores que podrian afectar el acierto: descanso, clima, bajas, tipo de liga.

Para cada factor mide, con partidos ya terminados, si los picks aciertan MAS o MENOS
de lo que el modelo esperaba (la probabilidad que daba). Solo cuenta como hallazgo
si hay muestra suficiente (n >= 40) y la diferencia es estadisticamente fuerte (|z| >= 2).
Despues prueba el ajuste con datos que NO uso para aprenderlo (el 30 % mas reciente):
solo si mejora el Brier ahi, queda marcado "aplicar": true. No cambia ningun pick por si solo.
Salida: factores.json
"""
import json, glob, os, math, datetime, collections

RAIZ = os.path.dirname(os.path.abspath(__file__))
MIN_N = 40


def cargar_partidos():
    out = []
    ultimo = {}   # equipo -> fecha del ultimo partido jugado (para el descanso)
    for ruta in sorted(glob.glob(os.path.join(RAIZ, "dias", "*.json"))):
        fecha = os.path.basename(ruta)[:-5]
        try:
            d0 = datetime.date.fromisoformat(fecha)
            with open(ruta, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        ps = sorted(d.get("partidos", []), key=lambda p: p.get("hora", ""))
        for p in ps:
            if p.get("estado_partido") not in ("FT", "AET", "PEN"):
                continue
            loc, vis = p.get("local"), p.get("visita")
            dl = (d0 - ultimo[loc]).days if loc in ultimo else None
            dv = (d0 - ultimo[vis]).days if vis in ultimo else None
            p["_fecha"] = fecha
            p["_desc_l"], p["_desc_v"] = dl, dv
            out.append(p)
            ultimo[loc] = d0
            ultimo[vis] = d0
    return out


def factores(p):
    f = {}
    dl, dv = p["_desc_l"], p["_desc_v"]
    ds = [x for x in (dl, dv) if x is not None]
    if ds:
        f["descanso_corto"] = min(ds) <= 3          # algun equipo jugo hace 3 dias o menos
        f["descanso_largo"] = min(ds) >= 10
    c = p.get("clima") or {}
    if c:
        f["lluvia"] = (c.get("mm") or 0) >= 1.0
        f["viento_fuerte"] = (c.get("viento") or 0) >= 30
        f["frio"] = c.get("t") is not None and c["t"] <= 5
        f["calor"] = c.get("t") is not None and c["t"] >= 30
    b = p.get("bajas") or {}
    if "bajas" in p:
        f["baja_clave"] = bool(b.get("local") or b.get("visita"))
    f["liga_principal"] = bool(p.get("principal"))
    f["partido_importante"] = (p.get("imp") or 0) >= 70
    return f


def main():
    ps = cargar_partidos()
    filas = []
    for p in ps:
        pk = p.get("pick") or {}
        if p.get("acierto") is None or pk.get("prob") is None:
            continue
        filas.append({"f": factores(p), "y": 1.0 if p["acierto"] else 0.0,
                      "e": float(pk["prob"]), "fecha": p["_fecha"]})
    filas.sort(key=lambda r: r["fecha"])
    corte = int(len(filas) * 0.7)
    aprender, probar = filas[:corte], filas[corte:]

    def medir(sub, nombre, valor):
        g = [r for r in sub if r["f"].get(nombre) is valor]
        n = len(g)
        if n == 0:
            return None
        obs = sum(r["y"] for r in g) / n
        esp = sum(r["e"] for r in g) / n
        var = sum(r["e"] * (1 - r["e"]) for r in g) / (n * n)
        z = (obs - esp) / math.sqrt(var) if var > 0 else 0.0
        return {"n": n, "acierto": round(obs, 3), "esperado": round(esp, 3),
                "dif": round(obs - esp, 3), "z": round(z, 2)}

    nombres = sorted({k for r in filas for k in r["f"]})
    res = []
    for nom in nombres:
        todo = medir(filas, nom, True)
        if not todo:
            continue
        item = {"factor": nom, **todo}
        item["significativo"] = todo["n"] >= MIN_N and abs(todo["z"]) >= 2
        # prueba con datos que no uso para aprender
        a = medir(aprender, nom, True)
        if item["significativo"] and a and a["n"] >= 25:
            aj = a["dif"]            # correccion aprendida
            sub = [r for r in probar if r["f"].get(nom) is True]
            if len(sub) >= 15:
                b0 = sum((r["e"] - r["y"]) ** 2 for r in sub) / len(sub)
                b1 = sum((min(0.99, max(0.01, r["e"] + aj)) - r["y"]) ** 2 for r in sub) / len(sub)
                item["ajuste"] = aj
                item["brier_antes"], item["brier_despues"] = round(b0, 4), round(b1, 4)
                item["n_prueba"] = len(sub)
                item["aplicar"] = b1 < b0
        res.append(item)
    res.sort(key=lambda x: -abs(x["z"]))
    sig = [x for x in res if x["significativo"]]
    out = {"actualizado": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-5))).strftime("%Y-%m-%d %H:%M"),
           "partidos": len(filas), "dias": len({r["fecha"] for r in filas}),
           "factores": res,
           "conclusion": (f"{len(sig)} factor(es) con efecto claro" if sig else
                          "Ningún factor tiene todavía un efecto claro: no se cambia ningún pick.")}
    with open(os.path.join(RAIZ, "factores.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(out["conclusion"], f"({len(filas)} partidos)")
    for x in res:
        print(f"  {x['factor']:20} n={x['n']:4} acierto={x['acierto']:.3f} esperado={x['esperado']:.3f} "
              f"dif={x['dif']:+.3f} z={x['z']:+.2f}{'  *' if x['significativo'] else ''}"
              f"{'  aplicar' if x.get('aplicar') else ''}")


if __name__ == "__main__":
    main()
