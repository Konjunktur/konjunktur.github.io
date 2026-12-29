import os, numpy as np, pandas as pd, matplotlib.pyplot as plt, plotly.graph_objects as go
from scripts.chart_template import save_standard_png, save_standard_html, save_standard_table_png
def fmt_q(q, lang="de"): return (f"{q[5]}. Q {q[2:4]}" if lang=="de" else f"Q{q[5]} {q[2:4]}") if "Q" in q else q
def fmt_num(v, d=1):
    if v is None or pd.isna(v): return "—"
    v = round(float(v), d) + 0.0
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
def make_hyb(df_q, sum_cols, mean_cols, lang="de"):
    d = df_q.copy(); d["yr"] = d.index.str[:4]
    fy = [y for y, c in d.groupby("yr")["gdpn"].count().items() if c == 4]
    dy = pd.DataFrame(index=fy)
    for c in sum_cols: dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].sum()
    for c in mean_cols: dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].mean()
    dy["ls"] = dy["ca"] + dy["df"]; dy["cr"] = dy["act"] - dy["fix"] - dy["rem"]
    for c in ["cr", "gdpn", "gdpr", "unemp"]: dy[f"g_{c}"] = (dy[c]/dy[c].shift(1)-1)*100
    dy["fr"] = dy["g_gdpn"] - dy["g_cr"]; dy["vel"] = dy["g_gdpn"] - dy["m3"]
    dy["pot"] = (dy["emp"] + dy["unemp"]) * dy["prod"]; dy["g_pot"] = (dy["pot"]/dy["pot"].shift(1)-1)*100
    dy["diff"] = dy["g_gdpr"] - dy["g_pot"]
    rem = [q for q in d.index if q[:4] > fy[-1]]
    lbls = list(fy) + ([""] if rem else []) + [fmt_q(q, lang) for q in rem]
    sep = len(fy) if rem else None
    def col(c):
        v = list(dy[c].values) + ([np.nan] if rem else []) + list(d.loc[rem, c].values)
        return pd.Series(v, index=lbls)
    return lbls, sep, dy, col
def render_one(out_dir, slug, title, sub, src, stand, lbls, tidx, tlbl, sep, lines_s, bar_s, t_rows, t_lbls, lang):
    fh = go.Figure(); fp, ax = plt.subplots(figsize=(8.2, 5.2)); ax.axhline(0, color="#94A3B8", lw=0.8)
    if sep is not None: ax.axvline(sep - 0.5, color="#94A3B8", ls="--", lw=0.9)
    if bar_s is not None:
        bn, bs, bcol = bar_s; bv = [None if pd.isna(v) else float(v) for v in bs.values]
        fh.add_trace(go.Bar(x=lbls, y=bv, name=bn, marker_color=bcol, opacity=0.45))
        ax.bar(range(len(bv)), [0 if v is None else v for v in bv], width=0.55, color=bcol, alpha=0.38, label=bn)
    for name, s, col, dsh in lines_s:
        ys = [None if pd.isna(v) else float(v) for v in s.values]
        fh.add_trace(go.Scatter(x=lbls, y=ys, name=name, mode="lines+markers" if sep else "lines", line=dict(color=col, width=2.2, dash=dsh)))
        ax.plot(range(len(ys)), [np.nan if v is None else v for v in ys], label=name, color=col, lw=1.9, ls="--" if dsh=="dash" else "-")
        if sep is not None: ax.plot(range(sep+1, len(ys)), [np.nan if v is None else v for v in ys[sep+1:]], color=col, marker="o", markersize=4, lw=0)
    fh.update_xaxes(tickmode="array", tickvals=[lbls[i] for i in tidx], ticktext=tlbl)
    ax.set_xticks(tidx); ax.set_xticklabels(tlbl, fontsize=8.5, rotation=45 if len(tlbl)>10 else 0); ax.grid(axis="y", color="#E2E8F0", lw=0.6); ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    save_standard_html(fh, os.path.join(out_dir, f"{slug}.html"), title, sub, src, stand)
    save_standard_png(fp, os.path.join(out_dir, f"{slug}.png"), title, sub, src, stand)
    tdf = pd.DataFrame(t_rows, columns=["Kennzahl" if lang=="de" else "Indicator"] + t_lbls)
    save_standard_table_png(tdf, os.path.join(out_dir, f"{slug}_tabelle.png"), title, sub, src, stand)
def build_gp_charts(df, out_dir, stand, lang="de"):
    os.makedirs(out_dir, exist_ok=True); d = df.copy()
    d["ls"] = (d["ca"] + d["df"]) / 1000.0; d["ur_res"] = (d["ca"] + d["df"] - d["mrr"]) / 1000.0
    d["lp_bn"] = (d["mro"] + d["ltro"] + d["sec"].fillna(0) + d["mlf"] - d["df"]) / 1000.0; d["mf_bn"] = d["ls"] - d["lp_bn"]
    for c in ["ls", "ov", "cr", "gdpn", "gdpr", "unemp"]: d[f"g_{c}"] = (d[c]/d[c].shift(4)-1)*100
    d["fr"] = d["g_gdpn"] - d["g_cr"]; d["vel"] = d["g_gdpn"] - d["m3"]
    d["pot"] = (d["emp"] + d["unemp"]) * d["prod"]; d["g_pot"] = (d["pot"]/d["pot"].shift(4)-1)*100; d["diff"] = d["g_gdpr"] - d["g_pot"]
    ql = [fmt_q(x, lang) for x in d.index]; qti = [i for i, x in enumerate(d.index) if x.endswith("Q1") and int(x[:4]) % 3 == 0]; qtl = [x[:4] for x in d.index[qti]]
    hl, sep, dy, hcol = make_hyb(d, ["gdpn", "gdpr"], ["ca", "df", "act", "fix", "rem", "m3", "ov", "emp", "unemp", "prod", "ur"], lang)
    hti = [i for i, x in enumerate(hl) if (len(x)==4 and int(x)%3==0) or "Q" in x]; htl = [hl[i] for i in hti]
    se = "EZB, eigene Berechnungen nach Claus Köhler" if lang=="de" else "ECB, own calculations following Claus Köhler"
    sr = "EZB (EONIA bis Dez. 2021, €STR ab Jan. 2022)" if lang=="de" else "ECB (EONIA until Dec 2021, €STR from Jan 2022)"
    sa = "EZB, Eurostat, eigene Berechnungen nach Claus Köhler" if lang=="de" else "ECB, Eurostat, own calculations following Claus Köhler"
    q_sub = f"{ql[0]} – {ql[-1]}"; h_sub = f"1999 – {ql[-1]}"; vhl = [x for x in hl if x != ""][-10:]
    s1 = [("Liquiditätspolitik" if lang=="de" else "Liquidity policy", d["lp_bn"], "#1B3A6B", "solid"), ("Marktfaktoren (netto)" if lang=="de" else "Autonomous factors (net)", d["mf_bn"], "#D97706", "solid"), ("Liquiditätssaldo" if lang=="de" else "Liquidity balance", d["ls"], "#059669", "solid"), ("Überschussreserve" if lang=="de" else "Excess reserves", d["ur_res"], "#7C3AED", "dash")]
    render_one(out_dir, "01_liquiditaetsanalyse", "Liquiditätsanalyse des Eurosystems" if lang=="de" else "Eurosystem Liquidity Analysis", f"Mrd. EUR | {q_sub}" if lang=="de" else f"EUR bn | {q_sub}", se, stand, ql, qti, qtl, None, s1, None, [[n]+[fmt_num(v,1) for v in s.values[-10:]] for n,s,_,_ in s1], ql[-10:], lang)
    s2 = [("Hauptrefinanzierung" if lang=="de" else "Main refinancing rate", d["rmro"], "#1B3A6B", "solid"), ("Spitzenrefinanzierung" if lang=="de" else "Marginal lending facility", d["rmlf"], "#D97706", "dash"), ("Einlagenfazilität" if lang=="de" else "Deposit facility", d["rdf"], "#059669", "dash"), ("Tagesgeld (EONIA/€STR)" if lang=="de" else "Overnight rate (EONIA/€STR)", d["ov"], "#DC2626", "solid")]
    render_one(out_dir, "02_leitzinsen_tagesgeld", "EZB-Leitzinsen und Tagesgeldzins" if lang=="de" else "ECB Key Interest Rates and Overnight Rate", f"% p. a. | {q_sub}" if lang=="de" else f"% p.a. | {q_sub}", sr, stand, ql, qti, qtl, None, s2, None, [[n]+[fmt_num(v,2) for v in s.values[-10:]] for n,s,_,_ in s2], ql[-10:], lang)
    s3 = [("Kredite (gg. Vj. in %)" if lang=="de" else "Credit growth (YoY %)", d["g_cr"], "#1B3A6B", "solid"), ("Tagesgeld (% p. a.)" if lang=="de" else "Overnight rate (% p.a.)", d["ov"], "#D97706", "solid")]
    render_one(out_dir, "03_tagesgeld_kreditwachstum", "Tagesgeldzins und Kreditwachstum in der EWU" if lang=="de" else "Overnight Rate and Credit Growth in the Euro Area", f"% bzw. % p. a. | {q_sub}" if lang=="de" else f"% / % p.a. | {q_sub}", se, stand, ql, qti, qtl, None, s3, None, [[n]+[fmt_num(v,1) for v in s.values[-10:]] for n,s,_,_ in s3], ql[-10:], lang)
    s4 = [("Kredite (gg. Vj. in %)" if lang=="de" else "Credit growth (YoY %)", hcol("g_cr"), "#1B3A6B", "solid"), ("BIP nominal (gg. Vj. in %)" if lang=="de" else "Nominal GDP (YoY %)", hcol("g_gdpn"), "#059669", "solid")]
    b4 = ("Finanzierungsrelation (%-Pkt.)" if lang=="de" else "Financing relation (pp)", hcol("fr"), "#D97706")
    render_one(out_dir, "04_kredite_bip_finanzierungsrelation", "Kreditwachstum, nominales BIP und Finanzierungsrelation" if lang=="de" else "Credit Growth, Nominal GDP and Financing Relation", f"% bzw. %-Pkt. | {h_sub}" if lang=="de" else f"% / pp | {h_sub}", sa, stand, hl, hti, htl, sep, s4, b4, [[n]+[fmt_num(s[k],1) for k in vhl] for n,s,_,_ in s4]+[[b4[0]]+[fmt_num(b4[1][k],1) for k in vhl]], vhl, lang)
    s5 = [("Geldmenge M3 (gg. Vj. in %)" if lang=="de" else "Money supply M3 (YoY %)", hcol("m3"), "#1B3A6B", "solid"), ("BIP nominal (gg. Vj. in %)" if lang=="de" else "Nominal GDP (YoY %)", hcol("g_gdpn"), "#059669", "solid")]
    b5 = ("Umlaufgeschwindigkeit (%-Pkt.)" if lang=="de" else "Velocity of money (pp)", hcol("vel"), "#D97706")
    render_one(out_dir, "05_geldmenge_m3_umlaufgeschwindigkeit", "Geldmenge M3, nominales BIP und Umlaufgeschwindigkeit" if lang=="de" else "Money Supply M3, Nominal GDP and Velocity of Money", f"% bzw. %-Pkt. | {h_sub}" if lang=="de" else f"% / pp | {h_sub}", sa, stand, hl, hti, htl, sep, s5, b5, [[n]+[fmt_num(s[k],1) for k in vhl] for n,s,_,_ in s5]+[[b5[0]]+[fmt_num(b5[1][k],1) for k in vhl]], vhl, lang)
    s6 = [("Angemessenes (+) / nicht angemessenes (−) Wachstum (Ppkt.)" if lang=="de" else "Appropriate (+) / inappropriate (−) growth (pp)", hcol("diff"), "#1B3A6B", "solid")]
    b6 = ("Erwerbslose gg. Vj. (%)" if lang=="de" else "Unemployed YoY (%)", hcol("g_unemp"), "#D97706")
    render_one(out_dir, "06_angemessenes_wachstum_ewu", "Angemessenes/nicht angemessenes Wachstum und Arbeitslosigkeit (EWU)" if lang=="de" else "Appropriate/Inappropriate Growth and Unemployment (Euro Area)", f"Ppkt. bzw. % | {h_sub}" if lang=="de" else f"pp / % | {h_sub}", sa, stand, hl, hti, htl, sep, s6, b6, [[n]+[fmt_num(s[k],1) for k in vhl] for n,s,_,_ in s6]+[[b6[0]]+[fmt_num(b6[1][k],1) for k in vhl]], vhl, lang)
