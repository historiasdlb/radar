import os, json, re, urllib.request
def get(url, h=None):
    req = urllib.request.Request(url, headers=dict({"User-Agent": "Mozilla/5.0 RadarDePartidos"}, **(h or {})))
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, dict(r.headers), r.read()
try:
    s, h, b = get("https://sportscore.com/developers/openapi.yaml"); t = b.decode("utf-8", "ignore")
    print("OPENAPI", s, len(t))
    for line in t.splitlines():
        if re.match(r"^  /", line) or re.search(r"name: |^\s{8,12}[a-z_]+:$", line):
            print("OA", line[:140])
except Exception as e:
    print("OPENAPI error", e)
for q in ["sport=football&limit=2", "sport=football&status=live&limit=2", "sport=football&date=2026-12-01&limit=2"]:
    try:
        s, h, b = get("https://sportscore.com/api/widget/matches/?" + q)
        print("SS", q, s, b.decode()[:1500])
    except Exception as e:
        print("SS", q, "error", e)
key = os.environ.get("HL_KEY", "")
for u in ["https://soccer.highlightly.net/highlights?date=2026-11-30&limit=2&timezone=America/Bogota"]:
    try:
        s, h, b = get(u, {"x-rapidapi-key": key})
        print("HLV", s, h.get("x-ratelimit-requests-remaining"), b.decode()[:1500])
    except Exception as e:
        print("HLV error", e)
