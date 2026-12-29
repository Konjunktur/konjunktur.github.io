import os, numpy as np, pandas as pd, matplotlib.pyplot as plt
def fmt_v(v, d=1):
    if v is None or pd.isna(v): return "—"
    v = round(float(v), d) + 0.0
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
def fmt_c(c, lang):
    if "Q" not in c: return c
    return f"{c[5]}. Q {c[2:4]}" if lang == "de" else f"Q{c[5]} {c[2:4]}"
def build_trans_table(df, out_html, out_png, stand, lang="de"):
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    d = df.copy(); d["yr"] = d.index.str[:4]
    fy = [y for y, c in d.groupby("yr")["gdpn"].count().items() if c == 4]
    dy = pd.DataFrame(index=fy)
    for c in ["gdpn", "gdpr"]: dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].sum()
    for c in ["ca", "df", "ov", "act", "fix", "rem", "m3"]: dy[c] = d[d["yr"].isin(fy)].groupby("yr")[c].mean()
    dy["ls"] = dy["ca"] + dy["df"]; dy["cr"] = dy["act"] - dy["fix"] - dy["rem"]
