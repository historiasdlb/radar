# Radar de Partidos - alineaciones para la app (campo con camisetas)
# Para cada partido de ESPN de ayer a pasado manana escribe en onces.json:
#   "t": "c" (confirmada, la publica ESPN ~1 h antes) o "p" (probable: los titulares del ultimo partido del equipo)
#   cada equipo: {"n": nombre, "f": esquema, "j": [[nombre, numero, x, y, baja(0/1)], ...]}
#   x: 0 (izquierda) a 1 (derecha); y: 0 (ataque, arriba) a 1 (porteria, abajo)
# Corre en el robot en vivo (cada 10 min). Si ESPN falla, deja lo que ya habia.
import json, os, re, glob, unicodedata, urllib.request
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor

BOGOTA = timezone(timedelta(hours=-5))
RESUMEN = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/summary?event={}"
MIN_ANTES = 100      # minutos antes del partido desde los que se pide la alineacion oficial
SALIDA = "onces.json"


def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s.lower())


def linea(cod, hay_am):
    c = (cod or "").upper()
    if c in ("G", "GK"):
        return 0
    if c.startswith("DM") or c == "CDM":
        return 2
    if c.startswith(("CD", "CB", "SW", "LB", "RB", "LWB", "RWB")) or c == "D":
        return 1
    if c in ("LM", "RM"):
        return 2 if hay_am else 3     # con AM-L/AM-R, ESPN usa LM/RM para el doble pivote
    if c.startswith("AM") or c == "CAM":
        return 4
    if c.startswith(("CM", "RCM", "LCM")) or c == "M":
        return 3
    if c.startswith(("F", "CF", "LF", "RF", "RCF", "LCF", "ST", "SS", "LW", "RW")) or c == "S":
        return 5
    return 3


def lado(cod):
    c = (cod or "").upper()
    if c.endswith("-L") or c.startswith(("L", "RL")) and c not in ("LB",) and False:
        return 0
    if c.endswith("-L") or c in ("LB", "LWB", "LM", "LW", "LF", "LCM", "LCF"):
        return 0
    if c.endswith("-R") or c in ("RB", "RWB", "RM", "RW", "RF", "RCM", "RCF"):
        return 2
    return 1


def colocar(titulares):
    """titulares: [(nombre, numero, codigo_posicion, baja)] -> lista [nombre, numero, x, y, baja]"""
    hay_am = any((t[2] or "").upper() in ("AM-L", "AM-R") for t in titulares)
    grupos = {}
    for t in titulares:
        grupos.setdefault(linea(t[2], hay_am), []).append(t)
    usadas = sorted(k for k in grupos if k != 0)
    out = []
    for k, jugs in grupos.items():
        if k == 0:
            y = 0.90
        elif len(usadas) == 1:
            y = 0.45
        else:
            y = 0.72 - 0.60 * usadas.index(k) / (len(usadas) - 1)
        jugs = sorted(jugs, key=lambda t: lado(t[2]))
        n = len(jugs)
        for i, t in enumerate(jugs):
            x = 0.5 if n == 1 else 0.12 + 0.76 * (i + 0.5) / n
            out.append([t[0], t[1], round(x, 3), round(y, 3), 1 if t[3] else 0])
    return out


def esquema(titulares):
    hay_am = any((t[2] or "").upper() in ("AM-L", "AM-R") for t in titulares)
    cuenta = {}
    for t in titulares:
        k = linea(t[2], hay_am)
        if k:
            cuenta[k] = cuenta.get(k, 0) + 1
    return "-".join(str(cuenta[k]) for k in sorted(cuenta)) if cuenta else ""


def numeros_liga(liga_id, cache):
    if liga_id in cache:
        return cache[liga_id]
    m = {}
    ruta = f"plantillas/{liga_id}.json"
    if os.path.exists(ruta):
        try:
            for eq, v in json.load(open(ruta, encoding="utf-8")).get("equipos", {}).items():
                m[norm(eq)] = {norm(j[0]): j[3] for j in v.get("jug", []) if len(j) > 3 and j[3]}
        except Exception:
            pass
    cache[liga_id] = m
    return m


def numero(m, equipo, jugador):
    e = norm(equipo)
    d = m.get(e)
    if d is None:
        for k, v in m.items():
            if k and (k in e or e in k):
                d = v
                break
    return str((d or {}).get(norm(jugador), ""))


def pedir(a):
    codigo, eid = a
    try:
        req = urllib.request.Request(RESUMEN.format(codigo, eid), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def oficial(s, bajas):
    """Alineacion confirmada desde el resumen de ESPN: {'home': {...}, 'away': {...}} o None."""
    res = {}
    for r in s.get("rosters") or []:
        tit = []
        for x in r.get("roster") or []:
            if not x.get("starter"):
                continue
            at = x.get("athlete") or {}
            tit.append((at.get("displayName", ""), str(x.get("jersey") or ""),
                        (x.get("position") or {}).get("abbreviation", ""), norm(at.get("displayName", "")) in bajas))
        if len(tit) < 10:
            return None
        f = r.get("formation") or esquema(tit)
        res[r.get("homeAway")] = {"n": (r.get("team") or {}).get("displayName", ""), "f": f, "j": colocar(tit)}
    return res if "home" in res and "away" in res else None


def main():
    from en_vivo import ESPN_LIGAS
    ahora = datetime.now(BOGOTA)
    previo = json.load(open(SALIDA, encoding="utf-8")) if os.path.exists(SALIDA) else {}
    hist = json.load(open("alineaciones.json", encoding="utf-8")) if os.path.exists("alineaciones.json") else {}
    ultimo = {}
    for eid, v in sorted(hist.items(), key=lambda kv: kv[1].get("f", ""), reverse=True):
        for t in v.get("eq", []):
            ultimo.setdefault(norm(t["n"]), t)
    cache_num = {}
    salida, pedir_lista = {}, []
    for k in range(-1, 3):
        dia = (ahora + timedelta(days=k)).strftime("%Y-%m-%d")
        ruta = f"dias/{dia}.json"
        if not os.path.exists(ruta):
            continue
        for p in json.load(open(ruta, encoding="utf-8")).get("partidos", []):
            if p.get("fuente") != "espn" or p.get("id", 0) < 80000000:
                continue
            pid = str(p["id"])
            if previo.get(pid, {}).get("t") == "c":
                salida[pid] = previo[pid]
                continue
            codigo = ESPN_LIGAS.get(p.get("liga_id"))
            try:
                ini = datetime.strptime(dia + " " + p.get("hora", "00:00"), "%Y-%m-%d %H:%M").replace(tzinfo=BOGOTA)
            except Exception:
                ini = None
            bajas = p.get("bajas") or {}
            if ini and codigo and ahora >= ini - timedelta(minutes=MIN_ANTES):
                pedir_lista.append((pid, codigo, str(p["id"] - 80000000), p))
            # alineacion probable
            m = numeros_liga(p.get("liga_id"), cache_num)
            ent = {"t": "p"}
            for lado_, clave in (("l", "local"), ("v", "visita")):
                nom = p.get(clave, "")
                h = ultimo.get(norm(nom))
                if not h or len(h.get("s", [])) < 10:
                    ent = None
                    break
                baja = {norm(b.get("nombre", "")) for b in (bajas.get("local" if lado_ == "l" else "visita") or [])}
                tit = [(j[1], numero(m, nom, j[1]), j[2], norm(j[1]) in baja) for j in h["s"]]
                ent[lado_] = {"n": nom, "f": esquema(tit), "j": colocar(tit)}
            if ent:
                salida[pid] = ent
    # alineaciones oficiales
    with ThreadPoolExecutor(6) as ex:
        for (pid, codigo, eid, p), s in zip(pedir_lista[:40], ex.map(pedir, [(c, e) for _, c, e, _ in pedir_lista[:40]])):
            if not s:
                continue
            b = p.get("bajas") or {}
            bl = {norm(x.get("nombre", "")) for x in (b.get("local") or []) + (b.get("visita") or [])}
            o = oficial(s, bl)
            if o:
                o["home"]["n"] = p.get("local", o["home"]["n"])
                o["away"]["n"] = p.get("visita", o["away"]["n"])
                salida[pid] = {"t": "c", "l": o["home"], "v": o["away"]}
    with open(SALIDA, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))
    c = sum(1 for v in salida.values() if v["t"] == "c")
    print(f"onces: {len(salida)} partidos ({c} confirmadas, {len(salida) - c} probables)")


if __name__ == "__main__":
    main()
