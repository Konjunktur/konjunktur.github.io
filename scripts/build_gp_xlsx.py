#!/usr/bin/env python3
import concurrent.futures
import datetime as dt
import io
import os
import time
import numpy as np
import pandas as pd
import requests
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

BASE = "https://" + "data-api.ecb.europa.eu/service/data"
OUT_XLSX = "docs/geldpolitik_entwurf/geldpolitik_daten_und_grafiken.xlsx"

SERIES = [
    ("mrr", "Zu deckender Liquiditätsbedarf (MindResSoll)", "BSI", ["M.U2.N.R.MRR.X.1.A1.3000.Z01.E"]),
    ("nfa", "Gold und Devisen (Netto-Auslandsaktiva)", "ILM", ["W.U2.C.AN00001.Z5.Z01", "M.U2.C.AN00001.Z5.Z01", "M.U2.C.AN00001MP.Z5.Z0Z"]),
    ("notes", "Banknotenumlauf", "ILM", ["W.U2.C.L010000.Z5.EUR"]),
    ("gov", "Einlagen von Zentralstaaten", "ILM", ["W.U2.C.L050100.U2.EUR", "M.U2.C.L050100.U2.EUR", "M.U2.C.L050100MP.U2.EUR"]),
    ("oth", "Sonstige Faktoren (netto)", "ILM", ["W.U2.C.AN00002.Z5.Z01", "M.U2.C.AN00002.Z5.Z01", "M.U2.C.AN00002MP.Z5.Z0Z"]),
    ("mro", "HauptrefGeschäfte", "ILM", ["W.U2.C.A050100.U2.EUR"]),
    ("ltro", "Längerfr. Refinanzierung", "ILM", ["W.U2.C.A050200.U2.EUR"]),
    ("sec", "Kauf von Wertpapieren (geldpolitisch)", "ILM", ["W.U2.C.A070100.U2.EUR"]),
    ("mlf", "SpitzenrefFazilität", "ILM", ["W.U2.C.A050500.U2.EUR"]),
    ("df", "Einlagenfazilität", "ILM", ["W.U2.C.L020200.U2.EUR"]),
    ("ca", "Girokonten der Kreditinstitute", "ILM", ["W.U2.C.L020100.U2.EUR"]),
    ("act", "MFI Aktiva insgesamt", "BSI", ["M.U2.N.U.N00.A.1.Z5.0000.Z01.E"]),
    ("fix", "Sachanlagen (Non-financial assets)", "BSI", ["M.U2.N.U.A60.X.1.Z5.0000.Z01.E"]),
    ("rem", "Sonstige Aktivpositionen (Remaining assets)", "BSI", ["M.U2.N.U.A70.X.1.Z5.0000.Z01.E"]),
    ("m3", "Geldmenge M3 (Zuwachsrate gg. Vj.)", "BSI", ["M.U2.N.V.M30.X.I.U2.2300.Z01.A"]),
    ("rmro", "Leitzins (Hauptrefinanzierungssatz)", "FM", ["B.U2.EUR.4F.KR.MRR_FR.LEV"]),
    ("rmlf", "Spitzenrefinanzierungsfazilität (Zins)", "FM", ["B.U2.EUR.4F.KR.MLFR.LEV"]),
    ("rdf", "Einlagenfazilität (Zins)", "FM", ["B.U2.EUR.4F.KR.DFR.LEV"]),
    ("eon", "Tagesgeld EONIA (bis Dez. 2021)", "FM", ["M.U2.EUR.4F.MM.EONIA.HSTA"]),
    ("est", "Tagesgeld €STR (ab Jan. 2022)", "EST", ["B.EU000A2X2A25.WT"]),
    ("gdpn", "BIP nominal (EWU, Quartale)", "MNA", ["Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.V.N"]),
    ("gdpr", "BIP real (EWU, Quartale)", "MNA", ["Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N"]),
    ("emp", "Erwerbstätige (EWU, Quartale)", "MNA", ["Q.N.I9.W2.S1.S1._Z.EMP._Z._T._Z.PS._Z.N"]),
    ("prod", "Arbeitsproduktivität je Erwerbstätigen", "MNA", ["Q.N.I9.W0.S1.S1._Z.LPR_PS._Z._T._Z.IX.LR.N"]),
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
    return code, best_k, best_s

def to_m(s):
    if s.empty:
        return pd.Series(dtype=float)
    idx = s.index.astype(str)
    if "-W" in idx[0]:
        d = pd.to_datetime(idx + "-3", format="%G-W%V-%u", errors="coerce")
        v = ~d.isna()
        return pd.Series(s.values[v], index=d[v].to_period("M").astype(str)).groupby(level=0).mean().sort_index()
    return pd.Series(s.values, index=pd.PeriodIndex(idx.str[:7], freq="M").astype(str)).groupby(level=0).mean().sort_index()

def norm_q(s):
    idx = s.index.astype(str).str.replace("-", "", regex=False)
    return pd.Series(s.values, index=idx).groupby(level=0).mean().sort_index()

def val(v):
    return None if pd.isna(v) else round(float(v), 4)

def style_ws(ws, ncols, dec_map):
    fill = PatternFill("solid", fgColor="1E3A8A")
    font = Font(bold=True, color="FFFFFF", size=10)
    ws.freeze_panes = "B2"
    for c in range(1, ncols + 1):
        cell = ws.cell(1, c)
        cell.fill = fill
        cell.font = font
    for r in range(2, ws.max_row + 1):
        for c, fmt in dec_map.items():
  cell = ws.cell(r, c)
  if cell.value is not None:
      cell.number_format = fmt
      if isinstance(cell.value, str) and cell.value.startswith("="):
          cell.data_type = "f"
    for col in ws.columns:
        ltr = col[0].column_letter
        ml = max((len(str(c.value or "")) for c in col if not str(c.value or "").startswith("=")), default=10)
        ws.column_dimensions[ltr].width = min(max(ml + 3, 13), 40)
