import datetime as dt, os, numpy as np, pandas as pd, openpyxl
from openpyxl.styles import Font, PatternFill
from scripts.gp_data import SERIES, load_all
OUT = "docs/geldpolitik_entwurf/geldpolitik_daten_und_grafiken.xlsx"
def val(v): return None if pd.isna(v) else round(float(v), 4)
def style_ws(ws, ncols, dec):
    ws.freeze_panes = "B2"
    for c in range(1, ncols + 1):
        cell = ws.cell(1, c); cell.fill = PatternFill("solid", fgColor="1E3A8A"); cell.font = Font(bold=True, color="FFFFFF", size=10)
    for r in range(2, ws.max_row + 1):
        for c, fmt in dec.items():
            cell = ws.cell(r, c)
            if cell.value is not None:
                cell.number_format = fmt
                if isinstance(cell.value, str) and cell.value.startswith("="): cell.data_type = "f"
    for col in ws.columns:
        ltr = col[0].column_letter
        ml = max((len(str(c.value or "")) for c in col if not str(c.value or "").startswith("=")), default=10)
        ws.column_dimensions[ltr].width = min(max(ml + 3, 13), 38)
def main():
    raw, df = load_all()
    df["yr"] = df.index.str[:4]
    fy = [y for y, c in df.groupby("yr")["gdpn"].count().items() if c == 4]
    dfy = pd.DataFrame(index=fy)
    for c in ["gdpn", "gdpr"]: dfy[c] = df[df["yr"].isin(fy)].groupby("yr")[c].sum()
    for c in ["cr", "ur", "m3", "ov", "emp", "unemp", "prod"]: dfy[c] = df[df["yr"].isin(fy)].groupby("yr")[c].mean()
    dfy["fr"] = (dfy["gdpn"]/dfy["gdpn"].shift(1)-1)*100 - (dfy["cr"]/dfy["cr"].shift(1)-1)*100
    pot = (dfy["emp"] + dfy["unemp"]) * (dfy["gdpr"] / dfy["emp"])
    dfy["gp"] = (pot/pot.shift(1)-1)*100
    stand = dt.date.today().strftime("%d.%m.%Y")
    wb = openpyxl.Workbook()
    ws1 = wb.active; ws1.title = "1_Amtliche_Quellen"
    ws1.append(["Code", "Bezeichnung (Claus Köhler)", "Dataset", "ECB Series Key", "Werte", "Stand"])
    for c, lbl, fl, k in SERIES: ws1.append([c, lbl, fl, k, len(raw[c]), stand])
    style_ws(ws1, 6, {5: "#,##0"})
    ws2 = wb.create_sheet("2_Transmission_Quartale")
    ws2.append(["Quartal", "MindResSoll", "Netto_Auslandsaktiva", "Banknotenumlauf", "Einlagen_Zentralstaaten", "Sonstige_Faktoren", "Marktfaktoren_insg", "HauptrefGeschaefte", "Laengerfr_Refinanzierung", "Kauf_Wertpapiere", "SpitzenrefFazilitaet", "Einlagenfazilitaet", "Liquiditaetspolitik_insg", "Liquiditaetssaldo_Entstehung", "Liquiditaetseffekt", "Girokonten_KI", "Liquiditaetssaldo_Verwendung", "Bilanzprobe_Diff", "Ueberschussreserve", "MFI_Aktiva_insg", "Sachanlagen", "Sonstige_Aktiva", "Kredite_Mittelbereitstellung", "g_Liquiditaet_Entst_pct", "g_Liquiditaet_Verw_pct", "Tagesgeld_pct", "g_Tagesgeld_pct", "Zinselastizitaet_Liq", "g_Kredite_pct", "Kreditelastizitaet_Zins", "BIP_nom_Mio_EUR", "g_BIP_nom_pct", "Finanzierungsrelation", "BIP_Elastizitaet_Kredite", "BIP_real_Mio_EUR", "g_BIP_real_pct", "BIP_Deflator_pct", "Preiselastizitaet_Zins", "RealBIP_Elastizitaet_Zins", "g_M3_pct", "Umlaufgeschwindigkeit", "Erwerbslose_Tsd", "Erwerbstaetige_Tsd", "Arbeitsprod_Index", "Prodpot_Index", "g_Prodpot_pct", "Angem_Wachstum_Diff", "Erwerbslosenquote_pct"])
    for i, (idx, r) in enumerate(df.iterrows()):
        er = 2 + i
        qf = [f"=IFERROR(100*(N{er}/N{er-4}-1),\"\")", f"=IFERROR(100*(Q{er}/Q{er-4}-1),\"\")", val(r["ov"]), f"=IFERROR(100*(Z{er}/Z{er-4}-1),\"\")", f"=IFERROR(AA{er}/X{er},\"\")", f"=IFERROR(100*(W{er}/W{er-4}-1),\"\")", f"=IFERROR(AC{er}/AA{er},\"\")", val(r["gdpn"]), f"=IFERROR(100*(AE{er}/AE{er-4}-1),\"\")", f"=AF{er}-AC{er}", f"=IFERROR(AF{er}/AC{er},\"\")", val(r["gdpr"]), f"=IFERROR(100*(AI{er}/AI{er-4}-1),\"\")", f"=AF{er}-AJ{er}", f"=IFERROR(AK{er}/AA{er},\"\")", f"=IFERROR(AJ{er}/AA{er},\"\")", val(r["m3"]), f"=AF{er}-AN{er}", val(r["unemp"]), val(r["emp"]), val(r["prod"]), f"=(AP{er}+AQ{er})*AR{er}", f"=IFERROR(100*(AS{er}/AS{er-4}-1),\"\")", f"=AJ{er}-AT{er}", val(r["ur"])] if i >= 4 else [None, None, val(r["ov"]), None, None, None, None, val(r["gdpn"]), None, None, None, val(r["gdpr"]), None, None, None, None, val(r["m3"]), None, val(r["unemp"]), val(r["emp"]), val(r["prod"]), f"=(AP{er}+AQ{er})*AR{er}", None, None, val(r["ur"])]
        ws2.append([idx, val(r["mrr"]), val(r["nfa"]), val(r["notes"]), val(r["gov"]), val(r["oth"]), f"=C{er}-D{er}-E{er}-F{er}", val(r["mro"]), val(r["ltro"]), val(r["sec"]), val(r["mlf"]), val(r["df"]), f"=H{er}+I{er}+J{er}+K{er}-L{er}", f"=M{er}+G{er}", f"=M{er}-G{er}", val(r["ca"]), f"=P{er}+L{er}", f"=N{er}-Q{er}", f"=Q{er}-B{er}", val(r["act"]), val(r["fix"]), val(r["rem"]), f"=T{er}-U{er}-V{er}", *qf])
    style_ws(ws2, 48, {**{c: "#,##0.0" for c in range(2, 24)}, 24: "0.00", 25: "0.00", 26: "0.000", 27: "0.00", 28: "0.00", 29: "0.00", 30: "0.00", 31: "#,##0.0", 32: "0.00", 33: "0.00", 34: "0.00", 35: "#,##0.0", **{c: "0.00" for c in range(36, 42)}, 42: "#,##0.0", 43: "#,##0.0", 44: "0.00", 45: "#,##0.0", 46: "0.00", 47: "0.00", 48: "0.0"})
    ws3 = wb.create_sheet("3_Jahreswerte_EWU")
    ws3.append(["Jahr", "BIP_nom_Mio_EUR", "BIP_real_Mio_EUR", "g_BIP_nom_pct", "g_BIP_real_pct", "Kredite_Mio_EUR", "g_Kredite_pct", "Finanzierungsrelation", "Prodpot_Index", "g_Prodpot_pct", "ALQ_pct", "g_M3_pct", "Tagesgeld_pct"])
    for i, (idx, r) in enumerate(dfy.iterrows()):
        er = 2 + i
        ws3.append([idx, val(r["gdpn"]), val(r["gdpr"]), f"=IFERROR(100*(B{er}/B{er-1}-1),\"\")" if i >= 1 else None, f"=IFERROR(100*(C{er}/C{er-1}-1),\"\")" if i >= 1 else None, val(r["cr"]), f"=IFERROR(100*(F{er}/F{er-1}-1),\"\")" if i >= 1 else None, f"=D{er}-G{er}" if i >= 1 else None, val((r["emp"]+r["unemp"])*r["prod"]), f"=IFERROR(100*(I{er}/I{er-1}-1),\"\")" if i >= 1 else None, val(r["ur"]), val(r["m3"]), val(r["ov"])])
    style_ws(ws3, 13, {2: "#,##0.0", 3: "#,##0.0", 4: "0.00", 5: "0.00", 6: "#,##0.0", 7: "0.00", 8: "0.00", 9: "#,##0.0", 10: "0.00", 11: "0.0", 12: "0.00", 13: "0.000"})
    ws4 = wb.create_sheet("4_Orientierungsgroessen")
    ws4.append(["Zieljahr", "ALQ_Start_pct", "ALQ_Ziel_pct", "Potenzialwachstum_pct", "Notw_reales_BIP_pct", "Unverm_Preissteigerung_pct", "Angem_nom_BIP_pct", "Finanzierungsrel_5J_pct", "Orientierungsgroesse_Kredite_pct"])
    vu = dfy["ur"].dropna(); ly = int(vu.index[-1]); up = float(vu.iloc[-1]); gp = round(float(dfy["gp"].dropna().iloc[-5:].mean()), 2); fr3 = round(float(dfy["fr"].dropna().iloc[-5:].mean()), 2); st = 0
    while up > 3.0001 and st < 12:
        st += 1; er = 1 + st; un = round(max(3.0, up - 1.0), 2)
        ws4.append([str(ly + st), round(up, 2), un, gp, f"=D{er}-100*((1+C{er}/100)/(1+B{er}/100)-1)", 2.0, f"=E{er}+F{er}", fr3, f"=G{er}-H{er}"])
        up = un
    style_ws(ws4, 9, {c: "0.00" for c in range(2, 10)})
    os.makedirs("docs/geldpolitik_entwurf", exist_ok=True); wb.save(OUT); print("SAVED:", OUT); _write_en_copy()
if __name__ == "__main__": main()

def _write_en_copy():
    src = OUT
    dst = "static/downloads/documentation_monetary_policy_en.xlsx"
    if not os.path.exists(src):
        return
    wb = openpyxl.load_workbook(src)
    sheet_map = {
        "1_Amtliche_Quellen": "1_Official_Sources",
        "1_Datenquellen": "1_Official_Sources",
        "2_Transmission_Quartale": "2_Transmission_Quarterly",
        "2_Quartalsdaten": "2_Transmission_Quarterly",
        "3_Jahreswerte_EWU": "3_Annual_Values_EA",
        "3_Jahresdaten": "3_Annual_Values_EA",
        "4_Orientierungsgroessen": "4_Orientation_Benchmarks",
    }
    for old_s, new_s in sheet_map.items():
        if old_s in wb.sheetnames:
            wb[old_s].title = new_s

    tr_map = {
        "Bezeichnung (Claus Köhler)": "Indicator (Claus Köhler)",
        "Werte": "Observations",
        "Stand": "As_of",
        "Mindestreservesoll": "Minimum reserve requirements",
        "Netto-Auslandsaktiva": "Net foreign assets",
        "Banknotenumlauf": "Banknotes in circulation",
        "Einlagen Zentralstaaten": "Central government deposits",
        "Sonstige Faktoren (netto)": "Other autonomous factors (net)",
        "Hauptrefinanzierung": "Main refinancing operations (MRO)",
        "Längerfr. Refinanzierung": "Longer-term refinancing operations (LTRO)",
        "Kauf von Wertpapieren": "Outright holdings of securities",
        "SpitzenrefFazilität": "Marginal lending facility",
        "Einlagenfazilität": "Deposit facility",
        "Girokonten Kreditinstitute": "Current accounts of credit institutions",
        "MFI Aktiva insgesamt": "Total MFI assets",
        "Sachanlagen": "Fixed assets",
        "Sonstige Aktiva": "Remaining assets",
        "M3 Zuwachsrate gg. Vj.": "M3 annual growth rate",
        "Leitzins (MRO)": "Main refinancing rate (MRO)",
        "SpitzenrefFazilität Zins": "Marginal lending facility rate",
        "Einlagenfazilität Zins": "Deposit facility rate",
        "Tagesgeld EONIA": "Overnight rate EONIA",
        "Tagesgeld €STR": "Overnight rate €STR",
        "BIP nominal (EWU)": "Nominal GDP (Euro area)",
        "BIP real (EWU)": "Real GDP (Euro area)",
        "Erwerbstätige (EWU)": "Employment (Euro area)",
        "Arbeitsproduktivität": "Labor productivity",
        "Erwerbslose (EWU)": "Unemployed persons (Euro area)",
        "Erwerbslosenquote (EWU)": "Unemployment rate (Euro area)",
        "Quartal": "Quarter",
        "MindResSoll": "Min_Reserve_Req",
        "Netto_Auslandsaktiva": "Net_Foreign_Assets",
        "Banknotenumlauf": "Banknotes_Circ",
        "Einlagen_Zentralstaaten": "Central_Gov_Deposits",
        "Sonstige_Faktoren": "Other_Factors_Net",
        "Marktfaktoren_insg": "Autonomous_Factors_Total",
        "HauptrefGeschaefte": "Main_Refinancing_Ops",
        "Laengerfr_Refinanzierung": "Longer_Term_Refinancing",
        "Kauf_Wertpapiere": "Securities_Holdings",
        "SpitzenrefFazilitaet": "Marginal_Lending_Fac",
        "Einlagenfazilitaet": "Deposit_Facility",
        "Liquiditaetspolitik_insg": "Liquidity_Policy_Total",
        "Liquiditaetssaldo_Entstehung": "Liquidity_Balance_Supply",
        "Liquiditaetseffekt": "Liquidity_Effect",
        "Girokonten_KI": "Current_Accounts_CI",
        "Liquiditaetssaldo_Verwendung": "Liquidity_Balance_Use",
        "Bilanzprobe_Diff": "Balance_Check_Diff",
        "Ueberschussreserve": "Excess_Reserves",
        "MFI_Aktiva_insg": "MFI_Assets_Total",
        "Sachanlagen": "Fixed_Assets",
        "Sonstige_Aktiva": "Remaining_Assets",
        "Kredite_Mittelbereitstellung": "Credit_Financing_Provided",
        "g_Liquiditaet_Entst_pct": "g_Liquidity_Supply_pct",
        "g_Liquiditaet_Verw_pct": "g_Liquidity_Use_pct",
        "Tagesgeld_pct": "Overnight_Rate_pct",
        "g_Tagesgeld_pct": "g_Overnight_Rate_pct",
        "Zinselastizitaet_Liq": "Interest_Elasticity_Liq",
        "g_Kredite_pct": "g_Credit_pct",
        "Kreditelastizitaet_Zins": "Credit_Elasticity_Rate",
        "BIP_nom_Mio_EUR": "Nominal_GDP_Mio_EUR",
        "g_BIP_nom_pct": "g_Nominal_GDP_pct",
        "Finanzierungsrelation": "Financing_Relation",
        "BIP_Elastizitaet_Kredite": "GDP_Elasticity_Credit",
        "BIP_real_Mio_EUR": "Real_GDP_Mio_EUR",
        "g_BIP_real_pct": "g_Real_GDP_pct",
        "BIP_Deflator_pct": "GDP_Deflator_pct",
        "Preiselastizitaet_Zins": "Price_Elasticity_Rate",
        "RealBIP_Elastizitaet_Zins": "RealGDP_Elasticity_Rate",
        "Umlaufgeschwindigkeit": "Velocity_of_Money",
        "Erwerbslose_Tsd": "Unemployed_Thsd",
        "Erwerbstaetige_Tsd": "Employed_Thsd",
        "Arbeitsprod_Index": "Labor_Prod_Index",
        "Prodpot_Index": "Potential_Output_Index",
        "g_Prodpot_pct": "g_Potential_Output_pct",
        "Angem_Wachstum_Diff": "Appropriate_Growth_Diff",
        "Erwerbslosenquote_pct": "Unemployment_Rate_pct",
        "Jahr": "Year",
        "Kredite_Mio_EUR": "Credit_Mio_EUR",
        "ALQ_pct": "UR_pct",
        "Zieljahr": "Target_Year",
        "ALQ_Start_pct": "UR_Start_pct",
        "ALQ_Ziel_pct": "UR_Target_pct",
        "Potenzialwachstum_pct": "Potential_Growth_pct",
        "Notw_reales_BIP_pct": "Required_Real_GDP_pct",
        "Unverm_Preissteigerung_pct": "Unavoidable_Inflation_pct",
        "Angem_nom_BIP_pct": "Appropriate_Nom_GDP_pct",
        "Finanzierungsrel_5J_pct": "Financing_Rel_5Yr_pct",
        "Orientierungsgroesse_Kredite_pct": "Credit_Benchmark_pct",
    }
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value in tr_map:
                    cell.value = tr_map[cell.value]
    os.makedirs("static/downloads", exist_ok=True); wb.save(dst)
    os.makedirs("static/geldpolitik", exist_ok=True); wb.save("static/geldpolitik/documentation_monetary_policy_en.xlsx")
