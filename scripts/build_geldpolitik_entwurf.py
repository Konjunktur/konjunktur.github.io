#!/usr/bin/env python3
import concurrent.futures
import datetime as dt
import io
import os
import time
import numpy as np
import pandas as pd
import requests

BASE_URL = "https://" + "data-api.ecb.europa.eu/service/data"
OUT_DIR = "docs/geldpolitik_entwurf"

SERIES = [
    ("mrr_req", "Zu deckender Liquiditätsbedarf (MindResSoll)", "BSI", "M.U2.N.R.MRR.X.1.A1.3000.Z01.E", "Mio. EUR"),
    ("nfa", "Gold und Devisen (Netto-Auslandsaktiva)", "ILM", "W.U2.C.AN00001.Z5.Z01", "Mio. EUR"),
    ("notes", "Banknotenumlauf", "ILM", "W.U2.C.L010000.Z5.EUR", "Mio. EUR"),
    ("gov", "Einlagen von Zentralstaaten", "ILM", "W.U2.C.L050100.U2.EUR", "Mio. EUR"),
    ("oth", "Sonstige Faktoren (netto)", "ILM", "W.U2.C.AN00002.Z5.Z01", "Mio. EUR"),
    ("mro", "HauptrefGeschäfte", "ILM", "W.U2.C.A050100.U2.EUR", "Mio. EUR"),
    ("ltro", "Längerfr. Refinanzierung", "ILM", "W.U2.C.A050200.U2.EUR", "Mio. EUR"),
    ("sec", "Kauf von Wertpapieren (geldpolitisch)", "ILM", "W.U2.C.A070100.U2.EUR", "Mio. EUR"),
    ("mlf", "SpitzenrefFazilität", "ILM", "W.U2.C.A050500.U2.EUR", "Mio. EUR"),
    ("df", "Einlagenfazilität", "ILM", "W.U2.C.L020200.U2.EUR", "Mio. EUR"),
    ("ca", "Girokonten der Kreditinstitute", "ILM", "W.U2.C.L020100.U2.EUR", "Mio. EUR"),
    ("assets", "MFI Aktiva insgesamt", "BSI", "M.U2.N.U.N00.A.1.Z5.0000.Z01.E", "Mio. EUR"),
    ("nfa_mfi", "Sachanlagen (Non-financial assets)", "BSI", "M.U2.N.U.A60.X.1.Z5.0000.Z01.E", "Mio. EUR"),
    ("rem_mfi", "Sonstige Aktivpositionen (Remaining assets)", "BSI", "M.U2.N.U.A70.X.1.Z5.0000.Z01.E", "Mio. EUR"),
    ("m3_g", "Geldmenge M3 (Zuwachsrate gg. Vj.)", "BSI", "M.U2.N.V.M30.X.I.U2.2300.Z01.A", "% p.a."),
    ("rate_mro", "Leitzins (Hauptrefinanzierungssatz)", "FM", "B.U2.EUR.4F.KR.MRR_FR.LEV", "% p.a."),
    ("rate_mlf", "Spitzenrefinanzierungsfazilität (Zins)", "FM", "B.U2.EUR.4F.KR.MLFR.LEV", "% p.a."),
    ("rate_df", "Einlagenfazilität (Zins)", "FM", "B.U2.EUR.4F.KR.DFR.LEV", "% p.a."),
    ("eonia", "Tagesgeld (EONIA bis Dez. 2021)", "FM", "M.U2.EUR.4F.MM.EONIA.HSTA", "% p.a."),
    ("estr", "Tagesgeld (€STR ab Jan. 2022)", "EST", "B.EU000A2X2A25.WT", "% p.a."),
    ("gdp_n", "BIP nominal (EWU, Quartale)", "MNA", "Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.V.N", "Mio. EUR"),
    ("gdp_r", "BIP real (EWU, Quartale)", "MNA", "Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N", "Mio. EUR"),
    ("emp", "Erwerbstätige (EWU, Quartale)", "MNA", "Q.N.I9.W2.S1.S1._Z.EMP._Z._T._Z.PS._Z.N", "Tsd. Pers."),
    ("prod", "Arbeitsproduktivität je Erwerbstätigen", "MNA", "Q.N.I9.W0.S1.S1._Z.LPR_PS._Z._T._Z.IX.LR.N", "Index"),
    ("unemp", "Erwerbslose (EWU, Quartale)", "LFSI", "Q.I9.N.UNEMPL.TOTAL0.15_74.T", "Tsd. Pers."),
    ("ur", "Erwerbslosenquote (EWU, Quartale)", "LFSI", "Q.I9.N.UNEHRT.TOTAL0.15_74.T", "%"),
]

def fetch_series(row):
    code, label, flow, key, unit = row
    url = f"{BASE_URL}/{flow}/{key}?startPeriod=1999-01"
    for attempt in range(3):
        try:
            r = requests.get(url, headers={"Accept": "text/csv"}, timeout=90)
            if r.status_code == 200 and r.text.strip():
                df = pd.read_csv(io.StringIO(r.text))
                s = df.set_index("TIME_PERIOD")["OBS_VALUE"].astype(float).dropna()
                print(f"[OK] {code}: {s.index[0]} -> {s.index[-1]} (n={len(s)})")
                return code, s
        except Exception:
            time.sleep(2 * (attempt + 1))
    print(f"[FAIL] {code}")
    return code, pd.Series(dtype=float)

def to_monthly(s):
    if s.empty:
        return pd.Series(dtype=float)
    idx = s.index.astype(str)
    if "-W" in idx[0]:
        dt_idx = pd.to_datetime(idx + "-3", format="%G-W%V-%u", errors="coerce")
        valid = ~dt_idx.isna()
        p_idx = dt_idx[valid].to_period("M").astype(str)
        return pd.Series(s.values[valid], index=p_idx).groupby(level=0).mean().sort_index()
    if "Q" in idx[0]:
        return pd.Series(dtype=float)
    p_idx = pd.PeriodIndex(idx.str[:7], freq="M").astype(str)
    return pd.Series(s.values, index=p_idx).groupby(level=0).mean().sort_index()

def norm_q(s):
    if s.empty:
        return pd.Series(dtype=float)
    idx = s.index.astype(str).str.replace("-", "", regex=False)
    return pd.Series(s.values, index=idx).groupby(level=0).mean().sort_index()
