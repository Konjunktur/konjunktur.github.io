import os, numpy as np, pandas as pd, matplotlib.pyplot as plt, plotly.graph_objects as go
from scripts.chart_template import save_standard_png, save_standard_html, save_standard_table_png
def fmt_q(q): return f"{q[5]}. Q {q[2:4]}" if "Q" in q else q
def fmt_num(v, d=1):
    if v is None or pd.isna(v): return "—"
    v = round(float(v), d) + 0.0
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
def make_hyb(df_q, sum_cols, mean_cols):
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
    lbls = list(fy) + ([""] if rem else []) + [fmt_q(q) for q in rem]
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
        fh.add_trace(go.Scatter(x=lbls, y=ys, name=name, mode="lines", line=dict(color=col, width=2.2, dash=dsh)))
        ax.plot(range(len(ys)), [np.nan if v is None else v for v in ys], label=name, color=col, lw=1.9, ls="--" if dsh=="dash" else "-")
    fh.update_xaxes(tickmode="array", tickvals=[lbls[i] for i in tidx], ticktext=tlbl)
    ax.set_xticks(tidx); ax.set_xticklabels(tlbl, fontsize=8.5, rotation=45 if len(tlbl)>10 else 0); ax.grid(axis="y", color="#E2E8F0", lw=0.6); ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    save_standard_html(fh, os.path.join(out_dir, f"{slug}.html"), title, sub, src, stand)
    save_standard_png(fp, os.path.join(out_dir, f"{slug}.png"), title, sub, src, stand)
    tdf = pd.DataFrame(t_rows, columns=["Kennzahl" if lang=="de" else "Indicator"] + t_lbls)
    save_standard_table_png(tdf, os.path.join(out_dir, f"{slug}_tabelle.png"), title, sub, src, stand)
