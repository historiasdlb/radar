import json, urllib.request
for q in ("status=live", "status=finished&date=2026-12-02"):
    req = urllib.request.Request("https://sportscore.com/api/v1/fixtures/?sport=football&limit=200&" + q, headers={"User-Agent": "Mozilla/5.0 RadarDePartidos"})
    ms = json.loads(urllib.request.urlopen(req, timeout=40).read().decode()).get("matches") or []
    print(q, len(ms))
    for m in ms:
        if "everkusen" in json.dumps(m) or "Leipzig" in json.dumps(m):
            print(json.dumps(m, ensure_ascii=False)[:1500])
