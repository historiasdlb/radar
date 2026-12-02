# Importancia de un partido segun el nivel mundial de los equipos (para ordenar "Principales").
# Puntaje 0-100 por club, a mano por niveles (prestigio + ranking mundial/continental). Lo que no
# aparece recibe un puntaje base. Se puede ajustar editando las listas.
import glob, json, os, re, unicodedata

NIVELES = {
    100: ["Real Madrid", "Barcelona", "Manchester City|Man City", "Bayern Munich|Bayern Munchen|Bayern", "Liverpool",
          "Paris Saint Germain|PSG|Paris SG", "Arsenal"],
    92: ["Inter|Inter Milan|Internazionale", "Atletico Madrid|Atletico de Madrid", "Chelsea", "Manchester United|Man United",
         "Juventus", "AC Milan|Milan", "Borussia Dortmund|Dortmund", "Bayer Leverkusen|Leverkusen", "Tottenham|Tottenham Hotspur",
         "Napoli"],
    85: ["Aston Villa", "Roma|AS Roma", "Atalanta", "Lazio", "Benfica", "Porto|FC Porto", "Sporting CP|Sporting Lisbon|Sporting",
         "Ajax", "PSV|PSV Eindhoven", "Sevilla", "Real Betis|Betis", "Athletic Club|Athletic Bilbao", "Real Sociedad", "Villarreal",
         "Marseille|Olympique Marseille", "Monaco|AS Monaco", "Lyon|Olympique Lyonnais", "Lille", "Lens|RC Lens", "RB Leipzig|Leipzig",
         "Eintracht Frankfurt|Frankfurt", "Newcastle|Newcastle United", "West Ham|West Ham United", "Fiorentina", "Galatasaray",
         "Fenerbahce", "Besiktas", "Celtic", "Rangers", "Flamengo", "Palmeiras", "River Plate", "Boca Juniors", "Al Hilal",
         "Al Nassr", "Inter Miami|Inter Miami CF"],
    75: ["Brighton|Brighton Hove Albion", "Crystal Palace", "Everton", "Brentford", "Fulham", "Wolves|Wolverhampton|Wolverhampton Wanderers",
         "Bournemouth", "Nottingham Forest|Nottingham", "Leeds|Leeds United", "Girona", "Valencia", "Celta Vigo|Celta", "Bologna", "Torino",
         "VfB Stuttgart|Stuttgart", "Wolfsburg|VfL Wolfsburg", "Borussia Monchengladbach|M'gladbach|Monchengladbach|Gladbach", "Freiburg|SC Freiburg",
         "Hoffenheim", "Feyenoord", "Club Brugge", "Anderlecht", "Olympiacos", "Salzburg|RB Salzburg", "Shakhtar Donetsk|Shakhtar",
         "Dynamo Kyiv|Dynamo Kiev", "Sao Paulo", "Corinthians", "Santos", "Fluminense", "Botafogo", "Atletico Mineiro", "Gremio",
         "Internacional", "Cruzeiro", "Racing Club", "Independiente", "San Lorenzo", "Estudiantes|Estudiantes La Plata",
         "Club America|America", "Guadalajara|Chivas", "Tigres UANL|Tigres", "Monterrey", "Cruz Azul", "Pumas UNAM|Pumas",
         "Atletico Nacional", "Millonarios", "America de Cali", "Junior|Junior FC|Atletico Junior", "Independiente Santa Fe|Santa Fe",
         "Deportivo Cali", "Penarol", "Colo-Colo|Colo Colo", "Universidad de Chile", "LDU Quito|Liga de Quito",
         "Barcelona SC", "Al Ahli", "Al Ittihad", "LA Galaxy", "Seattle Sounders", "Los Angeles FC|LAFC"],
}
# peso de la competicion (id de liga en API-Football)
COMPETICION = {2: 25, 3: 10, 848: 4, 13: 15, 11: 6, 39: 6, 140: 6, 135: 4, 78: 4, 61: 3}
BASE_PRINCIPAL, BASE_OTRO = 40, 25


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\b(fc|cf|ac|sc|afc|ssc|cd|ca|fk|sk|club|de|the)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


PUNTAJE = {}
for pts, lista in NIVELES.items():
    for entrada in lista:
        for nombre in entrada.split("|"):
            PUNTAJE.setdefault(norm(nombre), pts)


def puntaje(nombre, principal):
    n = norm(nombre)
    if n in PUNTAJE:
        return PUNTAJE[n]
    return BASE_PRINCIPAL if principal else BASE_OTRO


def importancia(p):
    pr = p.get("principal", False)
    return puntaje(p.get("local"), pr) + puntaje(p.get("visita"), pr) + COMPETICION.get(p.get("liga_id"), 0)


def poner(partidos):
    for p in partidos:
        p["imp"] = importancia(p)
    return partidos


def poner_en_todos(carpeta="dias"):
    """Anota 'imp' en todos los dias guardados (incluidos los que no se vuelven a pedir)."""
    for ruta in glob.glob(os.path.join(carpeta, "*.json")):
        try:
            with open(ruta, encoding="utf-8") as f:
                d = json.load(f)
            cambio = False
            for p in d.get("partidos", []):
                v = importancia(p)
                if p.get("imp") != v:
                    p["imp"] = v
                    cambio = True
            if cambio:
                with open(ruta + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
                os.replace(ruta + ".tmp", ruta)
        except Exception as e:
            print("Aviso importancia", ruta, e)


if __name__ == "__main__":
    poner_en_todos()
