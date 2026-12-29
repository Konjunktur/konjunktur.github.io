import concurrent.futures, datetime as dt, io, os, time
import numpy as np, pandas as pd, requests, openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

BASE = "https://" + "data-api.ecb.europa.eu/service/data"
OUT_XLSX = "docs/geldpolitik_entwurf/geldpolitik_daten_und_grafiken.xlsx"

SERIES = [
    ("mrr", "Zu deckender Liquiditätsbedarf (MindResSoll)", "BSI", "M.U2.N.R.MRR.X.1.A1.3000.Z01.E"),
    ("nfa", "Netto-Auslandsaktiva (Gold & Devisen netto)", "ILM", "M.U2.C.AN00001MP.Z5.Z0Z"),
    ("notes", "Banknotenumlauf", "ILM", "M.U2.C.L010000MP.Z5.EUR"),
    ("gov", "Einlagen von Zentralstaaten", "ILM", "M.U2.C.L050100MP.U2.EUR"),
    ("oth", "Sonstige Faktoren (netto)", "ILM", "M.U2.C.AN00002MP.Z5.Z0Z"),
    ("mro", "Hauptrefinanzierungsgeschäfte", "ILM", "M.U2.C.A050100MP.U2.EUR"),
    ("ltro", "Längerfristige Refinanzierung", "ILM", "M.U2.C.A050200MP.U2.EUR"),
    ("sec", "Kauf von Wertpapieren (geldpolitisch)", "ILM", "M.U2.C.A070100MP.U2.EUR"),
    ("mlf", "Spitzenrefinanzierungsfazilität", "ILM", "M.U2.C.A050500MP.U2.EUR"),
    ("df", "Einlagenfazilität", "ILM", "M.U2.C.L020200MP.U2.EUR"),
    ("ca", "Girokonten der Kreditinstitute", "ILM", "M.U2.C.L020100MP.U2.EUR"),
    ("act", "MFI Aktiva insgesamt", "BSI", "M.U2.N.U.N00.A.1.Z5.0000.Z01.E"),
    ("fix", "Sachanlagen (Non-financial assets)", "BSI", "M.U2.N.U.A60.X.1.Z5.0000.Z01.E"),
    ("rem", "Sonstige Aktivpositionen (Remaining assets)", "BSI", "M.U2.N.U.A70.X.1.Z5.0000.Z01.E"),
    ("m3", "Geldmenge M3 (Zuwachsrate gg. Vj.)", "BSI", "M.U2.N.V.M30.X.I.U2.2300.Z01.A"),
    ("rmro", "Leitzins (Hauptrefinanzierungssatz)", "FM", "B.U2.EUR.4F.KR.MRR_FR.LEV"),
    ("rmlf", "Spitzenrefinanzierungsfazilität (Zins)", "FM", "B.U2.EUR.4F.KR.MLFR.LEV"),
    ("rdf", "Einlagenfazilität (Zins)", "FM", "B.U2.EUR.4F.KR.DFR.LEV"),
    ("eon", "Tagesgeld EONIA (bis Dez. 2021)", "FM", "M.U2.EUR.4F.MM.EONIA.HSTA"),
    ("est", "Tagesgeld €STR (ab Jan. 2022)", "EST", "B.EU000A2X2A25.WT"),
    ("gdpn", "BIP nominal (EWU, Quartale)", "MNA", "Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.V.N"),
    ("gdpr", "BIP real (EWU, Quartale)", "MNA", "Q.N.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N"),
    ("emp", "Erwerbstätige (EWU, Quartale)", "MNA", "Q.N.I9.W2.S1.S1._Z.EMP._Z._T._Z.PS._Z.N"),
    ("prod", "Arbeitsproduktivität je Erwerbstätigen", "MNA", "Q.N.I9.W0.S1.S1._Z.LPR_PS._Z._T._Z.IX.LR.N"),
    ("unemp", "Erwerbslose (EWU, Monate)", "LFSI", "M.I9.N.UNEMPL.TOTAL0.15_74.T"),
    ("ur", "Erwerbslosenquote (EWU, Monate)", "LFSI", "M.I9.N.UNEHRT.TOTAL0.15_74.T"),
]

def fetch_one(row):
    code, label, flow, key = row
    r = requests.get(f"{BASE}/{flow}/{key}?startPeriod=1999-01", headers={"Accept": "text/csv"}, timeout=60)
    s = pd.read_csv(io.StringIO(r.text)).set_index("TIME_PERIOD")["OBS_VALUE"].astype(float).dropna()
    return code, s

def to_q(s):
    idx = s.index.astype(str)
    if "Q" in idx[0]:
        return pd.Series(s.values, index=idx.str.replace("-", "", regex=False)).groupby(level=0).mean().sort_index()
    d = pd.to_datetime(idx.str[:7] + "-15")
    return pd.Series(s.values, index=d.to_period("Q").astype(str)).groupby(level=0).mean().sort_index()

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
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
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
