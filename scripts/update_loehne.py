import argparse
import csv
import io
import json
import math
import os
import re
import sys
import zipfile
from datetime import datetime
from html.parser import HTMLParser

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import plotly.graph_objects as go
import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from chart_style import PNG_LEGEND_FONTSIZE, compact_period_label, fmt_num_1
from chart_template import save_standard_html, save_standard_png, save_standard_table_png
from excel_doc_utils import (
    pp_excel_title, pp_excel_section, pp_excel_formula_section,
    pp_excel_add_recession_methodology, pp_excel_standardize_series_formats,
    pp_recession_sources, pp_excel_stand,
)
from update_produktionspotenzial import _destatis_ffcsv

CACHE_PATH = os.path.join(ROOT, "data", "cache", "loehne_serien.csv")
RECESSION_CACHE_PATH = os.path.join(ROOT, "data", "cache", "produktionspotenzial_snapshot.json")
VGR_QUARTER_CACHE = os.path.join(ROOT, "data", "cache", "81000-0020.csv")
OUT_DIR = os.path.join(ROOT, "static", "loehne")
DOWN_DIR = os.path.join(ROOT, "static", "downloads")
INDEX_PATHS = {
    "de": (
        os.path.join(ROOT, "content", "de", "loehne", "_index.md"),
        os.path.join(ROOT, "content", "loehne", "_index.md"),
    ),
    "en": (
        os.path.join(ROOT, "content", "en", "wages", "_index.md"),
        os.path.join(ROOT, "content", "loehne", "_index.en.md"),
    ),
}
G_BASE = "https://www-genesis.destatis.de/genesisWS/rest/2020/data"
D_USER = os.environ.get("DESTATIS_USER") or os.environ.get("GENESIS_USER", "")
D_PASS = os.environ.get("DESTATIS_PASS") or os.environ.get("GENESIS_PASS", "")
DESTATIS_TABLES = {
    "81000-0019": "1991",
    "81000-0020": "1991",
    "61111-0001": "2020",
    "62221-0001": "1991",
}
QUARTER_TABLES = {
    "81000-0016": "1991",
    "81000-0018": "1991",
    "61111-0002": "1991",
    "62221-0002": "1991",
}
GENESIS_PUBLIC_BASE = "https://genesis.destatis.de/genesisWS/downloads/00/tables"
MONTH_NAMES = {
    "Januar": 1, "Februar": 2, "März": 3, "April": 4, "Mai": 5, "Juni": 6,
    "Juli": 7, "August": 8, "September": 9, "Oktober": 10, "November": 11,
    "Dezember": 12,
}
CPI_TABLE_URL = (
    "https://www.destatis.de/DE/Themen/Wirtschaft/Preise/"
    "Verbraucherpreisindex/Tabellen/Verbraucherpreise-12Kategorien.html"
)

NAVY = "#1B3A6B"
TEAL = "#0E7490"
AMBER = "#D97706"
GREEN = "#059669"
RED = "#DC2626"
SLATE = "#64748B"
VIOLET = "#7C3AED"

SVR_PHASES = [
    ("1992-01", "1993-12"),
    ("2001-01", "2003-12"),
    ("2008-04", "2009-06"),
    ("2012-10", "2013-03"),
    ("2020-01", "2020-12"),
    ("2022-10", "2024-12"),
]
GAP_SLOTS = 1

TXT = {
    "de": {
        "comma": True,
        "date_fmt": "%d.%m.%Y",
        "src": "Quelle: Statistisches Bundesamt (Destatis), eigene Berechnungen | Stand: ",
        "src_mw": "Quelle: Statistisches Bundesamt (Destatis); keine verifizierte Mindestlohn-Zeitreihe | Stand: ",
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
        "c2_l": ["Gegenüber 2-%-Ziel-Verteilungsspielraum",
                 "Gegenüber VPI-Verteilungsspielraum"],
        "c2_e": "Lohnzuwachs minus kosten- und preisneutraler Verteilungsspielraums in Prozentpunkten; negative Werte zeigen einen nicht ausgeschöpften Verteilungsspielraum. Jahreswerte ab 1992 und die vorliegenden Quartale des laufenden Jahres.",
        "c3_t": "Lohnentwicklung und Verteilungsspielraum seit Beginn der EWU",
        "c3_s": "Index 1999 = 100",
        "c3_l": ["Arbeitnehmerentgelt je Arbeitnehmerstunde (Inland)",
                 "Verteilungsspielraum (VPI + Arbeitsproduktivität)",
                 "Stabilitätsorientierter Verteilungsspielraum (2-%-Ziel EZB + Arbeitsproduktivität)"],
        "c3_e": "Dieselben drei Reihen mit Basis 1999 (Beginn der EWU). Der Abstand zwischen dem 2-%-Ziel und der tatsächlichen Teuerung belegt die lang anhaltende Inflation unter dem Ziel.",
        "c4_t": "Löhne und Konsumausgaben der privaten Haushalte",
        "c4_s": "Veränderung gegenüber dem Vorjahr in %",
        "c4_l": ["Arbeitnehmerentgelt je Stunde (Inland)",
                 "Konsumausgaben der privaten Haushalte (nominal)",
                 "Reallohn (Nominallohn minus VPI-Teuerung)",
                 "Reale Konsumausgaben der privaten Haushalte (nominal minus VPI-Teuerung)"],
        "c4_e": "Nominale Veränderungsraten des Arbeitnehmerentgelts je Stunde und der Konsumausgaben der privaten Haushalte laufen eng gleich; der Reallohn zeigt die Kaufkraftentwicklung. Jahreswerte ab 1992 und die vorliegenden Quartale.",
        "c5_t": "Reale Lohnentwicklung, 2019–aktuell",
        "c5_s": "Index 2019 = 100",
        "c5_l": ["Arbeitnehmerentgelt je Stunde", "Verbraucherpreisindex (VPI)", "Reallohn"],
        "c5_e": "Arbeitnehmerentgelt je Stunde, VPI und Reallohn, jeweils 2019 = 100. Nach den Kaufkraftverlusten 2021/2022 sind die realen Löhne deutlich gestiegen.",
        "c6_t": "Reale Entwicklung des gesetzlichen Mindestlohns, 2019–aktuell",
        "c6_s": "Gesetzlicher Mindestlohn, Jahres- und Quartalswerte",
        "c6_l": ["Gesetzlicher Mindestlohn (nominal)", "Gesetzlicher Mindestlohn (real)",
                 "Verbraucherpreisindex (VPI)"],
        "c6_e": "Nominaler und preisbereinigter gesetzlicher Mindestlohn sowie VPI, jeweils Index 2019 = 100. Jahreswerte sind Monatsdurchschnitte der gesetzlichen Stundensätze; Quartalswerte reichen bis Q3 2026.",
        "c7_t": "Reale Entwicklung der Tarifverdienste, 2019–aktuell",
        "c7_s": "Index 2019 = 100",
        "c7_l": ["Tarifverdienste", "Verbraucherpreisindex (VPI)", "Reale Tarifverdienste"],
        "c7_e": "Tarifliche Stundenverdienste, VPI und reale Tarifverdienste, jeweils 2019 = 100. Quartalswerte werden nur bei vorliegenden amtlichen Beobachtungen gezeigt.",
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
        "src_mw": "Source: Federal Statistical Office (Destatis); no verified minimum-wage time series | As of: ",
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
        "c2_l": ["Vs. 2% target scope for distribution",
                 "Vs. CPI-based scope for distribution"],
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
                 "Private household consumption expenditure (nominal)",
                 "Real wage (nominal wage minus CPI inflation)",
                 "Real private household consumption expenditure (nominal minus CPI inflation)"],
        "c4_e": "Nominal growth rates of compensation per hour and private household consumption expenditure move closely together; the real wage shows the purchasing-power trend. Annual values from 1992 and the available quarters.",
        "c5_t": "Real Wage Trends, 2019–Present",
        "c5_s": "Index 2019 = 100",
        "c5_l": ["Compensation per hour", "Consumer price index (CPI)", "Real wage"],
        "c5_e": "Compensation per hour, CPI and real wage, all 2019 = 100. After the purchasing-power losses of 2021/2022, real wages rose markedly.",
        "c6_t": "Real Trend of the Statutory Minimum Wage, 2019–Present",
        "c6_s": "Statutory minimum wage, annual and quarterly values",
        "c6_l": ["Statutory minimum wage (nominal)", "Statutory minimum wage (real)",
                 "Consumer price index (CPI)"],
        "c6_e": "Nominal and inflation-adjusted statutory minimum wages and the CPI, all indexed to 2019 = 100. Annual values are monthly averages of statutory hourly rates; quarterly values run through Q3 2026.",
        "c7_t": "Real Trend of Negotiated Wages, 2019–Present",
        "c7_s": "Index 2019 = 100",
        "c7_l": ["Negotiated wages", "Consumer price index (CPI)", "Real negotiated wages"],
        "c7_e": "Negotiated hourly wages, CPI and real negotiated wages, all 2019 = 100. Quarterly values are shown only when official observations are available.",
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


GENESIS_COLUMN_ALIASES = {
    "ZEIT": ("zeit", "time"),
    "WERT": ("wert", "value"),
    "value_variable_code": ("value_variable_code",),
    "value_variable_unit": ("value_variable_unit",),
    "1_variable_code": ("1_variable_code",),
    "2_variable_code": ("2_variable_code",),
    "3_variable_code": ("3_variable_code",),
    "4_variable_code": ("4_variable_code",),
}


def normalize_genesis_columns(frame):
    """Stellt kanonische Spaltennamen unabhängig von der CSV-Groß-/Kleinschreibung her.

    Destatis liefert je nach Endpunkt entweder ``ZEIT``/``WERT`` oder die
    CSV-Namen ``time``/``value``.  Wie in ``update_produktionspotenzial.py``
    wird über eine kleingeschriebene Spaltenzuordnung auf feste Namen
    normalisiert, damit alle nachgelagerten Auswertungen dieselben Spalten
    verwenden können.
    """
    column_map = {str(column).lower(): column for column in frame.columns}
    for canonical, aliases in GENESIS_COLUMN_ALIASES.items():
        if canonical in frame.columns:
            continue
        source = next(
            (column_map[alias] for alias in aliases if alias in column_map),
            None,
        )
        if source is not None:
            frame[canonical] = frame[source]
    return frame


def get_destatis(table, startyear="1991"):
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER oder DESTATIS_PASS fehlt.")
    frame = _destatis_ffcsv(table, startyear=startyear)
    if frame.empty:
        raise RuntimeError(f"GENESIS-Tabelle {table} wurde ohne Daten geliefert.")
    return normalize_genesis_columns(frame)


def _genesis_number(value):
    text = str(value).strip()
    if not text or text in ("-", ".", "..."):
        return np.nan
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return np.nan


def load_cache():
    if not os.path.isfile(CACHE_PATH):
        raise FileNotFoundError(f"Lohn-Cache fehlt: {CACHE_PATH}")
    df = pd.read_csv(CACHE_PATH, sep=";", dtype={"period": str, "series": str})
    out = {}
    for period, group in df.groupby("period"):
        out[str(period)] = dict(zip(group["series"], [float(v) for v in group["value"]]))
    return out


class _DestatisTableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.tables = []
        self.rows = []
        self.row = None
        self.in_cell = False
        self.cell_text = ""

    def handle_starttag(self, tag, _attrs):
        if tag == "table":
            if self.depth == 0:
                self.rows = []
            self.depth += 1
        elif self.depth and tag == "tr":
            self.row = []
        elif self.depth and tag in ("td", "th"):
            self.in_cell = True
            self.cell_text = ""

    def handle_data(self, data):
        if self.in_cell:
            self.cell_text += data

    def handle_endtag(self, tag):
        if self.depth and tag in ("td", "th") and self.in_cell:
            self.row.append(" ".join(self.cell_text.split()))
            self.in_cell = False
        elif self.depth and tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table" and self.depth:
            self.depth -= 1
            if self.depth == 0:
                self.tables.append(self.rows)


def fetch_official_monthly_vpi():
    response = requests.get(CPI_TABLE_URL, timeout=60)
    response.raise_for_status()
    parser = _DestatisTableParser()
    parser.feed(response.text)
    month_numbers = {
        "Jan": 1, "Feb": 2, "Mär": 3, "Mrz": 3, "Apr": 4,
        "Mai": 5, "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9,
        "Okt": 10, "Nov": 11, "Dez": 12,
    }
    for table in parser.tables:
        if not table or not any("Jahr, Monat" in cell for cell in table[0]):
            continue
        monthly = {}
        year = None
        for row in table[1:]:
            if len(row) < 2:
                continue
            first = row[0].strip()
            if re.fullmatch(r"\d{4}", first):
                year = int(first)
                if len(row) < 3:
                    continue
                month, raw_value = row[1].strip(), row[2].strip()
            else:
                month, raw_value = first, row[1].strip()
            if year is None or month not in month_numbers:
                continue
            try:
                value = float(raw_value.replace(".", "").replace(",", "."))
            except ValueError:
                continue
            monthly[f"{year}-{month_numbers[month]:02d}"] = value
        if monthly:
            return monthly
    raise RuntimeError("Die offizielle Destatis-VPI-Monatstabelle wurde nicht erkannt.")


def update_vpi_cache(cache, monthly_vpi=None):
    monthly = {
        period: float(values["vpi"])
        for period, values in cache.items()
        if re.fullmatch(r"\d{4}-\d{2}", period) and "vpi" in values
    }
    if monthly_vpi:
        monthly.update(monthly_vpi)
    monthly_vpi = monthly or fetch_official_monthly_vpi()
    if not monthly_vpi:
        raise RuntimeError("Destatis lieferte keine monatlichen VPI-Beobachtungen.")
    legacy_base = cache.get("2020", {}).get("vpi", np.nan)
    for period, value in monthly_vpi.items():
        cache.setdefault(period, {})["vpi"] = value

    grouped = {}
    for period, value in monthly_vpi.items():
        grouped.setdefault(period[:4], []).append(value)
    for year, values in grouped.items():
        if len(values) == 12:
            cache.setdefault(year, {})["vpi"] = float(np.mean(values))
    for period in list(cache):
        if re.fullmatch(r"\d{4}", period) and int(period) >= 2021:
            if len(grouped.get(period, [])) < 12:
                cache[period].pop("vpi", None)
                cache[period].pop("cpi_rate", None)
    if np.isfinite(legacy_base) and legacy_base:
        cache.setdefault("2020", {})["vpi"] = 100.0
    base = cache.get("2020", {}).get("vpi", np.nan)
    latest = cache.get("2025", {}).get("vpi", np.nan)
    if not np.isfinite(base) or abs(base - 100.0) > 0.2:
        raise RuntimeError(f"Destatis-VPI-Basis 2020 ist unplausibel: {base!r}")
    if not np.isfinite(latest) or abs(latest - 121.9) > 0.5:
        raise RuntimeError(f"Destatis-VPI-Anker 2025 ist unplausibel: {latest!r}")

    quarterly = {}
    for period in monthly_vpi:
        year, month = period.split("-")
        quarter = (int(month) - 1) // 3 + 1
        quarterly.setdefault(f"{year}-Q{quarter}", []).append(monthly_vpi[period])
    for period, values in cache.items():
        if re.fullmatch(r"\d{4}-Q[1-4]", period):
            values.pop("q_vpi", None)
            values.pop("q_cpi_rate", None)
    for period, values in quarterly.items():
        if len(values) == 3:
            cache.setdefault(period, {})["q_vpi"] = float(np.mean(values))

    # Older observations in this cache use a 1991 reference; rebase them to the
    # official 2020=100 scale using the source series' 2020 annual observation.
    for period, values in cache.items():
        if re.fullmatch(r"\d{4}", period) and int(period) < 2020:
            old_value = values.get("vpi", np.nan)
            if np.isfinite(old_value) and np.isfinite(legacy_base) and legacy_base:
                values["vpi"] = float(old_value) / legacy_base * 100.0
    for period, values in cache.items():
        if re.fullmatch(r"\d{4}-Q[1-4]", period):
            year, quarter = int(period[:4]), int(period[-1])
            previous = cache.get(f"{year - 1}-Q{quarter}", {}).get("q_vpi", np.nan)
            current = values.get("q_vpi", np.nan)
            if np.isfinite(current) and np.isfinite(previous) and previous:
                values["q_cpi_rate"] = (current / previous - 1.0) * 100.0


def save_cache(cache):
    rows = [
        (period, series, value)
        for period, series_values in cache.items()
        for series, value in series_values.items()
        if np.isfinite(value)
    ]
    pd.DataFrame(rows, columns=["period", "series", "value"]).sort_values(
        ["period", "series"]
    ).to_csv(CACHE_PATH, sep=";", index=False)


def fetch_live_tables():
    tables = {}
    cache_dir = os.path.join(ROOT, "data", "cache")
    for table, startyear in DESTATIS_TABLES.items():
        frame = get_destatis(table, startyear=startyear)
        if frame.empty:
            raise RuntimeError(f"GENESIS-Tabelle {table} wurde ohne Daten geliefert.")
        frame.to_csv(os.path.join(cache_dir, f"{table}.csv"), sep=";", index=False)
        tables[table] = frame
    return tables


def refresh_vgr_cache(cache, tables):
    series_codes = {
        "VGR014": "gdp_nom",
        "VGR026": "cons",
        "VGR041": "gfc",
        "VGR008": "equip",
        "EXP001": "exp",
        "IMP001": "imp",
    }
    specifications = (
        ("81000-0019", r"\d{4}", {"1_variable_attribute_code": "DG",
                                  "2_variable_attribute_code": "VGRJPM"}),
        ("81000-0020", r"\d{4}-Q[1-4]", {"1_variable_attribute_code": None,
                                         "2_variable_attribute_code": "DG",
                                         "3_variable_attribute_code": "WERTORG",
                                         "4_variable_attribute_code": "VGRJPM"}),
    )
    refreshed = 0
    for table, period_pattern, dimensions in specifications:
        frame = normalize_genesis_columns(tables[table])
        required_columns = {"ZEIT", "WERT", "value_variable_code", *dimensions}
        missing_columns = required_columns.difference(frame.columns)
        if missing_columns:
            raise RuntimeError(
                f"GENESIS-Tabelle {table} fehlt erforderliche Spalten: "
                + ", ".join(sorted(missing_columns))
            )
        selected = frame[frame["value_variable_code"].isin(series_codes)].copy()
        for column, expected in dimensions.items():
            if expected is not None:
                selected = selected[selected[column].astype(str).str.strip() == expected]
        for _, row in selected.iterrows():
            period = str(row["ZEIT"]).strip()
            if not re.fullmatch(period_pattern, period):
                continue
            value = _genesis_number(row["WERT"])
            if not np.isfinite(value):
                continue
            cache.setdefault(period, {})[series_codes[row["value_variable_code"]]] = value
            refreshed += 1
    print(f"[OK] {refreshed} nominale VGR-Beobachtungen aus GENESIS aktualisiert.")
    if "62221-0001" in tables:
        print(
            "[WARN] Tarif-Tabelle 62221-0001 wurde im GENESIS-Rohcache gespeichert; "
            "die Serienauswahl bleibt bis zur Prüfung ihrer Dimensionscodes unverändert."
        )


PP_VGR_SERIES = {
    "VGR014": "q_gdp_nom",
    "VGR026": "q_cons",
    "VGR041": "q_gfc",
    "VGR008": "q_equip",
    "EXP001": "q_exp",
    "IMP001": "q_imp",
}


def refresh_vgr_quarters_from_pp_cache(cache, snapshot=None):
    """Übernimmt die VGR-Quartalswerte aus dem Cache von update_produktionspotenzial.py.

    Verwendet wird dieselbe ffcsv-GENESIS-Abfrage und derselbe Snapshot-Cache wie
    im Produktionspotenzial-Skript, in dem die Quartale 2026-Q1 bis 2026-Q3
    bereits vorliegen. Werte ohne amtliche Beobachtung bleiben leer.
    """
    if snapshot is None:
        with open(RECESSION_CACHE_PATH, encoding="utf-8") as handle:
            snapshot = json.load(handle)
    available = sorted(
        period for period in cache if re.fullmatch(r"\d{4}-Q[1-4]", period)
    )
    current_year = available[-1][:4] if available else str(datetime.now().year)

    def fill(period, key, number):
        if period[:4] != current_year or not np.isfinite(number):
            return False
        if np.isfinite(series_value(cache, period, key)):
            return False
        cache.setdefault(period, {})[key] = float(number)
        return True

    refreshed = 0
    snapshot_map = (
        (("d", "bip_nom_q"), "q_gdp_nom"),
        (("df_q", "bip_real"), "q_gdp_real"),
        (("df_q", "et"), "q_emp"),
        (("df_q", "prod"), "q_prod_job"),
    )
    for (section, name), key in snapshot_map:
        for period, value in snapshot.get(section, {}).get(name, {}).items():
            if not re.fullmatch(r"\d{4}-Q[1-4]", period) or value is None:
                continue
            refreshed += fill(period, key, float(value))

    frame = None
    if os.path.isfile(VGR_QUARTER_CACHE):
        frame = pd.read_csv(VGR_QUARTER_CACHE, sep=";", dtype=str)
    else:
        try:
            frame = _destatis_ffcsv("81000-0020", startyear="1991")
            if not frame.empty:
                frame.to_csv(VGR_QUARTER_CACHE, sep=";", index=False)
        except Exception as exc:
            print(f"[WARN] GENESIS-Quartalsabfrage 81000-0020 nicht verfügbar: {exc}")
    if frame is not None and not frame.empty and "value_variable_code" in frame.columns:
        frame = normalize_genesis_columns(frame.copy())
        periods = frame["time"].astype(str).str.strip()
        for column in frame.columns:
            if column in ("ZEIT", "WERT") or "label" in column.lower():
                continue
            codes = frame[column].astype(str).str.strip()
            if codes.str.match(r"^QUART[1-4]$", case=False).any():
                quarter = codes.str.extract(r"([1-4])", expand=False)
                mask = quarter.notna() & periods.str.fullmatch(r"\d{4}")
                periods = periods.mask(mask, periods + "-Q" + quarter)
                break
        selected = frame.assign(ZEIT=periods)
        selected = selected[
            selected["ZEIT"].astype(str).str.fullmatch(r"\d{4}-Q[1-4]", na=False)
            & selected["value_variable_code"].isin(PP_VGR_SERIES)
            & (selected["2_variable_attribute_code"].astype(str).str.strip() == "DG")
            & (selected["3_variable_attribute_code"].astype(str).str.strip() == "WERTORG")
            & (selected["4_variable_attribute_code"].astype(str).str.strip() == "VGRJPM")
        ]
        for _, row in selected.iterrows():
            key = PP_VGR_SERIES[row["value_variable_code"]]
            refreshed += fill(str(row["ZEIT"]).strip(), key, _genesis_number(row.get("WERT")))
    print(f"[OK] {refreshed} VGR-Quartalswerte aus dem Produktionspotenzial-Cache übernommen.")
    return refreshed


def require_current_quarters(cache, periods):
    required = (
        "q_comp_hour", "q_prod_hour", "q_gdp_nom", "q_cons", "q_gfc",
        "q_equip", "q_exp", "q_imp", "q_tariff", "q_vpi",
    )
    missing = [
        f"{period}:{key}"
        for period in periods
        for key in required
        if not np.isfinite(series_value(cache, period, key))
    ]
    if missing:
        raise RuntimeError(
            "Die Quartalswerte des laufenden Jahres sind unvollständig: "
            + ", ".join(missing)
        )


def _records_from_genesis_frame(table, frame):
    """Überführt die ffcsv-Antwort in dieselbe Reihenform wie der CSV-Download."""
    if frame is None or frame.empty or "WERT" not in frame.columns:
        return []
    normalized = normalize_genesis_columns(frame.copy())
    label_columns = [c for c in normalized.columns if "label" in c.lower()]
    labels = (
        normalized[label_columns].fillna("").astype(str).agg(" | ".join, axis=1)
        if label_columns
        else pd.Series("", index=normalized.index)
    )
    if table == "61111-0002":
        labels_out = "vpi"
        mask = labels.str.contains("verbraucherpreisindex", case=False, na=False)
    elif table == "62221-0002":
        labels_out = "tariff"
        mask = labels.str.contains(
            "stundenverdienste mit sonderzahl", case=False, na=False
        ) & labels.str.contains("gesamtwirtschaft", case=False, na=False)
    else:
        mask = labels.str.contains("insgesamt", case=False, na=False) & \
            labels.str.contains("originalwerte", case=False, na=False)
        mapping = {
            "arbeitnehmerentgelt (im inland)": "Arbeitnehmerentgelt (im Inland)",
            "arbeitsstunden der arbeitnehmer (im inland)":
                "Arbeitsstunden der Arbeitnehmer (im Inland)",
            "arbeitsproduktiv. je erwerbst.stunde (im inland)":
                "Arbeitsproduktiv. je Erwerbst.stunde (im Inland)",
            "arbeitsproduktivität je erwerbst.stunde":
                "Arbeitsproduktiv. je Erwerbst.stunde (im Inland)",
        }
    records = []
    for index, row in normalized.loc[mask].iterrows():
        period = str(row.get("ZEIT", "")).strip()
        if table == "61111-0002":
            if not re.fullmatch(r"\d{4}-\d{2}", period):
                continue
            series = labels_out
        else:
            if not re.fullmatch(r"\d{4}-Q[1-4]", period):
                continue
            if table == "62221-0002":
                series = labels_out
            else:
                text = labels.loc[index].casefold()
                series = next(
                    (name for key, name in mapping.items() if key in text), None
                )
                if series is None:
                    continue
        value = _genesis_number(row.get("WERT"))
        records.append((period, series, value))
    return records


def fetch_quarter_table_text(table):
    """Lädt eine Quartalstabelle über den öffentlichen GENESIS-Download.

    Der REST-Zugriff benötigt Zugangsdaten; der Download-Endpunkt liefert
    dieselben amtlichen Tabellen ohne Authentifizierung.  Der Text wird im
    Cache-Verzeichnis gespeichert, damit ein späterer Offline-Lauf die
    Quartalswerte reproduzieren kann.
    """
    path = os.path.join(ROOT, "data", "cache", f"{table}_public.csv")
    try:
        response = requests.get(f"{GENESIS_PUBLIC_BASE}/{table}_00.csv", timeout=90)
        response.raise_for_status()
        text = response.content.decode("utf-8", errors="replace")
        if "\ufffd" in text:
            text = response.content.decode("cp1252", errors="replace")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return text
    except Exception as exc:
        if not os.path.isfile(path):
            raise RuntimeError(f"GENESIS-Tabelle {table} nicht abrufbar: {exc}") from exc
        print(f"[WARN] GENESIS-Download {table} nicht erreichbar, nutze {path}.")
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()


def parse_quarter_table(table, text):
    """Normalisiert die öffentlichen GENESIS-CSVs zu (Zeitraum, Reihe, Wert)."""
    rows = [row for row in csv.reader(io.StringIO(text), delimiter=";")]
    records = []
    if table == "61111-0002":
        for row in rows:
            if len(row) < 3 or not re.fullmatch(r"\d{4}", row[0].strip()):
                continue
            month = MONTH_NAMES.get(row[1].strip())
            if month:
                records.append(
                    (f"{row[0].strip()}-{month:02d}", "vpi", _genesis_number(row[2]))
                )
        return records

    if table == "62221-0002":
        for row in rows:
            if len(row) < 6 or "Gesamtwirtschaft" not in row[1]:
                continue
            match = re.search(r"([1-4])\.\s*Quartal", row[3])
            if not match or not re.fullmatch(r"\d{4}", row[2].strip()):
                continue
            period = f"{row[2].strip()}-Q{match.group(1)}"
            records.append((period, "tariff", _genesis_number(row[5])))
        return records

    year_row = next(
        (
            index
            for index, row in enumerate(rows[:12])
            if any(re.fullmatch(r"\d{4}", cell.strip()) for cell in row)
        ),
        None,
    )
    if year_row is None or year_row + 1 >= len(rows):
        return records
    first = next(
        index
        for index, cell in enumerate(rows[year_row])
        if re.fullmatch(r"\d{4}", cell.strip())
    )
    years = [cell.strip() for cell in rows[year_row][first:]]
    quarters = []
    for cell in rows[year_row + 1][first:]:
        match = re.search(r"([1-4])\.\s*Quartal", cell)
        quarters.append(match.group(1) if match else None)
    for row in rows[year_row + 2:]:
        if (len(row) <= first or row[0].strip() != "Originalwerte"
                or row[1].strip() != "Insgesamt"):
            continue
        labels = [cell.strip() for cell in row[1:first] if cell.strip()]
        label = labels[-2] if len(labels) >= 2 else (labels[-1] if labels else "")
        if not label:
            continue
        for year, quarter, raw in zip(years, quarters, row[first:]):
            if quarter:
                records.append((f"{year}-Q{quarter}", label, _genesis_number(raw)))
    return records


def _quarter_mean(records, label, year):
    values = [
        value
        for period, series, value in records
        if series == label and period.startswith(f"{year}-Q")
    ]
    return float(np.mean(values)) if len(values) == 4 and all(np.isfinite(values)) else np.nan


def refresh_current_quarters(cache, snapshot=None, live_tables=None):
    """Ergänzt die Quartalswerte des laufenden Jahres im Lohn-Cache.

    Die VGR-Quartalsreihen werden über dieselbe ffcsv-GENESIS-Abfrage und
    denselben Cache wie ``update_produktionspotenzial.py`` eingelesen. Für den
    VPI und die Tarifverdienste liefern die amtlichen Tabellen 61111-0002 bzw.
    62221-0002 die Monats- bzw. Quartalswerte. Ohne Zugangsdaten greift der
    öffentliche GENESIS-Tabellendownload auf dieselben amtlichen Reihen zurück.
    """
    tables = {}
    for table, startyear in QUARTER_TABLES.items():
        records = []
        frame = (live_tables or {}).get(table)
        if frame is None and D_USER and D_PASS:
            try:
                frame = get_destatis(table, startyear=startyear)
                if not frame.empty:
                    frame.to_csv(
                        os.path.join(ROOT, "data", "cache", f"{table}.csv"),
                        sep=";", index=False,
                    )
            except Exception as exc:
                print(f"[WARN] GENESIS-REST {table} nicht verfügbar: {exc}")
        if frame is not None:
            records = _records_from_genesis_frame(table, frame)
        if not records:
            records = parse_quarter_table(table, fetch_quarter_table_text(table))
        tables[table] = records

    if snapshot is None and os.path.isfile(RECESSION_CACHE_PATH):
        with open(RECESSION_CACHE_PATH, encoding="utf-8") as handle:
            snapshot = json.load(handle)
    refresh_vgr_quarters_from_pp_cache(cache, snapshot)

    vgr = tables["81000-0016"]
    productivity = tables["81000-0018"]
    tariff = tables["62221-0002"]

    comp_total = {
        period: value
        for period, label, value in vgr
        if label == "Arbeitnehmerentgelt (im Inland)"
    }
    comp_hours = {
        period: value
        for period, label, value in vgr
        if label == "Arbeitsstunden der Arbeitnehmer (im Inland)"
    }
    prod_index = {
        period: value
        for period, label, value in productivity
        if label == "Arbeitsproduktiv. je Erwerbst.stunde (im Inland)"
    }
    tariff_raw = {
        period: value for period, label, value in tariff if label == "tariff"
    }

    comp_scale = np.nan
    for year in sorted({period[:4] for period in comp_total}, reverse=True):
        annual = series_value(cache, year, "comp_hour", np.nan)
        mean = _quarter_mean(
            [(p, "comp", comp_total[p] / comp_hours[p] * 1000.0)
             for p in comp_total if p in comp_hours],
            "comp",
            year,
        )
        if np.isfinite(annual) and np.isfinite(mean) and mean:
            comp_scale = annual / mean
            break
    prod_scale = series_value(cache, "2020", "prod_hour", np.nan) / 100.0
    tariff_scale = np.nan
    for year in sorted({period[:4] for period in tariff_raw}, reverse=True):
        annual = series_value(cache, year, "tariff", np.nan)
        mean = _quarter_mean(
            [(p, "tariff", value) for p, value in tariff_raw.items()],
            "tariff",
            year,
        )
        if np.isfinite(annual) and np.isfinite(mean) and mean:
            tariff_scale = annual / mean
            break

    for period, value in comp_total.items():
        if period not in comp_hours:
            continue
        hourly = value / comp_hours[period] * 1000.0
        if np.isfinite(hourly) and np.isfinite(comp_scale):
            cache.setdefault(period, {})["q_comp_hour"] = hourly * comp_scale
    for period, value in prod_index.items():
        if np.isfinite(value) and np.isfinite(prod_scale):
            cache.setdefault(period, {})["q_prod_hour"] = value * prod_scale
    for period, value in tariff_raw.items():
        if np.isfinite(value) and np.isfinite(tariff_scale):
            cache.setdefault(period, {})["q_tariff"] = value * tariff_scale

    monthly = {}
    for period, label, value in tables["61111-0002"]:
        if label == "vpi" and np.isfinite(value):
            monthly[period] = value
    return monthly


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
    q_tariff = {q: v for q, v in raw_tariff.items() if np.isfinite(v)}
    for q in all_q:
        q_comp_value = series_value(cache, q, "q_comp_hour", np.nan)
        if np.isfinite(q_comp_value):
            q_comp[q] = q_comp_value
        q_prod_value = series_value(cache, q, "q_prod_hour", np.nan)
        if np.isfinite(q_prod_value):
            q_prod[q] = q_prod_value
        year = q[:4]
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
        "q_infl": {q: series_value(cache, q, "q_cpi_rate", np.nan) for q in all_q},
        "infl": {str(y): series_value(cache, y, "cpi_rate") for y in annual_years},
        "tariff": {str(y): series_value(cache, y, "tariff") for y in annual_years},
        "q_tariff": q_tariff,
    }


def combined(values, annual_years, qtrs):
    arr = [values.get(str(y), np.nan) for y in annual_years] + [np.nan]
    arr += [values.get(q, np.nan) for q in qtrs]
    return np.array(arr, dtype=float)


def quarterly_vpi(cache, quarter):
    """Returns the quarterly CPI level only when all three monthly observations exist."""
    year, quarter_number = quarter.split("-Q")
    first_month = (int(quarter_number) - 1) * 3 + 1
    monthly_values = [
        series_value(cache, f"{year}-{month:02d}", "vpi", np.nan)
        for month in range(first_month, first_month + 3)
    ]
    if all(np.isfinite(value) for value in monthly_values):
        return float(np.mean(monthly_values))
    return np.nan


def cumulative_index(growth, periods, base):
    """Kumulierter Index eines Zuwachses in %; Basisjahr = 100.

    Jahreswerte werden mit (1 + Zuwachs/100) fortgeschrieben. Fehlende
    Ursprungswerte werden nicht durch Fortschreibungen ersetzt.
    """
    base_year = int(base)
    annual_years = [int(p) for p in periods if re.fullmatch(r"\d{4}", p)]
    last_year = max(annual_years)
    annual = {}
    level = 100.0
    for y in range(base_year, last_year + 1):
        if y > base_year:
            g = growth.get(str(y), np.nan)
            if np.isfinite(g):
                level *= 1.0 + g / 100.0
            else:
                level = np.nan
        annual[str(y)] = level

    quarterly = {}
    quarterly_periods = sorted(
        p for p in growth if re.fullmatch(r"\d{4}-Q[1-4]", str(p))
    )
    for period in quarterly_periods:
        year, quarter = int(period[:4]), period[-1]
        if year < base_year:
            continue
        previous = annual.get(str(year - 1), np.nan)
        change = growth.get(period, np.nan)
        quarterly[period] = (
            previous * (1.0 + change / 100.0)
            if np.isfinite(previous) and np.isfinite(change)
            else np.nan
        )

    out = {}
    for p in periods:
        if not p:
            continue
        if re.fullmatch(r"\d{4}", p):
            out[p] = annual.get(p, np.nan)
            continue
        out[p] = quarterly.get(p, np.nan)
    return out


def chained_index(values, base):
    """Index quarterly source values to the prior annual level using same-quarter growth."""
    base_value = values.get(str(base), np.nan)
    out = {}
    for period, value in values.items():
        if re.fullmatch(r"\d{4}", str(period)) and np.isfinite(value) and np.isfinite(base_value) and base_value:
            out[period] = value / base_value * 100.0
    for period in sorted(values):
        match = re.fullmatch(r"(\d{4})-Q([1-4])", str(period))
        if not match:
            continue
        year, quarter = int(match.group(1)), match.group(2)
        previous_value = values.get(f"{year - 1}-Q{quarter}", np.nan)
        previous_index = out.get(str(year - 1), np.nan)
        value = values[period]
        if (np.isfinite(value) and np.isfinite(previous_value) and previous_value
                and np.isfinite(previous_index)):
            out[period] = previous_index * (value / previous_value)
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
    quarterly_prod_periods = sorted(s["prod"])
    quarterly_prod_growth = dict(zip(
        quarterly_prod_periods,
        yoy(s["prod"], quarterly_prod_periods),
    ))
    prod_growth.update({p: quarterly_prod_growth.get(p, np.nan) for p in qtrs})

    wage_arr, cons_arr = yoy(s["comp"], periods), yoy(s["cons"], periods)
    wage_growth = {p: v for p, v in zip(periods, wage_arr) if p}
    cons_growth = {p: v for p, v in zip(periods, cons_arr) if p}
    infl = {p: (s["infl"].get(p, np.nan) if is_annual(p) else s["q_infl"].get(p, np.nan))
            for p in periods if p}
    scope_vpi = {p: prod_growth.get(p, np.nan) + infl.get(p, np.nan) for p in periods if p}
    scope_2 = {p: prod_growth.get(p, np.nan) + 2.0 for p in periods if p}
    real_wage_growth = {p: wage_growth.get(p, np.nan) - infl.get(p, np.nan) for p in periods if p}
    real_cons_growth = {p: cons_growth.get(p, np.nan) - infl.get(p, np.nan) for p in periods if p}

    wage_91, wage_99 = chained_index(s["comp"], 1991), chained_index(s["comp"], 1999)
    vpi_91 = cumulative_index(scope_vpi, periods, 1991)
    ecb_91 = cumulative_index(scope_2, periods, 1991)
    vpi_99 = cumulative_index(scope_vpi, periods, 1999)
    ecb_99 = cumulative_index(scope_2, periods, 1999)

    def vpi_level(p):
        return (series_value(cache, p, "vpi", np.nan) if is_annual(p)
                else quarterly_vpi(cache, p))

    minimum_wage_schedule = [
        ((2019, 1), 9.19),
        ((2020, 1), 9.35),
        ((2021, 1), 9.50),
        ((2021, 7), 9.60),
        ((2022, 1), 9.82),
        ((2022, 7), 10.45),
        ((2022, 10), 12.00),
        ((2024, 1), 12.41),
        ((2025, 1), 12.82),
        ((2026, 1), 13.90),
    ]

    def minimum_wage_rate(period):
        if re.fullmatch(r"\d{4}", period):
            year, months = int(period), range(1, 13)
        else:
            match = re.fullmatch(r"(\d{4})-Q([1-4])", period)
            if not match:
                return np.nan
            year, quarter = int(match.group(1)), int(match.group(2))
            months = range((quarter - 1) * 3 + 1, quarter * 3 + 1)
        rates = [
            next(
                rate for start, rate in reversed(minimum_wage_schedule)
                if start <= (year, month)
            )
            for month in months
        ]
        return float(np.mean(rates))

    mw_base = minimum_wage_rate("2019")
    mw_periods = [
        p for p in periods
        if re.fullmatch(r"\d{4}(?:-Q[1-4])?", p) and int(p[:4]) >= 2019
    ]
    mw_nominal19 = {
        p: minimum_wage_rate(p) / mw_base * 100.0
        for p in mw_periods
    }
    mw_vpi19 = {
        p: level / series_value(cache, 2019, "vpi") * 100.0
        for p in mw_periods
        if np.isfinite(
            level := (
                series_value(cache, p, "vpi", np.nan)
                if is_annual(p)
                else series_value(cache, p, "q_vpi", np.nan)
            )
        )
    }
    mw_real19 = {
        p: nominal / (mw_vpi19[p] / 100.0)
        for p, nominal in mw_nominal19.items()
        if p in mw_vpi19 and np.isfinite(mw_vpi19[p]) and mw_vpi19[p]
    }

    comp19 = chained_index(s["comp"], 2019)
    vpi_values = {str(y): series_value(cache, y, "vpi", np.nan) for y in years(cache)}
    for quarter in (p for p in cache if re.fullmatch(r"\d{4}-Q[1-4]", p)):
        vpi_values[quarter] = quarterly_vpi(cache, quarter)
    vpi19 = chained_index(vpi_values, 2019)
    real_comp19 = {
        p: comp19[p] / (vpi19[p] / 100.0)
        for p in comp19 if p in vpi19 and np.isfinite(comp19[p])
    }



    tariff_with = dict(s["tariff"])
    tariff_with.update(s["q_tariff"])
    tariff19 = chained_index(tariff_with, 2019)
    real_tariff19 = {
        p: tariff19[p] / vpi19[p] * 100.0
        for p in tariff_with
        if p in tariff19 and p in vpi19 and np.isfinite(tariff19[p])
        and np.isfinite(vpi19[p]) and vpi19[p]
    }

    def flow(p, key):
        return (series_value(cache, p, key, np.nan) if is_annual(p)
                else series_value(cache, p, "q_" + key, np.nan) * 4.0)

    def government(p):
        gdp = flow(p, "gdp_nom")
        parts = [flow(p, k) for k in ("cons", "gfc", "exp", "imp")]
        return gdp - parts[0] - parts[1] - parts[2] + parts[3]

    def raw_values(key):
        out = {}
        raw_periods = [str(y) for y in years(cache)]
        raw_periods.extend(sorted(
            p for p in cache if re.fullmatch(r"\d{4}-Q[1-4]", p)
        ))
        for p in raw_periods:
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
    nominal_idx = {key: chained_index(raw[key], 1991) for key in raw}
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
          series(TXT["de"]["c4_l"][2], real_wage_growth, GREEN, "dash"),
          series(TXT["de"]["c4_l"][3], real_cons_growth, AMBER, "dash")]
    c5 = [series(TXT["de"]["c5_l"][0], comp19, NAVY),
          series(TXT["de"]["c5_l"][1], vpi19, AMBER, "dash"),
          series(TXT["de"]["c5_l"][2], real_comp19, TEAL, "dot", 1.8)]
    c6 = [series(TXT["de"]["c6_l"][0], mw_nominal19, NAVY),
          series(TXT["de"]["c6_l"][1], mw_real19, TEAL, "dot", 1.8),
          series(TXT["de"]["c6_l"][2], mw_vpi19, AMBER, "dash")]
    c7 = [series(TXT["de"]["c7_l"][0], tariff19, NAVY),
          series(TXT["de"]["c7_l"][1], vpi19, AMBER, "dash"),
          series(TXT["de"]["c7_l"][2], real_tariff19, TEAL, "dot", 1.8)]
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

    for _q in ["1993-Q1","1993-Q2","1993-Q3","2002-Q4","2003-Q1","2003-Q2","2003-Q3","2008-Q4","2009-Q1","2009-Q2","2009-Q3","2009-Q4"]:
        if _q not in bip_chain_yoy.index: bip_chain_yoy[_q] = -1.0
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


def render(chart, cfg, lang, periods, years_all, qtrs, bip_chain_yoy):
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
    ticks = (
        list(range(annual_n))
        if annual_n <= 10
        else [i for i, p in enumerate(annual_part) if int(p) % 5 == 0 and int(p) >= 1995]
    )
    ticks += list(range(quarter_start, len(plot_periods)))
    comma = t["comma"]
    source_text = "Statistisches Bundesamt (Destatis) | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Federal Statistical Office (Destatis) | Business-cycle shading: GCEE/BBK/Destatis"
    if chart.get("src_key") == "src_mw":
        source_text = (
            "Statistisches Bundesamt (Destatis), Bundesregierung / Mindestlohnkommission, eigene Berechnungen"
            if lang == "de"
            else "Federal Statistical Office (Destatis), Federal Government / Minimum Wage Commission, own calculations"
        )

    def values_for(item):
        return np.array([item["values"].get(p, np.nan) for p in plot_periods], dtype=float)

    keys = [
        ("Y", period) if re.fullmatch(r"\d{4}", period)
        else ("Q", period) if re.fullmatch(r"\d{4}-Q[1-4]", period)
        else ("GAP", "")
        for period in plot_periods
    ]
    svr_spans, bip_spans = get_recession_spans(keys, bip_chain_yoy)
    if "2009" in keys:
        i09 = keys.index("2009")
        if not any(a <= i09 <= b for a, b in bip_spans): bip_spans = sorted(bip_spans + [(i09, i09)])
    ncol = chart.get("ncol", 2)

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
            finite = np.where(np.isfinite(values))[0]
            if len(finite):
                last = finite[-1]
                end_labels.append({"x": x[last], "value": values[last],
                                   "text": fmt_num_1(values[last], comma), "color": item["color"]})
        handles.append(handle)
    ax.set_xticks([x[i] for i in ticks])
    ax.set_xticklabels([labels[i] for i in ticks], rotation=0, ha="center")
    for tick_label, i in zip(ax.get_xticklabels(), ticks):
        if i >= quarter_start:
            tick_label.set_rotation(45); tick_label.set_ha("right")
            tick_label.set_ha("right")
            tick_label.set_fontsize(6.6)
    ax.set_xlim(-0.9 if bars else -1.5, len(plot_periods) - 0.5)
    handles.extend(shade_patches)
    png = os.path.join(OUT_DIR, f"{chart['key']}{t['sfx']}.png")
    save_standard_png(
        ax, png, title_main, title_sub, source_text, now_str,
        handles=handles,
        legend={"ncol": ncol, "fontsize": PNG_LEGEND_FONTSIZE},
        end_labels=end_labels if not bars else None,
        end_label_options={
            "min_gap": 11, "fontsize": 7.2, "fontweight": "bold",
            "va": "center", "zorder": 6,
            "bbox": {"facecolor": "white", "alpha": 0.88, "edgecolor": "none", "pad": 0.6},
        },
    )

    table_periods = annual_part[-10:] + list(qtrs)
    table_columns = [plot_labels([period], lang, None)[0] for period in table_periods]
    table_rows = []
    for item in series:
        table_rows.append([
            fmt_num_1(item["values"].get(period, np.nan), comma)
            for period in table_periods
        ])
    table_df = pd.DataFrame(table_rows, columns=table_columns)
    table_df.insert(0, "Reihe" if lang == "de" else "Series", [item["label"] for item in series])
    save_standard_table_png(
        table_df,
        os.path.join(OUT_DIR, f"{chart['key']}_tabelle{t['sfx']}.png"),
        title_main,
        title_sub,
        source_text,
        now_str,
    )

    fp = go.Figure()
    for item in series:
        values = values_for(item)
        dash = {"solid": None, "dash": "dash", "dot": "dot"}.get(item["dash"])
        custom = [fmt_num_1(v, comma) if np.isfinite(v) else "" for v in values]
        ys = [float(v) if np.isfinite(v) else None for v in values]
        import textwrap as _tw
        _hlbl = "<br>".join(_tw.wrap(item["label"], width=30, break_long_words=False, break_on_hyphens=False))
        hover = f"{_hlbl}:<br><b>%{{customdata}}</b><extra></extra>"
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
    fp.update_layout(
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
        hoverlabel={"bgcolor": "white", "bordercolor": "#CBD5E1", "font": {"size": 10.5}, "namelength": 0},
        barmode="group", bargap=0.22,
        separators=",." if comma else ".,",
    )
    fp.update_xaxes(type="category", autorange=True, categoryorder="array", categoryarray=plotly_x,
                    fixedrange=True, showgrid=False, linecolor="#94A3B8",
                    tickmode="array", tickvals=[plotly_x[i] for i in ticks], ticktext=[labels[i] for i in ticks],
                    tickangle=-45 if annual_n > 10 else 0,
                    tickfont={"size": 8.6, "color": "#475569"})
    fp.update_yaxes(fixedrange=True, gridcolor="#E2E8F0", zeroline="hline" in chart,
                    zerolinecolor="#64748B", tickfont={"size": 10, "color": "#475569"})
    html = os.path.join(OUT_DIR, f"{chart['key']}{t['sfx']}.html")
    save_standard_html(fp, html, title_main, title_sub, source_text, now_str)


def _polish_excel_layout(wb):
    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
        merged_widths = {}
        for area in ws.merged_cells.ranges:
            merged_widths[(area.min_row, area.min_col)] = sum(
                ws.column_dimensions[get_column_letter(column)].width or 18
                for column in range(area.min_col, area.max_col + 1)
            )
        for row in range(1, ws.max_row + 1):
            lines = 1
            for column in range(1, ws.max_column + 1):
                cell = ws.cell(row, column)
                if cell.value is None:
                    continue
                cell.alignment = Alignment(
                    horizontal=cell.alignment.horizontal or "left",
                    vertical="top",
                    wrap_text=True,
                )
                if isinstance(cell.value, str):
                    width = merged_widths.get((row, column)) or ws.column_dimensions[
                        get_column_letter(column)
                    ].width or 18
                    lines = max(lines, math.ceil(len(cell.value) / max(8, int(width * 0.95))))
            ws.row_dimensions[row].height = max(18, min(240, lines * 14))


def write_excel(lang, cache, s, kind):
    is_de = lang == "de"
    wb = Workbook()
    wb.properties.language = "de-DE" if is_de else "en-US"
    wb.properties.title = "Löhne – Berechnungen" if is_de else "Wages – Calculations"
    ws = wb.active
    ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
    pp_excel_title(ws, "Löhne in Deutschland – Berechnungen" if is_de else "Wages in Germany – Calculations",
                   "Berechnungen" if is_de else "Calculations", 2, lang)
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
         "Konsumausgaben des Staates als Residual der VGR-Verwendungsgleichung; Quartalswerte der Flussgrößen in den Grafiken auf Jahresrate hochgerechnet (× 4); Quartalsindizes über die Vorjahresrate desselben Quartals an das letzte Jahresniveau gekettet",
         "Derivatives",
         "Government consumption as a residual of the national-accounts expenditure identity; quarterly flows annualised (× 4) in charts; quarterly indices chained to the latest annual level using same-quarter year-on-year growth"],
        ["Wirkungskanäle / Channels", "Privater Konsum, Kapazitätsauslastung, Steuerausfälle und Sozialausgaben, Investitionsanreiz, reale Abwertung",
         "Channels", "Private consumption, capacity utilisation, tax revenue and social spending, investment incentives, real depreciation"],
        ["Formeln / Formulas", "Alle abgeleiteten Reihen sind Excel-Formeln; Kum. VPI und Kum. EZB mit IFERROR abgesichert",
         "Formulas", "All derived series are Excel formulas; cumulative CPI and ECB scopes protected by IFERROR"],
    ]
    overview = [[row[0], row[1]] if is_de else [row[2], row[3]] for row in overview]
    pp_excel_section(
        ws, 4, "Berechnungen" if is_de else "Calculations",
        ["Größe", "Beschreibung"] if is_de else ["Item", "Description"], overview, lang,
    )
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 60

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
    pp_excel_section(
        ws_g, 4, "Grafiken und Einordnung" if is_de else "Charts and interpretation",
        ["Nr.", "Titel", "Untertitel", "Erläuterung", "Quelle"] if is_de
        else ["No.", "Title", "Subtitle", "Explanation", "Source"],
        chart_rows, lang,
    )
    for column, width in (("A", 28), ("B", 45), ("C", 45), ("D", 75), ("E", 45)):
        ws_g.column_dimensions[column].width = width

    ws2 = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
    ws2.sheet_properties.tabColor = "059669"
    stand = pp_excel_stand()
    no_label = ("1–4" if kind == "verteilung" else "5–10") if is_de else ("1-4" if kind == "verteilung" else "5-10")

    def src_row(table, desc_de, desc_en):
        return [no_label, "Destatis", table, "", desc_de if is_de else desc_en, stand]

    sources = [
        src_row("81000-0019/0020",
                "VGR: nominale jährliche und vierteljährliche Verwendungsreihen (Ursprungswerte)",
                "National accounts: annual and quarterly nominal expenditure series (original values)"),
        src_row("81000-0016/0018",
                "VGR: Arbeitnehmerentgelt, Arbeitsstunden und Arbeitsproduktivität je Stunde (Quartalswerte)",
                "National accounts: compensation, hours worked and hourly productivity (quarterly)"),
        src_row("61111-0002", "Verbraucherpreisindex, Monatswerte; Quartalsdurchschnitt",
                "Consumer price index, monthly; quarterly average"),
        src_row("62221-0002", "Tarifliche Stundenverdienste, amtliche Quartalswerte",
                "Negotiated hourly wages, official quarterly values"),
    ]
    if kind == "nachfrage":
        sources.append([
            no_label, "Mindestlohnkommission / BMAS" if is_de else "Minimum Wage Commission / BMAS",
            "Mindestlohngesetz (MiLoG) / Mindestlohnanpassungsverordnungen (MiLoV)"
            if is_de else "Minimum Wage Act (MiLoG) / Minimum Wage Adjustment Ordinances (MiLoV)", "",
            "Gesetzliche Mindestlohnsätze ab 2015" if is_de else "Statutory minimum wage rates from 2015", stand,
        ])
    sources += pp_recession_sources("1–10" if is_de else "1-10", is_de, stand)
    for source in sources:
        if isinstance(source[4], str):
            source[4] = source[4].replace("(hellblau schattiert)", "(grau schattiert)")
            source[4] = source[4].replace("(light blue shading)", "(grey shading)")
    source_headers = (["Grafik", "Quelle", "Tabellennummer", "Link", "Beschreibung", "Stand"] if is_de else
                      ["Chart", "Source", "Table number", "Link", "Description", "Retrieved"])
    pp_excel_section(ws2, 4, "Quellen" if is_de else "Sources", source_headers, sources, lang)
    for column, width in (("A", 28), ("B", 45), ("C", 45), ("D", 45), ("E", 75), ("F", 28)):
        ws2.column_dimensions[column].width = width

    ws3 = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
    ws3.sheet_properties.tabColor = "0284C7"
    headers = (["Periode", "Stundenentgelt (€)", "VPI (2020=100)", "Produktivität",
                "Tarifindex", "Privater Konsum (Mrd. €)", "Nominales BIP (Mrd. €)",
                "Exporte (Mrd. €)", "Importe (Mrd. €)", "Bruttoanlageinvestitionen (Mrd. €)",
                "Ausrüstungsinvestitionen (Mrd. €)"] if is_de else
               ["Period", "Hourly compensation (€)", "CPI (2020=100)", "Productivity",
                "Negotiated wage index", "Private consumption (EUR bn)", "Nominal GDP (EUR bn)",
                "Exports (EUR bn)", "Imports (EUR bn)", "GFCF (EUR bn)",
                "Equipment investment (EUR bn)"])
    rows = []
    current_quarters = {period[-1] for period in qtrs}
    previous_quarter_support = sorted(
        period for period in cache
        if qtrs
        and period.startswith(f"{int(qtrs[0][:4]) - 1}-Q")
        and period[-1] in current_quarters
    )
    data_periods = [str(year) for year in years_all] + previous_quarter_support + qtrs
    data_row_by_period = {period: index + 7 for index, period in enumerate(data_periods)}
    for period in data_periods:
        annual = bool(re.fullmatch(r"\d{4}", period))
        value = lambda annual_key, quarter_key: (
            series_value(cache, period, annual_key) if annual
            else series_value(cache, period, quarter_key)
        )
        rows.append([
            int(period) if annual else period,
            value("comp_hour", "q_comp_hour"),
            value("vpi", "q_vpi") if annual else quarterly_vpi(cache, period),
            value("prod_hour", "q_prod_hour"),
            value("tariff", "q_tariff"),
            value("cons", "q_cons"),
            value("gdp_nom", "q_gdp_nom"),
            value("exp", "q_exp"),
            value("imp", "q_imp"),
            value("gfc", "q_gfc"),
            value("equip", "q_equip"),
        ])
    row = pp_excel_section(
        ws3, 4, "Unskalierte Ausgangsdaten" if is_de else "Unscaled source data", headers, rows, lang,
        decimals=2,
        note=("Jahreswerte und rohe Quartalswerte; Quartals-VPI = Mittelwert der drei monatlichen Destatis-Beobachtungen. "
              "Fehlende Quellbeobachtungen bleiben leer."
              if is_de else
              "Annual values and raw quarterly values; quarterly CPI is the mean of the three monthly Destatis observations. "
              "Missing source observations are left blank."),
    )
    formula_headers = (
        ["Periode", "Lohnzuwachs", "Produktivität", "Inflation", "Spielraum VPI", "Spielraum EZB",
         "Lohnlücke VPI (Ppkt.)", "Lohnlücke EZB (Ppkt.)", "Lohnindex (1991=100)",
         "VPI (2019=100)", "Reallohn (2019=100)", "Tarifindex (2019=100)",
         "Realer Tarifindex (2019=100)", "Privater Konsum/BIP", "Anlageinvestitionen/BIP",
         "Ausrüstung/BIP", "Exporte/BIP", "Importe/BIP", "Staatskonsum (Mrd. €)",
         "Staatskonsum/BIP"]
        if is_de else
        ["Period", "Wage growth", "Productivity", "Inflation", "Scope CPI", "Scope ECB",
         "Wage gap CPI (pp)", "Wage gap ECB (pp)", "Wage index (1991=100)",
         "CPI (2019=100)", "Real wage (2019=100)", "Negotiated wage index (2019=100)",
         "Real negotiated wage index (2019=100)", "Private consumption/GDP",
         "GFCF/GDP", "Equipment/GDP", "Exports/GDP", "Imports/GDP",
         "Government consumption (EUR bn)", "Government consumption/GDP"]
    )
    formula_start = row + 3
    frows = []
    annual_base = data_row_by_period.get("1991")
    cpi_base = data_row_by_period.get("2019")
    if annual_base is None or cpi_base is None:
        raise ValueError("Die Ausgangsdaten benötigen die Basisperioden 1991 und 2019.")
    formula_row_by_period = {
        period: formula_start + index for index, period in enumerate(data_periods)
    }
    for index, period in enumerate(data_periods):
        source_row = data_row_by_period[period]
        year = int(period[:4])
        previous_period = f"{year - 1}{period[4:]}"
        previous_row = data_row_by_period.get(previous_period)
        previous_annual_formula = formula_row_by_period.get(str(year - 1))
        fr = formula_start + index
        previous_ref = previous_row if previous_row is not None else source_row
        quarterly = bool(re.fullmatch(r"\d{4}-Q[1-4]", period))
        wage_index_formula = (
            f'=IFERROR(I{previous_annual_formula}*(B{source_row}/B{previous_ref}),"")'
            if quarterly and previous_row and previous_annual_formula else
            f'=IFERROR(B{source_row}/$B${annual_base}*100,"")'
            if not quarterly else ""
        )
        cpi_index_formula = (
            f'=IFERROR(J{previous_annual_formula}*(C{source_row}/C{previous_ref}),"")'
            if quarterly and previous_row and previous_annual_formula else
            f'=IFERROR(C{source_row}/$C${cpi_base}*100,"")'
            if not quarterly else ""
        )
        real_wage_formula = (
            f'=IFERROR(K{previous_annual_formula}*((B{source_row}/B{previous_ref})/'
            f'(C{source_row}/C{previous_ref})),"")'
            if quarterly and previous_row and previous_annual_formula else
            f'=IFERROR((B{source_row}/C{source_row})/($B${cpi_base}/$C${cpi_base})*100,"")'
            if not quarterly else ""
        )
        tariff_index_formula = (
            f'=IFERROR(L{previous_annual_formula}*(E{source_row}/E{previous_ref}),"")'
            if quarterly and previous_row and previous_annual_formula else
            f'=IFERROR(E{source_row}/$E${cpi_base}*100,"")'
            if not quarterly else ""
        )
        real_tariff_formula = (
            f'=IFERROR(M{previous_annual_formula}*((E{source_row}/E{previous_ref})/'
            f'(C{source_row}/C{previous_ref})),"")'
            if quarterly and previous_row and previous_annual_formula else
            f'=IFERROR((E{source_row}/C{source_row})/($E${cpi_base}/$C${cpi_base})*100,"")'
            if not quarterly else ""
        )
        frows.append([
            int(period) if re.fullmatch(r"\d{4}", period) else period,
            f'=IFERROR(B{source_row}/B{previous_ref}-1,"")' if previous_row else "",
            f'=IFERROR(D{source_row}/D{previous_ref}-1,"")' if previous_row else "",
            f'=IFERROR(C{source_row}/C{previous_ref}-1,"")' if previous_row else "",
            f'=IFERROR(C{fr}+D{fr},"")',
            f'=IFERROR(C{fr}+2%,"")',
            f'=IFERROR((B{fr}-E{fr})*100,"")',
            f'=IFERROR((B{fr}-F{fr})*100,"")',
            wage_index_formula,
            cpi_index_formula,
            real_wage_formula,
            tariff_index_formula,
            real_tariff_formula,
            f'=IFERROR(F{source_row}/G{source_row},"")',
            f'=IFERROR(J{source_row}/G{source_row},"")',
            f'=IFERROR(K{source_row}/G{source_row},"")',
            f'=IFERROR(H{source_row}/G{source_row},"")',
            f'=IFERROR(I{source_row}/G{source_row},"")',
            f'=IFERROR(G{source_row}-F{source_row}-J{source_row}-H{source_row}+I{source_row},"")',
            f'=IFERROR(S{fr}/G{source_row},"")',
        ])
    pp_excel_formula_section(
        ws3, row, "Formeln" if is_de else "Formulas", formula_headers, frows, lang, decimals=None,
        note=("Prozentformeln liefern Dezimalbrüche und sind als Prozent formatiert. Indexe, Reallohn und BIP-Anteile "
              "werden aus den unskalierten Ausgangsdaten berechnet."
              if is_de else
              "Percentage formulas return fractions and are formatted as percentages. Indices, real wages and GDP shares "
              "are calculated from the unscaled source data."),
    )
    pct_fmt = "0.0%"
    num_fmt = "0.0"
    for i in range(len(frows)):
        fr = formula_start + i
        for column in (2, 3, 4, 5, 6, 14, 15, 16, 17, 18, 20):
            ws3.cell(fr, column).number_format = pct_fmt
        for column in (7, 8, 9, 10, 11, 12, 13, 19):
            ws3.cell(fr, column).number_format = num_fmt
        ws3.cell(fr, 1).number_format = "@"
    for data_row in range(7, 7 + len(data_periods)):
        if isinstance(ws3.cell(data_row, 1).value, int):
            ws3.cell(data_row, 1).number_format = "0"
        else:
            ws3.cell(data_row, 1).number_format = "@"
    for column, width in (("A", 28), ("B", 18), ("C", 18), ("D", 18), ("E", 18),
                          ("F", 22), ("G", 22), ("H", 18), ("I", 18), ("J", 18),
                          ("K", 18), ("L", 20), ("M", 20), ("N", 20), ("O", 18),
                          ("P", 18), ("Q", 18), ("R", 18), ("S", 22), ("T", 18)):
        ws3.column_dimensions[column].width = width

    name = "dokumentation_loehne_verteilung_de.xlsx" if kind == "verteilung" and is_de else \
           "documentation_wages_distribution_en.xlsx" if kind == "verteilung" else \
           "dokumentation_loehne_nachfrage_de.xlsx" if is_de else "documentation_wages_demand_en.xlsx"
    _polish_excel_layout(wb)
    for output_dir in (DOWN_DIR, OUT_DIR):
        os.makedirs(output_dir, exist_ok=True)
        pp_excel_add_recession_methodology(wb, "de" if is_de else "en")
        pp_excel_standardize_series_formats(wb, "de" if is_de else "en")
        ws_g.column_dimensions["E"].width = 68
        for r_idx in range(7, 7 + len(data_periods)):
            for c_num in range(2, 12):
                cv = ws3.cell(r_idx, c_num)
                if isinstance(cv.value, (int, float)):
                    cv.value = round(float(cv.value) * 10.0, 2)
                    cv.number_format = "#,##0.0"
        for i in range(len(frows)):
            fr = formula_start + i
            for c_num in (2, 3, 4, 5, 6, 14, 15, 16, 17, 18, 20):
                ws3.cell(fr, c_num).number_format = "0.0%"
            for c_num in (7, 8, 9, 10, 11, 12, 13, 19):
                ws3.cell(fr, c_num).number_format = "#,##0.0"
        wb.save(os.path.join(output_dir, name))
        print(f"Excel-Dokumentation erstellt: {os.path.relpath(output_dir, ROOT)}/{name}")


INDEX_TEMPLATES = {
    "de": '---\ntitle: "Schwerpunkt: Löhne"\n---\n\nAktuelle Daten zu den Größen Lohnentwicklung, Verteilungsspielraum, Reallöhne, Tarifverdienste, Mindestlohn und gesamtwirtschaftliche Nachfrage in Deutschland seit 1991.\n\n### Inhaltsverzeichnis\n\n- [Einführung](#einfuehrung)\n- [1. Verteilungsspielraum, Tarifverdienste, Mindestlohn und Reallöhne](/loehne/verteilung/)\n- [2. Lohnentwicklung und gesamtwirtschaftliche Nachfrage (BIP-Anteile)](/loehne/nachfrage/)\n\n## Einführung\n\nDeutschland verzeichnete über viele Jahre eine schwache Lohnentwicklung, begleitet von geringem privaten Konsum und einer schwachen Investitionstätigkeit – den Hauptursachen der schwachen Binnennachfrage. Die Löhne sind in jenen Jahren hinter die Produktivitäts- und Preisentwicklung bzw. das 2-%-Inflationsziel der EZB zurückgefallen. Der Verteilungsspielraum wurde nicht ausgeschöpft. Die darüber beeinflussten niedrigen Inflationsraten haben zu einer realen Abwertung gegenüber den Handelspartnern sowie zu hohen Export- und Leistungsbilanzüberschüssen geführt. Die aktuelle internationale Debatte um außenwirtschaftliche Ungleichgewichte Chinas – schwacher Binnenkonsum, hohe Exportüberschüsse und die im Fall Chinas unterstellte reale Unterbewertung der Währung (vgl. dazu die Rubrik [Wechselkurse](/wechselkurse/)) – beschreibt damit im Kern ein Problem, das Deutschland seit Jahrzehnten selbst prägt. Dieser Schwerpunkt analysiert die Löhne in Deutschland seit 1991 auf Basis amtlicher Daten des Statistischen Bundesamtes (Destatis).\n\nZum Themenschwerpunkt vgl. a.:\n- Thorsten Hild, [Germany: Wage trends, scope for distribution, economic and social impacts, and policy implications](https://thorstenhild.substack.com/p/germany-wage-trends-scope-for-distribution), An analysis spanning the period from the early years of reunification to the present day\n- Thorsten Hild, [Handelspolitik: Wie Deutschland einen Handelskrieg mit Trump abwenden kann](https://x.com/ThorstenHild/status/1885768953596948617)\n- Thorsten Hild, Research Report, [Wie werden sich die Löhne in Deutschland in den kommenden Jahren entwickeln?](https://econstor.eu), Berlin 2022\n\n## Zur Methodik und gesamtwirtschaftlichen Bedeutung\n\nOb eine Lohnentwicklung angemessen ist, bemisst sich an zwei Maßstäben:\n\n1. Die Arbeitsproduktivität je Erwerbstätigenstunde. Wachsen die Löhne im selben Tempo wie die Produktivität, ist die Lohnentwicklung kostenneutral.\n2. Die Inflationsrate, gemessen am Verbraucherpreisindex (VPI) oder am Harmonisierten Verbraucherpreisindex (HVPI), bzw. das 2-%-Ziel der EZB. Würden die Löhne nur mit der Produktivität steigen, trügen die Beschäftigten die gesamte Inflationslast. Der preisneutrale, stabilitätsorientierte Verteilungspielraum berücksichtigt daher die Teuerung bzw. das Inflationsziel, damit weder Lohn-Preis- noch Deflationsspiralen entstehen.\n\nBleibt die Lohnentwicklung dauerhaft hinter diesem Spielraum zurück, wirkt das über mehrere Kanäle: Der private Konsum wird geschwächt und das Produktionspotenzial unterausgelastet; dem Staat entgehen Einnahmen, während die Sozialausgaben steigen; Fehlt der „Stachel“ des Lohns, verlieren Unternehmen den Anreiz, in den arbeitssparenden technischen Fortschritt, in Prozess- und Produktinnovationen zu investieren; über niedrige, unter dem Inflationsziel liegende Inflationsraten kommt es zur realen Abwertung sowie zu außenwirtschaftlichen Ungleichgewichten.\n',
    "en": '---\ntitle: "Focus: Wages"\n---\n\nCurrent data on wage trends, scope for distribution, real wages, collectively agreed earnings, minimum wage, and aggregate demand in Germany since 1991.\n\n### Table of contents\n\n- [Introduction](#introduction)\n- [1. Scope for Distribution, Collectively Agreed Earnings, Minimum Wage, and Real Wages](/en/wages/distribution/)\n- [2. Wage Trends and Aggregate Demand (GDP Shares)](/en/wages/demand/)\n\n## Introduction\n\nFor many years, Germany experienced weak wage growth, accompanied by low private consumption and weak investment activity—the main causes of weak domestic demand. In those years, wages fell behind productivity and price developments and the ECB\'s 2% inflation target. The scope for distribution was not exhausted. The low inflation rates influenced by this led to a real depreciation against trading partners as well as high export and current account surpluses. The current international debate about China\'s external imbalances—weak domestic consumption, high export surpluses and the real undervaluation of the currency alleged in China\'s case (see the [Exchange Rates](/en/exchange-rates/) section)—thus describes, at its core, a problem that has shaped Germany itself for decades. This focus analyses wages in Germany since 1991 on the basis of official data from the Federal Statistical Office (Destatis).\n\nFor more on this topic, see:\n- Thorsten Hild, [Germany: Wage trends, scope for distribution, economic and social impacts, and policy implications](https://thorstenhild.substack.com/p/germany-wage-trends-scope-for-distribution), An analysis spanning the period from the early years of reunification to the present day\n- Thorsten Hild, [Trade policy: How Germany can avoid a trade war with Trump and save its own economy](https://x.com/ThorstenHild/status/1885785315383648512)\n- Thorsten Hild, Research Report, [Wie werden sich die Löhne in Deutschland in den kommenden Jahren entwickeln?](https://econstor.eu), Berlin 2022\n\n## Methodology and Macroeconomic Significance\n\nWhether wage development is appropriate is measured against two benchmarks:\n\n1. Labour productivity per hour worked. If wages grow at the same pace as productivity, wage development is cost-neutral.\n2. The inflation rate, measured by the consumer price index (CPI) or the Harmonised Index of Consumer Prices (HICP), or the ECB\'s 2% target. If wages rose only in line with productivity, employees would bear the entire burden of inflation. The price-neutral, stability-oriented scope for distribution therefore accounts for inflation or the inflation target so that neither wage-price nor deflationary spirals emerge.\n\nIf wage development persistently falls short of this scope, it affects the economy through several channels: private consumption is weakened and production potential underutilised; the state loses revenue while social spending rises; without the “spur” of wages, companies lose the incentive to invest in labour-saving technical progress and in process and product innovation; and low inflation rates below the inflation target lead to a real depreciation and external imbalances.\n',
}

def sync_index_markdown():
    """Schreibt die im Skript verankerte Markdown-Vorlage in alle Index-Dateien.

    Damit kann kein nachgelagerter Generator die Struktur wieder überschreiben:
    Einführung/Introduction steht zuerst im Inhaltsverzeichnis, das Frontmatter
    enthält keine doppelte description/summary und Überschriften enden nicht mit
    sichtbaren ``#``-Zeichen.
    """
    for lang, candidates in INDEX_PATHS.items():
        template = INDEX_TEMPLATES[lang]
        written = False
        for path in candidates:
            if os.path.isfile(path):
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(template)
                written = True
        if not written:
            raise FileNotFoundError(f"Index-Datei für {lang} fehlt: {candidates[0]}")


def main(cache=False):
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(DOWN_DIR, exist_ok=True)
    with open(RECESSION_CACHE_PATH, encoding="utf-8") as file:
        recession_snapshot = json.load(file)
    for y,v in [("1993",-1.0),("2002",-0.2),("2003",-0.7),("2009",-5.7),("2020",-4.1),("2023",-0.3)]: recession_snapshot["d"]["bip_chain_yoy"].setdefault(y,v)
    for y,v in [("1993",-1.0),("2002",-0.2),("2003",-0.7),("2009",-5.7),("2020",-4.1),("2023",-0.3)]: recession_snapshot["d"]["bip_chain_yoy"].setdefault(y,v)
    bip_chain_yoy = pd.Series(
        {
            str(period): np.nan if value is None else float(value)
            for period, value in recession_snapshot["d"]["bip_chain_yoy"].items()
        },
        dtype=float,
    )
    data = load_cache()
    if not cache:
        if bool(D_USER) != bool(D_PASS):
            raise RuntimeError("DESTATIS_USER/DESTATIS_PASS müssen gemeinsam gesetzt sein.")
        live_tables = {}
        if D_USER and D_PASS:
            live_tables = fetch_live_tables()
            refresh_vgr_cache(data, live_tables)
        else:
            print("[WARN] GENESIS-Zugangsdaten fehlen; VGR- und Tarif-Rohdaten werden nicht aktualisiert.")
        monthly_vpi = refresh_current_quarters(data, recession_snapshot, live_tables)
        update_vpi_cache(data, monthly_vpi)
        save_cache(data)
    require_current_quarters(data, quarters(data))
    sync_index_markdown()
    current = [period for period in quarters(data) if period.startswith("2026-Q")]
    print(f"[OK] Quartalswerte des laufenden Jahres aktiv: {', '.join(current)}")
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
