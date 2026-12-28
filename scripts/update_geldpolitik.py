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

def normalize_q_index(s):
    if s is None or s.empty:
        return pd.Series(dtype=float)
    idx = s.index.astype(str).str.replace("-", "", regex=False)
    return pd.Series(s.values, index=idx).groupby(level=0).mean().sort_index()

def to_monthly(s):
    if s is None or s.empty:
        return pd.Series(dtype=float)
    idx = s.index.astype(str)
    if "-W" in idx[0]:
        dt_idx = pd.to_datetime(idx + "-3", format="%G-W%V-%u", errors="coerce")
        valid = ~dt_idx.isna()
        s2 = pd.Series(s.values[valid], index=dt_idx[valid].to_period("M").astype(str))
        return s2.groupby(level=0).mean().sort_index()
    if "Q" in idx[0]:
        return pd.Series(dtype=float)
    p_idx = pd.PeriodIndex(idx.str[:7], freq="M").astype(str)
    return pd.Series(s.values, index=p_idx).groupby(level=0).mean().sort_index()

def monthly_to_quarterly(s, agg="mean"):
    if s is None or s.empty:
        return pd.Series(dtype=float)
    q_idx = pd.PeriodIndex(s.index, freq="M").to_timestamp().to_period("Q").astype(str)
    grp = s.groupby(q_idx)
    res = grp.sum() if agg == "sum" else grp.mean()
    counts = grp.count()
    return res[counts == 3].sort_index()

def yoy(s, periods):
    return (s / s.shift(periods) - 1.0) * 100.0

def compute_all(raw):
    m = {k: to_monthly(v) for k, v in raw.items()}
    idx_m = sorted(set().union(*[m[k].index for k in ["nfa", "notes", "gov", "oth", "mro", "ltro", "mlf", "sec", "df", "ca", "mrr_req", "assets", "nfa_mfi", "rem_mfi", "m3_g"]]))
    df_m = pd.DataFrame(index=idx_m)
    for k in ["nfa", "notes", "gov", "oth", "mro", "ltro", "mlf", "sec", "df", "ca", "mrr_req", "assets", "nfa_mfi", "rem_mfi", "m3_g", "rate_mro", "rate_mlf", "rate_df"]:
        df_m[k] = m[k].reindex(idx_m)
    for k in ["rate_mro", "rate_mlf", "rate_df"]:
        df_m[k] = df_m[k].ffill()

    eonia_m = m["eonia"].reindex(idx_m)
    estr_m = m["estr"].reindex(idx_m)
    df_m["overnight"] = np.where(df_m.index < "2022-01", eonia_m, estr_m)

    # Liquiditaetsanalyse (Mio. EUR)
    df_m["market_factors"] = df_m["nfa"] - df_m["notes"] - df_m["gov"] - df_m["oth"]
    df_m["liq_policy"] = df_m["mro"] + df_m["ltro"] + df_m["mlf"] + df_m["sec"] - df_m["df"]
    df_m["liq_balance"] = df_m["liq_policy"] + df_m["market_factors"]
    df_m["liq_effect"] = df_m["liq_policy"] - df_m["market_factors"]
    df_m["excess_res"] = df_m["liq_balance"] - df_m["mrr_req"]

    # Kredite / Mittelbereitstellung (Koehler 1971 S. 21 Fn. 5; 2019 S. 66)
    df_m["credit"] = df_m["assets"] - df_m["nfa_mfi"] - df_m["rem_mfi"]
    df_m["credit_g"] = yoy(df_m["credit"], 12)
    df_m["liq_bal_g"] = yoy(df_m["liq_balance"], 12)
    df_m["liq_eff_g"] = yoy(df_m["liq_effect"], 12)
    df_m = df_m[df_m.index >= "2000-01"].copy()

    # Quartalsdaten (Ursprungswerte)
    q_raw = {k: normalize_q_index(raw[k]) for k in ["gdp_n", "gdp_r", "emp", "prod"]}
    q_keys = sorted(q_raw["gdp_n"].index)
    df_q = pd.DataFrame(index=q_keys)
    for k in ["gdp_n", "gdp_r", "emp", "prod"]:
        df_q[k] = q_raw[k].reindex(q_keys)
    unemp_q = normalize_q_index(raw["unemp"]) if (not raw["unemp"].empty and "Q" in str(raw["unemp"].index[0])) else monthly_to_quarterly(m["unemp"], "mean")
    ur_q = normalize_q_index(raw["ur"]) if (not raw["ur"].empty and "Q" in str(raw["ur"].index[0])) else monthly_to_quarterly(m["ur"], "mean")
    df_q["unemp"] = unemp_q.reindex(q_keys)
    df_q["ur"] = ur_q.reindex(q_keys)
    for col in ["market_factors", "liq_policy", "liq_balance", "liq_effect", "excess_res", "credit", "overnight", "m3_g"]:
        df_q[col] = monthly_to_quarterly(df_m[col], "mean").reindex(q_keys)

    df_q["g_liq_bal"] = yoy(df_q["liq_balance"], 4)
    df_q["g_liq_eff"] = yoy(df_q["liq_effect"], 4)
    df_q["g_rate"] = yoy(df_q["overnight"], 4)
    df_q["g_credit"] = yoy(df_q["credit"], 4)
    df_q["g_gdp_n"] = yoy(df_q["gdp_n"], 4)
    df_q["g_gdp_r"] = yoy(df_q["gdp_r"], 4)
    df_q["deflator"] = df_q["g_gdp_n"] - df_q["g_gdp_r"]
    df_q["fin_rel"] = df_q["g_gdp_n"] - df_q["g_credit"]
    df_q["velocity"] = df_q["g_gdp_n"] - df_q["m3_g"]

    # Elastizitaeten (Koehler 2004 S. 95-100)
    df_q["el_rate_liq"] = df_q["g_rate"] / df_q["g_liq_bal"]
    df_q.loc[df_q["el_rate_liq"] > 0, "el_rate_liq"] = np.nan
    df_q["el_cred_rate"] = df_q["g_credit"] / df_q["g_rate"]
    df_q["el_gdp_cred"] = df_q["g_gdp_n"] / df_q["g_credit"]
    df_q["el_price_rate"] = df_q["deflator"] / df_q["g_rate"]
    df_q["el_gdpr_rate"] = df_q["g_gdp_r"] / df_q["g_rate"]

    # Produktionspotenzial EWU (Index 2010 = 100)
    pot_raw = (df_q["emp"] + df_q["unemp"]) * df_q["prod"]
    base_2010 = pot_raw.loc[pot_raw.index.str.startswith("2010")].mean()
    df_q["pot_idx"] = 100.0 * pot_raw / base_2010
    df_q["g_pot"] = yoy(df_q["pot_idx"], 4)
    df_q["app_growth"] = df_q["g_gdp_r"] - df_q["g_pot"]
    df_q = df_q[df_q.index >= "2000Q1"].copy()

    # Jahresdaten fuer Orientierungsgroessen (vollstaendige Jahre mit 4 Quartalen)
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
    pot_y = (df_y["emp"] + df_y["unemp"]) * df_y["prod"]
    df_y["g_pot"] = yoy(pot_y, 1)

    # Orientierungsgroessen-Pfad (Abbau ALQ um 1 %-Punkt p.a. bis 3,0 % Vollbesch.-Referenz)
    valid_ur = df_y["ur"].dropna()
    last_y = int(valid_ur.index[-1])
    ur_curr = float(valid_ur.iloc[-1])
    g_pot_ref = float(df_y["g_pot"].dropna().iloc[-3:].mean())
    fin_rel_3y = float(df_y["fin_rel"].dropna().iloc[-3:].mean())
    orient_rows = []
    ur_prev = ur_curr
    step = 0
    while ur_prev > 3.0001 and step < 12:
        step += 1
        yr_target = last_y + step
        ur_next = max(3.0, ur_prev - 1.0)
        w_1_alq = ((1.0 + ur_next / 100.0) / (1.0 + ur_prev / 100.0) - 1.0) * 100.0
        w_yr = g_pot_ref - w_1_alq
        w_yn = w_yr + 2.0
        w_cred = w_yn - fin_rel_3y
        orient_rows.append({
            "year": str(yr_target),
            "ur_start": ur_prev,
            "ur_end": ur_next,
            "g_pot": g_pot_ref,
            "w_yr": w_yr,
            "infl_target": 2.0,
            "w_yn": w_yn,
            "fin_rel_3y": fin_rel_3y,
            "w_cred": w_cred,
        })
        ur_prev = ur_next
    df_orient = pd.DataFrame(orient_rows)
    return df_m, df_q, df_y, df_orient

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from chart_template import save_standard_html, save_standard_png

def fmt_num(v, dec=1, lang="de", na="#NV"):
    if v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v))):
        return na if lang == "de" else "N/A"
    s = f"{v:.{dec}f}"
    return s.replace(".", ",") if lang == "de" else s

def write_dual_chart(fig_mpl, fig_py, base_name, title, subtitle, source_text, stand_date):
    os.makedirs(OUT_DIR, exist_ok=True)
    fig_py.update_layout(template="plotly_white", hovermode="x unified", font=dict(family="Arial, sans-serif", size=12))
    save_standard_png(fig_mpl, os.path.join(OUT_DIR, f"{base_name}.png"), title, subtitle, source_text, stand_date)
    save_standard_html(fig_py, os.path.join(OUT_DIR, f"{base_name}.html"), title, subtitle, source_text, stand_date)

def plot_lines(x_vals, df, cols, labs, colors, title, src, base_name, tick_idx, tick_lbl, scale=1.0, dec=1, ylim=None):
    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    for c, lb, col in zip(cols, labs, colors):
        y = df[c] / scale
        if ylim:
            y = y.clip(ylim[0], ylim[1])
        ax.plot(range(len(x_vals)), y, label=lb, color=col, linewidth=1.8)
    ax.axhline(0, color="#666666", linewidth=0.8)
    ax.set_xticks(tick_idx)
    ax.set_xticklabels(tick_lbl, rotation=0)
    if ylim:
        ax.set_ylim(ylim[0] - 1, ylim[1] + 1)
    ax.set_title(title, fontsize=12.5, fontweight="bold", pad=12)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper left", frameon=False, ncol=2)
    fig.text(0.01, -0.02, src, fontsize=8.5, color="#555555")

    fpy = go.Figure()
    for c, lb, col in zip(cols, labs, colors):
        y = df[c] / scale
        if ylim:
            y = y.clip(ylim[0], ylim[1])
        fpy.add_trace(go.Scatter(x=x_vals, y=y.round(dec), name=lb, mode="lines", line=dict(color=col, width=2)))
    fpy.update_layout(title=title)
    if ylim:
        fpy.update_layout(yaxis=dict(range=[ylim[0] - 1, ylim[1] + 1]))
    sub = "Ursprungswerte der EZB, eigene Berechnungen nach Claus Köhler" if "Quelle:" in src else "Unadjusted ECB series, own calculations following Claus Köhler"
    st = src.split("Stand: ")[-1] if "Stand: " in src else src.split("As of: ")[-1]
    write_dual_chart(fig, fpy, base_name, title, sub, src, st)

def build_charts(df_m, df_q, df_orient, stand):
    xm = df_m.index.tolist()
    tim = [i for i, d in enumerate(xm) if d.endswith("-01") and int(d[:4]) % 5 == 0]
    tlm = [xm[i][:4] for i in tim]
    xq = df_q.index.tolist()
    tiq = [i for i, d in enumerate(xq) if d.endswith("Q1") and int(d[:4]) % 5 == 0]
    tlq = [xq[i][:4] for i in tiq]

    for lang, suf in [("de", ""), ("en", "_en")]:
        plot_lines(
            xm, df_m, ["liq_policy", "market_factors", "liq_balance", "excess_res"],
            ["Liquiditätspolitik", "Marktfaktoren", "Liquiditätssaldo", "Überschussreserve"] if lang == "de" else ["Liquidity policy", "Market factors", "Liquidity balance", "Excess reserves"],
            ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e"],
            "Liquiditätspolitik und Marktfaktoren des Eurosystems (Mrd. EUR)" if lang == "de" else "Eurosystem Liquidity Policy and Market Factors (EUR bn)",
            f"Quelle: EZB (ILM, BSI), eigene Berechnungen. Stand: {stand}" if lang == "de" else f"Source: ECB (ILM, BSI), own calculations. As of: {stand}",
            f"liquiditaet_ezb{suf}", tim, tlm, scale=1000.0, dec=1
        )
        plot_lines(
            xm, df_m, ["rate_mro", "rate_df", "overnight", "credit_g"],
            ["Hauptrefinanzierungssatz", "Einlagenfazilität", "Tagesgeld (EONIA/€STR)", "Kredite (gg. Vorjahr)"] if lang == "de" else ["Main refinancing rate", "Deposit facility", "Overnight rate (EONIA/€STR)", "Credit growth (YoY)"],
            ["#1f77b4", "#7f7f7f", "#d62728", "#2ca02c"],
            "Leitzinsen, Tagesgeldzins und Kreditwachstum in der EWU (%)" if lang == "de" else "Policy Rates, Overnight Rate, and Credit Growth in the Euro Area (%)",
            f"Quelle: EZB (FM, EST, BSI), eigene Berechnungen. Stand: {stand}" if lang == "de" else f"Source: ECB (FM, EST, BSI), own calculations. As of: {stand}",
            f"zinsen_kredite{suf}", tim, tlm, scale=1.0, dec=2
        )
        plot_lines(
            xq, df_q, ["el_rate_liq", "el_cred_rate", "el_price_rate", "el_gdpr_rate"],
            ["Zinselastizität Liquidität", "Kreditelastizität Zins", "Preiselastizität Zins", "Real-BIP-Elastizität Zins"] if lang == "de" else ["Interest elasticity of liquidity", "Interest elasticity of credit", "Interest elasticity of prices", "Interest elasticity of real GDP"],
            ["#1f77b4", "#2ca02c", "#d62728", "#9467bd"],
            "Elastizitäten entlang des Transmissionsprozesses in der EWU" if lang == "de" else "Elasticities Along the Transmission Process in the Euro Area",
            f"Quelle: EZB (ILM, BSI, FM, EST, MNA), eigene Berechnungen. Stand: {stand}" if lang == "de" else f"Source: ECB (ILM, BSI, FM, EST, MNA), own calculations. As of: {stand}",
            f"elastizitaeten{suf}", tiq, tlq, scale=1.0, dec=2, ylim=(-15, 15)
        )
        # Chart 4: Angemessenes Wachstum & Erwerbslosenquote EWU
        t4 = "Angemessenes Wirtschaftswachstum und Erwerbslosenquote in der EWU" if lang == "de" else "Appropriate Economic Growth and Unemployment Rate in the Euro Area"
        s4 = f"Quelle: EZB (MNA, LFSI), eigene Berechnungen. Stand: {stand}" if lang == "de" else f"Source: ECB (MNA, LFSI), own calculations. As of: {stand}"
        l4a = "Wachstumsdifferenz (BIP real − Potenzial, %-Pkt.)" if lang == "de" else "Growth gap (real GDP − potential, pp)"
        l4b = "Erwerbslosenquote (%)" if lang == "de" else "Unemployment rate (%)"
        fig, ax1 = plt.subplots(figsize=(10.5, 5.2))
        ax2 = ax1.twinx()
        gvals = df_q["app_growth"].fillna(0)
        ax1.bar(range(len(xq)), gvals, color=["#2ca02c" if v >= 0 else "#d62728" for v in gvals], alpha=0.55, label=l4a)
        ax2.plot(range(len(xq)), df_q["ur"], color="#1f77b4", linewidth=2.0, label=l4b)
        ax1.axhline(0, color="#666666", linewidth=0.8)
        ax1.set_xticks(tiq)
        ax1.set_xticklabels(tlq, rotation=0)
        ax1.set_title(t4, fontsize=12.5, fontweight="bold", pad=12)
        ax1.grid(True, linestyle="--", alpha=0.35)
        fig.text(0.01, -0.02, s4, fontsize=8.5, color="#555555")
        fpy = make_subplots(specs=[[{"secondary_y": True}]])
        fpy.add_trace(go.Bar(x=xq, y=df_q["app_growth"].round(1), name=l4a, marker_color=["#2ca02c" if (pd.notna(v) and v >= 0) else "#d62728" for v in df_q["app_growth"]], opacity=0.6), secondary_y=False)
        fpy.add_trace(go.Scatter(x=xq, y=df_q["ur"].round(1), name=l4b, line=dict(color="#1f77b4", width=2.2)), secondary_y=True)
        fpy.update_layout(title=t4)
        sub4 = "Ursprungswerte der EZB, eigene Berechnungen nach Claus Köhler" if lang == "de" else "Unadjusted ECB series, own calculations following Claus Köhler"
        write_dual_chart(fig, fpy, f"angemessenes_wachstum_ewu{suf}", t4, sub4, s4, stand)

        # Chart 5: Orientierungsgroessen-Pfad
        xo = df_orient["year"].tolist()
        plot_lines(
            xo, df_orient, ["w_yr", "w_yn", "w_cred"],
            ["Notwendiges reales BIP-Wachstum", "Angemessenes nominales BIP-Wachstum", "Orientierungsgröße Kreditwachstum"] if lang == "de" else ["Required real GDP growth", "Appropriate nominal GDP growth", "Reference credit growth"],
            ["#2ca02c", "#1f77b4", "#ff7f0e"],
            "Orientierungsgrößen für die Geldpolitik in der EWU (%)" if lang == "de" else "Reference Values for Monetary Policy in the Euro Area (%)",
            f"Quelle: EZB (MNA, LFSI, BSI), eigene Berechnungen (Vollbesch.-Referenz 3,0 %). Stand: {stand}" if lang == "de" else f"Source: ECB (MNA, LFSI, BSI), own calculations (3.0% benchmark). As of: {stand}",
            f"orientierungsgroessen_ewu{suf}", list(range(len(xo))), xo, scale=1.0, dec=1
        )

def replace_block(path, tag, content):
    with open(path, "r", encoding="utf-8") as f:
        txt = f.read()
    pat = re.compile(rf"<!--{tag}-->.*?<!--/{tag}-->", re.DOTALL)
    if pat.search(txt):
        txt = pat.sub(f"<!--{tag}-->\n{content}\n<!--/{tag}-->", txt)
    else:
        txt = txt.replace(f"<!--{tag}-->", f"<!--{tag}-->\n{content}\n<!--/{tag}-->")
    with open(path, "w", encoding="utf-8") as f:
        f.write(txt)

def update_markdown_tables(df_q, df_orient, stand):
    q_sub = df_q.dropna(subset=["g_gdp_n", "g_credit"]).tail(6)
    periods = q_sub.index.tolist()
    rows_spec = [
        ("1. Liquiditätstransaktionen & Geldmarktzinsen", "1. Liquidity Operations & Money Market Rates", None, 1),
        ("Zuwachsrate Liquiditätssaldo (%)", "Liquidity balance growth (%)", "g_liq_bal", 1),
        ("Zuwachsrate Liquiditätseffekt (%)", "Liquidity effect growth (%)", "g_liq_eff", 1),
        ("Zuwachsrate Tagesgeldzins (%)", "Overnight rate growth (%)", "g_rate", 1),
        ("Zinselastizität Liquidität", "Interest elasticity of liquidity", "el_rate_liq", 2),
        ("2. Geldmarktzinsen & Kreditgewährung", "2. Money Market Rates & Credit Provision", None, 1),
        ("Tagesgeldzins EONIA/€STR (% p. a.)", "Overnight rate EONIA/€STR (% p.a.)", "overnight", 2),
        ("Kreditelastizität des Zinses", "Interest elasticity of credit", "el_cred_rate", 2),
        ("Zuwachsrate Kredite (Mittelbereitstellung, %)", "Credit growth (funds provision, %)", "g_credit", 1),
        ("3. Finanzierung gesamtwirtschaftlicher Leistung", "3. Financing of Aggregate Output", None, 1),
        ("Finanzierungsrelation (%-Punkte)", "Financing relation (pp)", "fin_rel", 1),
        ("BIP-Elastizität der Kredite", "GDP elasticity of credit", "el_gdp_cred", 2),
        ("Zuwachsrate nominales BIP (%)", "Nominal GDP growth (%)", "g_gdp_n", 1),
        ("4. Verteilung auf reale Leistungen & Preise", "4. Split Between Real Output & Prices", None, 1),
        ("Preiselastizität in Bezug auf Zinsen", "Price elasticity wrt interest rates", "el_price_rate", 2),
        ("Preissteigerungsrate (BIP-Deflator, %)", "Price change (GDP deflator, %)", "deflator", 1),
        ("Real-BIP-Elastizität in Bezug auf Zinsen", "Real GDP elasticity wrt interest rates", "el_gdpr_rate", 2),
        ("Zuwachsrate reales BIP (%)", "Real GDP growth (%)", "g_gdp_r", 1),
        ("5. Einfluss auf die Geldmenge M3", "5. Impact on Broad Money M3", None, 1),
        ("Umlaufgeschwindigkeit des Geldes (%-Pkt.)", "Velocity of money (pp)", "velocity", 1),
        ("Zuwachsrate Geldmenge M3 (%)", "M3 money supply growth (%)", "m3_g", 1),
    ]
    for lang, path, tag in [("de", "content/geldpolitik/transmission/_index.md", "GP_TRANS_TABLE_DE"), ("en", "content/geldpolitik/transmission/_index.en.md", "GP_TRANS_TABLE_EN")]:
        hdr = "| " + ("Transmissionsstufe / Kennzahl" if lang == "de" else "Transmission Step / Indicator") + " | " + " | ".join(periods) + " |"
        sep = "|---|" + "|".join(["---:"] * len(periods)) + "|"
        lines = [hdr, sep]
        for lb_de, lb_en, col, dec in rows_spec:
            lb = lb_de if lang == "de" else lb_en
            if col is None:
                lines.append(f"| **{lb}** | " + " | ".join([""] * len(periods)) + " |")
            else:
                vals = [fmt_num(q_sub.loc[p, col], dec=dec, lang=lang) for p in periods]
                lines.append(f"| {lb} | " + " | ".join(vals) + " |")
        lines.append(f"\n*Quelle: EZB (ILM, BSI, FM, EST, MNA), eigene Berechnungen nach Claus Köhler. Stand: {stand}.*" if lang == "de" else f"\n*Source: ECB (ILM, BSI, FM, EST, MNA), own calculations following Claus Köhler. As of: {stand}.*")
        replace_block(path, tag, "\n".join(lines))

    lp = periods[-1]
    r_last = q_sub.loc[lp]
    sum_de = f"Im jüngsten verfügbaren Quartal **{lp}** lag der Tagesgeldzins bei **{fmt_num(r_last['overnight'], 2, 'de')} %**, das Kreditwachstum bei **{fmt_num(r_last['g_credit'], 1, 'de')} %**, das nominale BIP-Wachstum bei **{fmt_num(r_last['g_gdp_n'], 1, 'de')} %** (real **{fmt_num(r_last['g_gdp_r'], 1, 'de')} %**, BIP-Deflator **{fmt_num(r_last['deflator'], 1, 'de')} %**) und das M3-Wachstum bei **{fmt_num(r_last['m3_g'], 1, 'de')} %**."
    sum_en = f"In the latest available quarter **{lp}**, the overnight rate stood at **{fmt_num(r_last['overnight'], 2, 'en')}%**, credit growth at **{fmt_num(r_last['g_credit'], 1, 'en')}%**, nominal GDP growth at **{fmt_num(r_last['g_gdp_n'], 1, 'en')}%** (real **{fmt_num(r_last['g_gdp_r'], 1, 'en')}%**, GDP deflator **{fmt_num(r_last['deflator'], 1, 'en')}%**), and M3 growth at **{fmt_num(r_last['m3_g'], 1, 'en')}%**."
    replace_block("content/geldpolitik/transmission/_index.md", "GP_TRANS_SUMMARY_DE", sum_de)
    replace_block("content/geldpolitik/transmission/_index.en.md", "GP_TRANS_SUMMARY_EN", sum_en)

def update_orient_tables(df_y, df_orient, stand):
    cols_de = ["Zieljahr", "ALQ Start (%)", "ALQ Ziel (%)", "Potenzialwachstum (%)", "Notwendiges reales BIP (%)", "EZB-Inflationsziel (%)", "Angemessenes nom. BIP (%)", "Finanzierungsrelation (3J-Ø)", "Orientierungsgröße Kredite (%)"]
    cols_en = ["Target Year", "UR Start (%)", "UR Target (%)", "Potential Growth (%)", "Required Real GDP (%)", "ECB Inflation Target (%)", "Appropriate Nom. GDP (%)", "Financing Relation (3Y avg)", "Reference Credit Growth (%)"]
    keys = ["year", "ur_start", "ur_end", "g_pot", "w_yr", "infl_target", "w_yn", "fin_rel_3y", "w_cred"]

    for lang, path, tag, hdrs in [
        ("de", "content/geldpolitik/orientierungsgroessen/_index.md", "GP_ORIENT_TABLE_DE", cols_de),
        ("en", "content/geldpolitik/orientierungsgroessen/_index.en.md", "GP_ORIENT_TABLE_EN", cols_en),
    ]:
        lines = ["| " + " | ".join(hdrs) + " |", "|---|" + "|".join(["---:"] * (len(hdrs) - 1)) + "|"]
        for _, r in df_orient.iterrows():
            vals = [str(r["year"])] + [fmt_num(r[k], dec=1, lang=lang) for k in keys[1:]]
            lines.append("| " + " | ".join(vals) + " |")
        src = f"\n*Quelle: EZB (MNA, LFSI, BSI), eigene Berechnungen nach Claus Köhler (Vollbeschäftigungs-Referenz 3,0 %). Stand: {stand}.*" if lang == "de" else f"\n*Source: ECB (MNA, LFSI, BSI), own calculations following Claus Köhler (3.0% benchmark). As of: {stand}.*"
        lines.append(src)
        replace_block(path, tag, "\n".join(lines))

    r0 = df_orient.iloc[0]
    sum_de = (
        f"Ausgehend von einer Erwerbslosenquote von **{fmt_num(r0['ur_start'], 1, 'de')} %** in der EWU erfordert eine Rückführung um 1,0 Prozentpunkte auf **{fmt_num(r0['ur_end'], 1, 'de')} %** im Jahr **{r0['year']}** "
        f"(bei einem Potenzialwachstum von **{fmt_num(r0['g_pot'], 1, 'de')} %**) ein notwendiges reales BIP-Wachstum von **{fmt_num(r0['w_yr'], 1, 'de')} %**, "
        f"ein angemessenes nominales BIP-Wachstum von **{fmt_num(r0['w_yn'], 1, 'de')} %** sowie eine **Orientierungsgröße für das Kreditwachstum von {fmt_num(r0['w_cred'], 1, 'de')} %**."
    )
    sum_en = (
        f"Starting from an unemployment rate of **{fmt_num(r0['ur_start'], 1, 'en')}%** in the Euro Area, reducing unemployment by 1.0 percentage points to **{fmt_num(r0['ur_end'], 1, 'en')}%** in **{r0['year']}** "
        f"(given potential growth of **{fmt_num(r0['g_pot'], 1, 'en')}%**) requires real GDP growth of **{fmt_num(r0['w_yr'], 1, 'en')}%**, "
        f"appropriate nominal GDP growth of **{fmt_num(r0['w_yn'], 1, 'en')}%**, and a **reference credit growth rate of {fmt_num(r0['w_cred'], 1, 'en')}%**."
    )
    replace_block("content/geldpolitik/orientierungsgroessen/_index.md", "GP_ORIENT_SUMMARY_DE", sum_de)
    replace_block("content/geldpolitik/orientierungsgroessen/_index.en.md", "GP_ORIENT_SUMMARY_EN", sum_en)

import openpyxl
from excel_doc_utils import pp_excel_title, pp_excel_section, pp_excel_formula_section, pp_excel_standardize_series_formats

def build_excel_docs(df_m, df_q, df_orient, stand):
    os.makedirs(DL_DIR, exist_ok=True)
    for lang, fname in [("de", "dokumentation_geldpolitik_de.xlsx"), ("en", "documentation_monetary_policy_en.xlsx")]:
        path = os.path.join(DL_DIR, fname)
        title = "Geldpolitik EWU: Transmissionsprozess & Orientierungsgrößen" if lang == "de" else "Monetary Policy EA: Transmission Process & Reference Values"
        sub = f"Amtliche EZB-Ursprungsdaten (N); berechnete Kennzahlen als Excel-Formeln. Stand: {stand}" if lang == "de" else f"Official ECB unadjusted series (N); calculated indicators as Excel formulas. As of: {stand}"
        wb = openpyxl.Workbook()
        ws1 = wb.active
        ws1.title = "Methodik & Übersicht" if lang == "de" else "Methodology & Overview"
        ws2 = wb.create_sheet("Amtliche Quellen" if lang == "de" else "Official Sources")
        ws3 = wb.create_sheet("Zeitreihen (Daten)" if lang == "de" else "Time Series (Data)")
        ws4 = wb.create_sheet("Orientierungsgrößen" if lang == "de" else "Reference Values")

        m_rows = [
            ["Liquiditätssaldo", "Liquiditätspolitik + Marktfaktoren (Mio. EUR)"] if lang == "de" else ["Liquidity balance", "Liquidity policy + market factors (EUR mn)"],
            ["Liquiditätseffekt", "Liquiditätspolitik − Marktfaktoren (Mio. EUR)"] if lang == "de" else ["Liquidity effect", "Liquidity policy − market factors (EUR mn)"],
            ["Überschussreserve", "Liquiditätssaldo − Mindestreserve-Soll (Mio. EUR)"] if lang == "de" else ["Excess reserves", "Liquidity balance − minimum reserve requirements (EUR mn)"],
            ["Kredite (Mittelbereitstellung)", "MFI-Aktiva insgesamt − Sachanlagen − Sonstige Aktiva (Köhler 1971/2019)"] if lang == "de" else ["Credit (funds provision)", "Total MFI assets − non-financial assets − remaining assets"],
            ["Finanzierungsrelation", "Zuwachsrate nominales BIP − Zuwachsrate Kredite (%-Punkte)"] if lang == "de" else ["Financing relation", "Nominal GDP growth − credit growth (pp)"],
            ["Umlaufgeschwindigkeit", "Zuwachsrate nominales BIP − Zuwachsrate Geldmenge M3 (%-Punkte)"] if lang == "de" else ["Velocity of money", "Nominal GDP growth − M3 growth (pp)"],
            ["Orientierungsgrößen", "Abbau ALQ um 1,0 %-Pkt. p.a. bis 3,0 %; +2,0 % EZB-Ziel + Finanzierungsrelation (3J-Ø)"] if lang == "de" else ["Reference values", "1.0 pp/yr UR reduction to 3.0%; +2.0% ECB target + financing relation (3Y avg)"],
        ]
        pp_excel_title(ws1, title, sub, 2, lang)
        pp_excel_section(ws1, 4, "Methodik & Formeln" if lang == "de" else "Methodology & Formulas", ["Kennzahl", "Definition"] if lang == "de" else ["Indicator", "Definition"], m_rows, lang, decimals=None)

        s_rows = [[k, f"{v[0]}.{v[1]}", "EZB Data Portal (SDMX, Ursprungswerte N)" if lang == "de" else "ECB Data Portal (SDMX, unadjusted N)"] for k, v in SERIES.items()]
        pp_excel_title(ws2, title, sub, 3, lang)
        pp_excel_section(ws2, 4, "Amtliche Datenquellen" if lang == "de" else "Official Data Sources", ["Kurzname", "ECB Series Key", "Quelle"] if lang == "de" else ["Code", "ECB Series Key", "Source"], s_rows, lang, decimals=None)

        hdr3 = ["Quartal", "Marktfaktoren", "Liquiditätspolitik", "Liquiditätssaldo", "Liquiditätseffekt", "Tagesgeld (%)", "Kredite (Mio. €)", "BIP nom. (Mio. €)", "BIP real (Mio. €)", "g Liquidität (%)", "g Zins (%)", "Zinselastizität", "g Kredite (%)", "Kreditelastizität", "g BIP nom. (%)", "Finanzierungsrel.", "g BIP real (%)", "Deflator (%)", "g M3 (%)", "Umlaufgeschw."] if lang == "de" else ["Quarter", "Market factors", "Liquidity policy", "Liquidity balance", "Liquidity effect", "Overnight (%)", "Credit (EUR mn)", "GDP nom. (EUR mn)", "GDP real (EUR mn)", "g Liquidity (%)", "g Rate (%)", "Interest elast.", "g Credit (%)", "Credit elast.", "g GDP nom. (%)", "Financing rel.", "g GDP real (%)", "Deflator (%)", "g M3 (%)", "Velocity"]
        rows3 = []
        for i, (p, r) in enumerate(df_q.iterrows()):
            er = 6 + i
            f_bal = f"=B{er}+C{er}"
            f_eff = f"=C{er}-B{er}"
            f_gliq = f"=IFERROR(100*(D{er}/D{er-4}-1),0)" if i >= 4 else None
            f_grate = f"=IFERROR(100*(F{er}/F{er-4}-1),0)" if i >= 4 else None
            f_el1 = f"=IFERROR(K{er}/J{er},0)" if i >= 4 else None
            f_gcred = f"=IFERROR(100*(G{er}/G{er-4}-1),0)" if i >= 4 else None
            f_el2 = f"=IFERROR(M{er}/K{er},0)" if i >= 4 else None
            f_ggdpn = f"=IFERROR(100*(H{er}/H{er-4}-1),0)" if i >= 4 else None
            f_fin = f"=O{er}-M{er}" if i >= 4 else None
            f_ggdpr = f"=IFERROR(100*(I{er}/I{er-4}-1),0)" if i >= 4 else None
            f_def = f"=O{er}-Q{er}" if i >= 4 else None
            f_vel = f"=O{er}-S{er}" if i >= 4 else None
            rows3.append([p, round(r["market_factors"], 1), round(r["liq_policy"], 1), f_bal, f_eff, round(r["overnight"], 3), round(r["credit"], 1), round(r["gdp_n"], 1), round(r["gdp_r"], 1), f_gliq, f_grate, f_el1, f_gcred, f_el2, f_ggdpn, f_fin, f_ggdpr, f_def, round(r["m3_g"], 2) if pd.notna(r["m3_g"]) else None, f_vel])
        pp_excel_title(ws3, title, sub, len(hdr3), lang)
        pp_excel_formula_section(ws3, 4, "Quartalsreihen & Transmission" if lang == "de" else "Quarterly Series & Transmission", hdr3, rows3, lang, decimals=1)

        hdr4 = ["Jahr", "ALQ Start (%)", "ALQ Ziel (%)", "Potenzialwachstum (%)", "Notw. reales BIP (%)", "EZB-Ziel (%)", "Angem. nom. BIP (%)", "Finanzierungsrel. (3J-Ø)", "Orientierungsgröße Kredite (%)"] if lang == "de" else ["Year", "UR Start (%)", "UR Target (%)", "Potential growth (%)", "Req. real GDP (%)", "ECB target (%)", "Appr. nom. GDP (%)", "Financing rel. (3Y)", "Ref. credit growth (%)"]
        rows4 = []
        for i, (_, r) in enumerate(df_orient.iterrows()):
            er = 6 + i
            f_wyr = f"=D{er}-100*((1+C{er}/100)/(1+B{er}/100)-1)"
            f_wyn = f"=E{er}+F{er}"
            f_wcr = f"=G{er}-H{er}"
            rows4.append([r["year"], round(r["ur_start"], 2), round(r["ur_end"], 2), round(r["g_pot"], 2), f_wyr, 2.0, f_wyn, round(r["fin_rel_3y"], 2), f_wcr])
        pp_excel_title(ws4, title, sub, len(hdr4), lang)
        pp_excel_formula_section(ws4, 4, "Orientierungsgrößen EWU" if lang == "de" else "Euro Area Reference Values", hdr4, rows4, lang, decimals=1)

        pp_excel_standardize_series_formats(wb, lang)
        for sh in wb.worksheets:
            for row in sh.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and (cell.value.startswith("Konjunkturschattierungen:") or cell.value.startswith("Business-cycle shading:")):
                        cell.value = None
                    elif isinstance(cell.value, str) and cell.value.startswith("="):
                        cell.data_type = "f"
        wb.save(path)

def main():
    stand = dt.date.today().strftime("%d.%m.%Y")
    raw = load_data()
    df_m, df_q, df_y, df_orient = compute_all(raw)
    build_charts(df_m, df_q, df_orient, stand)
    update_markdown_tables(df_q, df_orient, stand)
    build_excel_docs(df_m, df_q, df_orient, stand)
    print("Geldpolitik update completed successfully.")

if __name__ == "__main__":
    main()
