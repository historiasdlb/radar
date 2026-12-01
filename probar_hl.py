import os, json, urllib.request
key = os.environ.get("HL_KEY", "")
print("clave presente:", bool(key), "largo:", len(key))
for lim in (1000, 100):
    url = f"https://soccer.highlightly.net/matches?date=2026-12-01&timezone=America/Bogota&limit={lim}"
    try:
        req = urllib.request.Request(url, headers={"x-rapidapi-key": key, "User-Agent": "radar"})
        with urllib.request.urlopen(req, timeout=40) as r:
            hs = {k: v for k, v in r.headers.items() if "limit" in k.lower() or "remaining" in k.lower()}
            d = json.loads(r.read())
        print("limit", lim, "-> recibidos", len(d.get("data", [])), "pagination", d.get("pagination"), "headers", hs)
        estados = {}
        for m in d.get("data", []):
            estados[m["state"]["description"]] = estados.get(m["state"]["description"], 0) + 1
        print("estados", estados)
        for m in d.get("data", [])[:2]:
            print(json.dumps({k: m.get(k) for k in ("date", "homeTeam", "awayTeam", "league", "country", "state")})[:600])
        for m in d.get("data", []):
            if any(x in m["homeTeam"]["name"] for x in ("Erfurt", "Ivory", "Karab", "Penafiel", "Katamon")):
                print("BUSCADO", m["homeTeam"]["name"], m["state"], m["date"])
        break
    except Exception as e:
        print("limit", lim, "error", e, getattr(e, "read", lambda: b"")()[:300])
