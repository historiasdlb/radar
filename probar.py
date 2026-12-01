import os, json, urllib.request, urllib.parse
k = os.environ.get("ODDS_KEY", "")
print("OP key", bool(k), len(k))
B = "https://api.oddspapi.io/v4/"
def g(path, **q):
    q["apiKey"] = k
    with urllib.request.urlopen(B + path + "?" + urllib.parse.urlencode(q), timeout=60) as r:
        return json.loads(r.read())
try:
    print("OP account", json.dumps(g("account"))[:600])
except Exception as e: print("OP account err", e, getattr(e,"read",lambda:b"")()[:300])
try:
    ts = g("tournaments", sportId=10)
    print("OP ntorneos", len(ts), json.dumps(ts[0])[:400])
    for t in ts:
        n = (t.get("tournamentName") or "") + " | " + str(t.get("categoryName"))
        if any(x in n for x in ["Primera A", "Colombia", "Serie A", "Premier League", "LaLiga", "Bundesliga", "Ligue 1", "Libertadores", "Champions"]):
            print("OP t", t.get("tournamentId"), n, t.get("upcomingFixtures"), t.get("liveFixtures"))
except Exception as e: print("OP torneos err", e, getattr(e,"read",lambda:b"")()[:300])
try:
    d = g("odds-by-tournaments", tournamentIds="17", bookmaker="bet365")
    print("OP nfix", len(d))
    f = d[0]
    print("OP fkeys", list(f.keys()))
    print("OP f", {x: f.get(x) for x in f if x != "bookmakerOdds"})
    bo = f.get("bookmakerOdds", {})
    for slug, v in bo.items():
        print("OP slug", slug, list(v.keys()))
        for mid, m in list(v.get("markets", {}).items())[:12]:
            outs = {oid: (o.get("players", {}).get("0", {}).get("price"), o.get("players", {}).get("0", {}).get("bookmakerOutcomeId")) for oid, o in m.get("outcomes", {}).items()}
            print("OP m", mid, m.get("bookmakerMarketId"), outs)
except Exception as e: print("OP odds err", e, getattr(e,"read",lambda:b"")()[:300])
try:
    print("OP account2", json.dumps(g("account"))[:300])
except Exception as e: print("OP acc2 err", e)
