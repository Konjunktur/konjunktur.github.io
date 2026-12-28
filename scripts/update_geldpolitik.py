#!/usr/bin/env python3
import concurrent.futures
import datetime as dt
import io
import json
import os
import re
import time
import numpy as np
import pandas as pd
import requests

BASE_URL = "https://" + "data-api.ecb.europa.eu/service/data"
CACHE_PATH = "data/cache/geldpolitik_snapshot.json"
OUT_DIR = "static/geldpolitik"
DL_DIR = "static/downloads"

SERIES = {
    "nfa": ("ILM", "M.U2.C.AN00001MP.Z5.Z0Z"),
    "notes": ("ILM", "W.U2.C.L010000.Z5.EUR"),
    "gov": ("ILM", "W.U2.C.L050100.U2.EUR"),
    "oth": ("ILM", "M.U2.C.AN00002MP.Z5.Z0Z"),
    "mro": ("ILM", "W.U2.C.A050100.U2.EUR"),
    "ltro": ("ILM", "W.U2.C.A050200.U2.EUR"),
    "mlf": ("ILM", "W.U2.C.A050500.U2.EUR"),
    "sec": ("ILM", "W.U2.C.A070100.U2.EUR"),
    "df": ("ILM", "W.U2.C.L020200.U2.EUR"),
    "ca": ("ILM", "M.U2.C.L020100MP.U2.EUR"),
    "mrr_req": ("BSI", "M.U2.N.R.MRR.X.1.A1.3000.Z01.E"),
    "assets": ("BSI", "M.U2.N.U.N00.A.1.Z5.0000.Z01.E"),
    "nfa_mfi": ("BSI", "M.U2.N.U.A60.X.1.Z5.0000.Z01.E"),
    "rem_mfi": ("BSI", "M.U2.N.U.A70.X.1.Z5.0000.Z01.E"),
    "m3_g": ("BSI", "M.U2.N.V.M30.X.I.U2.2300.Z01.A"),
    "rate_mro": ("FM", "B.U2.EUR.4F.KR.MRR_FR.LEV"),
    "rate_mlf": ("FM", "B.U2.EUR.4F.KR.MLFR.LEV"),
    "rate_df": ("FM", "B.U2.EUR.4F.KR.DFR.LEV"),
    "eonia": ("FM", "M.U2.EUR.4F.MM.EONIA.HSTA"),
    "estr": ("EST", "B.EU000A2X2A25.WT"),
    "gdp_n": ("MNA", "Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.V.N"),
    "gdp_r": ("MNA", "Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N"),
    "emp": ("MNA", "Q.N.I9.W2.S1.S1._Z.EMP._Z._T._Z.PS._Z.N"),
    "prod": ("MNA", "Q.N.I9.W0.S1.S1._Z.LPR_PS._Z._T._Z.IX.LR.N"),
    "unemp": ("LFSI", "M.I9.N.UNEMPL.TOTAL0.15_74.T"),
    "ur": ("LFSI", "M.I9.N.UNEHRT.TOTAL0.15_74.T"),
}

def fetch_one(item):
    name, (flow, key) = item
    url = f"{BASE_URL}/{flow}/{key}?startPeriod=1999-01"
    for attempt in range(3):
        try:
            r = requests.get(url, headers={"Accept": "text/csv"}, timeout=90)
            if r.status_code == 200 and r.text.strip():
                df = pd.read_csv(io.StringIO(r.text))
                s = df.set_index("TIME_PERIOD")["OBS_VALUE"].astype(float).dropna()
                return name, s.to_dict()
        except Exception:
            time.sleep(2 * (attempt + 1))
    return name, None

def load_data():
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    cached = {}
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            cached = json.load(f)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for name, vals in ex.map(fetch_one, SERIES.items()):
            if vals:
                cached[name] = vals
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cached, f, indent=2, sort_keys=True)
    return {k: pd.Series(v, dtype=float).sort_index() for k, v in cached.items()}
