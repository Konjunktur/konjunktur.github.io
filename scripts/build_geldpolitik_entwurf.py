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
    ("unemp", "Erwerbslose (EWU, Quartale)", "LFSI", "M.I9.N.UNEMPL.TOTAL0.15_74.T", "Tsd. Pers."),
    ("ur", "Erwerbslosenquote (EWU, Quartale)", "LFSI", "M.I9.N.UNEHRT.TOTAL0.15_74.T", "%"),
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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import openpyxl
from openpyxl.styles import Font, PatternFill

def yoy(s, p):
    return (s / s.shift(p) - 1.0) * 100.0

def compute_datasets(raw):
    m = {k: to_monthly(v) for k, v in raw.items()}
    idx_m = sorted(set().union(*[m[k].index for k in ["nfa", "notes", "gov", "oth", "mro", "ltro", "mlf", "sec", "df", "ca", "mrr_req", "assets", "nfa_mfi", "rem_mfi", "m3_g"]]))
    df_m = pd.DataFrame(index=idx_m)
    for k in ["nfa", "notes", "gov", "oth", "mro", "ltro", "mlf", "sec", "df", "ca", "mrr_req", "assets", "nfa_mfi", "rem_mfi", "m3_g", "rate_mro", "rate_mlf", "rate_df"]:
        df_m[k] = m[k].reindex(idx_m)
    for k in ["rate_mro", "rate_mlf", "rate_df"]:
        df_m[k] = df_m[k].ffill()
    df_m["overnight"] = np.where(df_m.index < "2022-01", m["eonia"].reindex(idx_m), m["estr"].reindex(idx_m))

    df_m["market_factors"] = df_m["nfa"] - df_m["notes"] - df_m["gov"] - df_m["oth"]
    df_m["liq_policy"] = df_m["mro"] + df_m["ltro"] + df_m["mlf"] + df_m["sec"] - df_m["df"]
    df_m["liq_balance"] = df_m["liq_policy"] + df_m["market_factors"]
    df_m["liq_effect"] = df_m["liq_policy"] - df_m["market_factors"]
    df_m["excess_res"] = df_m["liq_balance"] - df_m["mrr_req"]
    df_m["credit"] = df_m["assets"] - df_m["nfa_mfi"] - df_m["rem_mfi"]
    df_m["credit_g"] = yoy(df_m["credit"], 12)
    df_m["liq_bal_g"] = yoy(df_m["liq_balance"], 12)
    df_m["liq_eff_g"] = yoy(df_m["liq_effect"], 12)
    df_m = df_m[df_m.index >= "1999-01"].copy()

    q_raw = {k: norm_q(raw[k]) for k in ["gdp_n", "gdp_r", "emp", "prod"]}
    q_keys = sorted(q_raw["gdp_n"].index)
    df_q = pd.DataFrame(index=q_keys)
    for k in ["gdp_n", "gdp_r", "emp", "prod"]:
        df_q[k] = q_raw[k].reindex(q_keys)
    q_map_all = pd.PeriodIndex(m["ur"].index, freq="M").to_timestamp().to_period("Q").astype(str)
    for k in ["unemp", "ur"]:
        grp = m[k].groupby(q_map_all)
        sq = grp.mean()[grp.count() == 3]
        df_q[k] = sq.reindex(q_keys)
    q_map = pd.PeriodIndex(df_m.index, freq="M").to_timestamp().to_period("Q").astype(str)
    for col in ["market_factors", "liq_policy", "liq_balance", "liq_effect", "excess_res", "credit", "overnight", "m3_g"]:
        grp = df_m[col].groupby(q_map)
        s_q = grp.mean()
        s_q = s_q[grp.count() == 3]
        df_q[col] = s_q.reindex(q_keys)

    df_q["g_liq_bal"] = yoy(df_q["liq_balance"], 4)
    df_q["g_liq_eff"] = yoy(df_q["liq_effect"], 4)
    df_q["g_rate"] = yoy(df_q["overnight"], 4)
    df_q["g_credit"] = yoy(df_q["credit"], 4)
    df_q["g_gdp_n"] = yoy(df_q["gdp_n"], 4)
    df_q["g_gdp_r"] = yoy(df_q["gdp_r"], 4)
    df_q["deflator"] = df_q["g_gdp_n"] - df_q["g_gdp_r"]
    df_q["fin_rel"] = df_q["g_gdp_n"] - df_q["g_credit"]
    df_q["velocity"] = df_q["g_gdp_n"] - df_q["m3_g"]
    df_q["el_rate_liq"] = df_q["g_rate"] / df_q["g_liq_bal"]
    df_q["el_cred_rate"] = df_q["g_credit"] / df_q["g_rate"]
    df_q["el_gdp_cred"] = df_q["g_gdp_n"] / df_q["g_credit"]
    df_q["el_price_rate"] = df_q["deflator"] / df_q["g_rate"]
    df_q["el_gdpr_rate"] = df_q["g_gdp_r"] / df_q["g_rate"]

    pot_raw = (df_q["emp"] + df_q["unemp"]) * df_q["prod"]
    base_2010 = pot_raw.loc[pot_raw.index.str.startswith("2010")].mean()
    df_q["pot_idx"] = 100.0 * pot_raw / base_2010
    df_q["g_pot"] = yoy(df_q["pot_idx"], 4)
    df_q["app_growth"] = df_q["g_gdp_r"] - df_q["g_pot"]
    df_q = df_q[df_q.index >= "1999Q1"].copy()

    df_q["year"] = df_q.index.str[:4]
    full_years = [y for y, cnt in df_q.groupby("year")["gdp_n"].count().items() if cnt == 4]
    df_y = pd.DataFrame(index=full_years)
    for c in ["gdp_n", "gdp_r"]:
        df_y[c] = df_q[df_q["year"].isin(full_years)].groupby("year")[c].sum()
    for c in ["emp", "unemp", "prod", "ur", "credit", "m3_g", "overnight"]:
        df_y[c] = df_q[df_q["year"].isin(full_years)].groupby("year")[c].mean()
    df_y["g_gdp_n"] = yoy(df_y["gdp_n"], 1)
    df_y["g_gdp_r"] = yoy(df_y["gdp_r"], 1)
    df_y["g_credit"] = yoy(df_y["credit"], 1)
    df_y["fin_rel"] = df_y["g_gdp_n"] - df_y["g_credit"]
    df_y["g_pot"] = yoy((df_y["emp"] + df_y["unemp"]) * df_y["prod"], 1)

    valid_ur = df_y["ur"].dropna()
    last_y = int(valid_ur.index[-1])
    ur_prev = float(valid_ur.iloc[-1])
    g_pot_ref = float(df_y["g_pot"].dropna().iloc[-3:].mean())
    fin_rel_3y = float(df_y["fin_rel"].dropna().iloc[-3:].mean())
    orient_rows = []
    step = 0
    while ur_prev > 3.0001 and step < 12:
        step += 1
        ur_next = max(3.0, ur_prev - 1.0)
        w_1_alq = ((1.0 + ur_next / 100.0) / (1.0 + ur_prev / 100.0) - 1.0) * 100.0
        w_yr = g_pot_ref - w_1_alq
        w_yn = w_yr + 2.0
        w_cred = w_yn - fin_rel_3y
        orient_rows.append({"year": str(last_y + step), "ur_start": ur_prev, "ur_end": ur_next, "g_pot": g_pot_ref, "w_yr": w_yr, "infl": 2.0, "w_yn": w_yn, "fin_rel_3y": fin_rel_3y, "w_cred": w_cred})
        ur_prev = ur_next
    return df_m, df_q, df_y, pd.DataFrame(orient_rows)

def style_sheet(ws, ncols):
    hdr_fill = PatternFill("solid", fgColor="1E3A8A")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    for c in range(1, ncols + 1):
        cell = ws.cell(1, c)
        cell.fill = hdr_fill
        cell.font = hdr_font
    for col in ws.columns:
        letter = col[0].column_letter
        mlen = max((len(str(c.value or "")) for c in col if not str(c.value or "").startswith("=")), default=10)
        ws.column_dimensions[letter].width = min(max(mlen + 3, 13), 42)

def export_excel(df_m, df_q, df_y, df_orient, stand):
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "1_EZB_Links_Quellen"
    ws1.append(["Code", "Bezeichnung (Excel-Vorlage)", "Dataset", "ECB Series Key", "Einheit", "ECB Data Portal URL", "CSV API URL", "Stand"])
    for code, label, flow, key, unit in SERIES:
        ws1.append([code, label, flow, key, unit, f"https://europa.eu{flow}/{key}", f"https://europa.eu{flow}/{key}?format=csvdata", stand])
    style_sheet(ws1, 8)

    ws2 = wb.create_sheet("2_Monatsdaten_1999_heute")
    cols_m = ["Monat", "MindResSoll", "Gold_Devisen", "Banknotenumlauf", "Einlagen_Zentralstaaten", "Sonstige_Faktoren", "Marktfaktoren_insg", "HauptrefGeschaefte", "Laengerfr_Refinanzierung", "Kauf_Wertpapiere", "SpitzenrefFazilitaet", "Einlagenfazilitaet", "Liquiditaetspolitik_insg", "Liquiditaetssaldo", "Liquiditaetseffekt", "Ueberschussreserve", "MFI_Aktiva_insg", "Sachanlagen", "Sonstige_Aktiva", "Kredite_Mittelbereitstellung", "Kredite_gg_Vj_pct", "M3_gg_Vj_pct", "Leitzins_MRO", "Einlagenfazilitaet_Zins", "Tagesgeld_EONIA_ESTR"]
    ws2.append(cols_m)
    for idx, r in df_m.iterrows():
        row_vals = [idx, r["mrr_req"], r["nfa"], r["notes"], r["gov"], r["oth"], r["market_factors"], r["mro"], r["ltro"], r["sec"], r["mlf"], r["df"], r["liq_policy"], r["liq_balance"], r["liq_effect"], r["excess_res"], r["assets"], r["nfa_mfi"], r["rem_mfi"], r["credit"], r["credit_g"], r["m3_g"], r["rate_mro"], r["rate_df"], r["overnight"]]
        ws2.append([None if pd.isna(v) else (round(float(v), 4) if isinstance(v, (int, float, np.floating)) else v) for v in row_vals])
    style_sheet(ws2, len(cols_m))

    ws3 = wb.create_sheet("3_Transmission_Quartale")
    cols_q = ["Quartal", "Marktfaktoren", "Liquiditaetspolitik", "Liquiditaetssaldo", "Liquiditaetseffekt", "Tagesgeld_pct", "Kredite_Mio_EUR", "BIP_nom_Mio_EUR", "BIP_real_Mio_EUR", "g_Liquiditaet_pct", "g_Tagesgeld_pct", "Zinselastizitaet_Liq", "g_Kredite_pct", "Kreditelastizitaet_Zins", "g_BIP_nom_pct", "Finanzierungsrelation", "BIP_Elastizitaet_Kredite", "g_BIP_real_pct", "BIP_Deflator_pct", "Preiselastizitaet_Zins", "RealBIP_Elastizitaet_Zins", "g_M3_pct", "Umlaufgeschwindigkeit", "g_Prodpot_pct", "Angemessenes_Wachstum_Diff", "Erwerbslosenquote_pct"]
    ws3.append(cols_q)
    for idx, r in df_q.iterrows():
        vals = [idx, r["market_factors"], r["liq_policy"], r["liq_balance"], r["liq_effect"], r["overnight"], r["credit"], r["gdp_n"], r["gdp_r"], r["g_liq_bal"], r["g_rate"], r["el_rate_liq"], r["g_credit"], r["el_cred_rate"], r["g_gdp_n"], r["fin_rel"], r["el_gdp_cred"], r["g_gdp_r"], r["deflator"], r["el_price_rate"], r["el_gdpr_rate"], r["m3_g"], r["velocity"], r["g_pot"], r["app_growth"], r["ur"]]
        ws3.append([None if pd.isna(v) else (round(float(v), 4) if isinstance(v, (int, float, np.floating)) else v) for v in vals])
    style_sheet(ws3, len(cols_q))

    ws4 = wb.create_sheet("4_Orientierungsgroessen")
    cols_o = ["Zieljahr", "ALQ_Start_pct", "ALQ_Ziel_pct", "Potenzialwachstum_pct", "Notw_reales_BIP_pct", "EZB_Inflationsziel_pct", "Angem_nom_BIP_pct", "Finanzierungsrel_3J_pct", "Orientierungsgroesse_Kredite_pct"]
    ws4.append(cols_o)
    for i, (_, r) in enumerate(df_orient.iterrows()):
        er = 2 + i
        ws4.append([r["year"], round(r["ur_start"], 2), round(r["ur_end"], 2), round(r["g_pot"], 2), f"=D{er}-100*((1+C{er}/100)/(1+B{er}/100)-1)", 2.0, f"=E{er}+F{er}", round(r["fin_rel_3y"], 2), f"=G{er}-H{er}"])
    style_sheet(ws4, len(cols_o))

    ws5 = wb.create_sheet("5_Jahreswerte_EWU")
    cols_y = ["Jahr", "BIP_nom_Mio_EUR", "BIP_real_Mio_EUR", "g_BIP_nom_pct", "g_BIP_real_pct", "Kredite_Mio_EUR", "g_Kredite_pct", "Finanzierungsrelation", "g_Prodpot_pct", "ALQ_pct", "g_M3_pct", "Tagesgeld_pct"]
    ws5.append(cols_y)
    for idx, r in df_y.iterrows():
        vals = [idx, r["gdp_n"], r["gdp_r"], r["g_gdp_n"], r["g_gdp_r"], r["credit"], r["g_credit"], r["fin_rel"], r["g_pot"], r["ur"], r["m3_g"], r["overnight"]]
        ws5.append([None if pd.isna(v) else (round(float(v), 4) if isinstance(v, (int, float, np.floating)) else v) for v in vals])
    style_sheet(ws5, len(cols_y))

    wb.save(os.path.join(OUT_DIR, "geldpolitik_daten_und_grafiken.xlsx"))

def export_charts(df_m, df_q, df_orient, stand):
    xm = df_m.index.tolist()
    tim = [i for i, d in enumerate(xm) if d.endswith("-01") and int(d[:4]) % 5 == 0]
    tlm = [xm[i][:4] for i in tim]
    xq = df_q.index.tolist()
    tiq = [i for i, d in enumerate(xq) if d.endswith("Q1") and int(d[:4]) % 5 == 0]
    tlq = [xq[i][:4] for i in tiq]

    specs = [
        ("01_liquiditaet_ezb.png", xm, df_m, ["liq_policy", "market_factors", "liq_balance", "excess_res"], ["Liquiditätspolitik", "Marktfaktoren", "Liquiditätssaldo", "Überschussreserve"], "Liquiditätspolitik und Marktfaktoren des Eurosystems (Mrd. EUR)", 1000.0, tim, tlm, None),
        ("02_zinsen_kredite.png", xm, df_m, ["rate_mro", "rate_df", "overnight", "credit_g"], ["Hauptrefinanzierungssatz", "Einlagenfazilität", "Tagesgeld (EONIA/€STR)", "Kredite (gg. Vorjahr)"], "Leitzinsen, Tagesgeldzins und Kreditwachstum in der EWU (%)", 1.0, tim, tlm, None),
        ("03_elastizitaeten.png", xq, df_q, ["el_rate_liq", "el_cred_rate", "el_price_rate", "el_gdpr_rate"], ["Zinselastizität Liquidität", "Kreditelastizität Zins", "Preiselastizität Zins", "Real-BIP-Elastizität Zins"], "Elastizitäten entlang des Transmissionsprozesses in der EWU", 1.0, tiq, tlq, (-15, 15)),
    ]
    for fname, xv, df, cols, labs, title, sc, ti, tl, ylim in specs:
        fig, ax = plt.subplots(figsize=(10.5, 5.2))
        for c, lb in zip(cols, labs):
            y = df[c] / sc
            if ylim:
                y = y.clip(ylim[0], ylim[1])
            ax.plot(range(len(xv)), y, label=lb, linewidth=1.8)
        ax.axhline(0, color="#666666", linewidth=0.8)
        ax.set_xticks(ti)
        ax.set_xticklabels(tl)
        if ylim:
            ax.set_ylim(ylim[0] - 1, ylim[1] + 1)
        ax.set_title(title, fontsize=12, fontweight="bold")
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend(loc="upper left", frameon=False, ncol=2)
        fig.text(0.01, -0.02, f"Quelle: EZB, eigene Berechnungen nach Claus Köhler. Stand: {stand}", fontsize=8.5, color="#555555")
        fig.savefig(os.path.join(OUT_DIR, fname), dpi=220, bbox_inches="tight")
        plt.close(fig)

    fig, ax1 = plt.subplots(figsize=(10.5, 5.2))
    ax2 = ax1.twinx()
    gvals = df_q["app_growth"].fillna(0)
    ax1.bar(range(len(xq)), gvals, color=["#2ca02c" if v >= 0 else "#d62728" for v in gvals], alpha=0.55, label="BIP real − Potenzial (%-Pkt.)")
    ax2.plot(range(len(xq)), df_q["ur"], color="#1f77b4", linewidth=2.0, label="Erwerbslosenquote (%)")
    ax1.axhline(0, color="#666666", linewidth=0.8)
    ax1.set_xticks(tiq)
    ax1.set_xticklabels(tlq)
    ax1.set_title("Angemessenes Wirtschaftswachstum und Erwerbslosenquote in der EWU", fontsize=12, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.35)
    fig.text(0.01, -0.02, f"Quelle: EZB (MNA, LFSI), eigene Berechnungen. Stand: {stand}", fontsize=8.5, color="#555555")
    fig.savefig(os.path.join(OUT_DIR, "04_angemessenes_wachstum_ewu.png"), dpi=220, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10.5, 5.0))
    xo = df_orient["year"].tolist()
    for c, lb in [("w_yr", "Notwendiges reales BIP-Wachstum"), ("w_yn", "Angemessenes nominales BIP-Wachstum"), ("w_cred", "Orientierungsgröße Kreditwachstum")]:
        ax.plot(xo, df_orient[c], marker="o", label=lb, linewidth=2.0)
    ax.set_title("Orientierungsgrößen für die Geldpolitik in der EWU (Vollbeschäftigungs-Referenz 3,0 %)", fontsize=12, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", frameon=False)
    fig.text(0.01, -0.02, f"Quelle: EZB, eigene Berechnungen nach Claus Köhler. Stand: {stand}", fontsize=8.5, color="#555555")
    fig.savefig(os.path.join(OUT_DIR, "05_orientierungsgroessen_ewu.png"), dpi=220, bbox_inches="tight")
    plt.close(fig)

def main():
    stand = dt.date.today().strftime("%d.%m.%Y")
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        raw = dict(ex.map(fetch_series, SERIES))
    df_m, df_q, df_y, df_orient = compute_datasets(raw)
    export_excel(df_m, df_q, df_y, df_orient, stand)
    export_charts(df_m, df_q, df_orient, stand)
    print("DONE: Excel + 5 charts saved in", OUT_DIR)

if __name__ == "__main__":
    main()
