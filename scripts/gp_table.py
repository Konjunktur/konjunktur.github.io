import os, numpy as np, pandas as pd, matplotlib.pyplot as plt

def fmt_de(v, d=1):
    if v is None or pd.isna(v) or np.isinf(v):
        return "—"
    v = round(float(v), d) + 0.0
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")

def fmt_col(c, lang="de"):
    if "Q" not in c:
        return c
    return f"{c[5]}. Q {c[2:4]}" if lang == "de" else f"Q{c[5]} {c[2:4]}"

def build_trans_table(df, out_html, out_png, stand, lang="de"):
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    d = df.copy()
    d["ls"] = d["ca"] + d["df"]
    d["yr"] = d.index.str[:4]
    fy = [y for y, c in d.groupby("yr")["gdpn"].count().items() if c == 4 and y >= "2018"]
    dy = pd.DataFrame(index=fy)
    for c in ["gdpn", "gdpr"]:
        dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].sum()
    for c in ["ls", "ov", "cr", "m3"]:
        dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].mean()
    for c in ["ls", "ov", "cr", "gdpn", "gdpr"]:
        dy[f"g_{c}"] = (dy[c] / dy[c].shift(1) - 1) * 100
    dy["e_il"] = dy["g_ov"] / dy["g_ls"]
    dy["e_ci"] = dy["g_cr"] / dy["g_ov"]
    dy["fr"] = dy["g_gdpn"] - dy["g_cr"]
    dy["def"] = dy["g_gdpn"] - dy["g_gdpr"]
    dy["vel"] = dy["g_gdpn"] - dy["m3"]
    dy = dy.loc[[y for y in fy if y >= "2019"]]

    dq = d.copy()
    for c in ["ls", "ov", "cr", "gdpn", "gdpr"]:
        dq[f"g_{c}"] = (dq[c] / dq[c].shift(4) - 1) * 100
    dq["e_il"] = dq["g_ov"] / dq["g_ls"]
    dq["e_ci"] = dq["g_cr"] / dq["g_ov"]
    dq["fr"] = dq["g_gdpn"] - dq["g_cr"]
    dq["def"] = dq["g_gdpn"] - dq["g_gdpr"]
    dq["vel"] = dq["g_gdpn"] - dq["m3"]
    q_tail = [q for q in dq.index if q >= "2025Q1"]
    cols = list(dy.index) + q_tail
    col_lbls = [fmt_col(c, lang) for c in cols]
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

    ths = "".join(
        f"<th class=\"{'sep' if c == q_tail[0] else ''}\">{lbl}</th>"
        for c, lbl in zip(cols, col_lbls)
    )
    trs = []
    for kind, lbl, key, dec in rows:
        if kind == "SEC":
  empty_tds = "".join(
      f"<td class=\"{'sep' if c == q_tail[0] else ''}\"></td>" for c in cols
  )
  trs.append(f"<tr class=\"sec\"><td class=\"lbl\">{lbl}</td>{empty_tds}</tr>")
        else:
  rcls = " class=\"res\"" if kind == "RES" else ""
  tds = "".join(
      f"<td class=\"{'sep' if c == q_tail[0] else ''}\">{fmt_de(src.loc[c, key], dec)}</td>"
      for c in cols
  )
  trs.append(f"<tr{rcls}><td class=\"lbl\">{lbl}</td>{tds}</tr>")

    css = (
        "body{font-family:system-ui,-apple-system,sans-serif;margin:0;color:#111827;font-size:12.5px}"
        ".wrap{overflow-x:auto;border:1px solid #d1d5db;border-radius:8px}"
        "table{border-collapse:separate;border-spacing:0;width:100%}"
        "th,td{padding:5px 7px;text-align:right;white-space:nowrap;border-bottom:1px solid #e5e7eb}"
        "thead th{position:sticky;top:0;background:#1b3a6b;color:#fff;font-weight:600;z-index:4}"
        "thead th:first-child{left:0;z-index:5;text-align:left}"
        "td.lbl{position:sticky;left:0;text-align:left;background:#fff;z-index:2;border-right:1px solid #d1d5db}"
        "tr.sec td{background:#dbeafe;color:#1e3a8a;font-weight:700;text-align:left}"
        "tr.sec td.lbl{background:#dbeafe;z-index:3}"
        "tr.res td{font-weight:700;background:#f8fafc;border-bottom:2px solid #94a3b8}"
        "tr.res td.lbl{background:#f8fafc}"
        ".sep{border-left:2px dashed #9ca3af}"
        "@media(max-width:680px){td.lbl,thead th:first-child{max-width:195px;white-space:normal;line-height:1.2}}"
    )
    corner = "Kennzahl / Stufe*" if lang == "de" else "Indicator / Stage*"
    html = (
        f"<!doctype html><meta charset=\"utf-8\"><style>{css}</style>"
        f"<div class=\"wrap\"><table><thead><tr><th>{corner}</th>{ths}</tr></thead>"
        f"<tbody>{''.join(trs)}</tbody></table></div>"
    )
    open(out_html, "w", encoding="utf-8").write(html)

    fig, ax = plt.subplots(figsize=(16.5, 5.3))
    ax.axis("off")
    cell_txt = [
        [lbl] + ([""] * len(cols) if kind == "SEC" else [fmt_de(src.loc[c, key], dec) for c in cols])
        for kind, lbl, key, dec in rows
    ]
    tbl = ax.table(
        cellText=cell_txt,
        colLabels=[corner] + col_lbls,
        loc="center",
        cellLoc="right",
        colWidths=[0.25] + [0.062] * len(cols),
        bbox=[0.01, 0.11, 0.98, 0.80],
    )
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7.7)
    tbl.scale(1.0, 1.15)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor("#d1d5db")
        cell.set_linewidth(0.5)
        if c == 0:
  cell.get_text().set_ha("left")
        if r == 0:
  cell.set_facecolor("#1b3a6b")
  cell.get_text().set_color("#ffffff")
  cell.get_text().set_weight("bold")
        elif rows[r - 1][0] == "SEC":
  cell.set_facecolor("#dbeafe")
  cell.get_text().set_color("#1e3a8a")
  cell.get_text().set_weight("bold")
        elif rows[r - 1][0] == "RES":
  cell.set_facecolor("#f8fafc")
  cell.get_text().set_weight("bold")

    fig.suptitle(
        "Der Transmissionsprozess in der Europäischen Währungsunion" if lang == "de" else "The Monetary Transmission Process in the Euro Area",
        fontsize=12, fontweight="bold", x=0.01, y=0.97, ha="left",
    )
    fn1 = (
        f"Quelle: EZB, eigene Berechnungen nach Claus Köhler (2004, Tab. 8, S. 96). | Stand: {stand}"
        if lang == "de"
        else f"Source: ECB, own calculations following Claus Köhler (2004, Table 8, p. 96). | As of: {stand}"
    )
    fn2 = (
        "*Veränderungsraten gg. Vj. in %, ausgenommen Elastizitätskoeffizienten. **Tagesgeld: EONIA bis Dez. 2021, €STR ab Jan. 2022. ***Basiseffekt in 2023 durch Nulldurchgang des Tagesgeldzinses (2022: −0,01 %, 2023: +3,25 %)."
        if lang == "de"
        else "*YoY % changes, except elasticity coefficients. **Overnight rate: EONIA until Dec 2021, €STR from Jan 2022. ***Base effect in 2023 due to zero-crossing of the overnight rate (2022: −0.01%, 2023: +3.25%)."
    )
    fig.text(0.01, 0.035, fn1 + "\n" + fn2, fontsize=7.4, color="#4b5563", va="bottom")
    fig.text(0.99, 0.035, "T.H.", fontsize=8.5, color="#4b5563", ha="right", va="bottom")
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    plt.close(fig)

def build_orient_table(df, out_html, out_png, stand, lang="de"):
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    d = df.copy()
    d["yr"] = d.index.str[:4]
    fy = [y for y, c in d.groupby("yr")["gdpn"].count().items() if c == 4 and y >= "2018"]
    dy = pd.DataFrame(index=fy)
    for c in ["gdpn", "gdpr"]:
        dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].sum()
    for c in ["cr", "ur", "emp", "unemp", "prod"]:
        dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].mean()
    dy["fr"] = (dy["gdpn"] / dy["gdpn"].shift(1) - 1) * 100 - (dy["cr"] / dy["cr"].shift(1) - 1) * 100
    pot = (dy["emp"] + dy["unemp"]) * dy["prod"]
    dy["gp"] = (pot / pot.shift(1) - 1) * 100

    vu = dy["ur"].dropna()
    ly = int(vu.index[-1])
    up = float(vu.iloc[-1])
    gp5 = float(dy["gp"].dropna().iloc[-5:].mean())
    fr3 = float(dy["fr"].dropna().iloc[-3:].mean())

    g_cr_q = ((d["cr"] / d["cr"].shift(4) - 1) * 100).dropna()
    cur_q = fmt_col(g_cr_q.index[-1], lang)
    cur_cr = float(g_cr_q.iloc[-1])

    cols = [str(ly)]
    data = {y: {"ur": up, "gp": None, "util": None, "gdpr": None, "pi": None, "gdpn": None, "fr": None, "cr": None} for y in cols}
    st = 0
    while up > 3.0001 and st < 10:
        st += 1
        yr = str(ly + st)
        un = max(3.0, round(up - 1.0, 2))
        util = -100.0 * ((1.0 + un / 100.0) / (1.0 + up / 100.0) - 1.0)
        gdpr_t = gp5 + util
        gdpn_t = gdpr_t + 2.0
        cr_t = gdpn_t - fr3
        cols.append(yr)
        data[yr] = {"ur": un, "gp": gp5, "util": util, "gdpr": gdpr_t, "pi": 2.0, "gdpn": gdpn_t, "fr": fr3, "cr": cr_t}
        up = un

    ist_col = (f"Ist ({cur_q})" if lang == "de" else f"Actual ({cur_q})")
    cols.append(ist_col)
    data[ist_col] = {"ur": float(d["ur"].dropna().iloc[-1]), "gp": None, "util": None, "gdpr": None, "pi": None, "gdpn": None, "fr": None, "cr": cur_cr}

    rows = [
        ("ROW", "Erwerbslosenquote (Zielwert: ≤ 3,0 %)" if lang == "de" else "Unemployment rate (target: ≤ 3.0%)", "ur"),
        ("ROW", "Wachstumsrate des Produktionspotenzials (5-J.-Ø)" if lang == "de" else "Potential output growth rate (5-yr avg.)", "gp"),
        ("ROW", "+ Auslastungsgrad des Produktionspotenzials" if lang == "de" else "+ Capacity utilization contribution", "util"),
        ("RES", "= Notwendige Zuwachsrate des realen BIP" if lang == "de" else "= Required real GDP growth rate", "gdpr"),
        ("ROW", "+ Unvermeidliche Preissteigerungsrate" if lang == "de" else "+ Unavoidable inflation rate", "pi"),
        ("RES", "= Angemessene Zuwachsrate des nominalen BIP" if lang == "de" else "= Appropriate nominal GDP growth rate", "gdpn"),
        ("ROW", "− Finanzierungsrelation (3-J.-Ø, Vorleistungen usw.)" if lang == "de" else "− Financing relation (3-yr avg., intermediate inputs etc.)", "fr"),
        ("RES", "= Orientierungsgröße für die Kredite (Soll vs. Ist)" if lang == "de" else "= Orientation benchmark for credit (target vs. actual)", "cr"),
    ]

    ths = "".join(f"<th class=\"{'sep' if c == ist_col else ''}\">{c}</th>" for c in cols)
    trs = []
    for kind, lbl, key in rows:
        rcls = " class=\"res\"" if kind == "RES" else ""
        tds = "".join(f"<td class=\"{'sep' if c == ist_col else ''}\">{fmt_de(data[c][key], 1)}</td>" for c in cols)
        trs.append(f"<tr{rcls}><td class=\"lbl\">{lbl}</td>{tds}</tr>")

    css = (
        "body{font-family:system-ui,-apple-system,sans-serif;margin:0;color:#111827;font-size:12.5px}"
        ".wrap{overflow-x:auto;border:1px solid #d1d5db;border-radius:8px}"
        "table{border-collapse:separate;border-spacing:0;width:100%}"
        "th,td{padding:6px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid #e5e7eb}"
        "thead th{position:sticky;top:0;background:#1b3a6b;color:#fff;font-weight:600;z-index:4}"
        "thead th:first-child{left:0;z-index:5;text-align:left}"
        "td.lbl{position:sticky;left:0;text-align:left;background:#fff;z-index:2;border-right:1px solid #d1d5db}"
        "tr.res td{font-weight:700;background:#f8fafc;border-bottom:2px solid #94a3b8}"
        "tr.res td.lbl{background:#f8fafc}"
        ".sep{border-left:2px dashed #9ca3af;background:#eff6ff !important}"
        "@media(max-width:680px){td.lbl,thead th:first-child{max-width:205px;white-space:normal;line-height:1.2}}"
    )
    corner = "Ableitungsschritt (in % / % p. a.)" if lang == "de" else "Derivation step (in % / % p.a.)"
    html = f"<!doctype html><meta charset=\"utf-8\"><style>{css}</style><div class=\"wrap\"><table><thead><tr><th>{corner}</th>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>"
    open(out_html, "w", encoding="utf-8").write(html)

    fig, ax = plt.subplots(figsize=(13.5, 3.6))
    ax.axis("off")
    cell_txt = [[lbl] + [fmt_de(data[c][key], 1) for c in cols] for _, lbl, key in rows]
    tbl = ax.table(cellText=cell_txt, colLabels=[corner] + cols, loc="center", cellLoc="right", colWidths=[0.42] + [0.56 / len(cols)] * len(cols), bbox=[0.01, 0.16, 0.98, 0.72])
    tbl.auto_set_font_size(False); tbl.set_fontsize(8.3); tbl.scale(1.0, 1.25)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor("#d1d5db"); cell.set_linewidth(0.5)
        if c == 0: cell.get_text().set_ha("left")
        if r == 0:
  cell.set_facecolor("#1b3a6b"); cell.get_text().set_color("#ffffff"); cell.get_text().set_weight("bold")
        elif rows[r - 1][0] == "RES":
  cell.set_facecolor("#f8fafc"); cell.get_text().set_weight("bold")
        if r > 0 and c == len(cols):
  cell.set_facecolor("#eff6ff")
    fig.suptitle("Orientierungsgrößen für die monetäre Politik im Euroraum" if lang == "de" else "Orientation Benchmarks for Monetary Policy in the Euro Area", fontsize=11.5, fontweight="bold", x=0.01, y=0.96, ha="left")
    fn = (f"Quelle: EZB, eigene Berechnungen nach Claus Köhler (2013, Abb. 14, S. 67; 2019, S. 62–67). | Stand: {stand}" if lang == "de" else f"Source: ECB, own calculations following Claus Köhler (2013, Fig. 14, p. 67; 2019, pp. 62–67). | As of: {stand}")
    fig.text(0.01, 0.04, fn, fontsize=7.6, color="#4b5563", va="bottom")
    fig.text(0.99, 0.04, "T.H.", fontsize=8.5, color="#4b5563", ha="right", va="bottom")
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    plt.close(fig)

def build_orient_table(df, out_html, out_png, stand, lang="de"):
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    d = df.copy()
    d["yr"] = d.index.str[:4]
    fy = [y for y, c in d.groupby("yr")["gdpn"].count().items() if c == 4 and y >= "2018"]
    dy = pd.DataFrame(index=fy)
    for c in ["gdpn", "gdpr"]:
        dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].sum()
    for c in ["cr", "ur", "emp", "unemp", "prod"]:
        dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].mean()
    dy["fr"] = (dy["gdpn"] / dy["gdpn"].shift(1) - 1) * 100 - (dy["cr"] / dy["cr"].shift(1) - 1) * 100
    pot = (dy["emp"] + dy["unemp"]) * dy["prod"]
    dy["gp"] = (pot / pot.shift(1) - 1) * 100

    vu = dy["ur"].dropna()
    ly = int(vu.index[-1])
    up = float(vu.iloc[-1])
    gp5 = float(dy["gp"].dropna().iloc[-5:].mean())
    fr3 = float(dy["fr"].dropna().iloc[-3:].mean())

    g_cr_q = ((d["cr"] / d["cr"].shift(4) - 1) * 100).dropna()
    cur_q = fmt_col(g_cr_q.index[-1], lang)
    cur_cr = float(g_cr_q.iloc[-1])

    cols = [str(ly)]
    data = {y: {"ur": up, "gp": None, "util": None, "gdpr": None, "pi": None, "gdpn": None, "fr": None, "cr": None} for y in cols}
    st = 0
    while up > 3.0001 and st < 10:
        st += 1
        yr = str(ly + st)
        un = max(3.0, round(up - 1.0, 2))
        util = -100.0 * ((1.0 + un / 100.0) / (1.0 + up / 100.0) - 1.0)
        gdpr_t = gp5 + util
        gdpn_t = gdpr_t + 2.0
        cr_t = gdpn_t - fr3
        cols.append(yr)
        data[yr] = {"ur": un, "gp": gp5, "util": util, "gdpr": gdpr_t, "pi": 2.0, "gdpn": gdpn_t, "fr": fr3, "cr": cr_t}
        up = un

    ist_col = (f"Ist ({cur_q})" if lang == "de" else f"Actual ({cur_q})")
    cols.append(ist_col)
    data[ist_col] = {"ur": float(d["ur"].dropna().iloc[-1]), "gp": None, "util": None, "gdpr": None, "pi": None, "gdpn": None, "fr": None, "cr": cur_cr}

    rows = [
        ("ROW", "Erwerbslosenquote (Zielwert: ≤ 3,0 %)" if lang == "de" else "Unemployment rate (target: ≤ 3.0%)", "ur"),
        ("ROW", "Wachstumsrate des Produktionspotenzials (5-J.-Ø)" if lang == "de" else "Potential output growth rate (5-yr avg.)", "gp"),
        ("ROW", "+ Auslastungsgrad des Produktionspotenzials" if lang == "de" else "+ Capacity utilization contribution", "util"),
        ("RES", "= Notwendige Zuwachsrate des realen BIP" if lang == "de" else "= Required real GDP growth rate", "gdpr"),
        ("ROW", "+ Unvermeidliche Preissteigerungsrate" if lang == "de" else "+ Unavoidable inflation rate", "pi"),
        ("RES", "= Angemessene Zuwachsrate des nominalen BIP" if lang == "de" else "= Appropriate nominal GDP growth rate", "gdpn"),
        ("ROW", "− Finanzierungsrelation (3-J.-Ø, Vorleistungen usw.)" if lang == "de" else "− Financing relation (3-yr avg., intermediate inputs etc.)", "fr"),
        ("RES", "= Orientierungsgröße für die Kredite (Soll vs. Ist)" if lang == "de" else "= Orientation benchmark for credit (target vs. actual)", "cr"),
    ]

    ths = "".join(f"<th class=\"{'sep' if c == ist_col else ''}\">{c}</th>" for c in cols)
    trs = []
    for kind, lbl, key in rows:
        rcls = " class=\"res\"" if kind == "RES" else ""
        tds = "".join(f"<td class=\"{'sep' if c == ist_col else ''}\">{fmt_de(data[c][key], 1)}</td>" for c in cols)
        trs.append(f"<tr{rcls}><td class=\"lbl\">{lbl}</td>{tds}</tr>")

    css = (
        "body{font-family:system-ui,-apple-system,sans-serif;margin:0;color:#111827;font-size:12.5px}"
        ".wrap{overflow-x:auto;border:1px solid #d1d5db;border-radius:8px}"
        "table{border-collapse:separate;border-spacing:0;width:100%}"
        "th,td{padding:6px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid #e5e7eb}"
        "thead th{position:sticky;top:0;background:#1b3a6b;color:#fff;font-weight:600;z-index:4}"
        "thead th:first-child{left:0;z-index:5;text-align:left}"
        "td.lbl{position:sticky;left:0;text-align:left;background:#fff;z-index:2;border-right:1px solid #d1d5db}"
        "tr.res td{font-weight:700;background:#f8fafc;border-bottom:2px solid #94a3b8}"
        "tr.res td.lbl{background:#f8fafc}"
        ".sep{border-left:2px dashed #9ca3af;background:#eff6ff !important}"
        "@media(max-width:680px){td.lbl,thead th:first-child{max-width:205px;white-space:normal;line-height:1.2}}"
    )
    corner = "Ableitungsschritt (in % / % p. a.)" if lang == "de" else "Derivation step (in % / % p.a.)"
    html = f"<!doctype html><meta charset=\"utf-8\"><style>{css}</style><div class=\"wrap\"><table><thead><tr><th>{corner}</th>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>"
    open(out_html, "w", encoding="utf-8").write(html)

    fig, ax = plt.subplots(figsize=(13.5, 3.6))
    ax.axis("off")
    cell_txt = [[lbl] + [fmt_de(data[c][key], 1) for c in cols] for _, lbl, key in rows]
    tbl = ax.table(cellText=cell_txt, colLabels=[corner] + cols, loc="center", cellLoc="right", colWidths=[0.42] + [0.56 / len(cols)] * len(cols), bbox=[0.01, 0.16, 0.98, 0.72])
    tbl.auto_set_font_size(False); tbl.set_fontsize(8.3); tbl.scale(1.0, 1.25)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor("#d1d5db"); cell.set_linewidth(0.5)
        if c == 0: cell.get_text().set_ha("left")
        if r == 0:
  cell.set_facecolor("#1b3a6b"); cell.get_text().set_color("#ffffff"); cell.get_text().set_weight("bold")
        elif rows[r - 1][0] == "RES":
  cell.set_facecolor("#f8fafc"); cell.get_text().set_weight("bold")
        if r > 0 and c == len(cols):
  cell.set_facecolor("#eff6ff")
    fig.suptitle("Orientierungsgrößen für die monetäre Politik im Euroraum" if lang == "de" else "Orientation Benchmarks for Monetary Policy in the Euro Area", fontsize=11.5, fontweight="bold", x=0.01, y=0.96, ha="left")
    fn = (f"Quelle: EZB, eigene Berechnungen nach Claus Köhler (2013, Abb. 14, S. 67; 2019, S. 62–67). | Stand: {stand}" if lang == "de" else f"Source: ECB, own calculations following Claus Köhler (2013, Fig. 14, p. 67; 2019, pp. 62–67). | As of: {stand}")
    fig.text(0.01, 0.04, fn, fontsize=7.6, color="#4b5563", va="bottom")
    fig.text(0.99, 0.04, "T.H.", fontsize=8.5, color="#4b5563", ha="right", va="bottom")
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    plt.close(fig)
