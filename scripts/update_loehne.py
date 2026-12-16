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
import matplotlib.patches as mpatches
import plotly.graph_objects as go
import requests
from openpyxl import Workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from chart_style import (
    PNG_LEGEND_FONTSIZE, HTML_MARGIN_BOTTOM,
    RESPONSIVE_XAXIS_JS, compact_period_label, fmt_num_1, apply_standard_layout,
)
from excel_doc_utils import (
    pp_excel_title, pp_excel_section, pp_excel_formula_section,
    pp_recession_sources, pp_excel_stand,
)

CACHE_PATH = os.path.join(ROOT, "data", "cache", "loehne_serien.csv")
RECESSION_CACHE_PATH = os.path.join(ROOT, "data", "cache", "produktionspotenzial_snapshot.json")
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

SVR_PHASES = [
    ("2008-04", "2009-06"),
    ("2012-10", "2013-03"),
    ("2020-02", "2020-04"),
    ("2022-10", "2025-12"),
]
GAP_SLOTS = 1

TXT = {
    "de": {
        "comma": True,
        "date_fmt": "%d.%m.%Y",
        "src": "Quelle: Statistisches Bundesamt (Destatis), eigene Berechnungen | Stand: ",
        "src_mw": "Quelle: Statistisches Bundesamt (Destatis), Mindestlohnkommission/BMAS, eigene Berechnungen | Stand: ",
        "sfx": "",
        "gap": "",
        "c1_t": "Löhne und Verteilungsspielraum",
        "c1_s": "Index 1991 = 100",
        "c1_l": ["Arbeitnehmerentgelt je Arbeitnehmerstunde (Inland)",
                 "Verteilungsspielraum (VPI + Arbeitsproduktivität)",
                 "Stabilitätsorientierter Verteilungsspielraum (2-%-Ziel EZB + Arbeitsproduktivität)"],
        "c1_e": "Arbeitnehmerentgelt je Stunde, Verteilungsspielraum aus VPI und Arbeitsproduktivität sowie stabilitätsorientierter Verteilungsspielraum aus 2-%-Ziel und Arbeitsproduktivität, jeweils 1991 = 100. Die auseinanderlaufenden Linien zeigen den anhaltenden Lohnrückstand.",
        "c2_t": "Ausschöpfung des Verteilungsspielraums",
        "c2_s": "Verteilungsspielraum ausgeschöpft (+) / nicht ausgeschöpft (-)",
        "c2_l": ["Lohnlücke gegenüber 2-%-Ziel-Verteilungsspielraum",
                 "Lohnlücke gegenüber VPI-Verteilungsspielraum"],
        "c2_e": "Lohnzuwachsminus des kosten- und preisneutralen Verteilungsspielraums in Prozentpunkten; negative Werte zeigen einen nicht ausgeschöpften Verteilungsspielraum. Jahreswerte ab 1992 und die vorliegenden Quartale des laufenden Jahres.",
        "c3_t": "Lohnentwicklung und Verteilungsspielraum seit Beginn der EWU",
        "c3_s": "Index 1999 = 100",
        "c3_l": ["Arbeitnehmerentgelt je Arbeitnehmerstunde (Inland)",
                 "Verteilungsspielraum (VPI + Arbeitsproduktivität)",
                 "Stabilitätsorientierter Verteilungsspielraum (2-%-Ziel EZB + Arbeitsproduktivität)"],
        "c3_e": "Dieselben drei Reihen mit Basis 1999 (Beginn der EWU). Der Abstand zwischen dem 2-%-Ziel und der tatsächlichen Teuerung belegt die lang anhaltende Inflation unter dem Ziel.",
        "c4_t": "Löhne und Konsumausgaben der privaten Haushalte",
        "c4_s": "Veränderung gegenüber dem Vorjahr in %",
        "c4_l": ["Arbeitnehmerentgelt je Stunde (Inland)",
                 "Konsumausgaben der privaten Haushalte",
                 "Reallohn (Nominallohn minus VPI-Teuerung)"],
        "c4_e": "Nominale Veränderungsraten des Arbeitnehmerentgelts je Stunde und der Konsumausgaben der privaten Haushalte laufen eng gleich; der Reallohn zeigt die Kaufkraftentwicklung. Jahreswerte ab 1992 und die vorliegenden Quartale.",
        "c5_t": "Reale Lohnentwicklung, 2019–aktuell",
        "c5_s": "Index 2019 = 100",
        "c5_l": ["Arbeitnehmerentgelt je Stunde", "Verbraucherpreisindex (VPI)", "Reallohn"],
        "c5_e": "Arbeitnehmerentgelt je Stunde, VPI und Reallohn, jeweils 2019 = 100. Nach den Kaufkraftverlusten 2021/2022 sind die realen Löhne deutlich gestiegen.",
        "c6_t": "Reale Entwicklung des gesetzlichen Mindestlohns, 2019–aktuell",
        "c6_s": "Index 2019 = 100",
        "c6_l": ["Gesetzlicher Mindestlohn je Stunde", "Verbraucherpreisindex (VPI)",
                 "Realer gesetzlicher Mindestlohn"],
        "c6_e": "Gesetzlicher Mindestlohn je Stunde, VPI und realer Mindestlohn, jeweils 2019 = 100. Für die Quartale des laufenden Jahres wird der zuletzt gültige Mindestlohnsatz fortgeschrieben.",
        "c7_t": "Reale Entwicklung der Tarifverdienste, 2019–aktuell",
        "c7_s": "Index 2019 = 100",
        "c7_l": ["Tarifverdienste ohne Sonderzahlungen",
                 "Tarifverdienste einschl. Sonderzahlungen",
                 "Verbraucherpreisindex (VPI)",
                 "Reale Tarifverdienste ohne Sonderzahlungen",
                 "Reale Tarifverdienste einschl. Sonderzahlungen"],
        "c7_e": "Tarifliche Stundenverdienste ohne und einschließlich Sonderzahlungen sowie die realen Größen, jeweils 2019 = 100. Die Reihe ohne Sonderzahlungen ist aus den Jahreswerten geglättet; die Quartalswerte einschließlich Sonderzahlungen zeigen die Saisonspitzen.",
        "c8_t": "Bedeutung von privatem Konsum, Investitionen und Exporten",
        "c8_s": "Anteil am nominalen BIP in %",
        "c8_l": ["Konsumausgaben der privaten Haushalte", "Bruttoanlageinvestitionen",
                 "Ausrüstungsinvestitionen", "Exporte", "Importe",
                 "Konsumausgaben des Staates"],
        "c8_e": "Sechs Verwendungsanteile am nominalen BIP; die Konsumausgaben des Staates werden als Residual aus der VGR-Verwendungsgleichung berechnet.",
        "c9_t": "Nominale Entwicklung: Löhne, Konsum, Investitionen, Exporte",
        "c9_s": "Index 1991 = 100",
        "c9_l": ["Arbeitnehmerentgelt je Stunde", "Konsumausgaben der privaten Haushalte",
                 "Bruttoanlageinvestitionen", "Ausrüstungsinvestitionen",
                 "Exporte", "Importe", "Konsumausgaben des Staates"],
        "c9_e": "Sieben nominale Reihen, 1991 = 100. Quartalswerte der Flussgrößen sind auf eine Jahresrate hochgerechnet (× 4), damit sie mit den Jahreswerten vergleichbar sind.",
        "c10_t": "Reale Entwicklung: Löhne, Konsum, Investitionen, Exporte",
        "c10_s": "Index 1991 = 100",
        "c10_l": ["Reales Arbeitnehmerentgelt je Stunde",
                  "Reale Konsumausgaben der privaten Haushalte",
                  "Reale Bruttoanlageinvestitionen", "Reale Ausrüstungsinvestitionen",
                  "Reale Exporte", "Reale Importe", "Reale Konsumausgaben des Staates"],
        "c10_e": "Dieselben sieben Reihen wie in Grafik 9, preisbereinigt mit dem VPI und 1991 = 100.",
        "leg_svr": "Rezession/Schwäche (SVR/BBK)",
        "leg_bip": "Reales BIP < 0 % gg. Vj.",
    },
    "en": {
        "comma": False,
        "date_fmt": "%Y-%m-%d",
        "src": "Source: Federal Statistical Office (Destatis), own calculations | As of: ",
        "src_mw": "Source: Federal Statistical Office (Destatis), Minimum Wage Commission/BMAS, own calculations | As of: ",
        "sfx": "_en",
        "gap": "",
        "c1_t": "Wages and Scope for Distribution",
        "c1_s": "Index 1991 = 100",
        "c1_l": ["Compensation of employees per hour (domestic)",
                 "Scope for distribution (CPI + labour productivity)",
                 "Stability-oriented scope (ECB 2% target + labour productivity)"],
        "c1_e": "Compensation per hour, scope for distribution based on CPI and labour productivity, and stability-oriented scope based on the ECB's 2% target and productivity, all 1991 = 100. The diverging lines show the persistent wage shortfall.",
        "c2_t": "Utilisation of the Scope for Distribution",
        "c2_s": "Scope for distribution utilised (+) / not utilised (-)",
        "c2_l": ["Wage gap vs. 2% target scope for distribution",
                 "Wage gap vs. CPI-based scope for distribution"],
        "c2_e": "Wage growth minus the cost- and price-neutral scope for distribution in percentage points; negative values indicate an unused scope for distribution. Annual values from 1992 and the available quarters of the current year.",
        "c3_t": "Wage Trends and Scope for Distribution since the Start of EMU",
        "c3_s": "Index 1999 = 100",
        "c3_l": ["Compensation of employees per hour (domestic)",
                 "Scope for distribution (CPI + labour productivity)",
                 "Stability-oriented scope (ECB 2% target + labour productivity)"],
        "c3_e": "The same three series with base 1999 (start of EMU). The distance between the 2% target and actual inflation illustrates the prolonged period of inflation below target.",
        "c4_t": "Wages and Private Household Consumption Expenditure",
        "c4_s": "Change on the previous year in %",
        "c4_l": ["Compensation per hour (domestic)",
                 "Private household consumption expenditure",
                 "Real wage (nominal wage minus CPI inflation)"],
        "c4_e": "Nominal growth rates of compensation per hour and private household consumption expenditure move closely together; the real wage shows the purchasing-power trend. Annual values from 1992 and the available quarters.",
        "c5_t": "Real Wage Trends, 2019–Present",
        "c5_s": "Index 2019 = 100",
        "c5_l": ["Compensation per hour", "Consumer price index (CPI)", "Real wage"],
        "c5_e": "Compensation per hour, CPI and real wage, all 2019 = 100. After the purchasing-power losses of 2021/2022, real wages rose markedly.",
        "c6_t": "Real Trend of the Statutory Minimum Wage, 2019–Present",
        "c6_s": "Index 2019 = 100",
        "c6_l": ["Statutory minimum wage per hour", "Consumer price index (CPI)",
                 "Real statutory minimum wage"],
        "c6_e": "Statutory minimum wage per hour, CPI and real minimum wage, all 2019 = 100. For the quarters of the current year the most recent statutory rate is carried forward.",
        "c7_t": "Real Trend of Negotiated Wages, 2019–Present",
        "c7_s": "Index 2019 = 100",
        "c7_l": ["Negotiated wages excl. special payments",
                 "Negotiated wages incl. special payments",
                 "Consumer price index (CPI)",
                 "Real negotiated wages excl. special payments",
                 "Real negotiated wages incl. special payments"],
        "c7_e": "Negotiated hourly wages excluding and including special payments and their real counterparts, all 2019 = 100. The series excluding special payments is smoothed from annual values; the quarterly figures including special payments show the seasonal peaks.",
        "c8_t": "Significance of Private Consumption, Investment and Exports",
        "c8_s": "Share of nominal GDP in %",
        "c8_l": ["Private household consumption expenditure", "Gross fixed capital formation",
                 "Equipment investment", "Exports", "Imports",
                 "Government consumption expenditure"],
        "c8_e": "Six expenditure shares of nominal GDP; government consumption is derived as a residual from the national-accounts expenditure identity.",
        "c9_t": "Nominal Development: Wages, Consumption, Investment, Exports",
        "c9_s": "Index 1991 = 100",
        "c9_l": ["Compensation per hour", "Private household consumption expenditure",
                 "Gross fixed capital formation", "Equipment investment",
                 "Exports", "Imports", "Government consumption expenditure"],
        "c9_e": "Seven nominal series, 1991 = 100. Quarterly flow values are annualised (× 4) to make them comparable with the annual values.",
        "c10_t": "Real Development: Wages, Consumption, Investment, Exports",
        "c10_s": "Index 1991 = 100",
        "c10_l": ["Real compensation per hour",
                  "Real private household consumption expenditure",
                  "Real gross fixed capital formation", "Real equipment investment",
                  "Real exports", "Real imports", "Real government consumption expenditure"],
        "c10_e": "The same seven series as in chart 9, deflated by the CPI and indexed to 1991 = 100.",
        "leg_svr": "Recession/Weakness (GCEE/BBK)",
        "leg_bip": "Real GDP < 0% YoY",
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


def quarters(cache, n=None):
    qs = sorted(p for p in cache if re.fullmatch(r"\d{4}-Q[1-4]", p))
    if not qs:
        return []
    current = [q for q in qs if q.startswith(qs[-1][:4])]
    return current[-n:] if n else current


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
    all_q = sorted(p for p in cache if re.fullmatch(r"\d{4}-Q[1-4]", p))
    q_comp = {}
    q_prod = {}
    q_cons_growth = {}
    raw_tariff = {q: series_value(cache, q, "q_tariff", np.nan) for q in all_q}
    finite_tariff = [v for v in raw_tariff.values() if np.isfinite(v)]
    last_tariff = finite_tariff[-1] if finite_tariff else np.nan
    q_tariff = {q: (raw_tariff[q] if np.isfinite(raw_tariff[q]) else last_tariff) for q in all_q}
    prod_years = [y for y in annual_years if np.isfinite(series_value(cache, y, "prod_hour", np.nan))]
    fallback_prod = np.nan
    for y in reversed(prod_years):
        a, b = series_value(cache, y, "prod_hour", np.nan), series_value(cache, y - 1, "prod_hour", np.nan)
        if np.isfinite(a) and np.isfinite(b) and b:
            fallback_prod = (a / b - 1.0) * 100.0
            break
    infl_years = [y for y in annual_years if np.isfinite(series_value(cache, y, "cpi_rate", np.nan))]
    fallback_infl = series_value(cache, max(infl_years), "cpi_rate", np.nan) if infl_years else np.nan
    for q in all_q:
        year = q[:4]
        tq = q_tariff[q]
        base = [series_value(cache, f"{year}-Q{i}", "q_tariff", np.nan) for i in range(1, 5)]
        base = [v if np.isfinite(v) else last_tariff for v in base]
        base = [v for v in base if np.isfinite(v)]
        comp_base = series_value(cache, year, "comp_hour", np.nan)
        if not np.isfinite(comp_base):
            comp_years = [y for y in annual_years if np.isfinite(series_value(cache, y, "comp_hour", np.nan))]
            comp_base = series_value(cache, max(comp_years), "comp_hour", np.nan) if comp_years else np.nan
        if np.isfinite(tq) and base and np.isfinite(comp_base):
            q_comp[q] = comp_base * tq / float(np.mean(base))
        prod_now, prod_prev = series_value(cache, year, "prod_hour", np.nan), series_value(cache, int(year) - 1, "prod_hour", np.nan)
        q_prod[q] = ((prod_now / prod_prev - 1.0) * 100.0
                     if np.isfinite(prod_now) and np.isfinite(prod_prev) and prod_prev else fallback_prod)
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
    cons.update({q: series_value(cache, q, "q_cons") for q in all_q})
    gdp.update({q: series_value(cache, q, "q_gdp_nom") for q in all_q})

    return {
        "comp": comp, "cons": cons, "gdp": gdp, "prod": q_prod,
        "q_comp_growth": q_comp, "q_cons_growth": q_cons_growth,
        "q_infl": {q: (series_value(cache, q, "q_cpi_rate") if np.isfinite(series_value(cache, q, "q_cpi_rate", np.nan))
                        else series_value(cache, q[:4], "cpi_rate", fallback_infl)) for q in all_q},
        "infl": {str(y): series_value(cache, y, "cpi_rate") for y in annual_years},
        "tariff": {str(y): series_value(cache, y, "tariff") for y in annual_years},
        "q_tariff": q_tariff,
        "minwage": {str(y): series_value(cache, y, "minwage") for y in annual_years},
    }


def combined(values, annual_years, qtrs):
    arr = [values.get(str(y), np.nan) for y in annual_years] + [np.nan]
    arr += [values.get(q, np.nan) for q in qtrs]
    return np.array(arr, dtype=float)


def effective_vpi(cache, year):
    """VPI-Stand; für das laufende Jahr ohne Teuerungsrate mit der letzten Rate fortgeschrieben."""
    value = series_value(cache, year, "vpi", np.nan)
    rate = series_value(cache, year, "cpi_rate", np.nan)
    if not np.isfinite(value) or np.isfinite(rate):
        return value
    prior = [series_value(cache, y, "cpi_rate", np.nan) for y in years(cache) if y < int(year)]
    prior = [r for r in prior if np.isfinite(r)]
    last_rate = prior[-1] if prior else 0.0
    previous = series_value(cache, int(year) - 1, "vpi", np.nan)
    return previous * (1.0 + last_rate / 100.0) if np.isfinite(previous) else value


def cumulative_index(growth, periods, base):
    """Kumulierter Index eines Zuwachses in %; Basisjahr = 100.

    Jahreswerte werden mit (1 + Zuwachs/100) fortgeschrieben, Quartalswerte
    mit der vierten Wurzel des Jahreszuwachses. Fehlende Werte werden mit dem
    zuletzt verfügbaren Zuwachs fortgeschrieben.
    """
    base_year = int(base)
    annual_years = [int(p) for p in periods if re.fullmatch(r"\d{4}", p)]
    last_year = max(annual_years)
    annual = {}
    level = 100.0
    last_g = np.nan
    for y in range(base_year, last_year + 1):
        if y > base_year:
            g = growth.get(str(y), np.nan)
            if np.isfinite(g):
                last_g = g
            if np.isfinite(last_g):
                level *= 1.0 + last_g / 100.0
        annual[str(y)] = level

    out = {}
    for p in periods:
        if not p:
            continue
        if re.fullmatch(r"\d{4}", p):
            out[p] = annual.get(p, np.nan)
            continue
        match = re.fullmatch(r"(\d{4})-Q([1-4])", p)
        if not match:
            continue
        y, q = int(match.group(1)), int(match.group(2))
        value = annual.get(str(y - 1), np.nan)
        if not np.isfinite(value):
            value = annual.get(str(y), np.nan)
        for k in range(1, q + 1):
            g = growth.get(f"{y}-Q{k}", np.nan)
            if not np.isfinite(g):
                g = growth.get(str(y), np.nan)
            if not np.isfinite(g):
                g = last_g
            if np.isfinite(g):
                value *= (1.0 + g / 100.0) ** 0.25
        out[p] = value
    return out


def build_charts(cache, s):
    annual_years = [y for y in years(cache)
                    if 1991 <= y <= 2025 and np.isfinite(series_value(cache, y, "comp_hour"))]
    qtrs = quarters(cache)
    periods = [str(y) for y in annual_years] + [""] + qtrs

    def is_annual(p):
        return bool(re.fullmatch(r"\d{4}", p))

    prod_growth = {}
    for y in annual_years:
        a, b = series_value(cache, y, "prod_hour", np.nan), series_value(cache, y - 1, "prod_hour", np.nan)
        prod_growth[str(y)] = (a / b - 1.0) * 100.0 if np.isfinite(a) and np.isfinite(b) and b else np.nan
    prod_growth.update(s["prod"])

    wage_arr, cons_arr = yoy(s["comp"], periods), yoy(s["cons"], periods)
    wage_growth = {p: v for p, v in zip(periods, wage_arr) if p}
    cons_growth = {p: v for p, v in zip(periods, cons_arr) if p}
    infl = {p: (s["infl"].get(p, np.nan) if is_annual(p) else s["q_infl"].get(p, np.nan))
            for p in periods if p}
    scope_vpi = {p: prod_growth.get(p, np.nan) + infl.get(p, np.nan) for p in periods if p}
    scope_2 = {p: prod_growth.get(p, np.nan) + 2.0 for p in periods if p}
    real_wage_growth = {p: wage_growth.get(p, np.nan) - infl.get(p, np.nan) for p in periods if p}

    def idx_map(values, base):
        b = values.get(str(base), np.nan)
        out = {}
        for p, v in values.items():
            if not (np.isfinite(v) and np.isfinite(b) and b):
                continue
            m = re.fullmatch(r"(\d{4})-Q([1-4])", str(p))
            if m:
                q = m.group(2)
                base_q = values.get(f"{base}-Q{q}", np.nan)
                if np.isfinite(base_q) and base_q:
                    out[p] = v / base_q * 100.0
                    continue
                py = f"{int(m.group(1)) - 1}-Q{q}"
                pv = values.get(py, np.nan)
                pb = out.get(py, np.nan)
                if np.isfinite(pv) and pv and np.isfinite(pb):
                    out[p] = pb * (v / pv)
                    continue
            out[p] = v / b * 100.0
        return out

    wage_91, wage_99 = idx_map(s["comp"], 1991), idx_map(s["comp"], 1999)
    vpi_91 = cumulative_index(scope_vpi, periods, 1991)
    ecb_91 = cumulative_index(scope_2, periods, 1991)
    vpi_99 = cumulative_index(scope_vpi, periods, 1999)
    ecb_99 = cumulative_index(scope_2, periods, 1999)

    def vpi_level(p):
        return (series_value(cache, p, "vpi", np.nan) if is_annual(p)
                else effective_vpi(cache, int(p[:4])))

    vpi_2019 = series_value(cache, 2019, "vpi", np.nan)
    comp19 = idx_map(s["comp"], 2019)
    vpi19 = {p: vpi_level(p) / vpi_2019 * 100.0 for p in periods if p}
    real_comp19 = {p: comp19[p] / (vpi19[p] / 100.0) for p in comp19 if p in vpi19}

    # Gesetzliche Mindestlohn-Jahresdurchschnitte (exakte Vorgabe)
    mw_nom = {"2019": 9.19, "2020": 9.35, "2021": 9.55, "2022": 10.76,
              "2023": 12.00, "2024": 12.41, "2025": 12.82, "2026": 13.90}
    latest_mw = mw_nom["2026"]
    mw_level = {p: (mw_nom[p] if is_annual(p) and p in mw_nom else latest_mw) for p in periods if p}
    mw_2019 = mw_nom["2019"]
    mw19 = {p: v / mw_2019 * 100.0 for p, v in mw_level.items()}
    real_mw19 = {p: v / vpi_level(p) / (mw_2019 / vpi_2019) * 100.0 for p, v in mw_level.items()}

    tariff_years = [y for y in years(cache) if np.isfinite(s["tariff"].get(str(y), np.nan))]
    last_tariff = s["tariff"][str(max(tariff_years))]
    tariff_with = {p: (s["tariff"][p] if is_annual(p) and p in s["tariff"]
                       else s["q_tariff"].get(p, last_tariff)) for p in periods if p}
    tariff_without = {p: (s["tariff"][p] if is_annual(p) and p in s["tariff"]
                          else s["tariff"].get(p[:4], last_tariff)) for p in periods if p}
    tariff_2019 = s["tariff"]["2019"]
    tar_with19 = idx_map(tariff_with, 2019)
    tar_without19 = idx_map(tariff_without, 2019)
    real_tar_with19 = {p: tariff_with[p] / vpi_level(p) / (tariff_2019 / vpi_2019) * 100.0 for p in tariff_with}
    real_tar_without19 = {p: tariff_without[p] / vpi_level(p) / (tariff_2019 / vpi_2019) * 100.0 for p in tariff_without}

    def flow(p, key):
        return (series_value(cache, p, key, np.nan) if is_annual(p)
                else series_value(cache, p, "q_" + key, np.nan) * 4.0)

    def government(p):
        gdp = flow(p, "gdp_nom")
        parts = [flow(p, k) for k in ("cons", "gfc", "exp", "imp")]
        return gdp - parts[0] - parts[1] - parts[2] + parts[3]

    def raw_values(key):
        out = {}
        for p in periods:
            if not p:
                continue
            if key == "comp":
                v = s["comp"].get(p, np.nan)
            elif key == "gov":
                v = government(p)
            else:
                v = flow(p, key)
            out[p] = v
        return out

    raw = {key: raw_values(key) for key in ("comp", "cons", "gfc", "equip", "exp", "imp", "gov")}
    shares = {key: {p: v / flow(p, "gdp_nom") * 100.0
                    for p, v in raw[key].items()
                    if np.isfinite(v) and np.isfinite(flow(p, "gdp_nom")) and flow(p, "gdp_nom")}
              for key in ("cons", "gfc", "equip", "exp", "imp", "gov")}
    nominal_idx = {key: idx_map(raw[key], 1991) for key in raw}
    vpi_1991 = series_value(cache, 1991, "vpi", np.nan)
    real_idx = {key: {p: nominal_idx[key][p] / (vpi_level(p) / vpi_1991)
                      for p in nominal_idx[key] if np.isfinite(vpi_level(p)) and vpi_level(p)}
                for key in raw}

    def series(label, values, color, dash="solid", width=2.1):
        clean = {p: float(v) for p, v in values.items() if np.isfinite(v)}
        return {"label": label, "values": clean, "color": color, "dash": dash, "width": width}

    wage_label, vpi_label, ecb_label = TXT["de"]["c1_l"]
    c1 = [series(wage_label, wage_91, NAVY),
          series(vpi_label, vpi_91, TEAL, "dash"),
          series(ecb_label, ecb_91, AMBER, "dot", 1.8)]
    c2 = [series(TXT["de"]["c2_l"][0], {p: wage_growth[p] - scope_2[p] for p in periods if p}, AMBER),
          series(TXT["de"]["c2_l"][1], {p: wage_growth[p] - scope_vpi[p] for p in periods if p}, NAVY)]
    c3 = [series(wage_label, wage_99, NAVY),
          series(vpi_label, vpi_99, TEAL, "dash"),
          series(ecb_label, ecb_99, AMBER, "dot", 1.8)]
    c4 = [series(TXT["de"]["c4_l"][0], wage_growth, NAVY),
          series(TXT["de"]["c4_l"][1], cons_growth, TEAL),
          series(TXT["de"]["c4_l"][2], real_wage_growth, GREEN, "dash")]
    c5 = [series(TXT["de"]["c5_l"][0], comp19, NAVY),
          series(TXT["de"]["c5_l"][1], vpi19, AMBER, "dash"),
          series(TXT["de"]["c5_l"][2], real_comp19, TEAL, "dot", 1.8)]
    c6 = [series(TXT["de"]["c6_l"][0], mw19, NAVY),
          series(TXT["de"]["c6_l"][1], vpi19, AMBER, "dash"),
          series(TXT["de"]["c6_l"][2], real_mw19, TEAL, "dot", 1.8)]
    c7 = [series(TXT["de"]["c7_l"][0], tar_without19, NAVY),
          series(TXT["de"]["c7_l"][1], tar_with19, AMBER, "dash"),
          series(TXT["de"]["c7_l"][2], vpi19, GREEN, "dot", 1.8),
          series(TXT["de"]["c7_l"][3], real_tar_without19, TEAL),
          series(TXT["de"]["c7_l"][4], real_tar_with19, RED, "dash")]
    share_keys = ("cons", "gfc", "equip", "exp", "imp", "gov")
    share_colors = (NAVY, AMBER, VIOLET, TEAL, RED, GREEN)
    c8 = [series(TXT["de"]["c8_l"][i], shares[k], col,
                 dash=("dash" if k in ("equip", "imp", "gov") else "solid"))
          for i, (k, col) in enumerate(zip(share_keys, share_colors))]
    all_keys = ("comp", "cons", "gfc", "equip", "exp", "imp", "gov")
    all_colors = (NAVY, TEAL, AMBER, VIOLET, GREEN, RED, SLATE)
    c9 = [series(TXT["de"]["c9_l"][i], nominal_idx[k], col,
                 dash=("dash" if k in ("equip", "imp", "gov") else "solid"))
          for i, (k, col) in enumerate(zip(all_keys, all_colors))]
    c10 = [series(TXT["de"]["c10_l"][i], real_idx[k], col,
                  dash=("dash" if k in ("equip", "imp", "gov") else "solid"))
           for i, (k, col) in enumerate(zip(all_keys, all_colors))]

    return [
        {"key": "01_loehne_verteilungsspielraum", "series": c1, "ncol": 2},
        {"key": "02_verteilungsspielraum_luecke", "series": c2, "ncol": 2, "hline": 0.0, "bars": True, "start_year": 1992},
        {"key": "03_lohnentwicklung_ewu", "series": c3, "ncol": 2, "start_year": 1999},
        {"key": "04_loehne_konsum", "series": c4, "ncol": 2, "hline": 0.0, "start_year": 1992},
        {"key": "05_reale_lohnentwicklung", "series": c5, "ncol": 2, "start_year": 2019},
        {"key": "06_mindestlohn_real", "series": c6, "ncol": 2, "start_year": 2019, "src_key": "src_mw"},
        {"key": "07_tarifverdienste_real", "series": c7, "ncol": 2, "start_year": 2019},
        {"key": "08_verwendungsanteile", "series": c8, "ncol": 3},
        {"key": "09_entwicklung_nominal", "series": c9, "ncol": 3},
        {"key": "10_entwicklung_real", "series": c10, "ncol": 3},
    ], periods, annual_years, qtrs


def plot_labels(periods, lang, gap_at):
    labels = [compact_period_label(p, lang) if re.fullmatch(r"\d{4}-Q[1-4]", p) else str(p) if p else TXT[lang]["gap"]
              for p in periods]
    if gap_at is not None:
        labels[gap_at] = TXT[lang]["gap"]
    return labels


def mpl_linestyle(style):
    return {"solid": "-", "dash": "--", "dot": ":"}.get(style, "-")


def get_recession_spans(keys, bip_chain_yoy):
    """Projiziert quartalsgenaue Phasen auf Jahres- und Quartalskategorien."""
    def month_number(year_month):
        year, month = (int(part) for part in year_month.split("-"))
        return year * 12 + month - 1

    def key_month_bounds(kind, key):
        if kind == "Y":
            start = int(key) * 12
            return start, start + 12
        if kind == "Q":
            quarter_start_month = (int(key[-1]) - 1) * 3
            start = int(key[:4]) * 12 + quarter_start_month
            return start, start + 3
        return None

    def project_period(start_month, end_month):
        spans = []
        for index, (kind, key) in enumerate(keys):
            bounds = key_month_bounds(kind, key)
            if bounds is None:
                continue
            cell_start, cell_end = bounds
            overlap_start = max(start_month, cell_start)
            overlap_end = min(end_month, cell_end)
            if overlap_start >= overlap_end:
                continue

            cell_width = cell_end - cell_start
            x_start = index - 0.5 + (overlap_start - cell_start) / cell_width
            x_end = index - 0.5 + (overlap_end - cell_start) / cell_width
            if spans and abs(spans[-1][1] - x_start) < 1e-9:
                spans[-1] = (spans[-1][0], x_end)
            else:
                spans.append((x_start, x_end))
        return spans

    def project_intervals(intervals):
        spans = sorted(
            span
            for start_month, end_month in intervals
            for span in project_period(start_month, end_month)
        )
        merged = []
        for x0, x1 in spans:
            if merged and x0 <= merged[-1][1] + 1e-9:
                merged[-1] = (merged[-1][0], max(merged[-1][1], x1))
            else:
                merged.append((x0, x1))
        return merged

    svr_intervals = [
        (month_number(start), month_number(end) + 1)
        for start, end in SVR_PHASES
    ]

    quarterly_bip_yoy = bip_chain_yoy.copy()
    quarterly_bip_yoy.index = quarterly_bip_yoy.index.astype(str)
    negative_quarters = []
    for quarter, value in quarterly_bip_yoy.items():
        if pd.notna(value) and value < 0 and re.fullmatch(r"\d{4}-Q[1-4]", quarter):
            bounds = key_month_bounds("Q", quarter)
            negative_quarters.append(bounds)

    negative_quarters.sort()
    bip_intervals = []
    for start_month, end_month in negative_quarters:
        if bip_intervals and start_month <= bip_intervals[-1][1]:
            bip_intervals[-1] = (
                bip_intervals[-1][0],
                max(bip_intervals[-1][1], end_month),
            )
        else:
            bip_intervals.append((start_month, end_month))

    return (
        project_intervals(svr_intervals),
        project_intervals(bip_intervals),
    )


def add_shades_mpl(ax, svr_spans, bip_spans, t):
    """Zeichnet SVR-Phasen grau und BIP-Rezessionen hellblau."""
    patches = []
    for x0, x1 in svr_spans:
        ax.axvspan(
            x0,
            x1,
            color="#E2E8F0",
            alpha=0.85,
            zorder=0,
        )
    for x0, x1 in bip_spans:
        ax.axvspan(
            x0,
            x1,
            color="#93C5FD",
            alpha=0.45,
            zorder=0.5,
        )
    if svr_spans:
        patches.append(
            mpatches.Patch(
                color="#E2E8F0",
                label=t["leg_svr"],
            )
        )
    if bip_spans:
        patches.append(
            mpatches.Patch(
                color="#93C5FD",
                alpha=0.55,
                label=t["leg_bip"],
            )
        )
    return patches


def add_shades_plotly(fp, svr_spans, bip_spans, t):
    """Zeichnet SVR-Phasen grau und BIP-Rezessionen hellblau."""
    shapes = [
        dict(
            type="rect",
            xref="x",
            yref="paper",
            x0=x0,
            x1=x1,
            y0=0,
            y1=1,
            fillcolor="rgba(203, 213, 225, 0.45)",
            line=dict(width=0),
            layer="below",
        )
        for x0, x1 in svr_spans
    ]
    shapes.extend(
        dict(
            type="rect",
            xref="x",
            yref="paper",
            x0=x0,
            x1=x1,
            y0=0,
            y1=1,
            fillcolor="rgba(147, 197, 253, 0.40)",
            line=dict(width=0),
            layer="below",
        )
        for x0, x1 in bip_spans
    )
    if shapes:
        fp.update_layout(shapes=shapes)
    if svr_spans:
        fp.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(
                    size=10,
                    symbol="square",
                    color="rgba(203, 213, 225, 0.85)",
                ),
                name=t["leg_svr"],
                hoverinfo="skip",
            )
        )
    if bip_spans:
        fp.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(
                    size=10,
                    symbol="square",
                    color="rgba(147, 197, 253, 0.75)",
                ),
                name=t["leg_bip"],
                hoverinfo="skip",
            )
        )


def _add_separator_plotly(fp, labels):
    for index, label in enumerate(labels):
        if str(label).strip():
            continue
        shapes = list(fp.layout.shapes or [])
        shapes.append(
            dict(
                type="line",
                xref="x",
                yref="paper",
                x0=index - 0.5,
                x1=index - 0.5,
                y0=0,
                y1=1,
                line=dict(
                    color="#94A3B8", width=0.7, dash="dash"
                ),
                layer="above",
            )
        )
        fp.update_layout(shapes=shapes)
        return


_MOBILE_POST_SCRIPT = """(function(gd) {
    const srcKey = "annotations[0].";
    const thKey = "annotations[1].";
    const desktopHeight = gd.layout.height;
    const desktopDivHeight = gd.style.height;
    const setContainerHeight = h => {
        if (window.frameElement) window.frameElement.style.height = h + "px";
        if (gd.parentElement) gd.parentElement.style.height = h + "px";
    };
    setContainerHeight(desktopHeight);
    const desktopLayout = {
        "legend.y": gd.layout.legend.y,
        "legend.yanchor": gd.layout.legend.yanchor,
        "legend.font.size": gd.layout.legend.font.size,
        "margin.t": gd.layout.margin.t,
        "margin.b": gd.layout.margin.b,
        "margin.l": gd.layout.margin.l,
        "margin.r": gd.layout.margin.r,
        "margin.autoexpand": gd._fullLayout.margin.autoexpand,
        "height": desktopHeight,
        "title.text": gd.layout.title.text,
        "title.y": gd._fullLayout.title.y,
        "title.font.size": gd.layout.title.font.size,
        "xaxis.tickangle": gd.layout.xaxis.tickangle,
        "xaxis.tickfont.size": gd.layout.xaxis.tickfont.size,
        [srcKey + "y"]: gd._fullLayout.annotations[0].y,
        [srcKey + "yanchor"]: gd._fullLayout.annotations[0].yanchor,
        [srcKey + "align"]: gd.layout.annotations[0].align,
        [srcKey + "font.size"]: gd.layout.annotations[0].font.size,
        [thKey + "y"]: gd._fullLayout.annotations[1].y,
        [thKey + "yanchor"]: gd._fullLayout.annotations[1].yanchor,
        [thKey + "align"]: gd.layout.annotations[1].align,
        [thKey + "font.size"]: gd.layout.annotations[1].font.size
    };
    const mobileBase = {
        "legend.y": 1.02,
        "legend.yanchor": "top",
        "legend.font.size": 9,
        "margin.t": 120,
        "margin.b": 60,
        "margin.l": 36,
        "margin.r": 12,
        "margin.autoexpand": false,
        "height": 420,
        "title.y": 0.95,
        "xaxis.tickangle": -45,
        "xaxis.tickfont.size": 9,
        [srcKey + "y"]: -0.1,
        [srcKey + "yanchor"]: "top",
        [srcKey + "align"]: "left",
        [srcKey + "font.size"]: 8.5,
        [thKey + "y"]: -0.1,
        [thKey + "yanchor"]: "top",
        [thKey + "align"]: "right",
        [thKey + "font.size"]: 9
    };
    const desktopTitle = gd.layout.title.text;
    const wrapLines = (text, maxChars) => {
        const lines = [];
        let line = "";
        String(text).split(/\\s+/).filter(Boolean).forEach(word => {
            if (!line) { line = word; return; }
            if ((line + " " + word).length > maxChars) { lines.push(line); line = word; }
            else { line += " " + word; }
        });
        if (line) lines.push(line);
        return lines;
    };
    const buildMobileTitle = () => {
        const parts = desktopTitle.match(/^(<b>.*?<\\/b>)(?:<br><span[^>]*>(.*)<\\/span>)?$/);
        const titleChars = Math.max(20, Math.floor((window.innerWidth - 72) / 6.4));
        const subChars = 40;
        if (!parts) {
            const lines = wrapLines(desktopTitle.replace(/<[^>]*>/g, ""), subChars);
            return { html: lines.join("<br>"), titleRows: 0, subRows: lines.length };
        }
        const titleLines = wrapLines(parts[1].replace(/^<b>(.*)<\\/b>$/, "$1"), titleChars);
        const subLines = parts[2] === undefined ? [] : wrapLines(parts[2].replace(/<br\\s*\\/?>/gi, " "), subChars);
        return {
            html: "<b>" + titleLines.join("<br>") + "</b>" + (subLines.length ? "<br><span style='font-size:11.5px;color:#475569;'>" + subLines.join("<br>") + "</span>" : ""),
            titleRows: titleLines.length,
            subRows: subLines.length
        };
    };
    let mobileMode = null;
    let layoutToken = 0;
    const applyLayout = () => {
        const isMobile = window.innerWidth < 680;
        if (isMobile === mobileMode) return;
        mobileMode = isMobile;
        const token = ++layoutToken;
        if (!isMobile) {
            gd.style.height = desktopDivHeight;
            setContainerHeight(desktopHeight);
            Plotly.relayout(gd, desktopLayout);
            return;
        }
        const mobileTitle = buildMobileTitle();
        const fitMobileLayout = () => {
            if (token !== layoutToken) return Promise.resolve();
            const svg = gd.querySelector(".main-svg");
            const size = gd._fullLayout._size;
            const svgTop = svg.getBoundingClientRect().top;
            const plotBottom = size.t + size.h;
            let ticksBottom = plotBottom;
            gd.querySelectorAll(".xaxislayer-above .xtick").forEach(tick => {
                const rect = tick.getBoundingClientRect();
                if (rect.height > 0) ticksBottom = Math.max(ticksBottom, rect.bottom - svgTop);
            });
            const ticksGap = Math.max(6, Math.ceil(ticksBottom - plotBottom) + 4);
            const titleNode = svg.querySelector(".gtitle");
            const titleRect = titleNode ? titleNode.getBoundingClientRect() : null;
            const titleTop = 4;
            const titleYNow = Number(gd._fullLayout.title.y);
            const titleOffset = (1 - titleYNow) * gd._fullLayout.height - (titleRect ? titleRect.top - svgTop : titleTop);
            const titleHeight = Math.max(20, (mobileTitle.titleRows + mobileTitle.subRows) * 20);
            const legend = gd.querySelector(".legend");
            const legendRect = legend ? legend.getBoundingClientRect() : null;
            const groupTops = legend ? Array.from(legend.querySelectorAll(".traces"))
                .map(group => group.getBoundingClientRect())
                .filter(rect => rect.height > 0)
                .map(rect => rect.top).sort((a, b) => a - b) : [];
            let legendRows = 0;
            let lastTop = -Infinity;
            groupTops.forEach(top => {
                if (top - lastTop > 4) { legendRows += 1; lastTop = top; }
            });
            legendRows = Math.max(1, legendRows);
            const rowHeight = legendRect && legendRect.height > 0 ? legendRect.height / legendRows : 16;
            const legendHeight = Math.ceil(legendRows * rowHeight);
            const legendTop = titleTop + Math.ceil(titleHeight) + 16;
            const marginT = Math.ceil(legendTop + legendHeight + 10);
            const sourceOffset = ticksGap + 10;
            const marginB = Math.ceil(sourceOffset + 16 + 8);
            const plotHeight = Math.max(220, size.h);
            const height = Math.ceil(marginT + plotHeight + marginB);
            gd.style.height = height + "px";
            setContainerHeight(height);
            return Plotly.relayout(gd, {
                "height": height,
                "margin.t": marginT,
                "margin.b": marginB,
                "title.y": Math.min(1, Math.max(0, 1 - (titleTop + titleOffset) / height)),
                "legend.y": 1 + (marginT - legendTop) / plotHeight,
                [srcKey + "y"]: -sourceOffset / plotHeight,
                [thKey + "y"]: -sourceOffset / plotHeight
            });
        };
        Plotly.relayout(gd, { ...mobileBase, "title.text": mobileTitle.html })
            .then(fitMobileLayout)
            .then(fitMobileLayout);
    };
    window.addEventListener("resize", applyLayout);
    applyLayout();
})(document.getElementById("{plot_id}"));"""


def _write_clean_html(fp, out_html):
    fp.write_html(
        out_html,
        include_plotlyjs="cdn",
        config={
            "displayModeBar": False,
            "responsive": True,
        },
        post_script=_MOBILE_POST_SCRIPT + "\n" + RESPONSIVE_XAXIS_JS,
    )
    with open(out_html, "r", encoding="utf-8") as file:
        html = file.read().replace(
            "<body>",
            '<body style="margin:0;padding:0;overflow:hidden;">',
        )
    with open(out_html, "w", encoding="utf-8") as file:
        file.write(html)


def render(chart, cfg, lang, periods, years_all, qtrs, bip_chain_yoy):
    import math

    t = TXT[lang]
    now_str = datetime.now().strftime(t["date_fmt"])
    no = cfg["no"]
    title_main, title_sub = t[f"c{no}_t"], t[f"c{no}_s"]
    series = []
    for i, item in enumerate(chart["series"]):
        item = dict(item)
        item["label"] = t[f"c{no}_l"][i]
        series.append(item)

    bars = bool(chart.get("bars"))
    annual_part = [p for p in periods if p and re.fullmatch(r"\d{4}", p)]
    if chart.get("start_year"):
        annual_part = [p for p in annual_part if int(p) >= chart["start_year"]]
    plot_periods = annual_part + [""] + list(qtrs)
    annual_n = len(annual_part)
    quarter_start = annual_n + GAP_SLOTS
    labels = plot_labels(plot_periods, lang, None)
    x = np.arange(len(plot_periods), dtype=float)
    plotly_x = [label if label else f"gap{i}" for i, label in enumerate(labels)]
    ticks = [i for i, p in enumerate(annual_part) if int(p) % 4 == 0 and int(p) >= 1992]
    ticks += list(range(quarter_start, len(plot_periods)))
    comma = t["comma"]
    origin = ("Ursprungswerte, nicht saison- oder kalenderbereinigt" if lang == "de"
              else "Original values, not seasonally or calendar adjusted")
    source = t[chart.get("src_key", "src")].replace(" | Stand: ", f" | {origin} | Stand: ")

    def values_for(item):
        return np.array([item["values"].get(p, np.nan) for p in plot_periods], dtype=float)

    keys = [
        ("Y", period) if re.fullmatch(r"\d{4}", period)
        else ("Q", period) if re.fullmatch(r"\d{4}-Q[1-4]", period)
        else ("GAP", "")
        for period in plot_periods
    ]
    svr_spans, bip_spans = get_recession_spans(keys, bip_chain_yoy)
    ncol = chart.get("ncol", 2)
    n_entries = len(series) + bool(svr_spans) + bool(bip_spans)
    legend_rows = max(1, math.ceil(n_entries / ncol)) + (1 if n_entries >= 7 else 0)

    fig, ax = plt.subplots(figsize=(9.4, 5.4), dpi=300, facecolor="white")
    ax.set_facecolor("#F8FAFC")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    ax.tick_params(axis="y", colors="#475569", labelsize=8.6, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=7.8, length=3, color="#CBD5E1")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_num_1(v, comma)))
    if "hline" in chart:
        ax.axhline(chart["hline"], color="#64748B", linewidth=1.0, zorder=1)
    shade_patches = add_shades_mpl(ax, svr_spans, bip_spans, t)
    for index, label in enumerate(plot_periods):
        if not str(label).strip():
            ax.axvline(index - 0.5, color="#94A3B8", linewidth=1.0, linestyle="--", zorder=2)
            break

    handles = []
    end_labels = []
    bar_width = 0.32
    for si, item in enumerate(series):
        values = values_for(item)
        if bars:
            offset = (si - (len(series) - 1) / 2.0) * bar_width
            handle = ax.bar(x + offset, values, width=bar_width, color=item["color"],
                            label=item["label"], zorder=3)
        else:
            handle, = ax.plot(x, values, color=item["color"], lw=item["width"],
                              linestyle=mpl_linestyle(item["dash"]), label=item["label"], zorder=3)
            qmask = np.isfinite(values) & (np.arange(len(values)) >= quarter_start)
            if qmask.any():
                ax.scatter(x[qmask], values[qmask], color=item["color"], s=18,
                           edgecolors="white", linewidths=0.5, zorder=5)
            finite = np.where(np.isfinite(values))[0]
            if len(finite):
                last = finite[-1]
                ax.scatter([x[last]], [values[last]], color=item["color"], s=16, zorder=5)
                end_labels.append({"x": x[last] + 1.0, "value": values[last],
                                   "text": fmt_num_1(values[last], comma), "color": item["color"]})
        handles.append(handle)
    ax.set_xticks([x[i] for i in ticks])
    ax.set_xticklabels([labels[i] for i in ticks], rotation=0, ha="center")
    for tick_label, i in zip(ax.get_xticklabels(), ticks):
        if i >= quarter_start:
            tick_label.set_rotation(60)
            tick_label.set_ha("right")
            tick_label.set_fontsize(6.6)
    ax.set_xlim(-0.9 if bars else -1.5, len(plot_periods) - 0.2 if bars else len(plot_periods) + 6)
    handles.extend(shade_patches)
    apply_standard_layout(
        fig, ax, title=title_main, subtitle=title_sub,
        source=source, now=now_str,
        handles=handles, legend={"ncol": ncol, "fontsize": PNG_LEGEND_FONTSIZE},
        end_labels=end_labels if not bars else None,
        end_label_options={
            "min_gap": 11, "fontsize": 7.2, "fontweight": "bold",
            "va": "center", "zorder": 6,
            "bbox": {"facecolor": "white", "alpha": 0.88, "edgecolor": "none", "pad": 0.6},
        },
    )
    png = os.path.join(OUT_DIR, f"{chart['key']}{t['sfx']}.png")
    fig.savefig(png, dpi=300)
    plt.close(fig)

    fp = go.Figure()
    for item in series:
        values = values_for(item)
        dash = {"solid": None, "dash": "dash", "dot": "dot"}.get(item["dash"])
        custom = [fmt_num_1(v, comma) if np.isfinite(v) else "" for v in values]
        ys = [float(v) if np.isfinite(v) else None for v in values]
        hover = f"{item['label']}: <b>%{{customdata}}</b><extra></extra>"
        if bars:
            fp.add_trace(go.Bar(x=plotly_x, y=ys, name=item["label"], customdata=custom,
                                marker={"color": item["color"]}, hovertemplate=hover))
            continue
        fp.add_trace(go.Scatter(
            x=plotly_x, y=ys, name=item["label"], mode="lines", connectgaps=False,
            customdata=custom, line={"color": item["color"], "width": item["width"] + 0.2, "dash": dash},
            hovertemplate=hover,
        ))
        quarter_idx = [i for i in range(quarter_start, len(values)) if np.isfinite(values[i])]
        if quarter_idx:
            fp.add_trace(go.Scatter(
                x=[plotly_x[i] for i in quarter_idx], y=[ys[i] for i in quarter_idx],
                mode="markers", showlegend=False, hoverinfo="skip",
                marker={"size": 5.5, "color": item["color"],
                        "line": {"color": "white", "width": 0.6}},
            ))
    if "hline" in chart:
        fp.add_hline(y=chart["hline"], line_color="#64748B", line_width=1.0)
    add_shades_plotly(fp, svr_spans, bip_spans, t)
    _add_separator_plotly(fp, plot_periods)
    margin_t = 120 + legend_rows * 22
    plot_height = 465 - margin_t - HTML_MARGIN_BOTTOM
    legend_y = 1 + (margin_t - 82) / plot_height
    footer_y = -0.22
    fp.update_layout(
        title={
            "text": f"<b>{title_main}</b><br><span style='font-size:11.5px;color:#475569;'>{title_sub}</span>",
            "x": 0.02, "y": 0.96, "yanchor": "top",
            "font": {"size": 15, "color": "#0F172A"},
        },
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
        hoverlabel={"bgcolor": "white", "bordercolor": "#CBD5E1", "font": {"size": 10.5}, "namelength": 0},
        legend={"orientation": "h", "x": 0.02, "y": legend_y, "xanchor": "left", "yanchor": "top",
                "bgcolor": "rgba(255,255,255,0)", "font": {"size": 9.8, "color": "#1E293B"}},
        barmode="group", bargap=0.22,
        margin={"l": 52, "r": 24, "t": margin_t, "b": HTML_MARGIN_BOTTOM}, height=465,
        separators=",." if comma else ".,",
        annotations=[
            {"text": f"{source}{now_str}", "x": 0.0, "y": footer_y,
             "xref": "paper", "yref": "paper", "showarrow": False,
             "font": {"size": 10, "color": "#64748B"}, "xanchor": "left", "align": "left"},
            {"text": "T.H.", "x": 1.0, "y": footer_y, "xref": "paper", "yref": "paper",
             "showarrow": False, "font": {"size": 10.5, "color": "#94A3B8"}, "xanchor": "right"},
        ],
    )
    fp.update_xaxes(type="category", autorange=True, categoryorder="array", categoryarray=plotly_x,
                    fixedrange=True, showgrid=False, linecolor="#94A3B8",
                    tickmode="array", tickvals=[plotly_x[i] for i in ticks], ticktext=[labels[i] for i in ticks],
                    tickangle=-45, tickfont={"size": 8.6, "color": "#475569"})
    fp.update_yaxes(fixedrange=True, gridcolor="#E2E8F0", zeroline="hline" in chart,
                    zerolinecolor="#64748B", tickfont={"size": 10, "color": "#475569"})
    html = os.path.join(OUT_DIR, f"{chart['key']}{t['sfx']}.html")
    _write_clean_html(fp, html)


def write_excel(lang, cache, s, kind):
    is_de = lang == "de"
    wb = Workbook()
    wb.properties.language = "de-DE" if is_de else "en-US"
    wb.properties.title = "Löhne – Berechnungen" if is_de else "Wages – Calculations"
    ws = wb.active
    ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
    pp_excel_title(ws, "Löhne in Deutschland – Berechnungen" if is_de else "Wages in Germany – Calculations",
                   "Berechnungen / Calculations", 4, lang)
    qtrs = quarters(cache)
    years_all = [y for y in years(cache) if 1991 <= y <= 2025]
    period_de = f"{min(years_all)}–{max(years_all)} + Quartale {qtrs[0][:4]} bis {qtrs[-1][:4]}" if qtrs else f"{min(years_all)}–{max(years_all)}"
    period_en = f"{min(years_all)}–{max(years_all)} + quarters {qtrs[0][:4]} to {qtrs[-1][:4]}" if qtrs else f"{min(years_all)}–{max(years_all)}"
    count = 4 if kind == "verteilung" else 6
    overview = [
        ["Bereich / Scope",
         f"Lohnentwicklung und Verteilungsspielraum seit 1991 ({count} Grafiken)" if kind == "verteilung"
         else f"Reallöhne, Tarifverdienste, Mindestlohn und gesamtwirtschaftliche Nachfrage ({count} Grafiken)",
         "Scope",
         f"Wage Trends and Scope for Distribution since 1991 ({count} charts)" if kind == "verteilung"
         else f"Real Wages, Negotiated Wages, Minimum Wage and Aggregate Demand ({count} charts)"],
        ["Zeitraum / Period", period_de, "Period", period_en],
        ["Datenbasis / Data basis",
         "Reine Ursprungswerte, weder saison- noch kalenderbereinigt; Jahreswerte bis 2025, danach eine Trennlücke und die vorliegenden Quartale 2026",
         "Data basis",
         "Original values only, neither seasonally nor calendar adjusted; annual values up to 2025, followed by a separation gap and the available quarters of 2026"],
        ["Schattierung / Shading",
         "Grau: SVR-Rezessionen 1992/93, 2001–2003, 2008/09, 2020; hellblau durchgängig alle Zeiträume mit realem BIP < 0 % gg. Vj., einschließlich 1993, 2002/2003, 2009, 2020 und 2023/2024 (Bundesbank, Monatsbericht August 2025)",
         "Shading",
         "Grey: GCEE recessions 1992/93, 2001–2003, 2008/09, 2020; light blue throughout all periods with real GDP < 0% YoY, including 1993, 2002/2003, 2009, 2020 and 2023/2024 (Bundesbank, Monthly Report August 2025)"],
        ["Maßstab 1 / Yardstick 1", "Arbeitsproduktivität je Erwerbstätigenstunde (Kostenneutralität)",
         "Yardstick 1", "Labour productivity per hour worked (cost neutrality)"],
        ["Maßstab 2 / Yardstick 2", "VPI-Teuerung bzw. 2-%-Ziel der EZB (Preisneutralität, stabilitätsorientierter Verteilungsspielraum)",
         "Yardstick 2", "CPI inflation or ECB 2% target (price neutrality, stability-oriented scope for distribution)"],
        ["Ableitungen / Derivatives",
         "Konsumausgaben des Staates als Residual der VGR-Verwendungsgleichung; Quartalswerte der Flussgrößen auf Jahresrate hochgerechnet (× 4); Tarifreihe ohne Sonderzahlungen aus Jahreswerten geglättet",
         "Derivatives",
         "Government consumption as a residual of the national-accounts expenditure identity; quarterly flows annualised (× 4); negotiated wages excluding special payments smoothed from annual values"],
        ["Wirkungskanäle / Channels", "Privater Konsum, Kapazitätsauslastung, Steuerausfälle und Sozialausgaben, Investitionsanreiz, reale Abwertung",
         "Channels", "Private consumption, capacity utilisation, tax revenue and social spending, investment incentives, real depreciation"],
        ["Formeln / Formulas", "Alle abgeleiteten Reihen sind Excel-Formeln; Kum. VPI und Kum. EZB mit IFERROR abgesichert",
         "Formulas", "All derived series are Excel formulas; cumulative CPI and ECB scopes protected by IFERROR"],
    ]
    pp_excel_section(ws, 4, "Berechnungen / Calculations" if is_de else "Calculations / Calculations",
                     ["Größe", "Beschreibung", "Item", "Description"], overview, lang)

    ws_g = wb.create_sheet("Grafiken & Erläuterungen" if is_de else "Charts & Explanations")
    ws_g.sheet_properties.tabColor = "1D4ED8"
    first_no = 1 if kind == "verteilung" else 5
    chart_rows = []
    for no in range(first_no, first_no + count):
        src_key = "src_mw" if no == 6 else "src"
        chart_rows.append([
            f"Grafik {no}" if is_de else f"Chart {no}",
            TXT[lang][f"c{no}_t"],
            TXT[lang][f"c{no}_s"],
            TXT[lang][f"c{no}_e"],
            TXT[lang][src_key] + ("Ursprungswerte, nicht saison- oder kalenderbereinigt | Stand: "
                                  if is_de else "Original values, not seasonally or calendar adjusted | As of: "),
        ])
    pp_excel_section(ws_g, 4, "Grafiken und Einordnung" if is_de else "Charts and interpretation",
                     ["Nr.", "Titel / Title", "Untertitel / Subtitle", "Erläuterung / Explanation", "Quelle / Source"],
                     chart_rows, lang)
    for column, width in (("A", 11), ("B", 42), ("C", 58), ("D", 105), ("E", 70)):
        ws_g.column_dimensions[column].width = width

    ws2 = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
    ws2.sheet_properties.tabColor = "059669"
    stand = pp_excel_stand()
    no_label = ("1–4" if kind == "verteilung" else "5–10") if is_de else ("1-4" if kind == "verteilung" else "5-10")

    def src_row(table, desc_de, desc_en):
        return [no_label, "Destatis", table, "", desc_de if is_de else desc_en, stand]

    sources = [
        src_row("81000-0032",
                "VGR: BIP, Arbeitsvolumen, Arbeitnehmerentgelt, Konsum, Exporte, Importe, Investitionen (Ursprungswerte)",
                "National accounts: GDP, hours worked, compensation, consumption, exports, imports, investment (original values)"),
        src_row("61111-0001", "Verbraucherpreisindex", "Consumer price index"),
        src_row("62221-0001", "Tarifliche Stundenverdienste", "Negotiated hourly wages"),
        src_row("VGR 81000-0019/0020", "Nominale Verwendungsreihen ab 2018", "Nominal expenditure series from 2018"),
    ]
    if kind == "nachfrage":
        sources.append([
            no_label, "Mindestlohnkommission / BMAS" if is_de else "Minimum Wage Commission / BMAS",
            "Mindestlohnbekanntermachung", "",
            "Gesetzliche Mindestlohnsätze ab 2015" if is_de else "Statutory minimum wage rates from 2015", stand,
        ])
    sources += pp_recession_sources("1–10" if is_de else "1-10", is_de, stand)
    source_headers = (["Grafik", "Quelle", "Tabellennummer", "Link", "Beschreibung", "Stand"] if is_de else
                      ["Chart", "Source", "Table number", "Link", "Description", "Retrieved"])
    pp_excel_section(ws2, 4, "Quellen / Sources", source_headers, sources, lang)
    for column, width in (("A", 10), ("B", 26), ("C", 24), ("D", 42), ("E", 75), ("F", 14)):
        ws2.column_dimensions[column].width = width

    ws3 = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
    ws3.sheet_properties.tabColor = "0284C7"
    headers = (["Jahr", "Stundenlohn", "VPI", "Produktivität", "Tarif", "Konsum", "BIP", "Exporte",
                "Importe", "Anlageinv.", "Ausrüstung", "Staatskonsum"] if is_de else
               ["Year", "Hourly wage", "CPI", "Productivity", "Negotiated", "Consumption", "GDP",
                "Exports", "Imports", "GFCF", "Equipment", "Government consumption"])
    rows = []
    data_years = years_all[:]
    if 2026 not in data_years and np.isfinite(series_value(cache, 2026, "minwage", np.nan)):
        data_years = data_years + [2026]
    for y in data_years:
        gov = (series_value(cache, y, "gdp_nom", np.nan) - series_value(cache, y, "cons", np.nan)
               - series_value(cache, y, "gfc", np.nan) - series_value(cache, y, "exp", np.nan)
               + series_value(cache, y, "imp", np.nan))
        rows.append([y] + [series_value(cache, y, k) for k in
                           ("comp_hour", "vpi", "prod_hour", "tariff", "cons", "gdp_nom", "exp", "imp", "gfc", "equip")]
                    + [gov])
    row = pp_excel_section(ws3, 4, "Ausgangsdaten / Source data", headers, rows, lang, decimals=2)
    formula_headers = (
        ["Jahr", "Lohnzuwachs", "Produktivität", "Inflation", "Spielraum VPI", "Spielraum EZB",
         "Lohnlücke (Ppkt.)", "Kum. Lohn (1991=100)", "Kum. VPI (1991=100)", "Kum. EZB (1991=100)"]
        if is_de else
        ["Year", "Wage growth", "Productivity", "Inflation", "Scope CPI", "Scope ECB",
         "Wage gap (pp)", "Cum. wages (1991=100)", "Cum. CPI scope (1991=100)", "Cum. ECB scope (1991=100)"]
    )
    formula_start = row + 3
    frows = []
    for i, y in enumerate(years_all):
        sr, fr = 5 + i, formula_start + i
        if i == 0:
            frows.append([y, "", "", "", "", "", "", "=B6/$B$6*100", 100, 100])
        else:
            frows.append([
                y,
                f'=IFERROR(B{sr+1}/B{sr}-1,"")',
                f'=IFERROR(D{sr+1}/D{sr}-1,"")',
                f'=IFERROR(C{sr+1}/C{sr}-1,"")',
                f'=IFERROR(C{fr}+D{fr},"")',
                f'=IFERROR(C{fr}+0.02,"")',
                f'=IFERROR((B{fr}-E{fr})*100,"")',
                f'=IFERROR(B{sr+1}/$B$6*100,"")',
                f'=IFERROR(I{fr-1}*(1+IFERROR(E{fr},0)),I{fr-1})',
                f'=IFERROR(J{fr-1}*(1+IFERROR(F{fr},0)),J{fr-1})',
            ])
    pp_excel_formula_section(
        ws3, row, "Formeln / Formulas", formula_headers, frows, lang, decimals=None,
        note=("Prozentspalten sind als Anteile (z. B. 0,06 = 6,0 %) gespeichert und als Prozent formatiert; "
              "kumulierte Spielräume: Fortschreibung mit (1 + Zuwachs), Basis 1991 = 100."
              if is_de else
              "Percentage columns are stored as fractions (e.g. 0.06 = 6.0%) and formatted as percentages; "
              "cumulative scopes: compounded with (1 + growth), base 1991 = 100."),
    )
    pct_fmt = "0,0%" if is_de else "0.0%"
    pp_fmt = "0,0" if is_de else "0.0"
    num_fmt = "0,00" if is_de else "0.00"
    for i in range(len(frows)):
        fr = formula_start + i
        for column in range(2, 7):
            ws3.cell(fr, column).number_format = pct_fmt
        ws3.cell(fr, 7).number_format = pp_fmt
        for column in range(8, 11):
            ws3.cell(fr, column).number_format = num_fmt
    for column, width in (("A", 10), ("B", 16), ("C", 16), ("D", 16), ("E", 17),
                          ("F", 17), ("G", 17), ("H", 22), ("I", 24), ("J", 24)):
        ws3.column_dimensions[column].width = width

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
    with open(RECESSION_CACHE_PATH, encoding="utf-8") as file:
        recession_snapshot = json.load(file)
    bip_chain_yoy = pd.Series(
        {
            str(period): np.nan if value is None else float(value)
            for period, value in recession_snapshot["d"]["bip_chain_yoy"].items()
        },
        dtype=float,
    )
    data = load_cache()
    s = build_series(data, quarters(data))
    charts, periods, years_all, qtrs = build_charts(data, s)
    for no, chart in enumerate(charts, 1):
        for lang in ("de", "en"):
            render(chart, {"no": no}, lang, periods, years_all, qtrs, bip_chain_yoy)
    for lang in ("de", "en"):
        write_excel(lang, data, s, "verteilung")
        write_excel(lang, data, s, "nachfrage")
    print(f"[OK] Löhne: {len(charts)} Grafiken x DE/EN x PNG/HTML erzeugt.")


def _post_fix_loehne_html():
    for name in os.listdir(OUT_DIR):
        if not name.endswith('.html'):
            continue
        p = os.path.join(OUT_DIR, name)
        t = open(p, encoding='utf-8').read()
        if 'overflow:visible' in t:
            t = t.replace('overflow:visible', 'overflow:hidden', 1)
            open(p, 'w', encoding='utf-8').write(t)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="store_true", help="nur lokale Caches verwenden")
    args = parser.parse_args()
    main(cache=args.cache)
    from fix_chart_layout import fix_html
    for name in os.listdir(OUT_DIR):
        if name.endswith(".html"):
            fix_html(os.path.join(OUT_DIR, name))
    _post_fix_loehne_html()
