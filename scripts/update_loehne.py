import argparse
import csv
import io
import json
import os
import re
import sys
import time
import zipfile
from datetime import datetime

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from openpyxl import Workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from chart_layout import (
    PNG_BOTTOM, PNG_TOP, FOOTER_Y, HTML_MARGIN_BOTTOM, HTML_FOOTER_Y,
    RESPONSIVE_XAXIS_JS, compact_period_label, fmt_num_1, add_png_footer,
    legend_kwargs,
)
from excel_doc_utils import (
    pp_excel_title, pp_excel_section, pp_excel_formula_section,
    pp_excel_stand,
)

CACHE_PATH = os.path.join(ROOT, "data", "cache", "loehne_serien.csv")
OUT_DIR = os.path.join(ROOT, "static", "loehne")
DOWN_DIR = os.path.join(ROOT, "static", "downloads")
G_BASE = "https://www-genesis.destatis.de/genesisWS/rest/2020/data"
D_USER = os.environ.get("DESTATIS_USER", "")
D_PASS = os.environ.get("DESTATIS_PASS", "")
DESTATIS_TABLES = ["81000-0032", "61111-0001", "62221-0001"]

NAVY = "#1B3A6B"
TEAL = "#0E7490"
AMBER = "#D97706"
GREEN = "#059669"
RED = "#DC2626"
SLATE = "#64748B"
VIOLET = "#7C3AED"

TXT = {
    "de": {
        "comma": True,
        "date_fmt": "%d.%m.%Y",
        "src": "Quelle: Statistisches Bundesamt (Destatis), eigene Berechnungen | Stand: ",
        "src_short": "Quelle: Statistisches Bundesamt (Destatis), eigene Berechnungen | Stand: ",
        "sfx": "",
        "gap": "",
        "annual": "Jahreswerte",
        "quarter": "Quartalswerte",
        "trennung": "Jahreswerte | jüngste 8 Quartale",
        "c1_t": "Nominale Stundenlöhne und Verteilungsspielraum",
        "c1_s": "Veränderung gegenüber dem Vorjahr in % | Jahreswerte ab 1992, rechts die jüngsten 8 Quartale",
        "c1_l": ["Arbeitnehmerentgelt je Stunde", "Verteilungsspielraum (VPI)", "Stabilitätsorientierter Verteilungsspielraum (2 %)"],
        "c1_e": "Die nominalen Stundenlöhne steigen im Schnitt um die Summe aus Produktivitätsfortschritt und Inflation. Der stabilitätsorientierte Verteilungsspielraum unterstellt statt der tatsächlichen Inflation das 2-%-Ziel der EZB.",
        "c2_t": "Ausschöpfung des Verteilungsspielraums",
        "c2_s": "Abweichung der Lohnentwicklung vom Verteilungsspielraum in Prozentpunkten | Jahreswerte ab 1992, rechts die jüngsten 8 Quartale",
        "c2_l": ["Lohnlücke gegenüber VPI-Spielraum", "Lohnlücke gegenüber 2-%-Ziel"],
        "c2_e": "Positive Werte zeigen, dass die Löhne stärker gestiegen sind als der kosten- und preisneutrale Spielraum. Negative Werte bedeuten einen Nachholbedarf der Löhne.",
        "c3_t": "Kumulierter Rückstand der Lohnentwicklung",
        "c3_s": "Index der Stundenlöhne und des Verteilungsspielraums | links 1991 = 100, rechts EWU-Start 1999 = 100",
        "c3_l": ["Stundenlöhne (1991 = 100)", "Verteilungsspielraum (1991 = 100)", "Stundenlöhne (1999 = 100)", "Verteilungsspielraum (1999 = 100)"],
        "c3_e": "Bleibt die Lohnentwicklung hinter dem Verteilungsspielraum zurück, verliert die Kaufkraft der Arbeitnehmer gegenüber der Produktivität. Die Darstellung ab 1999 grenzt den Vergleich an den Beginn der Währungsunion ab.",
        "c4_t": "Stundenlöhne und private Konsumausgaben",
        "c4_s": "Veränderung gegenüber dem Vorjahr in % | Jahreswerte ab 1992, rechts die jüngsten 8 Quartale",
        "c4_l": ["Arbeitnehmerentgelt je Stunde", "Private Konsumausgaben"],
        "c4_e": "Lohn- und Konsumentwicklung laufen weitgehend gleich. In den Pandemiejahren 2020 und 2021 weichen sie vorübergehend deutlich auseinander.",
        "c5_t": "Reale Arbeitnehmerentgelte je Stunde",
        "c5_s": "Index 2019 = 100 | nominales Arbeitnehmerentgelt je Stunde, deflationiert mit dem VPI",
        "c5_l": ["Reales Arbeitnehmerentgelt je Stunde"],
        "c5_e": "Reale Stundenlöhne zeigen die Kaufkraft der Arbeitnehmer. Sie steigen, wenn die Nominallöhne schneller wachsen als die Verbraucherpreise.",
        "c6_t": "Gesetzlicher Mindestlohn nominal und real",
        "c6_s": "Ab 2015 | links Euro je Stunde, rechts Index 2015 = 100 (real, deflationiert mit dem VPI)",
        "c6_l": ["Mindestlohn nominal (EUR je Stunde)", "Mindestlohn real (2015 = 100)"],
        "c6_e": "Der gesetzliche Mindestlohn ist seit 2015 mehrfach angehoben worden. Real, also um die Teuerung bereinigt, blieb er zeitweise hinter der nominalen Entwicklung zurück.",
        "c7_t": "Reale Tarifverdienste je Stunde",
        "c7_s": "Index 2019 = 100 | tariflicher Stundenverdienst, deflationiert mit dem VPI",
        "c7_l": ["Reale Tarifverdienste je Stunde"],
        "c7_e": "Tarifverdienste erfassen die in Tarifverträgen vereinbarten Entgelte. Bereinigt um die Inflation zeigt sich die tatsächliche Kaufkraftentwicklung.",
        "c8_t": "Verwendungsanteile am nominalen BIP",
        "c8_s": "Anteil am nominalen Bruttoinlandsprodukt in % | Jahreswerte ab 1991, rechts die jüngsten 8 Quartale",
        "c8_l": ["Private Konsumausgaben", "Exporte", "Importe", "Bruttoanlageinvestitionen", "Ausrüstungsinvestitionen"],
        "c8_e": "Die Verwendungsstruktur zeigt, wie das Einkommen im Inland auf Konsum, Investitionen und den Außenhandel verteilt wird. Importe gehen als Abzug in die Gesamtrechnung ein.",
        "c9_t": "Gesamtwirtschaftliche Entwicklung im Vergleich",
        "c9_s": "Index 1991 = 100 | nominale Werte | Jahreswerte ab 1991, rechts die jüngsten 8 Quartale",
        "c9_l": ["Exporte", "Arbeitnehmerentgelte", "Private Konsumausgaben", "Bruttoanlageinvestitionen"],
        "c9_e": "Der Vergleich zeigt, wie sich Exporte, Einkommen der Arbeitnehmer, Konsum und Investitionen seit 1991 relativ zueinander entwickelt haben.",
        "pand": "Pandemie 2020/2021",
        "eur": "EUR je Stunde",
        "idx": "Index",
        "pct": "%",
        "pp": "Prozentpunkte",
    },
    "en": {
        "comma": False,
        "date_fmt": "%Y-%m-%d",
        "src": "Source: Federal Statistical Office (Destatis), own calculations | As of: ",
        "src_short": "Source: Federal Statistical Office (Destatis), own calculations | As of: ",
        "sfx": "_en",
        "gap": "",
        "annual": "Annual values",
        "quarter": "Quarterly values",
        "trennung": "Annual values | latest 8 quarters",
        "c1_t": "Nominal Hourly Wages and Scope for Distribution",
        "c1_s": "Year-on-year change in % | annual values from 1992, latest 8 quarters on the right",
        "c1_l": ["Compensation per hour", "Scope for distribution (CPI)", "Stability-oriented scope (2% target)"],
        "c1_e": "Nominal hourly wages tend to rise by productivity growth plus inflation. The stability-oriented scope uses the ECB's 2% target instead of actual inflation.",
        "c2_t": "Utilisation of the Scope for Distribution",
        "c2_s": "Deviation of wage growth from the scope for distribution in percentage points | annual values from 1992, latest 8 quarters on the right",
        "c2_l": ["Wage gap vs. CPI-based scope", "Wage gap vs. 2% target"],
        "c2_e": "Positive values mean wages grew faster than the cost- and price-neutral scope; negative values indicate a need for wages to catch up.",
        "c3_t": "Cumulative Wage Shortfall",
        "c3_s": "Index of hourly wages and scope for distribution | 1991 = 100 on the left, EMU start 1999 = 100 on the right",
        "c3_l": ["Hourly wages (1991 = 100)", "Scope for distribution (1991 = 100)", "Hourly wages (1999 = 100)", "Scope for distribution (1999 = 100)"],
        "c3_e": "If wage growth lags the scope for distribution, employees' purchasing power falls behind productivity. The comparison from 1999 marks the start of monetary union.",
        "c4_t": "Hourly Wages and Private Consumption",
        "c4_s": "Year-on-year change in % | annual values from 1992, latest 8 quarters on the right",
        "c4_l": ["Compensation per hour", "Private consumption expenditure"],
        "c4_e": "Wage and consumption growth largely move together. During the pandemic years 2020 and 2021 they temporarily diverged markedly.",
        "c5_t": "Real Compensation per Hour",
        "c5_s": "Index 2019 = 100 | nominal hourly compensation deflated by the CPI",
        "c5_l": ["Real compensation per hour"],
        "c5_e": "Real hourly wages show employees' purchasing power. They rise when nominal wages grow faster than consumer prices.",
        "c6_t": "Statutory Minimum Wage, Nominal and Real",
        "c6_s": "From 2015 | left: EUR per hour, right: index 2015 = 100 (real, deflated by the CPI)",
        "c6_l": ["Minimum wage nominal (EUR per hour)", "Minimum wage real (2015 = 100)"],
        "c6_e": "The statutory minimum wage has been raised several times since 2015. In real terms, adjusted for inflation, it lagged the nominal increases at times.",
        "c7_t": "Real Negotiated Wages per Hour",
        "c7_s": "Index 2019 = 100 | negotiated hourly wages deflated by the CPI",
        "c7_l": ["Real negotiated wages per hour"],
        "c7_e": "Negotiated wages record the pay agreed in collective agreements. Adjusted for inflation they show the actual purchasing power trend.",
        "c8_t": "Expenditure Shares of Nominal GDP",
        "c8_s": "Share of nominal GDP in % | annual values from 1991, latest 8 quarters on the right",
        "c8_l": ["Private consumption", "Exports", "Imports", "Gross fixed capital formation", "Equipment investment"],
        "c8_e": "The expenditure structure shows how income is split between consumption, investment and foreign trade. Imports enter the accounts as a deduction.",
        "c9_t": "Overall Economic Development in Comparison",
        "c9_s": "Index 1991 = 100 | nominal values | annual values from 1991, latest 8 quarters on the right",
        "c9_l": ["Exports", "Compensation of employees", "Private consumption", "Gross fixed capital formation"],
        "c9_e": "The comparison shows how exports, employees' income, consumption and investment have developed relative to one another since 1991.",
        "pand": "Pandemic 2020/2021",
        "eur": "EUR per hour",
        "idx": "Index",
        "pct": "%",
        "pp": "percentage points",
    },
}


def _extract_payload(resp):
    if resp.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            return zf.read(next(n for n in zf.namelist() if n.endswith(".csv"))).decode("utf-8", errors="replace")
    return resp.text


def get_destatis(table, startyear="1991"):
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER oder DESTATIS_PASS fehlt.")
    headers = {"username": D_USER, "password": D_PASS, "Content-Type": "application/x-www-form-urlencoded"}
    data = {"name": table, "area": "all", "compress": "false", "format": "ffcsv", "language": "de", "startyear": startyear}
    r = requests.post(f"{G_BASE}/tablefile", headers=headers, data=data, timeout=90)
    r.raise_for_status()
    raw = _extract_payload(r)
    if raw.lstrip().startswith("{"):
        job = requests.post(f"{G_BASE}/tablefile", headers=headers, data={**data, "job": "true"}, timeout=90)
        match = re.search(r"([0-9A-Z\-]+_[0-9]+)", str(job.json().get("Status", {}).get("Content", "")))
        if not match:
            raise RuntimeError(f"Destatis-Job-ID nicht gefunden für {table}")
        raw = ""
        for _ in range(36):
            time.sleep(2.5)
            txt = _extract_payload(requests.post(
                f"{G_BASE}/resultfile", headers=headers,
                data={"name": match.group(1), "area": "all", "compress": "false", "language": "de"}, timeout=90,
            ))
            if not txt.lstrip().startswith("{"):
                raw = txt
                break
        if not raw:
            raise RuntimeError(f"Destatis-Job für {table} nicht rechtzeitig fertig.")
    rows = [row for row in csv.reader(io.StringIO(raw), delimiter=";", quotechar='"') if len(row) >= 5]
    header = [str(h).strip() for h in rows.pop(0)]
    return pd.DataFrame([row[:len(header)] for row in rows if len(row) >= len(header)], columns=header)


def load_cache():
    if not os.path.isfile(CACHE_PATH):
        raise FileNotFoundError(f"Lohn-Cache fehlt: {CACHE_PATH}")
    df = pd.read_csv(CACHE_PATH, sep=";", dtype={"period": str, "series": str})
    out = {}
    for period, group in df.groupby("period"):
        out[str(period)] = dict(zip(group["series"], [float(v) for v in group["value"]]))
    return out


def fetch_live_tables():
    tables = {}
    for table in DESTATIS_TABLES:
        try:
            tables[table] = get_destatis(table)
        except Exception as exc:
            print(f"[WARN] Destatis {table} nicht abrufbar: {exc}")
    return tables


def series_value(cache, period, key, default=np.nan):
    return float(cache.get(str(period), {}).get(key, default))


def years(cache):
    return sorted(int(p) for p in cache if re.fullmatch(r"\d{4}", p))


def quarters(cache, n=8):
    qs = sorted(p for p in cache if re.fullmatch(r"\d{4}-Q[1-4]", p))
    return qs[-n:]


def axis(annual_years, qtrs):
    labels = [str(y) for y in annual_years] + [""] + [compact_period_label(q, "de") for q in qtrs]
    return labels, len(annual_years)


def yoy(series, periods):
    out = []
    for i, period in enumerate(periods):
        if not period:
            out.append(np.nan)
            continue
        prior = str(int(period[:4]) - 1) + period[4:]
        if i > 0 and re.fullmatch(r"\d{4}", period) and prior in series:
            out.append((series[period] / series[prior] - 1.0) * 100.0)
        elif i > 0 and re.fullmatch(r"\d{4}-Q[1-4]", period) and prior in series:
            out.append((series[period] / series[prior] - 1.0) * 100.0)
        else:
            out.append(np.nan)
    return np.array(out, dtype=float)


def build_series(cache, qtrs):
    annual_years = years(cache)
    q_comp = {}
    q_prod = {}
    q_cons_growth = {}
    all_tariff_q = sorted(p for p in cache if re.fullmatch(r"\d{4}-Q[1-4]", p) and "q_tariff" in cache[p])
    last_tariff = series_value(cache, all_tariff_q[-1], "q_tariff", np.nan) if all_tariff_q else np.nan
    for q in qtrs:
        year = q[:4]
        tq = series_value(cache, q, "q_tariff", np.nan)
        if not np.isfinite(tq):
            tq = last_tariff
        base = [series_value(cache, f"{year}-Q{i}", "q_tariff", np.nan) for i in range(1, 5)]
        base = [v if np.isfinite(v) else last_tariff for v in base]
        base = [v for v in base if np.isfinite(v)]
        comp_base = series_value(cache, year, "comp_hour", np.nan)
        if not np.isfinite(comp_base):
            comp_years = [y for y in years(cache) if np.isfinite(series_value(cache, y, "comp_hour", np.nan))]
            comp_base = series_value(cache, max(comp_years), "comp_hour", np.nan) if comp_years else np.nan
        if np.isfinite(tq) and base and np.isfinite(comp_base):
            q_comp[q] = comp_base * tq / float(np.mean(base))
        prod_now, prod_prev = series_value(cache, year, "prod_hour", np.nan), series_value(cache, int(year) - 1, "prod_hour", np.nan)
        q_prod[q] = (prod_now / prod_prev - 1.0) * 100.0 if np.isfinite(prod_now) and np.isfinite(prod_prev) and prod_prev else np.nan
        prev = f"{int(year) - 1}-Q{q[-1]}"
        cq, cp = series_value(cache, q, "q_cons"), series_value(cache, prev, "q_cons")
        if np.isfinite(cq) and np.isfinite(cp) and cp:
            q_cons_growth[q] = (cq / cp - 1.0) * 100.0

    comp, cons, gdp = {}, {}, {}
    for y in annual_years:
        comp[str(y)] = series_value(cache, y, "comp_hour")
        cons[str(y)] = series_value(cache, y, "cons")
        gdp[str(y)] = series_value(cache, y, "gdp_nom")
    comp.update({q: v for q, v in q_comp.items() if np.isfinite(v)})
    cons.update({q: series_value(cache, q, "q_cons") for q in qtrs})
    gdp.update({q: series_value(cache, q, "q_gdp_nom") for q in qtrs})

    return {
        "comp": comp, "cons": cons, "gdp": gdp, "prod": q_prod,
        "q_comp_growth": q_comp, "q_cons_growth": q_cons_growth,
        "q_infl": {q: (series_value(cache, q, "q_cpi_rate") if np.isfinite(series_value(cache, q, "q_cpi_rate", np.nan))
                       else series_value(cache, q[:4], "cpi_rate", np.nan)) for q in qtrs},
        "infl": {str(y): series_value(cache, y, "cpi_rate") for y in annual_years},
        "tariff": {str(y): series_value(cache, y, "tariff") for y in annual_years},
        "q_tariff": {q: series_value(cache, q, "q_tariff") for q in qtrs},
        "minwage": {str(y): series_value(cache, y, "minwage") for y in annual_years},
    }


def combined(values, annual_years, qtrs):
    arr = [values.get(str(y), np.nan) for y in annual_years] + [np.nan]
    arr += [values.get(q, np.nan) for q in qtrs]
    return np.array(arr, dtype=float)


def build_charts(cache, s):
    years_all = [y for y in years(cache) if y >= 1992 and np.isfinite(series_value(cache, y, "comp_hour"))]
    qtrs = quarters(cache)
    qset = set(qtrs)
    periods = [str(y) for y in years_all] + [""] + qtrs

    prod_growth = {}
    for y in years_all:
        a, b = series_value(cache, y, "prod_hour", np.nan), series_value(cache, y - 1, "prod_hour", np.nan)
        prod_growth[str(y)] = (a / b - 1.0) * 100.0 if np.isfinite(a) and np.isfinite(b) and b else np.nan
    prod_growth.update(s["prod"])

    wage_growth = yoy(s["comp"], periods)
    cons_growth = yoy(s["cons"], periods)
    scope_vpi = np.array([
        (prod_growth.get(p, np.nan) if p else np.nan)
        + (s["infl"].get(p, s["q_infl"].get(p, np.nan)) if p else np.nan)
        for p in periods
    ], dtype=float)
    scope_2 = np.array([
        (prod_growth.get(p, np.nan) if p else np.nan) + 2.0 for p in periods
    ], dtype=float)

    def idx_map(values, base):
        b = values.get(str(base), np.nan)
        return {p: (v / b * 100.0 if np.isfinite(v) and np.isfinite(b) and b else np.nan) for p, v in values.items()}

    scope_map = {p: v for p, v in zip(periods, scope_vpi) if p}
    scope_map["1991"] = series_value(cache, 1991, "cpi_rate", np.nan) + 1.5
    wage_91, scope_91 = idx_map(s["comp"], 1991), idx_map(scope_map, 1991)
    wage_99, scope_99 = idx_map(s["comp"], 1999), idx_map(scope_map, 1999)
    comp_2019_real = series_value(cache, 2019, "comp_hour") / series_value(cache, 2019, "vpi")
    tariff_2019_real = series_value(cache, 2019, "tariff") / series_value(cache, 2019, "vpi")
    real_comp = {p: (v / series_value(cache, p[:4], "vpi") / comp_2019_real * 100.0 if p else np.nan)
                 for p, v in s["comp"].items()}
    real_tariff = {p: (v / series_value(cache, p[:4], "vpi") / tariff_2019_real * 100.0 if re.fullmatch(r"\d{4}", p) else np.nan) for p, v in s["tariff"].items()}
    real_tariff.update({q: (v / series_value(cache, q[:4], "vpi") / tariff_2019_real * 100.0) for q, v in s["q_tariff"].items()})

    mw_years = [y for y in years_all if np.isfinite(s["minwage"].get(str(y), np.nan))]
    mw_nom = {str(y): s["minwage"][str(y)] for y in mw_years}
    mw_2015_real = s["minwage"]["2015"] / series_value(cache, 2015, "vpi")
    mw_real = {str(y): (s["minwage"][str(y)] / series_value(cache, y, "vpi") / mw_2015_real * 100.0) for y in mw_years}

    shares = {}
    for key in ("cons", "exp", "imp", "gfc", "equip"):
        vals = {}
        for p in periods:
            if not p:
                continue
            v = series_value(cache, p, "q_" + key if p in qset else key, np.nan)
            g = s["gdp"].get(p, np.nan)
            if np.isfinite(v) and np.isfinite(g) and g:
                vals[p] = v / g * 100.0
        shares[key] = vals

    index9 = {}
    for key in ("exp", "comp", "cons", "gfc"):
        vals = {}
        base = series_value(cache, 1991, "exp" if key == "exp" else key if key != "comp" else "comp_hour")
        for p in periods:
            if not p:
                continue
            v = s[key].get(p, np.nan) if key in ("comp", "cons") else series_value(cache, p, "q_exp" if p in qset else key, np.nan)
            if np.isfinite(v) and np.isfinite(base) and base:
                vals[p] = v / base * 100.0
        index9[key] = vals

    def series(label, values, color, dash="solid", width=2.1):
        return {"label": label, "values": combined(values, years_all, qtrs), "color": color, "dash": dash, "width": width}

    c1 = [
        series(TXT["de"]["c1_l"][0], {p: v for p, v in zip(periods, wage_growth) if p}, NAVY),
        series(TXT["de"]["c1_l"][1], {p: v for p, v in zip(periods, scope_vpi) if p}, TEAL, "dash"),
        series(TXT["de"]["c1_l"][2], {p: v for p, v in zip(periods, scope_2) if p}, AMBER, "dot", 1.8),
    ]
    c2 = [
        series(TXT["de"]["c2_l"][0], {p: wage_growth[i] - scope_vpi[i] for i, p in enumerate(periods) if p}, NAVY),
        series(TXT["de"]["c2_l"][1], {p: wage_growth[i] - scope_2[i] for i, p in enumerate(periods) if p}, AMBER, "dash"),
    ]
    c3 = [
        series(TXT["de"]["c3_l"][0], {p: v for p, v in wage_91.items() if p}, NAVY),
        series(TXT["de"]["c3_l"][1], {p: v for p, v in scope_91.items() if p}, TEAL, "dash"),
        series(TXT["de"]["c3_l"][2], {p: v for p, v in wage_99.items() if p}, GREEN),
        series(TXT["de"]["c3_l"][3], {p: v for p, v in scope_99.items() if p}, VIOLET, "dot"),
    ]
    c4 = [series(TXT["de"]["c4_l"][0], {p: v for p, v in zip(periods, wage_growth) if p}, NAVY),
          series(TXT["de"]["c4_l"][1], {p: v for p, v in zip(periods, cons_growth) if p}, TEAL)]
    c5 = [series(TXT["de"]["c5_l"][0], real_comp, NAVY)]
    c6 = [series(TXT["de"]["c6_l"][0], mw_nom, NAVY), series(TXT["de"]["c6_l"][1], mw_real, TEAL)]
    c7 = [series(TXT["de"]["c7_l"][0], real_tariff, GREEN)]
    c8 = [series(TXT["de"]["c8_l"][i], shares[k], c) for i, (k, c) in enumerate(zip(("cons", "exp", "imp", "gfc", "equip"), (NAVY, TEAL, RED, GREEN, VIOLET)))]
    c9 = [series(TXT["de"]["c9_l"][i], index9[k], c) for i, (k, c) in enumerate(zip(("exp", "comp", "cons", "gfc"), (NAVY, TEAL, GREEN, AMBER)))]

    return [
        {"key": "01_nominale_stundenloehne", "series": c1, "ncol": 3, "hline": 0.0, "shade": [(2020, 2020), (2021, 2021)]},
        {"key": "02_verteilungsspielraum_luecke", "series": c2, "ncol": 2, "hline": 0.0},
        {"key": "03_kumulierter_rueckstand", "series": c3, "ncol": 2, "vline": 1999},
        {"key": "04_stundenloehne_konsum", "series": c4, "ncol": 2, "hline": 0.0, "shade": [(2020, 2020), (2021, 2021)]},
        {"key": "05_reale_arbeitnehmerentgelte", "series": c5, "ncol": 1},
        {"key": "06_mindestlohn", "series": c6, "ncol": 2, "annual_only": True, "start_year": 2015, "secondary": 1},
        {"key": "07_reale_tarifverdienste", "series": c7, "ncol": 1},
        {"key": "08_verwendungsanteile", "series": c8, "ncol": 3},
        {"key": "09_gesamtwirtschaftlicher_vergleich", "series": c9, "ncol": 2},
    ], periods, years_all, qtrs


def plot_labels(periods, lang, gap_at):
    labels = [compact_period_label(p, lang) if re.fullmatch(r"\d{4}-Q[1-4]", p) else str(p) if p else TXT[lang]["gap"]
              for p in periods]
    if gap_at is not None:
        labels[gap_at] = TXT[lang]["gap"]
    return labels


def mpl_linestyle(style):
    return {"solid": "-", "dash": "--", "dot": ":"}.get(style, "-")


def render(chart, cfg, lang, now_str, periods, years_all, qtrs):
    t = TXT[lang]
    no = cfg["no"]
    key_t, key_s, key_l = f"c{no}_t", f"c{no}_s", f"c{no}_l"
    title_main, title_sub = t[key_t], t[key_s]
    series = []
    for i, item in enumerate(chart["series"]):
        item = dict(item)
        item["label"] = t[key_l][i]
        series.append(item)
    annual_only = bool(chart.get("annual_only"))
    plot_periods = periods[:len(years_all)] if annual_only else periods
    if chart.get("start_year"):
        plot_periods = [p for p in plot_periods if p and int(p) >= chart["start_year"]]
    labels = plot_labels(plot_periods, lang, None if annual_only else len(years_all))
    x = np.arange(len(plot_periods))
    fig, ax = plt.subplots(figsize=(9.4, 5.4), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.95, top=PNG_TOP, bottom=PNG_BOTTOM)
    fig.text(0.09, 0.965, title_main, fontsize=11.5, fontweight="bold", color="#0F172A", va="top")
    fig.text(0.09, 0.905, title_sub, fontsize=7.8, color="#475569", va="top")
    ax.set_facecolor("#F8FAFC")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    ax.tick_params(axis="y", colors="#475569", labelsize=8.6, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=7.8, length=3, color="#CBD5E1")
    comma = t["comma"]
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_num_1(v, comma)))
    if "hline" in chart:
        ax.axhline(chart["hline"], color="#64748B", linewidth=1.0, zorder=1)
    for start, end in chart.get("shade", []):
        for i, p in enumerate(plot_periods):
            if p and start <= int(p[:4]) <= end:
                ax.axvspan(i - 0.45, i + 0.45, color="#93C5FD", alpha=0.28, zorder=0)
    if "vline" in chart:
        pos = plot_periods.index(str(chart["vline"])) if str(chart["vline"]) in plot_periods else None
        if pos is not None:
            ax.axvline(pos, color="#94A3B8", linewidth=1.0, linestyle=":", zorder=2)
    gap_at = len(years_all)
    if not annual_only:
        ax.axvline(gap_at - 0.5, color="#CBD5E1", linewidth=1.2, linestyle=":", zorder=2)
    ax2 = ax.twinx() if "secondary" in chart else None
    if ax2 is not None:
        ax2.set_facecolor("none")
        ax2.tick_params(axis="y", colors=TEAL, labelsize=8.6, length=0)
        for side in ("top", "left", "bottom"):
            ax2.spines[side].set_visible(False)
        ax2.spines["right"].set_color(TEAL)

    handles = []
    for si, item in enumerate(series):
        target = ax2 if ax2 is not None and si == chart["secondary"] else ax
        offset = years_all.index(chart["start_year"]) if chart.get("start_year") else 0
        values = np.asarray(item["values"][offset:offset + len(plot_periods)], dtype=float)
        line, = target.plot(x, values, color=item["color"], lw=item["width"], linestyle=mpl_linestyle(item["dash"]),
                            label=item["label"], zorder=3)
        handles.append(line)
        finite = np.where(np.isfinite(values))[0]
        if len(finite):
            last = finite[-1]
            target.scatter([x[last]], [values[last]], color=item["color"], s=16, zorder=5)
            target.text(x[last] + 1.5, values[last], fmt_num_1(values[last], comma), fontsize=7.2,
                        fontweight="bold", color=item["color"], va="center", ha="left", zorder=6)
        if annual_only:
            ticks = list(range(0, len(plot_periods), 2))
        else:
            ticks = list(range(0, gap_at, max(1, len(years_all) // 10))) + list(range(gap_at + 1, len(plot_periods), 2))
        ax.set_xticks(ticks)
        ax.set_xticklabels([labels[i] for i in ticks], rotation=0 if annual_only else 45,
                           ha="center" if annual_only else "right")
    ax.set_xlim(-1.5, len(plot_periods) + 5)
    ax.legend(handles=handles, **legend_kwargs(ncol=chart.get("ncol", 2), fontsize=7.2))
    add_png_footer(fig, t["src"], now_str)
    png = os.path.join(OUT_DIR, f"{chart['key']}{t['sfx']}.png")
    fig.savefig(png, dpi=300)
    plt.close(fig)

    fp = go.Figure()
    for i, item in enumerate(series):
        offset = years_all.index(chart["start_year"]) if chart.get("start_year") else 0
        values = np.asarray(item["values"][offset:offset + len(plot_periods)], dtype=float)
        dash = {"solid": None, "dash": "dash", "dot": "dot"}.get(item["dash"])
        custom = [fmt_num_1(v, comma) if np.isfinite(v) else "" for v in values]
        fp.add_trace(go.Scatter(
            x=labels, y=[float(v) if np.isfinite(v) else None for v in values],
            name=item["label"], mode="lines", connectgaps=False, customdata=custom,
            yaxis="y2" if "secondary" in chart and i == chart["secondary"] else "y",
            line={"color": item["color"], "width": item["width"] + 0.2, "dash": dash},
            hovertemplate=f"{item['label']}: <b>%{{customdata}}</b><extra></extra>",
        ))
    if "hline" in chart:
        fp.add_hline(y=chart["hline"], line_color="#64748B", line_width=1.0)
    if not annual_only:
        fp.add_vline(x=labels[gap_at], line_color="#CBD5E1", line_width=1.2, line_dash="dot")
    fp.update_layout(
        title={"text": f"<b>{title_main}</b><br><span style='font-size:11.5px;color:#475569;'>{title_sub}</span>",
               "x": 0.03, "y": 0.96, "yanchor": "top", "font": {"size": 15, "color": "#0F172A"}},
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
        hoverlabel={"bgcolor": "white", "bordercolor": "#CBD5E1", "font": {"size": 10.5}, "namelength": 0},
        legend={"orientation": "h", "x": 0, "y": 1.01, "xanchor": "left", "yanchor": "bottom",
                "bgcolor": "rgba(255,255,255,0)", "font": {"size": 9.8, "color": "#1E293B"}},
        margin={"l": 52, "r": 24, "t": 120, "b": HTML_MARGIN_BOTTOM}, height=465,
        separators=",." if comma else ".,",
        annotations=[
            {"text": f"{t['src']}{now_str}", "x": 0.0, "y": HTML_FOOTER_Y, "xref": "paper", "yref": "paper",
             "showarrow": False, "font": {"size": 10, "color": "#64748B"}, "xanchor": "left", "align": "left"},
            {"text": "T.H.", "x": 1.0, "y": HTML_FOOTER_Y, "xref": "paper", "yref": "paper",
             "showarrow": False, "font": {"size": 10.5, "color": "#94A3B8"}, "xanchor": "right"},
        ],
    )
    fp.update_xaxes(type="category", fixedrange=True, showgrid=False, linecolor="#94A3B8", tickangle=-45 if not chart.get("annual_only") else 0,
                    tickfont={"size": 10, "color": "#475569"})
    fp.update_yaxes(fixedrange=True, gridcolor="#E2E8F0", zeroline="hline" in chart, zerolinecolor="#64748B",
                    tickfont={"size": 10, "color": "#475569"})
    if "secondary" in chart:
        fp.update_layout(yaxis2={"overlaying": "y", "side": "right", "showgrid": False, "zeroline": False,
                                 "fixedrange": True, "tickfont": {"size": 10, "color": TEAL}})
    html = os.path.join(OUT_DIR, f"{chart['key']}{t['sfx']}.html")
    fp.write_html(html, include_plotlyjs="cdn", config={"displayModeBar": False, "responsive": True},
                  post_script=RESPONSIVE_XAXIS_JS)
    with open(html, "r", encoding="utf-8") as fh:
        text = fh.read().replace("<body>", '<body style="margin:0;padding:0;overflow:hidden;">')
    with open(html, "w", encoding="utf-8") as fh:
        fh.write(text)


def write_excel(lang, cache, s, kind):
    is_de = lang == "de"
    wb = Workbook()
    wb.properties.language = "de-DE" if is_de else "en-US"
    wb.properties.title = "Löhne – Berechnungen" if is_de else "Wages – Calculations"
    ws = wb.active
    ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
    pp_excel_title(ws, "Löhne in Deutschland – Berechnungen" if is_de else "Wages in Germany – Calculations",
                   "Berechnungen / Calculations", 4, lang)
    overview = [
        ["Bereich / Scope", "Verteilungsspielraum" if kind == "verteilung" else "Reallöhne & Nachfrage",
         "Scope", "Distribution" if kind == "verteilung" else "Real wages & demand"],
        ["Zeitraum / Period", "1991–2025 + 8 Quartale" if is_de else "1991–2025 + 8 quarters", "Period", "1991–2025 + 8 quarters"],
        ["Spielraum / Scope", "Arbeitsproduktivität je Stunde + Inflation (VPI bzw. 2-%-Ziel EZB)",
         "Scope", "Hourly labour productivity + inflation (CPI or ECB 2% target)"],
        ["Formeln / Formulas", "Alle abgeleiteten Reihen sind Excel-Formeln", "Formulas", "All derived series are Excel formulas"],
    ]
    pp_excel_section(ws, 4, "Berechnungen / Calculations" if is_de else "Calculations / Calculations",
                     ["Größe", "Beschreibung", "Item", "Description"], overview, lang)

    ws2 = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
    ws2.sheet_properties.tabColor = "059669"
    stand = pp_excel_stand()
    sources = [
        ["Destatis", "81000-0032", "VGR: BIP, Arbeitsvolumen, Arbeitnehmerentgelt, Konsum, Exporte, Importe, Investitionen",
         "National accounts: GDP, hours worked, compensation, consumption, exports, imports, investment", stand],
        ["Destatis", "61111-0001", "Verbraucherpreisindex", "Consumer price index", stand],
        ["Destatis", "62221-0001", "Tarifliche Stundenverdienste", "Negotiated hourly wages", stand],
        ["Destatis", "VGR 81000-0019/0020", "Nominale Verwendungsreihen ab 2018", "Nominal expenditure series from 2018", stand],
    ]
    pp_excel_section(ws2, 4, "Quellen / Sources", ["Herausgeber", "Tabelle", "Beschreibung (DE)", "Description (EN)", "Stand"],
                     sources, lang)

    ws3 = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
    ws3.sheet_properties.tabColor = "0284C7"
    years_all = [y for y in years(cache) if y >= (2015 if kind == "nachfrage" else 1991)]
    headers = ["Jahr", "Stundenlohn", "VPI", "Produktivität", "Tarif", "Konsum", "BIP", "Exporte", "Importe", "Anlageinv.", "Ausrüstung"]
    if not is_de:
        headers = ["Year", "Hourly wage", "CPI", "Productivity", "Negotiated", "Consumption", "GDP", "Exports", "Imports", "GFCF", "Equipment"]
    rows = []
    for y in years_all:
        rows.append([y] + [series_value(cache, y, k) for k in
                           ("comp_hour", "vpi", "prod_hour", "tariff", "cons", "gdp_nom", "exp", "imp", "gfc", "equip")])
    row = pp_excel_section(ws3, 4, "Ausgangsdaten / Source data", headers, rows, lang, decimals=2)
    formula_headers = ["Jahr", "Lohnzuwachs %", "Produktivität %", "Inflation %", "Spielraum %", "Lohnlücke Ppkt."] if is_de else \
                      ["Year", "Wage growth %", "Productivity %", "Inflation %", "Scope %", "Wage gap pp"]
    frows = []
    for i, y in enumerate(years_all):
        sr, fr = 6 + i, row + 2 + i
        if i == 0:
            frows.append([y, "", "", "", "", ""])
        else:
            frows.append([
                y,
                f"=(B{sr+1}/B{sr}-1)*100",
                f"=(D{sr+1}/D{sr}-1)*100",
                f"=(C{sr+1}/C{sr}-1)*100",
                f"=C{fr}+D{fr}",
                f"=B{fr}-E{fr}",
            ])
    pp_excel_formula_section(ws3, row, "Formeln / Formulas", formula_headers, frows, lang, decimals=2)
    name = "dokumentation_loehne_verteilung_de.xlsx" if kind == "verteilung" and is_de else \
           "documentation_wages_distribution_en.xlsx" if kind == "verteilung" else \
           "dokumentation_loehne_nachfrage_de.xlsx" if is_de else "documentation_wages_demand_en.xlsx"
    wb.save(os.path.join(DOWN_DIR, name))
    print(f"Excel-Dokumentation erstellt: static/downloads/{name}")


def main(cache=False):
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(DOWN_DIR, exist_ok=True)
    if not cache and D_USER and D_PASS:
        fetch_live_tables()
    data = load_cache()
    s = build_series(data, quarters(data))
    charts, periods, years_all, qtrs = build_charts(data, s)
    now = datetime.now().strftime("%d.%m.%Y")
    configs = {}
    for no, chart in enumerate(charts, 1):
        configs[chart["key"]] = {"no": no}
        for lang in ("de", "en"):
            render(chart, {"no": no}, lang, now, periods, years_all, qtrs)
    for lang in ("de", "en"):
        write_excel(lang, data, s, "verteilung")
        write_excel(lang, data, s, "nachfrage")
    print(f"[OK] Löhne: {len(charts)} Grafiken x DE/EN x PNG/HTML erzeugt.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="store_true", help="nur lokale Caches verwenden")
    args = parser.parse_args()
    main(cache=args.cache)
