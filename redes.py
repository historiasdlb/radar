# Radar de Partidos - imagenes y textos diarios para redes sociales.
# Escribe en redes/: pick_hoy.png, resultado_ayer.png, semana.png (1080x1350) y su texto listo para pegar (.txt).
import json, os, textwrap
from datetime import datetime, timedelta, timezone
from PIL import Image, ImageDraw, ImageFont

BOGOTA = timezone(timedelta(hours=-5))
W, H = 1080, 1350
F = lambda n, s: ImageFont.truetype(f"fuentes/Poppins-{n}.ttf", s)
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
VERDE, VERDE2, ROJO, GRIS, BLANCO = (34, 197, 94), (74, 222, 128), (239, 68, 68), (154, 168, 186), (241, 245, 249)
AVISO = "+18 · Análisis estadístico, no garantía. Juega con responsabilidad."


def fecha_txt(s):
    d = datetime.strptime(s, "%Y-%m-%d")
    return f"{d.day} {MESES[d.month - 1].upper()}"


def fondo():
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        t = y / H
        c = (int(9 + 4 * t), int(15 + 28 * t), int(26 + 6 * t))
        for x in range(W):
            px[x, y] = c
    d = ImageDraw.Draw(im, "RGBA")
    # circulos de radar muy suaves
    for r in (260, 420, 580):
        d.ellipse([W - 150 - r, 190 - r, W - 150 + r, 190 + r], outline=(34, 197, 94, 22), width=3)
    return im


def cabecera(im, d, etiqueta):
    logo = Image.open("redes/logo.png").resize((110, 110))
    im.paste(logo, (60, 56), logo)
    d.text((196, 70), "RADAR DE PARTIDOS", font=F("Bold", 40), fill=BLANCO)
    d.text((198, 120), "Pronósticos de fútbol con IA", font=F("Medium", 26), fill=GRIS)
    w = d.textlength(etiqueta, font=F("Bold", 28)) + 48
    d.rounded_rectangle([W - 60 - w, 78, W - 60, 138], radius=30, fill=(20, 40, 32), outline=VERDE, width=2)
    d.text((W - 60 - w / 2, 108), etiqueta, font=F("Bold", 28), fill=VERDE2, anchor="mm")


def pie(d, y=1218):
    d.rounded_rectangle([60, y, W - 60, y + 78], radius=39, fill=VERDE)
    d.text((W / 2, y + 39), "Descárgala gratis en Google Play", font=F("Bold", 34), fill=(6, 30, 16), anchor="mm")
    d.text((W / 2, y + 112), AVISO, font=F("Medium", 22), fill=GRIS, anchor="mm")


def lineas(d, txt, font, ancho):
    out, cur = [], ""
    for p in txt.split():
        t = (cur + " " + p).strip()
        if d.textlength(t, font=font) <= ancho: cur = t
        else:
            out.append(cur); cur = p
    if cur: out.append(cur)
    return out


def check(d, cx, cy, r, ok):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=VERDE if ok else ROJO)
    if ok: d.line([(cx - r * .45, cy), (cx - r * .1, cy + r * .4), (cx + r * .5, cy - r * .35)], fill="white", width=max(4, int(r * .22)), joint="curve")
    else:
        d.line([(cx - r * .38, cy - r * .38), (cx + r * .38, cy + r * .38)], fill="white", width=max(4, int(r * .22)))
        d.line([(cx - r * .38, cy + r * .38), (cx + r * .38, cy - r * .38)], fill="white", width=max(4, int(r * .22)))


def estrella(d, cx, cy, r, col):
    import math
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * .45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=col)


def pill(d, x, y, txt, col, fondo_c, size=32):
    f = F("Bold", size); w = d.textlength(txt, font=f) + 56
    d.rounded_rectangle([x, y, x + w, y + 64], radius=32, fill=fondo_c)
    d.text((x + w / 2, y + 32), txt, font=f, fill=col, anchor="mm")
    return w


def img_pick(res, hoy):
    p = hoy.get("pick_dia")
    if not p: return None, None
    im = fondo(); d = ImageDraw.Draw(im)
    cabecera(im, d, fecha_txt(hoy["fecha"]))
    estrella(d, 92, 262, 26, (250, 204, 21))
    d.text((132, 262), "PICK DEL DÍA", font=F("Bold", 36), fill=(250, 204, 21), anchor="lm")
    d.text((60, 322), f"{p.get('liga','')} · {p.get('hora','')} (hora Colombia)", font=F("Medium", 28), fill=GRIS)
    y = 378
    for l in lineas(d, p.get("partido", ""), F("Bold", 64), W - 120)[:2]:
        d.text((60, y), l, font=F("Bold", 64), fill=BLANCO); y += 82
    y = max(y + 24, 560)
    d.rounded_rectangle([60, y, W - 60, y + 250], radius=44, fill=VERDE)
    tl = lineas(d, p.get("texto", ""), F("Bold", 66), W - 180)[:2]
    ty = y + 70 if len(tl) == 1 else y + 52
    for l in tl:
        d.text((W / 2, ty), l, font=F("Bold", 66), fill="white", anchor="mm"); ty += 80
    pw = round(p.get("prob", 0) * 100)
    a = d.textlength(f"{pw}% probabilidad", font=F("Bold", 32)) + 56; b = d.textlength(f"Cuota {p.get('cuota','-')}", font=F("Bold", 32)) + 56
    x0 = (W - (a + b + 20)) / 2
    pill(d, x0, y + 160, f"{pw}% probabilidad", (6, 60, 30), (187, 247, 208))
    pill(d, x0 + a + 20, y + 160, f"Cuota {p.get('cuota','-')}", (6, 60, 30), (187, 247, 208))
    y += 292
    d.text((60, y), "💡" if False else "Por qué", font=F("Bold", 34), fill=VERDE2); y += 56
    for b_ in (p.get("porque") or [])[:3]:
        ls = lineas(d, b_, F("Medium", 30), W - 160)
        d.ellipse([64, y + 14, 78, y + 28], fill=VERDE)
        for l in ls[:2]:
            d.text((96, y), l, font=F("Medium", 30), fill=(213, 222, 233)); y += 42
        y += 8
        if y > 1100: break
    rx = 60
    for txt in (f"Riesgo: {p.get('riesgo_txt','-')}", f"Confianza: {p.get('confianza','-')}"):
        rx += pill(d, rx, 1128, txt, BLANCO, (28, 38, 52), 28) + 16
    pie(d)
    cap = (f"⭐ PICK DEL DÍA · {fecha_txt(hoy['fecha'])}\n\n{p['partido']} ({p.get('liga','')})\n🎯 {p['texto']} · {pw}% de probabilidad · cuota {p.get('cuota','-')}\n"
           f"💡 {(p.get('porque') or [''])[0]}\n\n📲 Descarga gratis Radar de Partidos en Google Play (enlace en la bio).\n⚠️ {AVISO}\n\n"
           "#pronosticos #futbol #picks #analisisdefutbol #radardepartidos")
    return im, cap


def img_resultado(res):
    c = res.get("cierre")
    if not c: return None, None
    im = fondo(); d = ImageDraw.Draw(im)
    cabecera(im, d, fecha_txt(c["fecha"]))
    d.text((60, 262), "RESULTADO DE AYER", font=F("Bold", 40), fill=BLANCO, anchor="lm")
    pc = round(c["acierto"] * 100)
    col = VERDE2 if pc >= 60 else (250, 204, 21)
    d.text((W / 2, 440), f"{pc}%", font=F("Bold", 230), fill=col, anchor="mm")
    d.text((W / 2, 580), "de acierto", font=F("Medium", 40), fill=GRIS, anchor="mm")
    d.text((W / 2, 650), f"{c['ganados']} acertados  ·  {c['perdidos']} fallados", font=F("Bold", 36), fill=BLANCO, anchor="mm")
    rc = res.get("racha") or {}
    if rc.get("tipo") == "ganado" and rc.get("n", 0) >= 3:
        d.text((W / 2, 702), f"Racha actual: {rc['n']} aciertos seguidos", font=F("Bold", 28), fill=(250, 204, 21), anchor="mm")
    y = 748
    d.text((60, y), "Algunos aciertos", font=F("Bold", 32), fill=VERDE2); y += 52
    for m in (c.get("mejores") or [])[:3]:
        check(d, 92, y + 28, 24, True)
        nom = m["partido"] if len(m["partido"]) <= 30 else m["partido"][:29] + "…"
        d.text((136, y), nom, font=F("Bold", 30), fill=BLANCO)
        d.text((136, y + 38), f"{m['texto']} · {m.get('marcador','')}", font=F("Medium", 26), fill=GRIS)
        y += 98
    if c.get("fallos"):
        f0 = c["fallos"][0]
        check(d, 92, y + 28, 24, False)
        nom = f0["partido"] if len(f0["partido"]) <= 30 else f0["partido"][:29] + "…"
        d.text((136, y), nom, font=F("Bold", 30), fill=BLANCO)
        d.text((136, y + 38), f"Fallo: {f0['texto']} · {f0.get('marcador','')}", font=F("Medium", 26), fill=GRIS)
        y += 98
    pie(d)
    cap = (f"✅ RESULTADO DE AYER · {fecha_txt(c['fecha'])}\n\n{c['ganados']} acertados y {c['perdidos']} fallados: {pc}% de acierto.\n"
           "Mostramos todos los resultados, también los fallos. Transparencia total.\n\n📲 Descarga gratis Radar de Partidos en Google Play (enlace en la bio).\n"
           f"⚠️ {AVISO}\n\n#pronosticos #futbol #resultados #radardepartidos")
    return im, cap


def img_semana(res):
    t, sem = res.get("total"), res.get("semanas") or []
    if not t or not sem: return None, None
    im = fondo(); d = ImageDraw.Draw(im)
    cabecera(im, d, "RESUMEN")
    d.text((60, 262), "NUESTRO RENDIMIENTO", font=F("Bold", 40), fill=BLANCO, anchor="lm")
    pc = round(t["acierto"] * 100)
    d.text((W / 2, 450), f"{pc}%", font=F("Bold", 250), fill=VERDE2, anchor="mm")
    d.text((W / 2, 600), "de acierto en total", font=F("Medium", 40), fill=GRIS, anchor="mm")
    d.text((W / 2, 668), f"{t['ganados']} acertados  ·  {t['perdidos']} fallados", font=F("Bold", 36), fill=BLANCO, anchor="mm")
    y = 760
    for s in reversed(sem[-2:]):
        a = datetime.strptime(s["semana"], "%Y-%m-%d"); b = a + timedelta(days=6)
        etiqueta = f"Semana del {a.day} al {b.day} de {MESES[b.month - 1]}"
        d.rounded_rectangle([60, y, W - 60, y + 150], radius=34, fill=(20, 28, 40))
        d.text((100, y + 40), etiqueta, font=F("Bold", 32), fill=BLANCO, anchor="lm")
        d.text((100, y + 100), f"{s['ganados']} acertados · {s['perdidos']} fallados", font=F("Medium", 28), fill=GRIS, anchor="lm")
        d.text((W - 100, y + 75), f"{round(s['acierto'] * 100)}%", font=F("Bold", 70), fill=VERDE2, anchor="rm")
        y += 176
    pie(d)
    cap = (f"📊 NUESTRO RENDIMIENTO\n\n{pc}% de acierto: {t['ganados']} acertados y {t['perdidos']} fallados.\nResultados reales, sin trucos.\n\n"
           f"📲 Descarga gratis Radar de Partidos en Google Play (enlace en la bio).\n⚠️ {AVISO}\n\n#pronosticos #futbol #radardepartidos #estadisticas")
    return im, cap


def main():
    os.makedirs("redes", exist_ok=True)
    for n in ("pick_hoy", "resultado_ayer", "semana"):
        for e in ("png", "txt"):
            if os.path.exists(f"redes/{n}.{e}"): os.remove(f"redes/{n}.{e}")
    res = json.load(open("resumen.json", encoding="utf-8"))
    hoy_f = datetime.now(BOGOTA).strftime("%Y-%m-%d")
    ruta = f"dias/{hoy_f}.json"
    hoy = json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else {}
    hoy.setdefault("fecha", hoy_f)
    for nombre, fn in (("pick_hoy", lambda: img_pick(res, hoy)), ("resultado_ayer", lambda: img_resultado(res)), ("semana", lambda: img_semana(res))):
        try:
            im, cap = fn()
        except Exception as e:
            print("fallo", nombre, e); continue
        if im:
            im.save(f"redes/{nombre}.png")
            open(f"redes/{nombre}.txt", "w", encoding="utf-8").write(cap)
            print("listo", nombre)


if __name__ == "__main__":
    main()
