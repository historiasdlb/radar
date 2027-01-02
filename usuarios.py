#!/usr/bin/env python3
"""Cosas pensadas para el usuario de la app.

Hace tres cosas, todo con datos que el robot ya tiene (sin llamadas a internet):
  1. A cada pick de los dias proximos le agrega:
       pick["riesgo"]      -> "seguro" | "medio" | "arriesgado"
       pick["riesgo_txt"]  -> "Seguro" | "Medio" | "Arriesgado"
       pick["porque"]      -> lista de 1 a 3 frases sencillas que explican el pick
  2. Escribe resumen.json con: resumen del dia, cierre de ayer (que paso y si
     acerto cada pick), rachas y aciertos por semana/liga, cambios importantes
     (bajas de jugadores clave), cuanto acerto cada nivel de riesgo en el pasado,
     glosario para principiantes y aviso de juego responsable.
  3. No inventa nada: si un dato no existe, esa frase simplemente no sale.
"""
import json, glob, os, datetime, collections

RAIZ = os.path.dirname(os.path.abspath(__file__))
BOG = datetime.timezone(datetime.timedelta(hours=-5))


def cargar(ruta, defecto=None):
    try:
        with open(os.path.join(RAIZ, ruta), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def guardar(ruta, datos):
    with open(os.path.join(RAIZ, ruta), "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))


def hoy_bogota():
    return datetime.datetime.now(BOG).date()


# ----------------------------------------------------------------- riesgo
def nivel_riesgo(prob, confianza=None):
    """Seguro >= 80 %, medio 65-80 %, arriesgado < 65 %. Confianza baja baja un nivel."""
    if prob is None:
        return None
    n = 2 if prob >= 0.80 else 1 if prob >= 0.65 else 0
    if confianza == "baja" and n > 0:
        n -= 1
    return ["arriesgado", "medio", "seguro"][n]


TXT_RIESGO = {"seguro": "Seguro", "medio": "Medio", "arriesgado": "Arriesgado"}


# --------------------------------------------------------------- porque
def prom(st, campo):
    try:
        pj = st.get("pj") or 0
        if pj >= 3:
            return st.get(campo, 0) / pj
    except Exception:
        pass
    return None


def f1(x):
    return f"{x:.1f}".replace(".", ",")


def explicar(p):
    pk = p.get("pick") or {}
    m = pk.get("mercado")
    loc, vis = p.get("local", "Local"), p.get("visita", "Visita")
    sl, sv = p.get("stats_local") or {}, p.get("stats_visita") or {}
    gfl, gcl = prom(sl, "gf"), prom(sl, "gc")
    gfv, gcv = prom(sv, "gf"), prom(sv, "gc")
    xl, xv = p.get("xg_local"), p.get("xg_visita")
    frases = []

    esperados = None
    if isinstance(xl, (int, float)) and isinstance(xv, (int, float)) and (xl + xv) > 0:
        esperados = xl + xv

    if m in ("O15", "O25", "O35"):
        if None not in (gfl, gcl, gfv, gcv):
            frases.append(f"{loc} marca {f1(gfl)} y recibe {f1(gcl)} por partido; "
                          f"{vis} marca {f1(gfv)} y recibe {f1(gcv)}.")
        if esperados:
            frases.append(f"El modelo espera unos {f1(esperados)} goles en total.")
    elif m in ("U25", "U35"):
        if esperados:
            lim = "2,5" if m == "U25" else "3,5"
            frases.append(f"El modelo espera unos {f1(esperados)} goles, por debajo del límite de {lim}.")
        if None not in (gfl, gfv):
            frases.append(f"{loc} marca {f1(gfl)} y {vis} marca {f1(gfv)} por partido.")
    elif m == "BTTS_SI":
        if None not in (gfl, gfv):
            frases.append(f"{loc} marca {f1(gfl)} goles por partido y {vis} marca {f1(gfv)}: "
                          "los dos suelen llegar al arco rival.")
        if None not in (gcl, gcv):
            frases.append(f"Además, ninguno cierra bien atrás ({f1(gcl)} y {f1(gcv)} recibidos por partido).")
    elif m == "BTTS_NO":
        if None not in (gfl, gfv):
            frases.append(f"Uno de los dos marca poco: {loc} {f1(gfl)} y {vis} {f1(gfv)} goles por partido.")
    elif m in ("1", "1X", "2", "X2", "X"):
        pl, pv = sl.get("pos"), sv.get("pos")
        if pl and pv:
            frases.append(f"{loc} va {pl}º y {vis} va {pv}º en la tabla.")
        ptl, ptv = prom(sl, "pts"), prom(sv, "pts")
        if None not in (ptl, ptv):
            frases.append(f"Puntos por partido: {loc} {f1(ptl)} y {vis} {f1(ptv)}.")
        if m in ("1", "1X") and p.get("estadio"):
            pass
    if not frases and pk.get("prob"):
        frases.append("El modelo lo estima a partir del rendimiento reciente de ambos equipos.")

    # bajas de jugadores clave
    b = p.get("bajas") or {}
    nombres = []
    for lado, eq in (("local", loc), ("visita", vis)):
        for j in b.get(lado, [])[:1]:
            nombres.append(f"{j.get('nombre')} ({eq})")
    if nombres:
        frases.append("Ojo: posible ausencia de " + " y ".join(nombres) + ".")

    try:      # lo que el robot aprendio de todos los partidos de estos dos equipos
        import cerebro
        fc = cerebro.frase(loc, vis)
        if fc:
            frases.insert(min(1, len(frases)), fc)
    except Exception:
        pass

    if pk.get("confianza") == "baja":
        frases.append("Hay pocos datos de esta liga, por eso la confianza es baja.")
    return frases[:3]


# ------------------------------------------------------------ dias proximos
def procesar_dias(hoy):
    marcados = 0
    partidos_hoy = []
    for ruta in sorted(glob.glob(os.path.join(RAIZ, "dias", "*.json"))):
        fecha = os.path.basename(ruta)[:-5]
        try:
            d0 = datetime.date.fromisoformat(fecha)
        except ValueError:
            continue
        if d0 < hoy or d0 > hoy + datetime.timedelta(days=3):
            continue
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
        cambio = False
        for p in d.get("partidos", []):
            pk = p.get("pick")
            if not pk:
                continue
            r = nivel_riesgo(pk.get("prob"), pk.get("confianza"))
            if r:
                pk["riesgo"] = r
                pk["riesgo_txt"] = TXT_RIESGO[r]
            por = explicar(p)
            if por:
                pk["porque"] = por
            cambio = True
            marcados += 1
        if cambio:
            guardar(os.path.join("dias", fecha + ".json"), d)
        if d0 == hoy:
            partidos_hoy = d.get("partidos", [])
        if d0 == hoy:
            d_hoy = d
    return marcados, partidos_hoy


# ---------------------------------------------------------------- resumen
GLOSARIO = [
    {"t": "Más de 1.5 / 2.5 / 3.5 goles (Over)", "d": "Apuesta a que el partido termine con más goles de esa cifra sumando los dos equipos. Over 2.5 significa 3 goles o más."},
    {"t": "Menos de 2.5 / 3.5 goles (Under)", "d": "Lo contrario: que haya menos goles que esa cifra."},
    {"t": "Ambos marcan (BTTS)", "d": "Los dos equipos anotan al menos un gol, sin importar quién gane."},
    {"t": "1 / X / 2", "d": "1 gana el local, X empate, 2 gana el visitante. 1X es local gana o empata."},
    {"t": "Probabilidad", "d": "Qué tan probable calcula el modelo que pase algo. 80 % no es seguro: significa que de cada 10 partidos parecidos, en 8 pasa."},
    {"t": "Cuota justa", "d": "El pago mínimo que valdría la pena para esa probabilidad. Si una casa paga menos, el riesgo no compensa."},
    {"t": "Nivel de riesgo", "d": "Seguro, medio o arriesgado según la probabilidad. Seguro no significa garantizado."},
    {"t": "xG (goles esperados)", "d": "Cuántos goles se espera que meta cada equipo según su juego. Sirve para saber si habrá muchos o pocos goles."},
]

RESPONSABLE = ("Radar de Partidos muestra análisis y opiniones, no apuestas ni dinero real. "
               "Ningún pronóstico es seguro. Si apuestas, hazlo solo con dinero que puedas perder, "
               "pon un límite y no intentes recuperar lo perdido. Solo mayores de 18 años. "
               "Si sientes que el juego te afecta, busca ayuda.")


def semana(fecha):
    d = datetime.date.fromisoformat(fecha)
    lunes = d - datetime.timedelta(days=d.weekday())
    return lunes.isoformat()


def resumen_historial(hoy):
    h = (cargar("historial.json", {}) or {}).get("picks", [])
    cerrados = [x for x in h if x.get("estado") in ("ganado", "perdido")]
    cerrados.sort(key=lambda x: (x.get("fecha", ""), x.get("hora", "")))

    # racha actual (picks ganados seguidos, o perdidos)
    racha = 0
    tipo = None
    for x in reversed(cerrados):
        if tipo is None:
            tipo = x["estado"]
        if x["estado"] == tipo:
            racha += 1
        else:
            break

    # por semana
    sem = collections.OrderedDict()
    for x in cerrados:
        w = semana(x["fecha"])
        s = sem.setdefault(w, [0, 0])
        s[0 if x["estado"] == "ganado" else 1] += 1
    semanas = [{"semana": w, "ganados": g, "perdidos": p, "acierto": round(g / (g + p), 3)}
               for w, (g, p) in sem.items() if g + p >= 20][-8:]

    # por liga
    lig = collections.defaultdict(lambda: [0, 0])
    for x in cerrados:
        lig[x.get("liga", "?")][0 if x["estado"] == "ganado" else 1] += 1
    ligas = sorted(({"liga": k, "ganados": v[0], "perdidos": v[1],
                     "acierto": round(v[0] / (v[0] + v[1]), 3)}
                    for k, v in lig.items() if v[0] + v[1] >= 15),
                   key=lambda z: -z["acierto"])

    # cuanto acerto cada nivel de riesgo
    nivel = {"seguro": [0, 0], "medio": [0, 0], "arriesgado": [0, 0]}
    for x in cerrados:
        r = nivel_riesgo(x.get("prob"))
        if r:
            nivel[r][0 if x["estado"] == "ganado" else 1] += 1
    riesgo_hist = {k: {"n": v[0] + v[1], "acierto": round(v[0] / (v[0] + v[1]), 3) if v[0] + v[1] else None}
                   for k, v in nivel.items()}

    # cierre de ayer (ultimo dia con picks cerrados antes de hoy)
    dias = sorted({x["fecha"] for x in cerrados if x["fecha"] < hoy.isoformat()})
    cierre = None
    if dias:
        f = dias[-1]
        del_dia = [x for x in cerrados if x["fecha"] == f]
        g = sum(1 for x in del_dia if x["estado"] == "ganado")
        fallos = [{"partido": x["partido"], "texto": x["texto"], "marcador": x.get("marcador", "")}
                  for x in del_dia if x["estado"] == "perdido"]
        # aciertos mas seguros que se cumplieron / fallaron
        del_dia.sort(key=lambda x: -x.get("prob", 0))
        top = [{"partido": x["partido"], "texto": x["texto"], "marcador": x.get("marcador", ""),
                "ok": x["estado"] == "ganado", "prob": x.get("prob")} for x in del_dia[:3]]
        cierre = {"fecha": f, "ganados": g, "perdidos": len(del_dia) - g,
                  "acierto": round(g / len(del_dia), 3) if del_dia else None,
                  "mejores": top, "fallos": fallos[:5]}
    total_g = sum(1 for x in cerrados if x["estado"] == "ganado")
    return {"cierre": cierre, "racha": {"tipo": tipo, "n": racha},
            "semanas": semanas, "ligas": ligas[:8], "riesgo_hist": riesgo_hist,
            "total": {"ganados": total_g, "perdidos": len(cerrados) - total_g,
                      "acierto": round(total_g / len(cerrados), 3) if cerrados else None}}


def resumen_hoy(partidos):
    prim = [p for p in partidos if p.get("pick")]
    ligas = {p.get("liga") for p in prim}
    seguros = sorted((p for p in prim if (p["pick"].get("riesgo") == "seguro")),
                     key=lambda p: -p["pick"].get("prob", 0))
    top = []
    for p in seguros[:3]:
        top.append({"id": p.get("id"), "partido": f"{p['local']} vs {p['visita']}",
                    "hora": p.get("hora"), "liga": p.get("liga"),
                    "texto": p["pick"].get("texto"), "prob": p["pick"].get("prob"),
                    "porque": (p["pick"].get("porque") or [""])[0]})
    cambios = []
    for p in prim:
        b = p.get("bajas") or {}
        for lado in ("local", "visita"):
            for j in b.get(lado, [])[:1]:
                if (j.get("peso") or 0) >= 0.10:
                    cambios.append({"id": p.get("id"), "partido": f"{p['local']} vs {p['visita']}",
                                    "hora": p.get("hora"), "jugador": j.get("nombre"),
                                    "equipo": p[lado == "local" and "local" or "visita"],
                                    "peso": j.get("peso")})
    cambios.sort(key=lambda c: -(c["peso"] or 0))
    niveles = collections.Counter(p["pick"].get("riesgo") for p in prim)
    return {"partidos": len(prim), "ligas": len(ligas),
            "niveles": {k: niveles.get(k, 0) for k in ("seguro", "medio", "arriesgado")},
            "destacados": top, "cambios": cambios[:5]}


def main():
    hoy = hoy_bogota()
    n, partidos = procesar_dias(hoy)
    out = {"actualizado": datetime.datetime.now(BOG).strftime("%Y-%m-%d %H:%M"),
           "fecha": hoy.isoformat(),
           "hoy": resumen_hoy(partidos),
           **resumen_historial(hoy),
           "glosario": GLOSARIO, "responsable": RESPONSABLE}
    guardar("resumen.json", out)
    print(f"usuarios.py: {n} picks marcados; resumen.json listo "
          f"({out['hoy']['partidos']} partidos hoy, riesgo {out['hoy']['niveles']})")
    print("acierto por nivel:", out["riesgo_hist"])


if __name__ == "__main__":
    main()
