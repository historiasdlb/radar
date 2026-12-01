import os, json, urllib.request
from collections import Counter
key = os.environ.get("HL_KEY", "")
def g(q):
    req = urllib.request.Request("https://soccer.highlightly.net/highlights?" + q, headers={"x-rapidapi-key": key, "User-Agent": "RadarDePartidos"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.headers.get("x-ratelimit-requests-remaining"), json.loads(r.read())
for q in ["date=2026-11-30&timezone=America/Bogota&limit=40&homeTeamName=Lecce", "date=2026-11-30&timezone=America/Bogota&limit=40&offset=0"]:
    try:
        h, d = g(q)
        print("HLV", q, h, d.get("pagination"), d.get("plan"))
        print("HLV tipos", Counter((x.get("type"), x.get("source")) for x in d.get("data") or []))
        for x in (d.get("data") or [])[:6]:
            print("HLV x", x.get("type"), x.get("source"), x.get("url"), x["match"]["homeTeam"]["name"], "-", x["match"]["awayTeam"]["name"], x["match"]["league"]["name"])
    except Exception as e:
        print("HLV", q, "error", e, getattr(e, "read", lambda: b"")()[:300])
