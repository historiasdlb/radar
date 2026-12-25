# Publica en el canal de Telegram las imagenes del dia (redes/). Necesita TELEGRAM_BOT_TOKEN y TELEGRAM_CANAL.
import os, sys, requests
tok, canal = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CANAL", "@radardepartidos_app")
if not tok:
    print("sin token, no se publica"); sys.exit(0)
from datetime import datetime, timedelta, timezone
dia_semana = datetime.now(timezone(timedelta(hours=-5))).weekday()  # 0 lunes ... 6 domingo
orden = ["resultado_ayer", "pick_hoy"] + (["semana"] if dia_semana == 6 else [])
for n in orden:
    png, txt = f"redes/{n}.png", f"redes/{n}.txt"
    if not (os.path.exists(png) and os.path.exists(txt)):
        print("no hay", n); continue
    cap = open(txt, encoding="utf-8").read()[:1000]
    r = requests.post(f"https://api.telegram.org/bot{tok}/sendPhoto", data={"chat_id": canal, "caption": cap}, files={"photo": open(png, "rb")}, timeout=60)
    print(n, r.status_code, r.text[:150] if r.status_code != 200 else "ok")
