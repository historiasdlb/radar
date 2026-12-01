import os, json, urllib.request, urllib.parse
k = os.environ.get("ODDS_KEY", "")
B = "https://api.oddspapi.io/v4/"
def g(path, **q):
    q["apiKey"] = k
    with urllib.request.urlopen(B + path + "?" + urllib.parse.urlencode(q), timeout=90) as r:
        return json.loads(r.read())
try:
    ms = g("markets", sportId=10)
    print("OP nmarkets", len(ms), json.dumps(ms[0])[:500])
    for m in ms:
        n = json.dumps(m)
        if m.get("marketId") in (101, 104, 1010, 1012, 1014, 1016, 10230, 10244, 101334) or (m.get("period") in ("result", "fulltime", None) and any(x in (m.get("marketName") or "") for x in ["1X2", "Double", "Both", "Over/Under", "Total"]) and m.get("handicap") in (1.5, 2.5, 3.5, 0, None)):
            print("OP M", n[:400])
except Exception as e: print("OP markets err", e, getattr(e,"read",lambda:b"")()[:300])
try:
    ps = g("participants", sportId=10)
    print("OP participants tipo", type(ps).__name__, len(ps), json.dumps(ps)[:300])
except Exception as e: print("OP part err", e, getattr(e,"read",lambda:b"")()[:300])
