import os, json, urllib.request
key = os.environ.get("HL_KEY", "")
for q in ["date=2026-11-30&timezone=America/Bogota&limit=100&offset=0", "date=2026-12-01&timezone=America/Bogota&limit=40&offset=0"]:
    try:
        req = urllib.request.Request("https://soccer.highlightly.net/highlights?" + q, headers={"x-rapidapi-key": key, "User-Agent": "RadarDePartidos"})
        with urllib.request.urlopen(req, timeout=40) as r:
            h = r.headers.get("x-ratelimit-requests-remaining"); d = json.loads(r.read())
        print("HLV", q, h, list(d.keys()), d.get("pagination"), len(d.get("data") or []))
        from collections import Counter
        print("HLV tipos", Counter((x.get("type"), x.get("source"), x.get("category")) for x in d.get("data") or []))
        for x in (d.get("data") or [])[:4]:
            print("HLV x", x.get("title"), x.get("url"), x["match"]["homeTeam"]["name"], x["match"]["awayTeam"]["name"], x["match"]["date"])
    except Exception as e:
        print("HLV", q, "error", e, getattr(e, "read", lambda: b"")()[:300])
