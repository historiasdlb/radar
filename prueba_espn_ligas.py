import json, urllib.request
codes = """eng.3 eng.4 eng.fa eng.league_cup tur.1 tur.2 tur.cup rou.1 rou.cup pol.1 pol.cup ksa.1 egy.1 isr.1 alg.1 uga.1 cmr.1 geo.1 arm.1 cyp.1
ned.cup ned.2 por.2 por.cup esp.2 esp.copa_del_rey ita.2 ita.coppa_italia ger.2 ger.dfb_pokal fra.2 fra.coupe_de_france
afc.champions afc.cup afc.champions.2 caf.champions caf.confed fifa.friendly fifa.friendly.w fifa.world.u17 fifa.worldq.uefa.w
idn.1 uzb.1 aus.1 jpn.1 kor.1 chn.1 ind.1 rsa.1 mar.1 tun.1 nga.1 gha.1 den.1 sco.1 bel.1 aut.1 sui.1 gre.1 rus.1 ukr.1 cro.1 srb.1 cze.1 hun.1 nor.1 swe.1 fin.1 irl.1 wal.1
col.2 arg.2 bra.2 bra.copa_do_brazil chi.2 mex.2 usa.usl.1 usa.open concacaf.champions uefa.europa.conf uefa.nations""".split()
for c in codes:
    res = []
    for d in ("20261202", "20261203", "20261204"):
        try:
            u = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{c}/scoreboard?dates={d}"
            r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20)
            ev = json.loads(r.read().decode()).get("events") or []
            res.append(len(ev))
        except Exception as e:
            res.append("E" + str(getattr(e, "code", "x")))
    print("PROBE", c, res)
