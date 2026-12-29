import concurrent.futures, io, numpy as np, pandas as pd, requests
BASE = "https://" + "data-api.ecb.europa.eu/service/data"
SERIES = [
    ("mrr", "Mindestreservesoll", "BSI", "M.I9.N.R.MRR.X.1.A1.3000.Z01.E"),
    ("nfa", "Netto-Auslandsaktiva", "ILM", "M.I9.C.AN00001MP.Z5.Z0Z"),
    ("notes", "Banknotenumlauf", "ILM", "M.I9.C.L010000MP.Z5.EUR"),
    ("gov", "Einlagen Zentralstaaten", "ILM", "M.I9.C.L050100MP.I9.EUR"),
    ("oth", "Sonstige Faktoren (netto)", "ILM", "M.I9.C.AN00002MP.Z5.Z0Z"),
    ("mro", "Hauptrefinanzierung", "ILM", "M.I9.C.A050100MP.I9.EUR"),
    ("ltro", "Längerfr. Refinanzierung", "ILM", "M.I9.C.A050200MP.I9.EUR"),
    ("sec", "Kauf von Wertpapieren", "ILM", "W.I9.C.A070100.I9.EUR"),
    ("mlf", "SpitzenrefFazilität", "ILM", "M.I9.C.A050500MP.I9.EUR"),
    ("df", "Einlagenfazilität", "ILM", "M.I9.C.L020200MP.I9.EUR"),
    ("ca", "Girokonten Kreditinstitute", "ILM", "M.I9.C.L020100MP.I9.EUR"),
    ("act", "MFI Aktiva insgesamt", "BSI", "M.I9.N.U.N00.A.1.Z5.0000.Z01.E"),
    ("fix", "Sachanlagen", "BSI", "M.I9.N.U.A60.X.1.Z5.0000.Z01.E"),
    ("rem", "Sonstige Aktiva", "BSI", "M.I9.N.U.A70.X.1.Z5.0000.Z01.E"),
    ("m3", "M3 Zuwachsrate gg. Vj.", "BSI", "M.I9.N.V.M30.X.I.I9.2300.Z01.A"),
    ("rmro", "Leitzins (MRO)", "FM", "B.I9.EUR.4F.KR.MRR_FR.LEV"),
    ("rmlf", "SpitzenrefFazilität Zins", "FM", "B.I9.EUR.4F.KR.MLFR.LEV"),
    ("rdf", "Einlagenfazilität Zins", "FM", "B.I9.EUR.4F.KR.DFR.LEV"),
    ("eon", "Tagesgeld EONIA", "FM", "M.I9.EUR.4F.MM.EONIA.HSTA"),
    ("est", "Tagesgeld €STR", "EST", "B.EU000A2X2A25.WT"),
    ("gdpn", "BIP nominal (EWU)", "MNA", "Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.V.N"),
    ("gdpr", "BIP real (EWU)", "MNA", "Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N"),
    ("emp", "Erwerbstätige (EWU)", "MNA", "Q.N.I9.W2.S1.S1._Z.EMP._Z._T._Z.PS._Z.N"),
    ("prod", "Arbeitsproduktivität", "MNA", "Q.N.I9.W0.S1.S1._Z.LPR_PS._Z._T._Z.IX.LR.N"),
    ("unemp", "Erwerbslose (EWU)", "LFSI", "M.I9.N.UNEMPL.TOTAL0.15_74.T"),
    ("ur", "Erwerbslosenquote (EWU)", "LFSI", "M.I9.N.UNEHRT.TOTAL0.15_74.T"),
]
def fetch(row):
    c, _, fl, k = row
    r = requests.get(f"{BASE}/{fl}/{k}?startPeriod=1999-01", headers={"Accept": "text/csv"}, timeout=60)
    return c, pd.read_csv(io.StringIO(r.text)).set_index("TIME_PERIOD")["OBS_VALUE"].astype(float).dropna()
def load_all():
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex: raw = dict(ex.map(fetch, SERIES))
    q = {}
    for k, s in raw.items():
        idx = s.index.astype(str)
        if "-W" in idx[0]: p = pd.to_datetime(idx.str.replace(r"-W(\d)$", r"-W0\1", regex=True) + "-3", format="%G-W%V-%u").to_period("Q").astype(str)
        elif "Q" in idx[0]: p = idx.str.replace("-", "", regex=False)
        else: p = pd.to_datetime(idx.str[:7] + "-15").to_period("Q").astype(str)
        q[k] = pd.Series(s.values, index=p).groupby(level=0).mean().sort_index()
    qk = [x for x in sorted(set().union(*(s.index for s in q.values()))) if x >= "1999Q1"]
    df = pd.DataFrame({k: q[k].reindex(qk) for k in q}, index=qk)
    for zk in ["rmro", "rmlf", "rdf"]: df[zk] = df[zk].ffill()
    df["ov"] = np.where(df.index < "2022Q1", df["eon"], df["est"])
    df["cr"] = df["act"] - df["fix"] - df["rem"]
    return raw, df
