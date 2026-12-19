import json, urllib.request, urllib.parse
def get(u, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
            t = r.read().decode("utf-8", "ignore")
            return t if raw else json.loads(t)
    except Exception as e:
        return {"error": str(e)}
B = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
for u in ("esp.1/teams/83/news", "esp.1/news", "esp.1/transfers", "all/transfers", "esp.1/teams/83"):
    d = get(B + u); print("ESPN", u, "->", (list(d.keys())[:8] if isinstance(d, dict) else d))
    if isinstance(d, dict) and d.get("articles"):
        a = d["articles"][0]; print("   art:", a.get("headline"), "|", a.get("published"), "|", (a.get("links", {}).get("web", {}) or {}).get("href"))
    if isinstance(d, dict) and d.get("transactions"): print("   trans:", json.dumps(d["transactions"][0])[:400])
d = get("https://sports.core.api.espn.com/v2/sports/soccer/leagues/esp.1/transactions"); print("core transactions:", json.dumps(d)[:300])
for q in ("Barcelona fichajes", "Barcelona transfer news"):
    t = get("https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=es-419&gl=CO&ceid=CO:es-419", True)
    print("GNEWS", q, "->", (t[:100] if isinstance(t, str) else t), "| items:", t.count("<item>") if isinstance(t, str) else 0)
    if isinstance(t, str) and "<item>" in t:
        i = t.index("<item>"); print("   ", t[i:i + 500].replace("\n", " "))
