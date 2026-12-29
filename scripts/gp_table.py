import os, numpy as np, pandas as pd, matplotlib.pyplot as plt
def fmt_de(v, d=1):
    if v is None or pd.isna(v) or np.isinf(v): return "—"
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
def build_trans_table(df, out_html, out_png, stand, lang="de"):
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    d = df.copy()
    d["ls"] = d["ca"] + d["df"]
    d["yr"] = d.index.str[:4]
    fy = [y for y, c in d.groupby("yr")["gdpn"].count().items() if c == 4 and y >= "2018"]
    dy = pd.DataFrame(index=fy)
    for c in ["gdpn", "gdpr"]: dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].sum()
    for c in ["ls", "ov", "cr", "m3"]: dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].mean()
    for c in ["ls", "ov", "cr", "gdpn", "gdpr"]: dy[f"g_{c}"] = (dy[c]/dy[c].shift(1)-1)*100
    dy["e_il"] = dy["g_ov"] / dy["g_ls"]
    dy["e_ci"] = dy["g_cr"] / dy["g_ov"]
    dy["fr"] = dy["g_gdpn"] - dy["g_cr"]
    dy["def"] = dy["g_gdpn"] - dy["g_gdpr"]
    dy["vel"] = dy["g_gdpn"] - dy["m3"]
    dy = dy.loc[[y for y in fy if y >= "2019"]]
    dq = d.copy()
    for c in ["ls", "ov", "cr", "gdpn", "gdpr"]: dq[f"g_{c}"] = (dq[c]/dq[c].shift(4)-1)*100
    dq["e_il"] = dq["g_ov"] / dq["g_ls"]
    dq["e_ci"] = dq["g_cr"] / dq["g_ov"]
    dq["fr"] = dq["g_gdpn"] - dq["g_cr"]
    dq["def"] = dq["g_gdpn"] - dq["g_gdpr"]
    dq["vel"] = dq["g_gdpn"] - dq["m3"]
    q_tail = list(dq.dropna(subset=["g_gdpn"]).index[-5:])
    cols = list(dy.index) + q_tail
    src = pd.concat([dy, dq.loc[q_tail]])
    rows = [
        ("SEC", "Liquiditätstransaktionen der EZB und Geldmarktzinsen" if lang=="de" else "ECB Liquidity Operations and Money Market Rates", None, 1),
        ("ROW", "Liquiditätssaldo" if lang=="de" else "Liquidity balance", "g_ls", 1),
        ("ROW", "× Elastizität d. Zinsen i. Bez. auf d. LiquS." if lang=="de" else "× Interest elasticity wrt liquidity balance", "e_il", 2),
        ("RES", "= Geldmarktzinsen (Tagesgeld)**" if lang=="de" else "= Money market rates (overnight)**", "g_ov", 1),
        ("SEC", "Geldmarktzinsen und Kreditgewährung" if lang=="de" else "Money Market Rates and Credit Creation", None, 1),
        ("ROW", "Geldmarktzinsen (Tagesgeld)**" if lang=="de" else "Money market rates (overnight)**", "g_ov", 1),
        ("ROW", "× Elastizität d. Kredite i. Bez. auf d. Zinsen" if lang=="de" else "× Credit elasticity wrt interest rates", "e_ci", 2),
        ("RES", "= Kredite (Mittelbereitstellung)" if lang=="de" else "= Credit (total financing provided)", "g_cr", 1),
        ("SEC", "Finanzierung der gesamtwirtschaftlichen Leistung" if lang=="de" else "Financing of Macroeconomic Output", None, 1),
        ("ROW", "Kredite (Mittelbereitstellung)" if lang=="de" else "Credit (total financing provided)", "g_cr", 1),
        ("ROW", "+ Finanzierungsrelation" if lang=="de" else "+ Financing relation", "fr", 1),
        ("RES", "= BIP nominal" if lang=="de" else "= Nominal GDP", "g_gdpn", 1),
        ("SEC", "Verteilung auf reale Leistungen und Preise" if lang=="de" else "Split into Real Output and Prices", None, 1),
        ("ROW", "BIP nominal" if lang=="de" else "Nominal GDP", "g_gdpn", 1),
        ("ROW", "− BIP real" if lang=="de" else "− Real GDP", "g_gdpr", 1),
        ("RES", "= Preise (BIP-Deflator)" if lang=="de" else "= Prices (GDP deflator)", "def", 1),
        ("SEC", "Einfluss auf die Geldmenge" if lang=="de" else "Impact on Money Supply", None, 1),
        ("ROW", "BIP nominal" if lang=="de" else "Nominal GDP", "g_gdpn", 1),
        ("ROW", "− Umlaufgeschwindigkeit des Geldes" if lang=="de" else "− Velocity of money", "vel", 1),
        ("RES", "= Geldmenge M3" if lang=="de" else "= Money supply M3", "m3", 1),
    ]
    ths = "".join(f"<th class={chr(39)}sep{chr(39) if c==q_tail[0] else chr(39)}{chr(39)}>{c}</th>" for c in cols)
    trs = []
    for kind, lbl, key, dec in rows:
        if kind == "SEC": trs.append(f"<tr class=sec><td colspan={len(cols)+1}>{lbl}</td></tr>")
        else:
            rcls = "res" if kind == "RES" else ""
            tds = "".join(f"<td class={chr(39)}sep{chr(39) if c==q_tail[0] else chr(39)}{chr(39)}>{fmt_de(src.loc[c, key], dec)}</td>" for c in cols)
            trs.append(f"<tr class={chr(39)}{rcls}{chr(39)}><td class=lbl>{lbl}</td>{tds}</tr>")
    css = "body{font-family:system-ui,-apple-system,sans-serif;margin:0;color:#111827;font-size:12.5px}.wrap{overflow-x:auto;border:1px solid #d1d5db;border-radius:8px}table{border-collapse:collapse;width:100%}th,td{padding:5px 7px;text-align:right;white-space:nowrap;border-bottom:1px solid #e5e7eb}th{background:#1b3a6b;color:#fff;font-weight:600}th:first-child,td.lbl{position:sticky;left:0;text-align:left;background:#fff;z-index:2;border-right:1px solid #d1d5db}th:first-child{background:#1b3a6b;z-index:3}tr.sec td{background:#dbeafe;color:#1e3a8a;font-weight:700;text-align:left}tr.res td{font-weight:700;background:#f8fafc}tr.res td.lbl{background:#f8fafc}.sep{border-left:2px dashed #9ca3af}.fn{font-size:11px;color:#4b5563;margin-top:6px}"
    fn = f"Quelle: EZB, Eurostat, eigene Berechnungen nach Claus Köhler (2004, Tab. 8, S. 96). *Veränderungsraten gg. Vj. in %, ausgenommen Elastizitätskoeffizienten. **Tagesgeld: EONIA bis Dez. 2021, €STR ab Jan. 2022. | Stand: {stand}. ***Basiseffekt in 2023 durch Nulldurchgang des Tagesgeldzinses (2022: −0,01 %, 2023: +3,25 %)." if lang=="de" else f"Source: ECB, Eurostat, own calculations following Claus Köhler (2004, Table 8, p. 96). *YoY % changes, except elasticity coefficients. **Overnight rate: EONIA until Dec 2021, €STR from Jan 2022. | As of: {stand}. ***Base effect in 2023 due to zero-crossing of the overnight rate (2022: −0.01%, 2023: +3.25%)."
    html = "<!doctype html><meta charset=utf-8><style>" + css + "</style><div class=wrap><table><thead><tr><th>" + ("Kennzahl / Stufe*" if lang=="de" else "Indicator / Stage*") + "</th>" + ths + "</tr></thead><tbody>" + "".join(trs) + "</tbody></table></div><div class=fn>" + fn + "</div>"
    open(out_html, "w", encoding="utf-8").write(html)
    fig, ax = plt.subplots(figsize=(16.5, 5.1)); ax.axis("off")
    cell_txt = [[lbl] + ([""]*len(cols) if kind=="SEC" else [fmt_de(src.loc[c, key], dec) for c in cols]) for kind, lbl, key, dec in rows]
    tbl = ax.table(cellText=cell_txt, colLabels=["Kennzahl / Stufe*" if lang=="de" else "Indicator / Stage*"] + cols, loc="center", cellLoc="right", colWidths=[0.33]+[0.055]*len(cols), bbox=[0.01, 0.08, 0.98, 0.83])
    tbl.auto_set_font_size(False); tbl.set_fontsize(8.2); tbl.scale(1.0, 1.15)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor("#d1d5db"); cell.set_linewidth(0.5)
        if c == 0: cell.get_text().set_ha("left")
        if r == 0: cell.set_facecolor("#1b3a6b"); cell.get_text().set_color("#ffffff"); cell.get_text().set_weight("bold")
        elif rows[r-1][0] == "SEC": cell.set_facecolor("#dbeafe"); cell.get_text().set_color("#1e3a8a"); cell.get_text().set_weight("bold")
        elif rows[r-1][0] == "RES": cell.set_facecolor("#f8fafc"); cell.get_text().set_weight("bold")
    fig.suptitle("Der Transmissionsprozess in der Europäischen Währungsunion*" if lang=="de" else "The Monetary Transmission Process in the Euro Area*", fontsize=12, fontweight="bold", y=0.96)
    fig.text(0.01, 0.01, fn, fontsize=7.5, color="#4b5563")
    fig.savefig(out_png, dpi=300, bbox_inches="tight"); plt.close(fig)
