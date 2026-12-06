# Radar de Partidos - pone en cada partido la posicion y puntos ACTUALES de sus equipos (de ligas.json)
# Corre despues de tablas.py, asi la tarjeta "En la tabla" de la app no se queda con los puntos de antes del juego.
from datetime import datetime, timedelta, timezone
import actualizar as fb

BOGOTA = timezone(timedelta(hours=-5))
hoy = datetime.now(BOGOTA)
ligas_t = fb.cargar_ligas()
for i in range(-3, 8):
    fecha = (hoy + timedelta(days=i)).strftime("%Y-%m-%d")
    ruta = f"dias/{fecha}.json"
    dia = fb.cargar(ruta, None)
    if not dia:
        continue
    n = 0
    for p in dia["partidos"]:
        antes = (p.get("stats_local"), p.get("stats_visita"))
        fb.enriquecer(p, ligas_t)
        n += antes != (p.get("stats_local"), p.get("stats_visita"))
    if n:
        fb.guardar(ruta, dia, ascii_=False)
        print(f"{fecha}: {n} partidos con tabla actualizada")
