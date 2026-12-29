import os, numpy as np, pandas as pd
from scripts.chart_template import save_standard_png, save_standard_html, save_standard_table_png
def fmt_q(q): return f"{q[5]}. Q {q[2:4]}" if "Q" in q else q
def build_gp_charts(df, out_dir, stand, lang="de"):
    os.makedirs(out_dir, exist_ok=True)
    d = df.copy()
    d["ls"] = (d["ca"] + d["df"]) / 1000.0
    d["ur_res"] = (d["ca"] + d["df"] - d["mrr"]) / 1000.0
    d["lp_bn"] = (d["mro"] + d["ltro"] + d["sec"].fillna(0) + d["mlf"] - d["df"]) / 1000.0
    d["mf_bn"] = d["ls"] - d["lp_bn"]
    for c in ["ls", "ov", "cr", "gdpn", "gdpr"]: d[f"g_{c}"] = (d[c]/d[c].shift(4)-1)*100
    d["fr"] = d["g_gdpn"] - d["g_cr"]
    d["vel"] = d["g_gdpn"] - d["m3"]
    d["pot"] = (d["emp"] + d["unemp"]) * d["prod"]
    d["g_pot"] = (d["pot"]/d["pot"].shift(4)-1)*100
    d["ang_r"] = d["g_pot"] + 1.0
    lbls = [fmt_q(x) for x in d.index]
    tidx = [i for i, x in enumerate(d.index) if x.endswith("Q1") and int(x[:4]) % 3 == 0]
    tlbl = [x[:4] for x in d.index[tidx]]
    src_ezb = f"Quelle: EZB, eigene Berechnungen nach Claus Köhler | Stand: {stand}" if lang=="de" else f"Source: ECB, own calculations following Claus Köhler | As of: {stand}"
    src_all = f"Quelle: EZB, Eurostat, eigene Berechnungen nach Claus Köhler | Stand: {stand}" if lang=="de" else f"Source: ECB, Eurostat, own calculations following Claus Köhler | As of: {stand}"
    charts = [
        ("01_liquiditaetsanalyse", "Liquiditätsanalyse des Eurosystems (Mrd. EUR)" if lang=="de" else "Eurosystem Liquidity Analysis (EUR bn)", "Mrd. EUR" if lang=="de" else "EUR bn", src_ezb, [
            ("Liquiditätspolitik" if lang=="de" else "Liquidity policy", d["lp_bn"], "#1B3A6B", "solid"),
            ("Marktfaktoren (netto)" if lang=="de" else "Autonomous factors (net)", d["mf_bn"], "#D97706", "solid"),
            ("Liquiditätssaldo" if lang=="de" else "Liquidity balance", d["ls"], "#059669", "solid"),
            ("Überschussreserve" if lang=="de" else "Excess reserves", d["ur_res"], "#7C3AED", "dash"),
        ]),
        ("02_leitzinsen_tagesgeld", "EZB-Leitzinsen und Tagesgeldzins (% p. a.)" if lang=="de" else "ECB Key Interest Rates and Overnight Rate (% p.a.)", "% p. a." if lang=="de" else "% p.a.", src_ezb, [
            ("Hauptrefinanzierung" if lang=="de" else "Main refinancing rate", d["rmro"], "#1B3A6B", "solid"),
            ("Spitzenrefinanzierung" if lang=="de" else "Marginal lending facility", d["rmlf"], "#D97706", "dash"),
            ("Einlagenfazilität" if lang=="de" else "Deposit facility", d["rdf"], "#059669", "dash"),
            ("Tagesgeld (EONIA/€STR)" if lang=="de" else "Overnight rate (EONIA/€STR)", d["ov"], "#DC2626", "solid"),
        ]),
        ("03_tagesgeld_kreditwachstum", "Tagesgeldzins und Kreditwachstum in der EWU" if lang=="de" else "Overnight Rate and Credit Growth in the Euro Area", "%" , src_ezb, [
            ("Kredite (gg. Vj. in %)" if lang=="de" else "Credit growth (YoY %)", d["g_cr"], "#1B3A6B", "solid"),
            ("Tagesgeld (% p. a.)" if lang=="de" else "Overnight rate (% p.a.)", d["ov"], "#D97706", "solid"),
        ]),
        ("04_kredite_bip_finanzierungsrelation", "Kreditwachstum, nominales BIP und Finanzierungsrelation" if lang=="de" else "Credit Growth, Nominal GDP and Financing Relation", "%" , src_all, [
            ("Kredite (gg. Vj. in %)" if lang=="de" else "Credit growth (YoY %)", d["g_cr"], "#1B3A6B", "solid"),
            ("BIP nominal (gg. Vj. in %)" if lang=="de" else "Nominal GDP (YoY %)", d["g_gdpn"], "#059669", "solid"),
            ("Finanzierungsrelation (%-Pkt.)" if lang=="de" else "Financing relation (pp)", d["fr"], "#D97706", "dash"),
        ]),
        ("05_geldmenge_m3_umlaufgeschwindigkeit", "Geldmenge M3, nominales BIP und Umlaufgeschwindigkeit" if lang=="de" else "Money Supply M3, Nominal GDP and Velocity of Money", "%" , src_all, [
            ("Geldmenge M3 (gg. Vj. in %)" if lang=="de" else "Money supply M3 (YoY %)", d["m3"], "#1B3A6B", "solid"),
            ("BIP nominal (gg. Vj. in %)" if lang=="de" else "Nominal GDP (YoY %)", d["g_gdpn"], "#059669", "solid"),
            ("Umlaufgeschwindigkeit (%-Pkt.)" if lang=="de" else "Velocity of money (pp)", d["vel"], "#D97706", "dash"),
        ]),
        ("06_orientierungsgroessen_ewu", "Reales BIP-Wachstum, Produktionspotenzial und Zielpfad" if lang=="de" else "Real GDP Growth, Potential Output and Target Path", "%" , src_all, [
            ("BIP real (gg. Vj. in %)" if lang=="de" else "Real GDP (YoY %)", d["g_gdpr"], "#1B3A6B", "solid"),
            ("Produktionspotenzial (gg. Vj. in %)" if lang=="de" else "Potential output (YoY %)", d["g_pot"], "#059669", "solid"),
            ("Angemessenes Wachstum (+1 %-Pkt. ALQ-Abbau)" if lang=="de" else "Appropriate growth (-1 pp UR)", d["ang_r"], "#D97706", "dash"),
        ]),
    ]
    for slug, title, ylab, src, ser_list in charts:
        s_dict = [{"name": n, "values": [None if pd.isna(v) else float(v) for v in s.values], "color": col, "dash": dsh} for n, s, col, dsh in ser_list]
        save_standard_png(os.path.join(out_dir, f"{slug}.png"), title, ylab, lbls, tidx, tlbl, s_dict, src)
        save_standard_html(os.path.join(out_dir, f"{slug}.html"), title, ylab, lbls, tidx, tlbl, s_dict, src)
        save_standard_table_png(os.path.join(out_dir, f"{slug}_tabelle.png"), title, lbls[-12:], [(n, [None if pd.isna(v) else float(v) for v in s.values[-12:]]) for n, s, _, _ in ser_list], src)
