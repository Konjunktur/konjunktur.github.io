#!/usr/bin/env python3
import concurrent.futures
import io
import time
import numpy as np
import pandas as pd
import requests

BASE = "https://" + "data-api.ecb.europa.eu/service/data"

SERIES = [
    ("mrr", "Mindestreservesoll", "BSI", ["M.U2.N.R.MRR.X.1.A1.3000.Z01.E", "M.U2.N.R.LRR.X.1.A1.3000.Z01.E"]),
    ("nfa", "Gold und Devisen (Netto-Auslandsaktiva)", "ILM", ["W.U2.C.AN00001.Z5.Z0Z", "M.U2.C.AN00001.Z5.Z0Z", "M.U2.C.AN00001MP.Z5.Z0Z"]),
    ("notes", "Banknotenumlauf", "ILM", ["W.U2.C.L010000.Z5.EUR", "M.U2.C.L010000.Z5.EUR"]),
    ("gov", "Einlagen von Zentralstaaten", "ILM", ["M.U2.C.L050100.U2.EUR", "W.U2.C.L050100.U2.EUR", "M.U2.C.L050100MP.U2.EUR"]),
    ("oth", "Sonstige Faktoren (netto)", "ILM", ["W.U2.C.AN00002.Z5.Z0Z", "M.U2.C.AN00002.Z5.Z0Z", "M.U2.C.AN00002MP.Z5.Z0Z"]),
    ("mro", "Hauptrefinanzierungsgeschäfte", "ILM", ["W.U2.C.A050100.U2.EUR", "M.U2.C.A050100.U2.EUR"]),
    ("ltro", "Längerfristige Refinanzierung", "ILM", ["W.U2.C.A050200.U2.EUR", "M.U2.C.A050200.U2.EUR"]),
    ("sec", "Kauf von Wertpapieren (geldpolitisch)", "ILM", ["W.U2.C.A070100.U2.EUR", "M.U2.C.A070100.U2.EUR"]),
    ("mlf", "Spitzenrefinanzierungsfazilität", "ILM", ["W.U2.C.A050500.U2.EUR", "M.U2.C.A050500.U2.EUR"]),
    ("df", "Einlagenfazilität", "ILM", ["W.U2.C.L020200.U2.EUR", "M.U2.C.L020200.U2.EUR"]),
    ("ca", "Girokonten der Kreditinstitute", "ILM", ["W.U2.C.L020100.U2.EUR", "M.U2.C.L020100.U2.EUR"]),
    ("act", "MFI Aktiva insgesamt", "BSI", ["M.U2.N.U.N00.A.1.Z5.0000.Z01.E"]),
    ("fix", "Sachanlagen (Non-financial assets)", "BSI", ["M.U2.N.U.A60.X.1.Z5.0000.Z01.E"]),
    ("rem", "Sonstige Aktivpositionen", "BSI", ["M.U2.N.U.A70.X.1.Z5.0000.Z01.E"]),
    ("m3", "Geldmenge M3 (Zuwachsrate gg. Vj.)", "BSI", ["M.U2.N.V.M30.X.I.U2.2300.Z01.A"]),
    ("rmro", "Leitzins (Hauptrefinanzierung)", "FM", ["B.U2.EUR.4F.KR.MRR_FR.LEV"]),
    ("rmlf", "Spitzenrefinanzierungsfazilität (Zins)", "FM", ["B.U2.EUR.4F.KR.MLFR.LEV"]),
    ("rdf", "Einlagenfazilität (Zins)", "FM", ["B.U2.EUR.4F.KR.DFR.LEV"]),
    ("eon", "Tagesgeld EONIA (bis Dez. 2021)", "FM", ["M.U2.EUR.4F.MM.EONIA.HSTA"]),
    ("est", "Tagesgeld €STR (ab Jan. 2022)", "EST", ["B.EU000A2X2A25.WT"]),
    ("gdpn", "BIP nominal (EWU, Quartale)", "MNA", ["Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.V.N"]),
    ("gdpr", "BIP real (EWU, Quartale)", "MNA", ["Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N"]),
    ("emp", "Erwerbstätige (EWU, Quartale)", "MNA", ["Q.N.I9.W2.S1.S1._Z.EMP._Z._T._Z.PS._Z.N"]),
    ("prod", "Arbeitsproduktivität (EWU, Quartale)", "MNA", ["Q.N.I9.W0.S1.S1._Z.LPR_PS._Z._T._Z.IX.LR.N"]),
    ("unemp", "Erwerbslose (EWU, Monate)", "LFSI", ["M.I9.N.UNEMPL.TOTAL0.15_74.T"]),
    ("ur", "Erwerbslosenquote (EWU, Monate)", "LFSI", ["M.I9.N.UNEHRT.TOTAL0.15_74.T"]),
]


def fetch_best(row):
    code, label, flow, keys = row
    best_k, best_s = keys[0], pd.Series(dtype=float)
    for k in keys:
        url = f"{BASE}/{flow}/{k}?startPeriod=1999-01"
        try:
            r = requests.get(url, headers={"Accept": "text/csv"}, timeout=60)
            if r.status_code == 200 and r.text.strip():
                df = pd.read_csv(io.StringIO(r.text))
                s = df.set_index("TIME_PERIOD")["OBS_VALUE"].astype(float).dropna()
                if len(s) > len(best_s):
                    best_k, best_s = k, s
        except Exception:
            time.sleep(1)
    print(f"[{code}] {best_k}: n={len(best_s)}")
    return code, best_s


def to_m(s):
    if s.empty:
        return pd.Series(dtype=float)
    idx = s.index.astype(str)
    if "-W" in idx[0]:
        d = pd.to_datetime(idx + "-3", format="%G-W%V-%u", errors="coerce")
        v = ~d.isna()
        return pd.Series(s.values[v], index=d[v].to_period("M").astype(str)).groupby(level=0).mean().sort_index()
    return pd.Series(s.values, index=pd.PeriodIndex(idx.str[:7], freq="M").astype(str)).groupby(level=0).mean().sort_index()


def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        raw = dict(ex.map(fetch_best, SERIES))
    m = {k: to_m(v) for k, v in raw.items()}
    idx = sorted(set().union(*[m[k].index for k in ["nfa", "notes", "gov", "oth", "mro", "ltro", "sec", "mlf", "df"]]))
    df = pd.DataFrame({k: m[k].reindex(idx) for k in ["mrr", "nfa", "notes", "gov", "oth", "mro", "ltro", "sec", "mlf", "df", "act", "fix", "rem", "m3"]})
    df["ov"] = np.where(df.index < "2022-01", m["eon"].reindex(idx), m["est"].reindex(idx))
    df["mf"] = df["nfa"] - df["notes"] - df["gov"] - df["oth"]
    df["lp"] = df["mro"] + df["ltro"] + df["mlf"] + df["sec"] - df["df"]
    df["ls"] = df["lp"] + df["mf"]
    df["cr"] = df["act"] - df["fix"] - df["rem"]
    qm = pd.PeriodIndex(df.index, freq="M").to_timestamp().to_period("Q").astype(str)
    q = df[["ls", "ov", "cr", "m3"]].groupby(qm).mean()
    for c in ["ls", "ov", "cr"]:
        q[f"g_{c}"] = (q[c] / q[c].shift(4) - 1.0) * 100.0
    print("=== CHECKPOINT-VERGLEICH ===")
    for p in ["2000Q1", "2001Q1", "2002Q1", "2020Q1", "2020Q2", "2021Q2", "2022Q4", "2023Q4", "2025Q4"]:
        if p in q.index:
            r = q.loc[p]
            print(f"{p}: g_LS={r.g_ls:.2f}%, g_Zins={r.g_ov:.2f}%, g_Kred={r.g_cr:.2f}%, M3={r.m3:.2f}%")


if __name__ == "__main__":
    main()
