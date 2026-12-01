import json, urllib.request
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 RadarDePartidos"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, dict(r.headers), r.read()
for q in ["fixtures/?sport=football&status=live&limit=200", "fixtures/?sport=football&date=2026-12-01&limit=200"]:
    try:
        s, h, b = get("https://sportscore.com/api/v1/" + q)
        d = json.loads(b)
        print("SS", q, s, {k: h.get(k) for k in h if "limit" in k.lower() or "cache" in k.lower()})
        print("SS keys", list(d.keys()) if isinstance(d, dict) else type(d))
        ms = d.get("matches") or d.get("data") or d.get("fixtures") or []
        print("SS n", len(ms))
        for m in ms[:3]: print("SS m", json.dumps(m)[:700])
        vivos = [m for m in ms if m.get("status") == "live"]
        print("SS vivos", len(vivos))
        for m in vivos[:3]: print("SS v", json.dumps(m)[:700])
    except Exception as e:
        print("SS", q, "error", e)
