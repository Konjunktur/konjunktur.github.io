import concurrent.futures, datetime as dt, io, os, time
import numpy as np, pandas as pd, openpyxl
from openpyxl.styles import Font, PatternFill

BASE_URL = "https://" + "data-api.ecb.europa.eu/service/data"
OUT_XLSX = "docs/geldpolitik_entwurf/geldpolitik_daten_und_grafiken.xlsx"

SERIES = [
    ("mrr_req", "Zu deckender Liquiditätsbedarf (MindResSoll)", "BSI", "M.U2.N.R.MRR.X.1.A1.3000.Z01.E", "Mio. EUR"),
    ("nfa", "Gold und Devisen (Netto-Auslandsaktiva)", "ILM", "M.U2.C.AN00001MP.Z5.Z0Z", "Mio. EUR"),
    ("notes", "Banknotenumlauf", "ILM", "M.U2.C.L010000MP.Z5.EUR", "Mio. EUR"),
    ("gov", "Einlagen von Zentralstaaten", "ILM", "M.U2.C.L050100MP.U2.EUR", "Mio. EUR"),
    ("oth", "Sonstige Faktoren (netto)", "ILM", "M.U2.C.AN00002MP.Z5.Z0Z", "Mio. EUR"),
    ("mro", "HauptrefGeschäfte", "ILM", "M.U2.C.A050100MP.U2.EUR", "Mio. EUR"),
    ("ltro", "Längerfr. Refinanzierung", "ILM", "M.U2.C.A050200MP.U2.EUR", "Mio. EUR"),
    ("sec", "Kauf von Wertpapieren (geldpolitisch)", "ILM", "M.U2.C.A070100MP.U2.EUR", "Mio. EUR"),
    ("mlf", "SpitzenrefFazilität", "ILM", "M.U2.C.A050500MP.U2.EUR", "Mio. EUR"),
    ("df", "Einlagenfazilität", "ILM", "M.U2.C.L020200MP.U2.EUR", "Mio. EUR"),
    ("ca", "Girokonten der Kreditinstitute", "ILM", "M.U2.C.L020100MP.U2.EUR", "Mio. EUR"),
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
    ("unemp", "Erwerbslose (EWU, Monate)", "LFSI", "M.I9.N.UNEMPL.TOTAL0.15_74.T", "Tsd. Pers."),
    ("ur", "Erwerbslosenquote (EWU, Monate)", "LFSI", "M.I9.N.UNEHRT.TOTAL0.15_74.T", "%"),
]

def get_csv(flow, key):
    url = f"{BASE_URL}/{flow}/{key}?startPeriod=1999-01"
    for attempt in range(3):
        try:
            r = requests.get(url, headers={"Accept": "text/csv"}, timeout=90)
            if r.status_code == 200 and r.text.strip():
                df = pd.read_csv(io.StringIO(r.text))
                return df.set_index("TIME_PERIOD")["OBS_VALUE"].astype(float).dropna()
        except Exception:
            time.sleep(2 * (attempt + 1))
    return pd.Series(dtype=float)

def fetch_one(row):
    code, label, flow, key, unit = row
    s = get_csv(flow, key)
    if s.empty and flow == "ILM" and "MP." in key:
        s = get_csv(flow, key.replace("MP.", "."))
    return code, s

def to_m(s):
    if s.empty:
        return pd.Series(dtype=float)
    idx = s.index.astype(str)
    if "Q" in idx[0]:
        return pd.Series(dtype=float)
    p_idx = pd.PeriodIndex(idx.str[:7], freq="M").astype(str)
    return pd.Series(s.values, index=p_idx).groupby(level=0).mean().sort_index()

def norm_q(s):
    idx = s.index.astype(str).str.replace("-", "", regex=False)
    return pd.Series(s.values, index=idx).groupby(level=0).mean().sort_index()

def val(v):
    return None if pd.isna(v) else round(float(v), 4)

def fmt_ws(ws, ncols, dec_cols):
    fill = PatternFill("solid", fgColor="1E3A8A")
    font = Font(bold=True, color="FFFFFF", size=10)
    ws.freeze_panes = "B2"
    for c in range(1, ncols + 1):
        cell = ws.cell(1, c)
        cell.fill = fill
        cell.font = font
    for r in range(2, ws.max_row + 1):
        for c, fmt in dec_cols.items():
  cell = ws.cell(r, c)
  if cell.value is not None:
      cell.number_format = fmt
      if isinstance(cell.value, str) and cell.value.startswith("="):
          cell.data_type = "f"
    for col in ws.columns:
        ltr = col[0].column_letter
        ml = max((len(str(c.value or "")) for c in col if not str(c.value or "").startswith("=")), default=10)
        ws.column_dimensions[ltr].width = min(max(ml + 3, 13), 42)

def build_data():
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        raw = dict(ex.map(fetch_one, SERIES))
    m = {k: to_m(v) for k, v in raw.items()}
    m_keys = ["nfa", "notes", "gov", "oth", "mro", "ltro", "mlf",
    "sec", "df", "ca", "mrr_req", "assets", "nfa_mfi",
    "rem_mfi", "m3_g"]
    all_m = set().union(*[m[k].index for k in m_keys])
    idx_m = sorted([x for x in all_m if x >= "1999-01"])
    df_m = pd.DataFrame(index=idx_m)
    for k in m_keys + ["rate_mro", "rate_mlf", "rate_df"]:
        df_m[k] = m[k].reindex(idx_m)
    for k in ["rate_mro", "rate_mlf", "rate_df"]:
        df_m[k] = df_m[k].ffill()
    ov = np.where(df_m.index < "2022-01",
        m["eonia"].reindex(idx_m),
        m["estr"].reindex(idx_m))
    df_m["overnight"] = ov
    df_m["mf"] = df_m["nfa"] - df_m["notes"] - df_m["gov"] - df_m["oth"]
    df_m["lp"] = (df_m["mro"] + df_m["ltro"] + df_m["mlf"]
        + df_m["sec"] - df_m["df"])
    df_m["cr"] = df_m["assets"] - df_m["nfa_mfi"] - df_m["rem_mfi"]
    q_raw = {k: norm_q(raw[k]) for k in ["gdp_n", "gdp_r", "emp", "prod"]}
    q_keys = [q for q in sorted(q_raw["gdp_n"].index) if q >= "1999Q1"]
    df_q = pd.DataFrame(index=q_keys)
    for k in ["gdp_n", "gdp_r", "emp", "prod"]:
        df_q[k] = q_raw[k].reindex(q_keys)
    qm = pd.PeriodIndex(df_m.index, freq="M").to_timestamp().to_period("Q").astype(str)
    for col in ["mf", "lp", "cr", "overnight", "m3_g"]:
        g = df_m[col].groupby(qm)
        df_q[col] = g.mean()[g.count() == 3].reindex(q_keys)
    qu = pd.PeriodIndex(m["ur"].index, freq="M").to_timestamp().to_period("Q").astype(str)
    for col in ["unemp", "ur"]:
        g = m[col].groupby(qu)
        df_q[col] = g.mean()[g.count() == 3].reindex(q_keys)
    return df_m, df_q
