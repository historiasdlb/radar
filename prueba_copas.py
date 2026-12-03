import json, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (compatible; RadarDePartidos)"}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            b = r.read().decode("utf-8")
            return r.status, b
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")[:300]
    except Exception as e:
        return "ERR", str(e)
B = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
for cod in ["esp.copa_del_rey", "eng.fa", "esp.1"]:
    for q in ["scoreboard", "scoreboard?dates=20261216", "scoreboard?dates=20261201-20261231", "scoreboard?limit=100&dates=20261201-20261231", "scoreboard?dates=2026"]:
        st, b = get(B + cod + "/" + q)
        n = ""
        if st == 200:
            try: n = len(json.loads(b).get("events", []))
            except Exception: n = "?"
        print(cod, q, "->", st, n, "" if st == 200 else b[:160].replace("\n", " "))
st, b = get("https://sports.core.api.espn.com/v2/sports/soccer/leagues?limit=1000")
print("leagues", st, b[:200])
