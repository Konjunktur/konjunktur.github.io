import pathlib
#!/usr/bin/env python3
"""
Aktualisiert alle 9 Grafiken (DE & EN, .png & .html) fuer die Rubrik:
"Produktionspotenzial, Auslastung des Produktionspotenzials, angemessenes/nicht angemessenes Wirtschaftswachstum, notwendiges Wirtschaftswachstum"
Methode: Claus Koehler / Thorsten Hild
Datenbasis: Statistisches Bundesamt (Destatis GENESIS-Online: 81000-0001, 81000-0002,
            81000-0011, 81000-0012, 81000-0031, 13211-0001, 13211-0002)
"""

import os
import re
import io
import csv
import json
import time
import sys
import textwrap
import zipfile
from datetime import datetime

import numpy as np
import pandas as pd
import requests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from chart_layout import (
    PNG_BOTTOM, RESPONSIVE_XAXIS_JS,
    compact_period_label, compact_period_labels,
    add_png_footer, add_png_xlabel, legend_kwargs,
)
from chart_template import save_standard_html, save_standard_png
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from excel_doc_utils import (
    pp_excel_add_recession_methodology,
    pp_excel_standardize_series_formats,
)


G_BASE = "https://www-genesis.destatis.de/genesisWS/rest/2020/data"
CACHE_SNAPSHOT = os.path.join("data", "cache", "produktionspotenzial_snapshot.json")
USE_CACHE = "--cache" in sys.argv
D_USER = os.environ.get("DESTATIS_USER", "").strip()
D_PASS = os.environ.get("DESTATIS_PASS", "").strip()

OUT_DIR = "static/produktionspotenzial"

SVR_PHASES = [
    ("1992-01", "1993-12"),
    ("2001-01", "2003-12"),
    ("2008-04", "2009-06"),
    ("2012-10", "2013-03"),
    ("2020-01", "2020-12"),
    ("2022-10", "2024-12"),
]

ROMAN_Q = {"Q1": "I", "Q2": "II", "Q3": "III", "Q4": "IV"}

TXT = {
    "de": {
        "sfx": "",
        "comma": True,
        "date_fmt": "%d.%m.%Y",
        "m": ["Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"],
        "xlabel": "Jahres- und Quartalswerte",
        "src": "Quelle: Statistisches Bundesamt | Stand: ",
        "leg_svr": "Rezession/Schwäche (SVR/BBK)",
        "leg_bip": "Reales BIP < 0 % gg. Vj.",
        "c1_t": "Produktionspotenzial in Deutschland",
        "c1_s": "Ursprungswerte",
        "c1_l": ["Produktionspotenzial"],
        "c2_t": "Auslastung des Produktionspotenzials",
        "c2_s": "Reales BIP in % des Produktionspotenzials (Jahreswerte ab 1991 + aktuelle Quartale)",
        "c2_l": ["Auslastung des Produktionspotenzials (%)", "Mittelwert 1991–2019"],
        "c3_t": "Angemessenes/nicht angemessenes Wachstum und Arbeitslosigkeit",
        "c3_s": "Links: Zuwachsrate reales BIP − Potenzial (Ppkt.) | Rechts: Arbeitslose gg. Vj. (%)",
        "c3_l": ["Angemessenes (+) / nicht angemessenes (−) Wachstum (Ppkt., links)", "Zuwachsrate Arbeitslose (%, rechts)"],
        "c4_t": "Angemessenes/nicht angemessenes Wachstum und Öffentliche Haushalte",
        "c4_s": "Links: Zuwachsrate reales BIP − Potenzial (Ppkt.) | Rechts: Finanzierungssaldo (% nom. BIP)",
        "c4_l": ["Angemessenes (+) / nicht angemessenes (−) Wachstum (Ppkt., links)", "Finanzierungssaldo des Staates (% nom. BIP, rechts)"],
        "c5_t": "Auslastung des Produktionspotenzials",
        "c5_s": "Reales BIP in % des Produktionspotenzials (Jahreswerte ab 2019 und aktuelle Quartale)",
        "c5_l": ["Reales BIP in % des Produktionspotenzials"],
        "c6_t": "Angemessenes/nicht angemessenes Wachstum und Arbeitslosigkeit",
        "c6_s": "Links: Angemessenes (+) / nicht angemessenes (−) Wachstum (Ppkt.) | Rechts: Arbeitslose gg. Vj. (%)",
        "c6_l": ["Angemessenes (+) / nicht angemessenes (−) Wachstum (Ppkt., links)", "Zuwachsrate Arbeitslose (%, rechts)"],
        "c7_t": "Angemessenes/nicht angemessenes Wachstum und Öffentliche Haushalte",
        "c7_s": "Links: Angemessenes (+) / nicht angemessenes (−) Wachstum (Ppkt.) | Rechts: Finanzierungssaldo (% nom. BIP)",
        "c7_l": ["Angemessenes (+) / nicht angemessenes (−) Wachstum (Ppkt., links)", "Finanzierungssaldo des Staates (% nom. BIP, rechts)"],
        "c8_t": "Notwendiges Wirtschaftswachstum zum Abbau der Arbeitslosigkeit (Jahresbasis)",
        "c8_s": "Ausgangspunkt {start_lbl} (ALQ {alq0} %) | Abbau um 1 Ppkt./Jahr bis ≤ 3,0 % | wY* (5J-Ø) = {wy} %",
        "c9_t": "Notwendiges Wirtschaftswachstum zum Abbau der Arbeitslosigkeit (Quartal)",
        "c9_s": "Ausgangspunkt {start_lbl} (ALQ {alq0} %) | Abbau um 1 Ppkt./Jahr bis ≤ 3,0 % | wY* (5J-Ø) = {wy} %",
        "cn_l": ["Arbeitslosenquote (%)", "Notwendiges Wirtschaftswachstum (%)"],
    },
    "en": {
        "sfx": "_en",
        "comma": False,
        "date_fmt": "%Y-%m-%d",
        "m": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "xlabel": "Annual and quarterly values",
        "src": "Source: Federal Statistical Office | As of: ",
        "leg_svr": "Recession/Weakness (GCEE/BBK)",
        "leg_bip": "Real GDP < 0% YoY",
        "c1_t": "Potential Output in Germany",
        "c1_s": "Unadjusted figures",
        "c1_l": ["Potential output"],
        "c2_t": "Capacity Utilization of Potential Output",
        "c2_s": "Real GDP as a percentage of potential output (annual values from 1991 + latest quarters)",
        "c2_l": ["Utilization of potential output (%)", "Average 1991–2019"],
        "c3_t": "Suitable/Unsuitable Economic Growth and Unemployment",
        "c3_s": "Left: Real GDP growth − potential growth (pp) | Right: Unemployed persons YoY (%)",
        "c3_l": ["Suitable (+) / not suitable (−) real GDP growth (pp, left)", "Number of unemployed persons, YoY (%, right)"],
        "c4_t": "Suitable/Unsuitable Economic Growth and Public Finances",
        "c4_s": "Left: Real GDP growth − potential growth (pp) | Right: Government net lending/borrowing (% of nom. GDP)",
        "c4_l": ["Suitable (+) / not suitable (−) real GDP growth (pp, left)", "Government deficit/surplus (% of nom. GDP, right)"],
        "c5_t": "Utilization of Potential Output",
        "c5_s": "Real GDP as a percentage of potential output (annual values from 2019 and latest quarters)",
        "c5_l": ["Real GDP as a percentage of potential output"],
        "c6_t": "Suitable/Unsuitable GDP Growth and Unemployment",
        "c6_s": "Left: Suitable (+) / not suitable (−) real GDP growth (pp) | Right: Unemployed persons YoY (%)",
        "c6_l": ["Suitable (+) / not suitable (−) real GDP growth (pp, left)", "Number of unemployed persons, YoY (%, right)"],
        "c7_t": "Suitable/Unsuitable GDP Growth and Public Finances",
        "c7_s": "Left: Suitable (+) / not suitable (−) real GDP growth (pp) | Right: Government deficit (% of nom. GDP)",
        "c7_l": ["Suitable (+) / not suitable (−) real GDP growth (pp, left)", "Government deficit (% of nom. GDP, right)"],
        "c8_t": "Necessary Economic Growth to Reduce Unemployment (Annual Basis)",
        "c8_s": "Starting point {start_lbl} (UR {alq0}%) | Reduction by 1 pp/year to ≤ 3.0% | wY* (5Y avg) = {wy}%",
        "c9_t": "Necessary Economic Growth to Reduce Unemployment (Quarterly Update)",
        "c9_s": "Starting point {start_lbl} (UR {alq0}%) | Reduction by 1 pp/year to ≤ 3.0% | wY* (5Y avg) = {wy}%",
        "cn_l": ["Unemployment rate (%)", "Necessary economic growth (%)"],
    },
}


def fmt_v(val, comma=True, dec=1):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    s = f"{float(val):,.{dec}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".") if comma else s


def fmt_axis_tick(val, comma=False):
    value = float(val)
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    s = f"{value:.1f}"
    return s.replace(".", ",") if comma else s


def _as_series(frame, col):
    s = frame[col]
    return s.iloc[:, 0] if isinstance(s, pd.DataFrame) else s


def _destatis_ffcsv(table, startyear="1991", extra=None):
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER / DESTATIS_PASS fehlen in den Environment-Variablen.")

    headers = {
        "username": D_USER,
        "password": D_PASS,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    data = {
        "name": table,
        "area": "all",
        "compress": "false",
        "format": "ffcsv",
        "language": "de",
        "startyear": startyear,
    }
    if extra:
        data.update(extra)

    def _unpack(resp):
        if resp.content[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                cname = next(n for n in zf.namelist() if n.endswith(".csv"))
                return zf.read(cname).decode("utf-8", errors="replace")
        return resp.text

    raw = _unpack(
        requests.post(
            f"{G_BASE}/tablefile",
            headers=headers,
            data=data,
            timeout=90,
        )
    )
    if raw.lstrip().startswith("{"):
        rj = requests.post(
            f"{G_BASE}/tablefile",
            headers=headers,
            data={**data, "job": "true"},
            timeout=90,
        )
        st = str(json.loads(rj.text).get("Status", {}).get("Content", ""))
        match = re.search(r"([0-9A-Z\-]+_[0-9]+)", st)
        if not match:
            raise RuntimeError(
                f"Destatis Job-ID nicht gefunden ({table}): {st[:180]}"
            )

        job_id = match.group(1)
        raw = ""
        for _ in range(36):
            time.sleep(2.5)
            text = _unpack(
                requests.post(
                    f"{G_BASE}/resultfile",
                    headers=headers,
                    data={
                        "name": job_id,
                        "area": "all",
                        "compress": "false",
                        "language": "de",
                    },
                    timeout=90,
                )
            )
            if not text.lstrip().startswith("{"):
                raw = text
                break

        if not raw:
            raise RuntimeError(
                f"Destatis Job-Timeout ({table} / {job_id})"
            )

    rows = [
        row
        for row in csv.reader(
            io.StringIO(raw),
            delimiter=";",
            quotechar='"',
        )
        if len(row) >= 5
    ]
    if len(rows) < 3:
        return pd.DataFrame()

    header = [str(value).strip() for value in rows.pop(0)]
    df = pd.DataFrame(
        [
            row[:len(header)]
            for row in rows
            if len(row) >= len(header)
        ],
        columns=header,
    )

    column_map = {column.lower(): column for column in df.columns}
    time_col = column_map.get("time") or column_map.get("zeit")
    value_col = column_map.get("value") or column_map.get("wert")

    time_values = _as_series(df, time_col).astype(str).str.strip()

    for column in df.columns:
        if column in (time_col, value_col) or "label" in column.lower():
            continue

        values = _as_series(df, column).astype(str).str.strip()
        if (
            values.str.match(r"^(?:QUART0?|Q)[1-4]$", case=False).any()
            and time_values.str.fullmatch(r"\d{4}").any()
        ):
            quarter = values.str.extract(r"([1-4])", expand=False)
            time_values = pd.Series(
                np.where(
                    quarter.notna(),
                    time_values + "-Q" + quarter.fillna(""),
                    time_values,
                ),
                index=df.index,
            )
            break

        if values.str.match(r"^MONAT0?(?:[1-9]|1[0-2])$", case=False).any():
            month = (
                values
                .str.extract(r"([0-9]+)", expand=False)
                .str.zfill(2)
            )
            time_values = pd.Series(
                np.where(
                    month.notna(),
                    time_values + "-" + month.fillna(""),
                    time_values,
                ),
                index=df.index,
            )
            break

    df["ZEIT"] = time_values
    df["NUM"] = pd.to_numeric(
        _as_series(df, value_col).astype(str).str.replace(",", "."),
        errors="coerce",
    )
    return df.dropna(subset=["NUM"]).copy()

def _filter_series(
    df,
    req_codes,
    lbl_terms,
    z_regex,
    excl_terms=None,
    pick="max",
    require_labels=False,
):
    """Filtert GENESIS-Reihen nach Codes, Bezeichnungen oder beidem."""
    def _as_text_series(frame, col):
        s = frame[col]
        s = s.iloc[:, 0] if isinstance(s, pd.DataFrame) else s
        return s.astype(str).str.strip().str.lower()

    if df is None or df.empty or "ZEIT" not in df.columns or "NUM" not in df.columns:
        return pd.Series(dtype=float)

    df = df.loc[:, ~df.columns.duplicated()].copy()
    code_cols = [
        column
        for column in df.columns
        if column.endswith("_code")
        and column not in {"statistics_code", "time_code"}
    ]

    sub = pd.DataFrame()
    if req_codes and code_cols:
        code_sets = (
            df[code_cols]
            .fillna("")
            .astype(str)
            .apply(
                lambda row: {
                    value.strip().upper()
                    for value in row
                    if value.strip()
                },
                axis=1,
            )
        )
        sub = df[
            code_sets.apply(
                lambda codes: {
                    str(code).strip().upper()
                    for code in req_codes
                }.issubset(codes)
            )
        ].copy()

    if lbl_terms and (sub.empty or require_labels):
        label_df = sub if require_labels else df
        label_cols = [
            column
            for column in label_df.columns
            if "label" in column.lower()
        ]
        if label_cols:
            label_text = (
                pd.concat(
                    [_as_text_series(label_df, column) for column in label_cols],
                    axis=1,
                )
                .apply(lambda row: " | ".join(row), axis=1)
            )
            label_text = (
                label_text.iloc[:, 0]
                if isinstance(label_text, pd.DataFrame)
                else label_text
            )
            mask = pd.Series(True, index=label_df.index)
            for term in lbl_terms:
                mask &= label_text.str.contains(
                    term.lower(),
                    regex=False,
                )
            if excl_terms:
                for term in excl_terms:
                    mask &= ~label_text.str.contains(
                        term.lower(),
                        regex=False,
                    )
            sub = label_df[mask].copy()

    if sub.empty:
        return pd.Series(dtype=float)

    sub = sub[
        _as_series(sub, "ZEIT").astype(str).str.match(z_regex)
    ].copy()
    if sub.empty:
        return pd.Series(dtype=float)

    if pick == "max":
        result = sub.groupby("ZEIT")["NUM"].max()
    elif pick == "min":
        result = sub.groupby("ZEIT")["NUM"].min()
    else:
        result = (
            sub.drop_duplicates(subset=["ZEIT"], keep="first")
            .set_index("ZEIT")["NUM"]
        )

    return result.sort_index()


def load_all_macro_data():
    """Lädt Destatis-Reihen und bildet Fallbacks für fehlende Reihen."""
    df_bip_y = _destatis_ffcsv("81000-0001", "1991")
    df_bip_q = _destatis_ffcsv("81000-0002", "1991")

    def _normalize_persons(series):
        values = pd.to_numeric(series, errors="coerce")
        magnitude = values.abs()
        factors = pd.Series(1.0, index=values.index)
        # GENESIS can switch units within a table; normalize each observation.
        factors.loc[(magnitude > 0) & (magnitude < 1_000)] = 1_000_000.0
        factors.loc[(magnitude >= 1_000) & (magnitude < 100_000)] = 1_000.0
        return values * factors

    # VGRPVU ("unverkettete Volumenangaben") wird jedes Jahr auf Vorjahrespreise
    # neu bewertet und erzeugt daher kuenstliche Niveauspruenge. Fuer Vergleichs-
    # und Wachstumsrechnungen wird VGRPVK ("verkettete Volumenangaben") verwendet.
    bip_real_y = _filter_series(
        df_bip_y,
        {"VGR014", "VGRPVK"},
        ["preisbereinigt", "verkettet", "bruttoinlandsprodukt"],
        r"^\d{4}$",
        pick="max",
    )
    bip_nom_y = _filter_series(
        df_bip_y,
        {"VGR014", "VGRJPM"},
        ["jeweiligen preisen", "bruttoinlandsprodukt"],
        r"^\d{4}$",
        pick="max",
    )

    # Falls die preisbereinigte BIP-Reihe fehlt, den Kettenindex VGRPKM
    # auf das nominale BIP des Basisjahres 2020 skalieren.
    if bip_real_y.empty:
        bip_chain_y = _filter_series(
            df_bip_y,
            {"VGRPKM"},
            ["originalwerte", "preisbereinigt", "kettenindex"],
            r"^\d{4}$",
            pick="max",
        )
        if (
            not bip_chain_y.empty
            and not bip_nom_y.empty
            and "2020" in bip_nom_y.index
        ):
            bip_real_y = (
                float(bip_nom_y.loc["2020"])
                * bip_chain_y
                / 100.0
            )

    bip_real_q = _filter_series(
        df_bip_q,
        {"WERTORG", "VGR014", "VGRPVK"},
        [
            "originalwerte",
            "preisbereinigt",
            "verkettet",
            "bruttoinlandsprodukt",
        ],
        r"^\d{4}-Q[1-4]$",
        pick="max",
    )
    bip_nom_q = _filter_series(
        df_bip_q,
        {"WERTORG", "VGR014", "VGRJPM"},
        ["originalwerte", "jeweiligen preisen", "bruttoinlandsprodukt"],
        r"^\d{4}-Q[1-4]$",
        pick="max",
    )

    if bip_real_q.empty:
        bip_chain_q = _filter_series(
            df_bip_q,
            {"WERTORG", "VGRPKM"},
            ["originalwerte", "preisbereinigt", "kettenindex"],
            r"^\d{4}-Q[1-4]$",
            pick="max",
        )
        if (
            not bip_chain_q.empty
            and not bip_nom_y.empty
            and "2020" in bip_nom_y.index
        ):
            bip_real_q = (
                float(bip_nom_y.loc["2020"])
                * bip_chain_q
                / 100.0
            )

    bip_chain_q = _filter_series(
        df_bip_q,
        {"WERTORG", "VGRPKM"},
        ["originalwerte", "preisbereinigt", "kettenindex"],
        r"^\d{4}-Q[1-4]$",
        pick="max",
    )
    bip_chain_yoy = (
        bip_chain_q / bip_chain_q.shift(4) - 1.0
    ) * 100.0

    df_et_y = _destatis_ffcsv("81000-0011", "1991")
    df_et_q = _destatis_ffcsv("81000-0012", "1991")

    et_y = _filter_series(
        df_et_y,
        {"WERTORG", "ERW060"},
        ["originalwerte", "erwerbstätige", "inland"],
        r"^\d{4}$",
        pick="max",
    )
    if et_y.empty:
        et_y = _filter_series(
            df_et_y,
            {"WERTORG"},
            ["originalwerte", "erwerbstätige", "inland"],
            r"^\d{4}$",
            pick="max",
        )
    et_y = _normalize_persons(et_y)

    et_q = _filter_series(
        df_et_q,
        {"WERTORG", "ERW060"},
        ["originalwerte", "erwerbstätige", "inland"],
        r"^\d{4}-Q[1-4]$",
        pick="max",
    )
    if et_q.empty:
        et_q = _filter_series(
            df_et_q,
            {"WERTORG"},
            ["originalwerte", "erwerbstätige", "inland"],
            r"^\d{4}-Q[1-4]$",
            pick="max",
        )
    et_q = _normalize_persons(et_q)

    df_alo_1991 = _destatis_ffcsv("13211-0001", "1991")
    df_alo = _destatis_ffcsv("13211-0002", "2005")

    def _unemployed_monthly(df, value_code):
        dimension_col = "2_variable_attribute_label"
        if dimension_col in df.columns:
            total_mask = (
                df[dimension_col].astype(str).str.strip() == "Insgesamt"
            )
            if total_mask.any():
                df = df.loc[total_mask].copy()

        series = _filter_series(
            df,
            {value_code},
            [],
            r"^\d{4}-\d{2}$",
            pick="first",
        )
        if series.empty:
            series = _filter_series(
                df,
                set(),
                ["arbeitslose"],
                r"^\d{4}-\d{2}$",
                excl_terms=["quote"],
                pick="first",
            )
        return _normalize_persons(series)

    def _unemployed_annual(df):
        if df.empty or "ZEIT" not in df.columns or "NUM" not in df.columns:
            return pd.Series(dtype=float)

        df = df.loc[:, ~df.columns.duplicated()].copy()
        years = _as_series(df, "ZEIT").astype(str).str.strip()
        year_mask = years.str.fullmatch(r"\d{4}")
        label_cols = [
            column for column in df.columns if "label" in column.lower()
        ]
        code_cols = [
            column
            for column in df.columns
            if column.endswith("_code")
            and column not in {"statistics_code", "time_code"}
        ]
        subset = pd.DataFrame()
        if label_cols:
            labels = (
                df[label_cols]
                .fillna("")
                .astype(str)
                .agg(" | ".join, axis=1)
                .str.casefold()
            )
            unemployed_mask = labels.str.contains(
                "arbeitslose",
                regex=False,
            ) & ~labels.str.contains("arbeitslosenquote", regex=False)
            subset = df.loc[year_mask & unemployed_mask].copy()
        if subset.empty and code_cols:
            codes = df[code_cols].fillna("").astype(str).apply(
                lambda row: row.str.strip().str.upper().eq("ERW006").any(),
                axis=1,
            )
            subset = df.loc[year_mask & codes].copy()
        if subset.empty:
            return pd.Series(dtype=float)

        subset["PERSONS"] = _normalize_persons(
            _as_series(subset, "NUM"),
        )
        subset = subset.dropna(subset=["PERSONS"])
        output = {}
        region_cols = [
            column
            for column in subset.columns
            if "region" in column.lower()
            or "gebiet" in column.lower()
            or column == "1_variable_attribute_label"
        ]
        for year, year_rows in subset.groupby("ZEIT", sort=True):
            if not region_cols:
                output[str(year)] = float(year_rows["PERSONS"].iloc[0])
                continue

            region_values = (
                year_rows[region_cols]
                .fillna("")
                .astype(str)
                .apply(lambda column: column.str.casefold().str.strip())
            )
            for total_label in (
                "deutschland",
                "gesamtdeutschland",
                "insgesamt",
                "bundesgebiet",
            ):
                total_rows = year_rows.loc[
                    region_values.eq(total_label).any(axis=1)
                ]
                if not total_rows.empty:
                    output[str(year)] = float(total_rows["PERSONS"].iloc[0])
                    break
            else:
                former_west = year_rows.loc[
                    region_values.apply(
                        lambda column: column.str.contains(
                            "früheres bundesgebiet",
                            regex=False,
                        )
                    ).any(axis=1),
                    "PERSONS",
                ]
                new_states = year_rows.loc[
                    region_values.apply(
                        lambda column: column.str.contains(
                            "neue länder",
                            regex=False,
                        )
                    ).any(axis=1),
                    "PERSONS",
                ]
                if not former_west.empty and not new_states.empty:
                    output[str(year)] = float(
                        former_west.iloc[0] + new_states.iloc[0]
                    )
                elif len(year_rows) == 1:
                    output[str(year)] = float(
                        year_rows["PERSONS"].iloc[0]
                    )
        return pd.Series(output, dtype=float).sort_index()

    print("Rohe Spaltennamen von 13211-0001:")
    print(df_alo_1991.columns.tolist())
    print("Erste 10 rohen Zeilen von 13211-0001:")
    print(df_alo_1991.head(10).to_string(index=False))

    alo_1991_y = _unemployed_annual(df_alo_1991)
    if alo_1991_y.empty:
        alo_1991_m = _unemployed_monthly(df_alo_1991, "ERW006")
        if not alo_1991_m.empty:
            alo_1991_y = alo_1991_m.groupby(
                lambda value: value[:4]
            ).mean()
    if alo_1991_y.empty:
        print(
            "[DIAG] 13211-0001 enthält nach dem Arbeitslosen-/Gebietsfilter "
            "keine Jahresreihe. Spalten:"
        )
        print(df_alo_1991.columns.tolist())
        print("Keine Jahreswerte aus 13211-0001 extrahiert.")

    alo_m = _unemployed_monthly(df_alo, "ERW006").sort_index()

    alq_m = _filter_series(
        df_alo,
        {"ALQ001"},
        ["arbeitslosenquote", "alle zivilen"],
        r"^\d{4}-\d{2}$",
        pick="min",
    )
    if alq_m.empty:
        alq_m = _filter_series(
            df_alo,
            set(),
            ["arbeitslosenquote", "alle zivilen"],
            r"^\d{4}-\d{2}$",
            pick="min",
        )
    if alq_m.empty:
        alq_m = _filter_series(
            df_alo,
            {"ALQ001"},
            ["arbeitslosenquote"],
            r"^\d{4}-\d{2}$",
            pick="min",
        )

    if alq_m.empty and not alo_m.empty:
        civilian_labor_force = _filter_series(
            df_alo,
            {"ERW001"},
            ["zivile erwerbspersonen"],
            r"^\d{4}-\d{2}$",
            pick="max",
        )
        if civilian_labor_force.empty:
            civilian_labor_force = _filter_series(
                df_alo,
                set(),
                ["zivile erwerbspersonen"],
                r"^\d{4}-\d{2}$",
                pick="max",
            )
        civilian_labor_force = _normalize_persons(civilian_labor_force)

        common_months = alo_m.index.intersection(
            civilian_labor_force.index
        )
        if len(common_months):
            alq_m = (
                alo_m.loc[common_months]
                / civilian_labor_force.loc[common_months]
                * 100.0
            )

    alo_q = alo_m.groupby(
        lambda value: (
            f"{value[:4]}-Q"
            f"{(int(value[5:7]) - 1) // 3 + 1}"
        )
    ).mean()
    alo_monthly_y = alo_m.groupby(
        lambda value: value[:4]
    ).mean()
    alo_1991_y = alo_1991_y.loc[
        (alo_1991_y.index.astype(str) >= "1991")
        & (alo_1991_y.index.astype(str) <= "2004")
    ]
    expected_alo_years = pd.Index(
        [str(year) for year in range(1991, 2005)]
    )
    missing_alo_years = expected_alo_years.difference(alo_1991_y.index)
    if len(missing_alo_years):
        raise ValueError(
            "13211-0001 liefert keine lückenlose Arbeitslosen-Jahresreihe "
            "1991–2004. Fehlende Jahre: "
            f"{', '.join(missing_alo_years)}."
        )
    alo_monthly_y = alo_monthly_y.loc[
        alo_monthly_y.index.astype(str) >= "2005"
    ]
    alo_y = pd.concat([alo_1991_y, alo_monthly_y]).sort_index()
    alo_y_from_1991 = alo_y.loc[alo_y.index.astype(str) >= "1991"]
    print("Erste fünf Jahreswerte alo_y ab 1991:")
    print(alo_y_from_1991.head(5).to_string())
    if alo_y_from_1991.empty or alo_y_from_1991.index[0] != "1991":
        raise ValueError(
            "alo_y beginnt nicht 1991. Verfügbare Jahreswerte ab 1991: "
            f"{', '.join(alo_y_from_1991.index.astype(str)) or 'keine'}."
        )

    df_fin = _destatis_ffcsv("81000-0031", "1991")
    print("81000-0031: rohe Spaltennamen:")
    print(df_fin.columns.tolist())
    for column in (
        "value_variable_code",
        "value_variable_label",
        "1_variable_attribute_label",
    ):
        print(f"81000-0031: eindeutige Werte in {column}:")
        if column in df_fin.columns:
            print(df_fin[column].dropna().unique().tolist())
        else:
            print(f"<Spalte fehlt>; vorhandene Spalten: {df_fin.columns.tolist()}")
    print("81000-0031: erste 10 rohe Zeilen:")
    print(df_fin.head(10).to_string(index=False))

    def _government_amount_series(
        time_pattern,
        value_codes=(),
        label_terms=(),
        source=None,
    ):
        source = df_fin if source is None else source
        if source.empty or "NUM" not in source.columns:
            return pd.Series(dtype=float)

        frame = source.loc[:, ~source.columns.duplicated()].copy()
        code_cols = [
            column
            for column in frame.columns
            if column.endswith("_code")
            and column
            not in {"statistics_code", "time_code", "value_variable_code"}
        ]
        label_cols = [
            column for column in frame.columns if "label" in column.lower()
        ]

        is_series = pd.Series(False, index=frame.index)
        if value_codes and "value_variable_code" in frame.columns:
            is_series |= (
                frame["value_variable_code"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.upper()
                .isin({str(code).upper() for code in value_codes})
            )
        if label_terms and label_cols:
            label_text = (
                frame[label_cols]
                .fillna("")
                .astype(str)
                .agg(" | ".join, axis=1)
                .str.casefold()
            )
            for term in label_terms:
                is_series |= label_text.str.contains(
                    term.casefold(), regex=False
                )

        is_germany = pd.Series(False, index=frame.index)
        for column in code_cols:
            is_germany |= (
                frame[column]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.upper()
                .isin({"DG", "DINSG"})
            )
        if label_cols:
            region_text = (
                frame[label_cols]
                .fillna("")
                .astype(str)
                .agg(" | ".join, axis=1)
                .str.casefold()
            )
            is_germany |= region_text.str.contains(
                "deutschland", regex=False
            )

        selected = frame.loc[is_series].copy()
        if is_germany.any():
            selected = selected.loc[is_germany.loc[selected.index]]
        selected = selected.loc[
            selected["ZEIT"].astype(str).str.fullmatch(time_pattern)
        ]
        if selected.empty:
            return pd.Series(dtype=float)

        series = selected.groupby("ZEIT")["NUM"].max().sort_index()
        if time_pattern == r"\d{4}":
            series.index = series.index.astype(int)
        return series

    def _financing_balance(time_pattern, source=None):
        balance = _government_amount_series(
            time_pattern,
            value_codes=("VGR114",),
            label_terms=("finanzierungssaldo",),
            source=source,
        )
        if not balance.empty:
            return balance

        einnahmen = _government_amount_series(
            time_pattern,
            value_codes=("INM003",),
            label_terms=("einnahmen",),
            source=source,
        )
        ausgaben = _government_amount_series(
            time_pattern,
            value_codes=("ASG009",),
            label_terms=("ausgaben",),
            source=source,
        )
        return einnahmen.subtract(ausgaben).dropna()

    fin_y = _financing_balance(r"\d{4}")
    fin_q = _financing_balance(r"\d{4}-Q[1-4]")

    try:
        df_fin_q = _destatis_ffcsv("81000-0032", "1991")
    except Exception as exc:
        print(f"[WARN] 81000-0032 nicht verfügbar: {exc}")
        df_fin_q = pd.DataFrame()
    if not df_fin_q.empty:
        fin_q_2 = _financing_balance(r"\d{4}-Q[1-4]", source=df_fin_q)
        if not fin_q_2.empty:
            fin_q = fin_q_2.combine_first(fin_q)
    fin_y_is_pct = False
    fin_q_is_pct = False

    # Jahresreihen aus Quartals- bzw. Monatsreihen ergänzen, falls nötig.
    if bip_real_y.empty and not bip_real_q.empty:
        bip_real_y = bip_real_q.groupby(
            bip_real_q.index.str[:4]
        ).sum(min_count=4).dropna()
    if et_y.empty and not et_q.empty:
        et_y = et_q.groupby(et_q.index.str[:4]).mean()

    return {
        "bip_real_y": bip_real_y,
        "bip_nom_y": bip_nom_y,
        "bip_real_q": bip_real_q,
        "bip_nom_q": bip_nom_q,
        "bip_chain_yoy": bip_chain_yoy,
        "et_y": et_y,
        "et_q": et_q,
        "alo_m": alo_m,
        "alq_m": alq_m,
        "alo_q": alo_q,
        "alo_y": alo_y,
        "fin_y": fin_y,
        "fin_q": fin_q,
        "fin_y_is_pct": fin_y_is_pct,
        "fin_q_is_pct": fin_q_is_pct,
        "fin_columns": df_fin.columns.tolist(),
    }


def compute_koehler_tables(d):
    """Berechnet das Produktionspotenzial nach der Claus-Köhler-Methode."""
    bip_real_y = d["bip_real_y"].copy()
    et_y = d["et_y"].copy()
    alo_y = d["alo_y"].copy()

    def _to_mrd(values):
        values = pd.Series(values, dtype=float)
        median = values.abs().median()
        if not np.isfinite(median):
            return values
        scale = 1e6 if median > 100_000_000 else (
            1000.0 if median > 100_000 else 1.0
        )
        return values / scale

    for series in (bip_real_y, et_y, alo_y):
        series.index = series.index.astype(str).str.strip()

    series_by_name = {
        "bip_real_y": bip_real_y,
        "et_y": et_y,
        "alo_y": alo_y,
    }
    year_coverage = {
        name: sorted(
            {
                year
                for year in series.index.astype(str)
                if re.fullmatch(r"\d{4}", year)
            }
        )
        for name, series in series_by_name.items()
    }
    coverage_text = "; ".join(
        f"{name}: {', '.join(years) if years else 'keine Jahreswerte'}"
        for name, years in year_coverage.items()
    )

    idx_y = (
        bip_real_y.index
        .intersection(et_y.index)
        .intersection(alo_y.index)
    )
    idx_y = idx_y[
        idx_y.str.fullmatch(r"\d{4}")
    ].sort_values()

    if idx_y.empty:
        raise ValueError(
            "Keine gemeinsamen Jahreswerte für die Köhler-Berechnung: "
            "prüfe die Reihenabdeckung. "
            f"Abdeckung (Jahre): {coverage_text}."
        )

    expected_years = pd.Index(
        [
            str(year)
            for year in range(1991, max(1991, int(idx_y[-1])) + 1)
        ]
    )
    missing_years = expected_years.difference(idx_y)
    if len(missing_years):
        raise ValueError(
            "Die gemeinsame Köhler-Jahresreihe ist nicht lückenlos ab 1991. "
            f"Fehlende gemeinsame Jahre: {', '.join(missing_years)}. "
            f"Abdeckung (Jahre): {coverage_text}."
        )
    if idx_y[0] != "1991":
        raise ValueError(
            "Die gemeinsame Köhler-Jahresreihe beginnt nicht 1991. "
            f"Erstes gemeinsames Jahr: {idx_y[0]}. "
            f"Abdeckung (Jahre): {coverage_text}."
        )

    df_y = pd.DataFrame(index=idx_y)
    df_y["bip_real"] = bip_real_y.loc[idx_y]
    df_y["et"] = et_y.loc[idx_y]
    df_y["alo"] = alo_y.loc[idx_y]

    # Claus-Köhler-Formeln unverändert.
    df_y["prod"] = (df_y["bip_real"] * 1e6) / df_y["et"]
    df_y["pot"] = ((df_y["et"] + df_y["alo"]) * df_y["prod"]) / 1e6
    df_y["ausl"] = (df_y["bip_real"] / df_y["pot"]) * 100.0
    df_y["g_bip"] = (
        df_y["bip_real"] / df_y["bip_real"].shift(1) - 1.0
    ) * 100.0
    # Claus Köhler: ausschließlich Ursprungswerte ohne Glättung/Trendbereinigung.
    df_y["g_pot"] = (
        df_y["pot"] / df_y["pot"].shift(1) - 1.0
    ) * 100.0
    df_y["diff"] = df_y["g_bip"] - df_y["g_pot"]
    df_y["g_alo"] = (
        df_y["alo"] / df_y["alo"].shift(1) - 1.0
    ) * 100.0

    fin_y = d["fin_y"].copy()
    bip_nom_y = d["bip_nom_y"].copy()
    fin_y_is_pct = bool(d.get("fin_y_is_pct", False))
    fin_y.index = fin_y.index.astype(str).str.strip().astype(int)
    bip_nom_y.index = bip_nom_y.index.astype(str).str.strip().astype(int)
    idx_y_int = pd.Index(idx_y.astype(int))

    common_fin_y = (
        idx_y_int
        .intersection(fin_y.index)
        .intersection(bip_nom_y.index)
    )
    df_y["fin_pct"] = np.nan
    if len(common_fin_y):
        if fin_y_is_pct:
            df_y.loc[
                common_fin_y.astype(str),
                "fin_pct",
            ] = fin_y.loc[common_fin_y].to_numpy(dtype=float)
        else:
            fin_mrd = _to_mrd(fin_y.loc[common_fin_y])
            bip_mrd = _to_mrd(bip_nom_y.loc[common_fin_y])
            df_y.loc[common_fin_y.astype(str), "fin_pct"] = (
                fin_mrd / bip_mrd
            ).to_numpy() * 100.0
    if not np.isfinite(df_y["fin_pct"].to_numpy(dtype=float)).any() or np.isinf(
        df_y["fin_pct"].to_numpy(dtype=float)
    ).any():
        print(
            "Warnung: fin_pct enthält keine endlichen Werte: "
            "81000-0031 lieferte keinen "
            "verwendbaren Finanzierungssaldo mit gemeinsamen Jahreswerten "
            "und nominalem BIP."
        )
        df_y["fin_pct"] = np.nan
        fin_pct = pd.Series(dtype=float)
    else:
        fin_pct = df_y["fin_pct"]
    print("fin_y.tail(10):")
    print(fin_y.tail(10).to_string())
    print("fin_pct.tail(10):")
    print(fin_pct.tail(10).to_string())

    bip_real_q = d["bip_real_q"].copy()
    et_q = d["et_q"].copy()
    alo_q = d["alo_q"].copy()
    for series in (bip_real_q, et_q, alo_q):
        series.index = series.index.astype(str).str.strip()

    idx_q = (
        bip_real_q.index
        .intersection(et_q.index)
        .intersection(alo_q.index)
    )
    idx_q = idx_q[
        idx_q.str.fullmatch(r"\d{4}-Q[1-4]")
    ].sort_values()

    df_q = pd.DataFrame(index=idx_q)
    if not idx_q.empty:
        df_q["bip_real"] = bip_real_q.loc[idx_q]
        df_q["et"] = et_q.loc[idx_q]
        df_q["alo"] = alo_q.loc[idx_q]

        # Claus-Köhler-Formeln unverändert.
        df_q["prod"] = (df_q["bip_real"] * 1e6) / df_q["et"]
        df_q["pot"] = ((df_q["et"] + df_q["alo"]) * df_q["prod"]) / 1e6
        df_q["ausl"] = (df_q["bip_real"] / df_q["pot"]) * 100.0
        df_q["g_bip"] = (
            df_q["bip_real"] / df_q["bip_real"].shift(4) - 1.0
        ) * 100.0
        df_q["g_pot"] = (
            df_q["pot"] / df_q["pot"].shift(4) - 1.0
        ) * 100.0
        df_q["diff"] = df_q["g_bip"] - df_q["g_pot"]
        df_q["g_alo"] = (
            df_q["alo"] / df_q["alo"].shift(4) - 1.0
        ) * 100.0

    fin_q = d["fin_q"].copy()
    bip_nom_q = d["bip_nom_q"].copy()
    fin_q_is_pct = bool(d.get("fin_q_is_pct", False))
    fin_q.index = fin_q.index.astype(str).str.strip()
    bip_nom_q.index = bip_nom_q.index.astype(str).str.strip()

    common_fin_q = (
        idx_q
        .intersection(fin_q.index)
        .intersection(bip_nom_q.index)
    )
    df_q["fin_pct"] = np.nan
    if len(common_fin_q):
        if fin_q_is_pct:
            df_q.loc[common_fin_q, "fin_pct"] = fin_q.loc[common_fin_q]
        else:
            fin_mrd = _to_mrd(fin_q.loc[common_fin_q])
            bip_mrd = _to_mrd(bip_nom_q.loc[common_fin_q])
            fin_pct_q = (fin_mrd / bip_mrd) * 100.0
            if np.nanmedian(np.abs(fin_pct_q.to_numpy(dtype=float))) > 50:
                fin_pct_q = (fin_mrd / 1000.0 / bip_mrd) * 100.0
            df_q.loc[common_fin_q, "fin_pct"] = fin_pct_q

    return (
        df_y[df_y.index >= "1991"].copy(),
        df_q[df_q.index >= "1991-Q1"].copy(),
    )


def build_hybrid_series(df_y, df_q, start_year="1991", add_gap=False):
    """Verbindet abgeschlossene Jahreswerte und darauf folgende Quartale."""
    start_year = str(start_year)
    annual_years = sorted(
        year
        for year in df_y.index.astype(str)
        if re.fullmatch(r"\d{4}", year) and year >= start_year
    )
    quarter_keys = sorted(
        quarter
        for quarter in df_q.index.astype(str)
        if re.fullmatch(r"\d{4}-Q[1-4]", quarter)
        and quarter[:4] >= start_year
    )

    quarter_counts = pd.Series(
        [quarter[:4] for quarter in quarter_keys],
        dtype="string",
    ).value_counts()

    completed_years = sorted(
        year
        for year, count in quarter_counts.items()
        if count == 4 and year in df_y.index.astype(str)
        and year >= start_year
    )

    if not completed_years:
        if annual_years:
            completed_years = annual_years
            print(
                "[WARN] Keine vollständig mit Quartalen abgeglichenen "
                "Jahre gefunden; verwende vorhandene Jahreswerte aus df_y "
                f"({annual_years[0]}–{annual_years[-1]})."
            )
        elif not quarter_keys:
            raise ValueError(
                "build_hybrid_series: df_y enthält keine gültigen "
                "Jahreswerte und df_q keine gültigen Quartalswerte."
            )
        else:
            print(
                "[WARN] df_y enthält keine gültigen Jahreswerte; "
                "verwende verfügbare Quartale aus df_q."
            )

    last_completed_year = (
        completed_years[-1]
        if completed_years
        else None
    )
    displayed_annual_years = (
        [
            year for year in annual_years
            if year <= last_completed_year
        ]
        if last_completed_year is not None
        else annual_years
    )
    if last_completed_year is None:
        remaining_quarters = quarter_keys
    else:
        remaining_quarters = [
            quarter
            for quarter in quarter_keys
            if quarter[:4] > last_completed_year
        ]

    labels = []
    keys = []
    is_q = []

    for year in displayed_annual_years:
        labels.append(year)
        keys.append(("Y", year))
        is_q.append(False)

    if add_gap and remaining_quarters and completed_years:
        labels.append("")
        keys.append(("GAP", ""))
        is_q.append(False)

    for quarter in remaining_quarters:
        labels.append(
            f"{quarter[:4]} {ROMAN_Q[quarter[-2:]]}"
        )
        keys.append(("Q", quarter))
        is_q.append(True)

    if not keys:
        raise ValueError(
            "build_hybrid_series: Nach den Prüfungen sind keine "
            "verwendbaren Jahres- oder Quartalswerte vorhanden."
        )

    def get_col(column):
        values = []
        for kind, key in keys:
            if kind == "Y":
                values.append(
                    float(df_y.loc[key, column])
                    if column in df_y.columns
                    else np.nan
                )
            elif kind == "Q":
                values.append(
                    float(df_q.loc[key, column])
                    if column in df_q.columns
                    else np.nan
                )
            else:
                values.append(np.nan)
        return values

    return labels, keys, is_q, get_col, completed_years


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


def add_png_data_table(fig, period_labels, rows, indicator_header, use_comma, separator_after=None, max_cols=13):
    labels = list(period_labels)
    chunks = [
        labels[index:index + max_cols]
        for index in range(0, len(labels), max_cols)
    ] or [labels]
    chunk_height = 0.62
    chunk_gap = 0.07
    label_gap = 0.06
    bottom_margin = 0.34
    source_y_inches = 0.10
    original_height = fig.get_figheight()
    fig.canvas.draw()
    label_bottoms = [
        label.get_window_extent().y0 / float(fig.dpi)
        for ax in fig.axes
        for label in ax.get_xticklabels()
        if str(label.get_text()).strip()
    ]
    label_bottom = (
        min(label_bottoms) if label_bottoms else 0.24 * original_height
    )
    table_height = chunk_height + (len(chunks) - 1) * (chunk_height + chunk_gap)
    extra = max(0.0, bottom_margin + label_gap + table_height - label_bottom)
    new_height = original_height + extra
    fig.set_size_inches(fig.get_figwidth(), new_height)
    original_positions = [
        (ax, ax.get_position().bounds) for ax in list(fig.axes)
    ]
    for ax, (x, y, width, height) in original_positions:
        y = (y * original_height + extra) / new_height
        height = height * original_height / new_height
        ax.set_position((x, y, width, height))
    for text in list(fig.texts):
        x, y = text.get_position()
        if y <= 0.05:
            text.set_position((x, source_y_inches / new_height))
        else:
            text.set_position((x, (y * original_height + extra) / new_height))
    table_top = label_bottom + extra - label_gap
    for chunk_index, chunk_labels in enumerate(chunks):
        bottom = table_top - chunk_height - chunk_index * (chunk_height + chunk_gap)
        table_ax = fig.add_axes((
            0.09,
            bottom / new_height,
            0.90 if indicator_header else 0.87,
            chunk_height / new_height,
        ))
        table_ax.axis("off")
        cell_text = []
        for label, values in rows:
            values = list(values)[
                chunk_index * max_cols:(chunk_index + 1) * max_cols
            ][:len(chunk_labels)]
            values += [np.nan] * (len(chunk_labels) - len(values))
            cell_text.append([
                label,
                *[
                    ""
                    if value is None or not np.isfinite(value)
                    else fmt_v(value, use_comma, 1)
                    for value in values
                ],
            ])
        indicator_width = (
            0.36 if max(len(str(label)) for label, _ in rows) > 20 else 0.28
        )
        period_width = (1.0 - indicator_width) / max(1, len(chunk_labels))
        table = table_ax.table(
            cellText=cell_text,
            colLabels=[indicator_header, *chunk_labels],
            colWidths=[indicator_width] + [period_width] * len(chunk_labels),
            cellLoc="center",
            colLoc="center",
            bbox=(0, 0, 1, 1),
        )
        table.auto_set_font_size(False)
        table.set_fontsize(6.2)
        header_row_height = table[0, 0].get_height() * 1.35
        body_row_height = table[1, 0].get_height()
        for (row, column), cell in table.get_celld().items():
            cell.set_height(header_row_height if row == 0 else body_row_height)
            cell.set_edgecolor("#E2E8F0")
            cell.set_linewidth(0.35)
            if column > 0 and re.search(r"Q\s*\d", str(chunk_labels[column - 1])):
                cell.PAD = 0.03
                if row == 0:
                    cell.get_text().set_fontsize(5.4)
            if column == 0:
                cell.get_text().set_ha("left")
            if row == 0:
                cell.set_facecolor("#E2E8F0")
                cell.get_text().set_weight("bold")
            elif column == 0:
                cell.set_facecolor("#F8FAFC")
                cell.get_text().set_weight("bold")
            else:
                cell.set_facecolor("white")
        if separator_after is not None:
            chunk_sep = separator_after - chunk_index * max_cols
            if 0 <= chunk_sep < len(chunk_labels):
                separator_x = indicator_width + period_width * chunk_sep
                table_ax.plot(
                    (separator_x, separator_x), (0, 1),
                    color="#94A3B8", linewidth=0.7,
                    transform=table_ax.transAxes, zorder=5,
                )


def _wrap_plt(text, width=108):
    return "\n".join(
        textwrap.wrap(
            str(text),
            width=width,
            break_long_words=False,
            break_on_hyphens=False,
        )
    )


def _wrap_html(text, width=104):
    parts = []
    for chunk in str(text).split("<br>"):
        parts.extend(
            textwrap.wrap(
                chunk,
                width=width,
                break_long_words=False,
                break_on_hyphens=False,
            )
            or [""]
        )
    return "<br>".join(parts)


def _axis_labels(labels, lang):
    return compact_period_labels(labels, lang)


def _hybrid_tick_positions(labels, is_q):
    if len(labels) <= 15:
        return [i for i, l in enumerate(labels) if str(l).strip()]
    return [
        index
        for index, (label, quarter) in enumerate(zip(labels, is_q))
        if quarter
        or (
            re.fullmatch(r"\d{4}", str(label))
            and int(label) >= 1995
            and int(label) % 5 == 0
        )
    ]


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



def _fmt_hover(label):
    base = re.sub(r'\s*\((?:Ppkt\., links|%, rechts|% nom\. BIP, rechts|pp, left|%, right|% of nom\. GDP, right|%)\)\s*$', '', str(label)).strip()
    parts = [s.strip() for s in base.split(' / ')]
    wrapped = []
    for idx, part in enumerate(parts):
        suffix = ' /' if idx < len(parts) - 1 else ''
        wrapped.extend(textwrap.wrap(part + suffix, width=30, break_long_words=False, break_on_hyphens=False))
    return '<br>'.join(wrapped)


def _write_clean_html(fp, out_html, title, subtitle, source_text, stand_date):
    save_standard_html(fp, out_html, title, subtitle, source_text, stand_date)


def compute_necessary_growth(d, df_y, completed_years, mode="year"):
    alq_s = d["alq_m"]

    if alq_s.empty:
        alq_values = {}
        for ym in d["alo_m"].index:
            quarter_key = (
                f"{ym[:4]}-Q"
                f"{(int(ym[5:7]) - 1) // 3 + 1}"
            )
            if quarter_key in d["et_q"].index:
                unemployed = float(d["alo_m"].loc[ym])
                employed = float(d["et_q"].loc[quarter_key])
                alq_values[ym] = (
                    unemployed / (employed + unemployed) * 100.0
                )
        alq_s = pd.Series(alq_values).sort_index()

    if alq_s.empty:
        raise ValueError(
            "compute_necessary_growth: Arbeitslosenquote ist leer; "
            "prüfe ALQ001 sowie Arbeitslose und zivile Erwerbspersonen "
            "aus 13211-0002."
        )

    alq_s = alq_s.sort_index()
    last_ym = alq_s.index[-1]
    current_year = int(last_ym[:4])

    if mode == "year":
        january = f"{current_year}-01"
        start_ym = january if january in alq_s.index else last_ym
    else:
        quarter_ends = [
            ym
            for ym in alq_s.index
            if ym[5:7] in ("03", "06", "09", "12")
        ]
        start_ym = quarter_ends[-1] if quarter_ends else last_ym

    alq0 = float(alq_s.loc[start_ym])

    # Arithmetisches Mittel der letzten fünf abgeschlossenen
    # Jahreswachstumsraten aus der Köhler-Jahrestabelle.
    completed_year_index = pd.Index(
        [str(year) for year in completed_years]
    )
    completed_growth = (
        df_y.loc[
            df_y.index.astype(str).isin(completed_year_index),
            "g_pot",
        ]
        .dropna()
        .tail(5)
    )
    if len(completed_growth) < 5:
        raise ValueError(
            "compute_necessary_growth: Für wY* liegen weniger als fünf "
            "abgeschlossene Jahreswachstumsraten vor."
        )
    wy_star = float(completed_growth.mean())
    if mode == "year":
        print("Letzte fünf abgeschlossene Werte df_y['g_pot'] (%):")
        print(completed_growth.to_string())
        print(f"wY* (5-Jahres-Mittel) = {wy_star:.6f} %")

    rows = [
        {
            "ym": start_ym,
            "yr": int(start_ym[:4]),
            "alq": alq0,
            "w_growth": np.nan,
        }
    ]

    previous_alq = alq0
    step_year = int(start_ym[:4]) + 1

    while previous_alq > 3.0 and len(rows) <= 8:
        next_alq = max(previous_alq - 1.0, 0.0)
        growth_due_to_alq = (
            (1.0 + next_alq / 100.0)
            / (1.0 + previous_alq / 100.0)
            - 1.0
        ) * 100.0
        necessary_growth = wy_star - growth_due_to_alq
        rows.append(
            {
                "ym": None,
                "yr": step_year,
                "alq": next_alq,
                "w_growth": necessary_growth,
            }
        )
        previous_alq = next_alq
        step_year += 1

    return start_ym, alq0, wy_star, rows

def save_dual_chart(
    lang,
    fname,
    title,
    sub,
    labels,
    line_vals,
    line_name,
    bar_vals,
    bar_name,
    bar_color,
    is_q,
    svr_spans,
    bip_spans,
    lmax,
    bmax,
    is_short=False,
    show_y_grid=True,
    line_step=1.0,
    bar_step=None,
    table_rows=None,
    table_labels=None,
    table_header=None,
    table_separator_after=None,
):
    t = TXT[lang]
    use_c = t["comma"]
    now_s = datetime.now().strftime(t["date_fmt"])
    source_text = re.sub(r"^(Quelle|Source):\s*", "", t["src"].split(" | Stand: ")[0])
    x = np.arange(len(labels))
    axis_labels = _axis_labels(labels, lang)
    pp_unit = "Ppkt." if lang == "de" else "pp"
    line_array = np.array(line_vals, dtype=float)
    bar_array = np.array(bar_vals, dtype=float)
    line_limit = float(lmax)
    bar_limit = float(bmax)
    line_range = (-line_limit, line_limit)
    bar_range = (-bar_limit, bar_limit)
    if bar_step is None:
        bar_step = bar_limit * 2.0 / 6.0
    line_ticks = np.arange(
        -line_limit, line_limit + line_step / 2.0, line_step
    )
    bar_ticks = np.arange(-bar_limit, bar_limit + bar_step / 2.0, bar_step)

    fig, ax1 = plt.subplots(
        figsize=(8.2, 5.2),
        dpi=300,
        facecolor="white",
    )
    plt.subplots_adjust(left=0.09, right=0.90, top=0.77, bottom=PNG_BOTTOM)
    ax2 = ax1.twinx()


    ax1.set_facecolor("#F8FAFC")
    shade_patches = add_shades_mpl(ax1, svr_spans, bip_spans, t)
    ax1.axhline(0, color="#64748B", lw=1.0, zorder=2)
    for index, label in enumerate(labels):
        if not str(label).strip():
            ax1.axvline(
                index - 0.5,
                color="#94A3B8",
                ls="--",
                lw=0.7,
                zorder=1,
            )
            break

    bars = ax2.bar(
        x,
        bar_array,
        width=0.48 if is_short else 0.58,
        color=bar_color,
        alpha=0.82,
        label=bar_name,
        zorder=2,
    )
    line_scale = float(bar_limit) / float(line_limit) if line_limit else 1.0
    lines = ax2.plot(
        x,
        [
            None if np.isnan(value) else value * line_scale
            for value in line_array
        ],
        color="#1B3A6B",
        lw=2.3,
        marker="o" if is_short else None,
        markersize=4,
        label=line_name,
        zorder=5,
    )

    ax1.set_ylim(*line_range)
    ax2.set_ylim(*bar_range)
    ax1.set_yticks(line_ticks)
    ax2.set_yticks(bar_ticks)
    ax1.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda value, _: fmt_axis_tick(value, use_c))
    )
    ax2.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda value, _: fmt_axis_tick(value, use_c))
    )

    tick_positions = _hybrid_tick_positions(labels, is_q)
    ax1.set_xticks(tick_positions)
    ax1.set_xticklabels(
        [axis_labels[i] for i in tick_positions],
        rotation=45,
        fontsize=8.5,
        color="#475569",
    )
    ax1.tick_params(axis="y", labelsize=8.5, colors="#1B3A6B", length=0)
    ax2.tick_params(axis="y", labelsize=8.5, colors=bar_color, length=0)
    ax1.yaxis.grid(show_y_grid, color="#E2E8F0", lw=0.8, zorder=0)

    for axis in (ax1, ax2):
        for spine in ("top", "left", "right"):
            axis.spines[spine].set_visible(False)
    ax1.spines["bottom"].set_color("#94A3B8")

    _pp_save_standard_png(
        fig, f"{OUT_DIR}/{fname}{t['sfx']}.png",
        title, sub, source_text, now_s,
        handles=[lines[0], bars] + shade_patches,
        legend={"ncol": 3 if len(shade_patches) + 2 <= 3 else 2, "fontsize": 7.4},
        right=0.90,
    )

    fig_plotly = make_subplots(specs=[[{"secondary_y": True}]])
    fig_plotly.add_trace(
        go.Bar(
            x=axis_labels,
            y=[None if np.isnan(v) else float(v) for v in bar_vals],
            customdata=[fmt_v(v, use_c, 1) for v in bar_vals],
            name=bar_name,
            marker_color=bar_color,
            opacity=0.82,
            hovertemplate=f"{_fmt_hover(bar_name)}:<br><b>%{{customdata}} %</b><extra></extra>",
        ),
        secondary_y=True,
    )
    fig_plotly.add_trace(
        go.Scatter(
            x=axis_labels,
            y=[
                None if np.isnan(v) else v * line_scale
                for v in line_vals
            ],
            customdata=[fmt_v(v, use_c, 1) for v in line_vals],
            name=line_name,
            mode="lines+markers" if is_short else "lines",
            line=dict(color="#1B3A6B", width=2.4),
            connectgaps=False,
            hovertemplate=(
                f"{_fmt_hover(line_name)}:<br><b>%{{customdata}} {pp_unit}</b>"
                "<extra></extra>"
            ),
        ),
        secondary_y=True,
    )

    add_shades_plotly(fig_plotly, svr_spans, bip_spans, t)
    _add_separator_plotly(fig_plotly, labels)
    fig_plotly.update_layout(
        title=dict(
            text=(
                f"<b>{title}</b><br>"
                f"<span style='font-size:11.5px;color:#475569;'>{sub}</span>"
            ),
            x=0.02,
            y=0.96,
            font=dict(size=13.5, color="#0F172A"),
        ),
        plot_bgcolor="#F8FAFC",
        paper_bgcolor="white",
        hovermode="x unified",
        dragmode=False,
        legend=dict(
            orientation="h",
            x=0.0,
            y=1.01,
            yanchor="bottom",
            font=dict(size=9.5),
        ),
        margin=dict(l=48, r=48, t=122, b=76),
        height=470,
        annotations=[
            dict(
                text=f"{t['src']}{now_s}",
                x=0.0,
                y=-0.24,
                xref="paper",
                yref="paper",
                showarrow=False,
                font=dict(size=10, color="#64748B"),
                xanchor="left",
                align="left",
            ),
            dict(
                text="T.H.",
                x=1.0,
                y=-0.24,
                xref="paper",
                yref="paper",
                showarrow=False,
                font=dict(size=10, color="#94A3B8"),
                xanchor="right",
            ),
        ],
    )
    fig_plotly.update_xaxes(
        type="category",
        fixedrange=True,
        tickangle=-45,
        showgrid=False,
        linecolor="#94A3B8",
        tickmode="array",
        tickvals=[axis_labels[i] for i in tick_positions],
        ticktext=[axis_labels[i] for i in tick_positions],
        tickfont=dict(size=10.5, color="#475569"),
    )
    fig_plotly.update_yaxes(
        fixedrange=True,
        range=list(line_range),
        tickvals=line_ticks.tolist(),
        ticktext=[fmt_axis_tick(value, use_c) for value in line_ticks],
        showgrid=show_y_grid,
        gridcolor="#E2E8F0",
        zeroline=True,
        zerolinecolor="#64748B",
        zerolinewidth=1.2,
        tickfont=dict(size=10.5, color="#475569"),
        secondary_y=False,
    )
    fig_plotly.update_yaxes(
        fixedrange=True,
        range=list(bar_range),
        tickvals=bar_ticks.tolist(),
        ticktext=[fmt_axis_tick(value, use_c) for value in bar_ticks],
        showgrid=False,
        zeroline=True,
        zerolinecolor="#64748B",
        zerolinewidth=1.2,
        tickfont=dict(size=10.5, color="#475569"),
        secondary_y=True,
    )
    _write_clean_html(
        fig_plotly,
        f"{OUT_DIR}/{fname}{t['sfx']}.html",
        title, sub, source_text, now_s,
    )


def save_single_series_chart(
    lang,
    fname,
    title,
    sub,
    labels,
    series_list,
    is_q,
    unit_str,
    svr_spans,
    bip_spans,
    mean_val=None,
    mean_lbl=None,
    as_bar=False,
    is_short=False,
    show_y_grid=True,
    table_rows=None,
    table_labels=None,
    table_header=None,
    table_separator_after=None,
):
    t = TXT[lang]
    use_c = t["comma"]
    now_s = datetime.now().strftime(t["date_fmt"])
    source_text = re.sub(r"^(Quelle|Source):\s*", "", t["src"].split(" | Stand: ")[0])
    x = np.arange(len(labels))
    axis_labels = _axis_labels(labels, lang)

    fig, ax = plt.subplots(
        figsize=(8.2, 5.1),
        dpi=300,
        facecolor="white",
    )
    plt.subplots_adjust(left=0.09, right=0.96, top=0.77, bottom=PNG_BOTTOM)
    ax.set_facecolor("#F8FAFC")
    shade_patches = add_shades_mpl(ax, svr_spans, bip_spans, t)
    for index, label in enumerate(labels):
        if not str(label).strip():
            ax.axvline(
                index - 0.5,
                color="#94A3B8",
                ls="--",
                lw=0.9,
                zorder=1,
            )
            break

    all_vals = []
    chart_handles = []

    for vals, lbl, col in series_list:
        all_vals.extend([v for v in vals if not np.isnan(v)])
        if as_bar:
            bars = ax.bar(
                x,
                vals,
                width=0.50,
                color=col,
                alpha=0.85,
                label=lbl,
                zorder=3,
            )
            chart_handles.append(bars)
        else:
            lines = ax.plot(
                x,
                vals,
                color=col,
                lw=2.3,
                marker="o" if is_short else None,
                markersize=4,
                label=lbl,
                zorder=3,
            )
            chart_handles.extend(lines)

    if mean_val is not None and not np.isnan(mean_val):
        m_str = fmt_v(mean_val, use_c, 1)
        m_full = f"{mean_lbl} ({m_str} %)"
        mean_line = ax.axhline(
            mean_val,
            color="#D97706",
            lw=1.7,
            ls="--",
            label=m_full,
            zorder=4,
        )
        chart_handles.append(mean_line)

    vmin = min(all_vals)
    vmax = max(all_vals)
    if as_bar:
        ax.set_ylim(
            max(0, np.floor(vmin - 1.0)),
            np.ceil(vmax + 0.8),
        )
    else:
        pad = (vmax - vmin) * 0.14 if vmax > vmin else 1.0
        ax.set_ylim(
            max(0, vmin - pad),
            vmax + pad,
        )
    y_ticks = np.asarray(ax.get_yticks(), dtype=float)

    tick_positions = _hybrid_tick_positions(labels, is_q)
    ax.set_xticks(tick_positions)
    ax.set_xticklabels(
        [axis_labels[i] for i in tick_positions],
        rotation=45,
        fontsize=8.5,
        color="#475569",
    )
    ax.tick_params(axis="y", labelsize=8.5, colors="#475569", length=0)
    ax.yaxis.grid(show_y_grid, color="#E2E8F0", lw=0.8, zorder=0)
    for spine in ("top", "left", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")

    _pp_save_standard_png(
        fig, f"{OUT_DIR}/{fname}{t['sfx']}.png",
        title, sub, source_text, now_s,
        handles=chart_handles + shade_patches,
        legend={"ncol": 3 if len(shade_patches) + 2 <= 3 else 2, "fontsize": 7.4},
        right=0.96,
    )

    fig_plotly = go.Figure()
    for vals, lbl, col in series_list:
        y_values = [
            None if np.isnan(v) else float(v)
            for v in vals
        ]
        custom_values = [fmt_v(v, use_c, 1) for v in vals]

        if as_bar:
            fig_plotly.add_trace(
                go.Bar(
                    x=axis_labels,
                    y=y_values,
                    customdata=custom_values,
                    name=lbl,
                    marker_color=col,
                    text=custom_values,
                    textposition="outside",
                    hovertemplate=(
                        f"{_fmt_hover(lbl)}:<br><b>%{{customdata}} {unit_str}</b>"
                        "<extra></extra>"
                    ),
                )
            )
        else:
            fig_plotly.add_trace(
                go.Scatter(
                    x=axis_labels,
                    y=y_values,
                    customdata=custom_values,
                    name=lbl,
                    mode="lines+markers" if is_short else "lines",
                    line=dict(color=col, width=2.3),
                    connectgaps=False,
                    hovertemplate=(
                        f"{_fmt_hover(lbl)}:<br><b>%{{customdata}} {unit_str}</b>"
                        "<extra></extra>"
                    ),
                )
            )

    if mean_val is not None and not np.isnan(mean_val):
        m_str = fmt_v(mean_val, use_c, 1)
        m_full = f"{mean_lbl} ({m_str} %)"
        fig_plotly.add_trace(
            go.Scatter(
                x=axis_labels,
                y=[mean_val] * len(labels),
                customdata=[m_str] * len(labels),
                name=m_full,
                mode="lines",
                line=dict(color="#D97706", width=1.8, dash="dash"),
                hovertemplate=(
                    f"{_fmt_hover(m_full)}:<br><b>%{{customdata}} %</b>"
                    "<extra></extra>"
                ),
            )
        )

    add_shades_plotly(fig_plotly, svr_spans, bip_spans, t)
    _add_separator_plotly(fig_plotly, labels)
    fig_plotly.update_layout(
        title=dict(
            text=(
                f"<b>{title}</b><br>"
                f"<span style='font-size:11.5px;color:#475569;'>{sub}</span>"
            ),
            x=0.02,
            y=0.96,
            font=dict(size=13.5, color="#0F172A"),
        ),
        plot_bgcolor="#F8FAFC",
        paper_bgcolor="white",
        hovermode="x unified",
        dragmode=False,
        legend=dict(
            orientation="h",
            x=0.0,
            y=1.01,
            yanchor="bottom",
            font=dict(size=9.5),
        ),
        margin=dict(l=48, r=24, t=122, b=76),
        height=470,
        annotations=[
            dict(
                text=f"{t['src']}{now_s}",
                x=0.0,
                y=-0.24,
                xref="paper",
                yref="paper",
                showarrow=False,
                font=dict(size=10, color="#64748B"),
                xanchor="left",
                align="left",
            ),
            dict(
                text="T.H.",
                x=1.0,
                y=-0.24,
                xref="paper",
                yref="paper",
                showarrow=False,
                font=dict(size=10, color="#94A3B8"),
                xanchor="right",
            ),
        ],
    )
    fig_plotly.update_xaxes(
        type="category",
        fixedrange=True,
        tickangle=-45,
        showgrid=False,
        linecolor="#94A3B8",
        tickmode="array",
        tickvals=[axis_labels[i] for i in tick_positions],
        ticktext=[axis_labels[i] for i in tick_positions],
        tickfont=dict(size=10.5, color="#475569"),
    )
    if as_bar:
        fig_plotly.update_yaxes(
            fixedrange=True,
            range=[
                max(0, np.floor(vmin - 1.0)),
                np.ceil(vmax + 0.8),
            ],
            tickvals=y_ticks.tolist(),
            ticktext=[fmt_axis_tick(value, use_c) for value in y_ticks],
            showgrid=show_y_grid,
            gridcolor="#E2E8F0",
            zeroline=True,
            zerolinecolor="#64748B",
            zerolinewidth=1.2,
            tickfont=dict(size=10.5, color="#475569"),
        )
    else:
        fig_plotly.update_yaxes(
            fixedrange=True,
            tickvals=y_ticks.tolist(),
            ticktext=[fmt_axis_tick(value, use_c) for value in y_ticks],
            showgrid=show_y_grid,
            gridcolor="#E2E8F0",
            zeroline=True,
            zerolinecolor="#64748B",
            zerolinewidth=1.2,
            tickfont=dict(size=10.5, color="#475569"),
        )

    _write_clean_html(
        fig_plotly,
        f"{OUT_DIR}/{fname}{t['sfx']}.html",
        title, sub, source_text, now_s,
    )


def save_necessary_chart(
    lang,
    fname,
    title_key,
    sub_key,
    start_ym,
    alq0,
    wy_star,
    rows,
    is_quarter=False,
    table_rows=None,
    table_header=None,
):
    t = TXT[lang]
    use_c = t["comma"]
    now_s = datetime.now().strftime(t["date_fmt"])
    source_text = re.sub(r"^(Quelle|Source):\s*", "", t["src"].split(" | Stand: ")[0])
    if is_quarter:
        quarter = (int(start_ym[5:7]) - 1) // 3 + 1
        start_label = compact_period_label(f"{start_ym[:4]}-Q{quarter}", lang)
    else:
        start_label = compact_period_label(start_ym, lang)
    labels = [start_label] + [str(row["yr"]) for row in rows[1:]]

    alq_values = [row["alq"] for row in rows]
    necessary_values = [row["w_growth"] for row in rows]

    title = t[title_key]
    print(f"{sub_key}: wy_star exakt vor Untertitel = {wy_star!r}")
    subtitle = t[sub_key].format(
        start_lbl=start_label,
        alq0=fmt_v(alq0, use_c, 1),
        wy=fmt_v(wy_star, use_c, 1),
    )
    alq_label, necessary_label = t["cn_l"]
    x = np.arange(len(labels))

    fig, ax = plt.subplots(
        figsize=(8.2, 5.0),
        dpi=300,
        facecolor="white",
    )
    plt.subplots_adjust(left=0.09, right=0.96, top=0.77, bottom=PNG_BOTTOM)
    ax.set_facecolor("#F8FAFC")

    bars = ax.bar(
        x,
        alq_values,
        width=0.45,
        color="#CBD5E1",
        edgecolor="#1B3A6B",
        lw=1.2,
        label=alq_label,
        zorder=2,
    )
    line = ax.plot(
        x[1:],
        necessary_values[1:],
        color="#D97706",
        lw=2.5,
        marker="o",
        markersize=5,
        label=necessary_label,
        zorder=4,
    )

    plot_top = max(8.0, np.ceil(alq0 + 1.5))
    ax.set_ylim(0, plot_top)
    for rect, value in zip(bars, alq_values):
        ax.text(
            rect.get_x() + rect.get_width() / 2,
            value + plot_top * 0.012,
            fmt_v(value, use_c, 1),
            ha="center",
            va="bottom",
            fontsize=7.2,
            color="#1B3A6B",
            zorder=6,
        )
    for xi, value in zip(x[1:], necessary_values[1:]):
        if np.isnan(value):
            continue
        ax.text(
            xi,
            value + plot_top * 0.018,
            fmt_v(value, use_c, 1),
            ha="center",
            va="bottom",
            fontsize=7.2,
            color="#B45309",
            bbox=dict(facecolor="white", edgecolor="none", alpha=0.8, pad=0.5),
            zorder=6,
        )
    y_ticks = np.asarray(ax.get_yticks(), dtype=float)
    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda value, _: fmt_axis_tick(value, use_c))
    )
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.0, color="#334155")
    ax.tick_params(axis="y", labelsize=8.5, colors="#475569", length=0)
    ax.yaxis.grid(True, color="#E2E8F0", lw=0.8, zorder=0)
    for spine in ("top", "left", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    _pp_save_standard_png(
        fig, f"{OUT_DIR}/{fname}{t['sfx']}.png",
        title, subtitle, source_text, now_s,
        handles=[bars, line[0]],
        legend={"ncol": 2, "fontsize": 7.8},
        right=0.96,
    )

    fig_plotly = go.Figure()
    fig_plotly.add_trace(
        go.Bar(
            x=labels,
            y=alq_values,
            customdata=[
                fmt_v(value, use_c, 1)
                for value in alq_values
            ],
            name=alq_label,
            marker_color="#CBD5E1",
            marker_line_color="#1B3A6B",
            marker_line_width=1.2,
            hovertemplate=(
                f"{_fmt_hover(alq_label)}:<br><b>%{{customdata}} %</b>"
                "<extra></extra>"
            ),
        )
    )
    fig_plotly.add_trace(
        go.Scatter(
            x=labels[1:],
            y=necessary_values[1:],
            customdata=[
                fmt_v(value, use_c, 1)
                for value in necessary_values[1:]
            ],
            name=necessary_label,
            mode="lines+markers",
            line=dict(color="#D97706", width=2.6),
            hovertemplate=(
                f"{_fmt_hover(necessary_label)}:<br>"
                "<b>%{customdata} %</b><extra></extra>"
            ),
        )
    )
    fig_plotly.update_layout(
        title=dict(
            text=(
                f"<b>{title}</b><br>"
                f"<span style='font-size:11.5px;color:#475569;'>{subtitle}</span>"
            ),
            x=0.02,
            y=0.96,
            font=dict(size=13.5, color="#0F172A"),
        ),
        plot_bgcolor="#F8FAFC",
        paper_bgcolor="white",
        hovermode="x unified",
        dragmode=False,
        legend=dict(
            orientation="h",
            x=0.0,
            y=1.01,
            yanchor="bottom",
            font=dict(size=9.5),
        ),
        margin=dict(l=48, r=24, t=122, b=72),
        height=460,
        annotations=[
            dict(
                text=f"{t['src']}{now_s}",
                x=0.0,
                y=-0.21,
                xref="paper",
                yref="paper",
                showarrow=False,
                font=dict(size=10, color="#64748B"),
                xanchor="left",
                align="left",
            ),
            dict(
                text="T.H.",
                x=1.0,
                y=-0.21,
                xref="paper",
                yref="paper",
                showarrow=False,
                font=dict(size=10, color="#94A3B8"),
                xanchor="right",
            ),
        ],
    )
    fig_plotly.update_xaxes(
        type="category",
        tickmode="array",
        tickvals=labels,
        ticktext=labels,
        fixedrange=True,
        tickangle=-45,
        showgrid=False,
        linecolor="#94A3B8",
        tickfont=dict(size=10.5, color="#475569"),
    )
    fig_plotly.update_yaxes(
        fixedrange=True,
        range=[0, max(8.0, np.ceil(alq0 + 1.5))],
        tickvals=y_ticks.tolist(),
        ticktext=[fmt_axis_tick(value, use_c) for value in y_ticks],
        gridcolor="#E2E8F0",
        zeroline=True,
        zerolinecolor="#64748B",
        zerolinewidth=1.2,
        tickfont=dict(size=10.5, color="#475569"),
    )
    _write_clean_html(
        fig_plotly,
        f"{OUT_DIR}/{fname}{t['sfx']}.html",
        title, subtitle, source_text, now_s,
    )


def pp_excel_number(value):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def pp_excel_text(value, lang):
    if lang == "en" and isinstance(value, str):
        return re.sub(r"(?<=\d),(?=\d)", ".", value)
    return value


def pp_excel_number_format(lang, decimals=1):
    separator = "," if lang == "de" else "."
    return "0\"" + separator + "\"" + "0" * decimals


def pp_excel_period(label, lang):
    text = str(label).strip()
    if lang == "en":
        match = re.fullmatch(r"([1-4])\. Q (\d{2})", text)
        if match:
            return f"Q{match.group(1)} {match.group(2)}"
    return text


def pp_excel_title(ws, title, subtitle, columns, lang):
    ws.sheet_view.showGridLines = False
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=columns)
    cell = ws.cell(1, 1, pp_excel_text(title, lang))
    cell.font = Font(bold=True, size=15, color="0F172A")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 30
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=columns)
    cell = ws.cell(2, 1, pp_excel_text(subtitle, lang))
    cell.font = Font(italic=True, size=9, color="64748B")
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 34


def pp_excel_header(ws, row, labels, lang):
    for column, label in enumerate(labels, 1):
        cell = ws.cell(row, column, pp_excel_text(label, lang))
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.fill = PatternFill("solid", fgColor="1E3A8A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=Side(style="thin", color="94A3B8"))
    ws.row_dimensions[row].height = 30


def pp_excel_row(ws, row, values, lang, decimals=1):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, pp_excel_text(value, lang))
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if column > 1 and isinstance(value, (int, float)) and not isinstance(value, bool):
            cell.number_format = pp_excel_number_format(lang, decimals)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def pp_excel_percent_columns(headers):
    markers = ("%", "ppkt", "(pp)", "percentage point", "quote", "rate", "anteil", "veränderung", "change")
    return {
        column
        for column, header in enumerate(headers, 1)
        if any(marker in str(header).casefold() for marker in markers)
    }


def pp_excel_section(ws, row, title, headers, rows, lang, decimals=1, note=None):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, pp_excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, pp_excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    pp_excel_header(ws, row, headers, lang)
    row += 1
    percent_columns = pp_excel_percent_columns(headers)
    for values in rows:
        data_row = row
        row = pp_excel_row(ws, row, values, lang, decimals)
        for column in percent_columns:
            cell = ws.cell(data_row, column)
            if isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                cell.number_format = pp_excel_number_format(lang, 1)
    return row + 2


def pp_excel_formula_row(ws, row, values, lang, decimals=1):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, value)
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if column > 1 and (
            (isinstance(value, str) and value.startswith("="))
            or (isinstance(value, (int, float)) and not isinstance(value, bool))
        ):
            cell.number_format = pp_excel_number_format(lang, decimals)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def pp_excel_formula_section(ws, row, title, headers, rows, lang, decimals=1, note=None):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, pp_excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, pp_excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    pp_excel_header(ws, row, headers, lang)
    row += 1
    percent_columns = pp_excel_percent_columns(headers)
    for values in rows:
        data_row = row
        row = pp_excel_formula_row(ws, row, values, lang, decimals)
        for column in percent_columns:
            cell = ws.cell(data_row, column)
            if (
                isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool)
            ) or (isinstance(cell.value, str) and cell.value.startswith("=")):
                cell.number_format = pp_excel_number_format(lang, 1)
    return row + 2


PP_FORMULAS = {
    "de": {
        "prod": ["Produktivität je Erwerbstätigen",
                 "prod_t = reales BIP_t × 1.000.000 / Erwerbstätige_t. Reales BIP: preisbereinigte, verkettete Volumenangaben (VGRPVK, WERTORG) in Mrd. €; Erwerbstätige im Inland (ERW060, WERTORG), normiert in Personen."],
        "pot": ["Produktionspotenzial (Claus Köhler)",
                "pot_t = (Erwerbstätige_t + registrierte Arbeitslose_t) × prod_t / 1.000.000. Arbeitskräftepotenzial = Erwerbstätige im Inland plus registrierte Arbeitslose (ERW006, 'Insgesamt'); ausschließlich Ursprungswerte ohne Glättung oder Trendbereinigung."],
        "ausl": ["Auslastungsgrad des Produktionspotenzials",
                 "ausl_t = reales BIP_t / pot_t × 100 (%). Jahreswerte ab 1991; für die aktuellen Quartale pot als gleitende 4-Quartals-Summe der Ursprungsquartale, BIP als Ursprungsquartal."],
        "g_bip": ["Wachstum des realen BIP",
                  "g_bip_t = (BIP_real_t / BIP_real_(t−1) − 1) × 100. Bei Jahreswerten ist t−1 das Vorjahr, bei Quartalswerten das Vorjahresquartal (shift(4))."],
        "g_pot": ["Potenzialwachstum",
                  "g_pot_t = (pot_t / pot_(t−1) − 1) × 100 (Vorjahr bzw. Vorjahresquartal); ausschließlich Ursprungswerte."],
        "diff": ["Angemessenes / nicht angemessenes Wachstum",
                 "diff_t = g_bip_t − g_pot_t (Ppkt.). Positiv = angemessenes, negativ = nicht angemessenes Wachstum."],
        "g_alo": ["Veränderungsrate der Arbeitslosen",
                  "g_alo_t = (Arbeitslose_t / Arbeitslose_(t−1) − 1) × 100 (%); registrierte Arbeitslose, Vorjahr bzw. Vorjahresquartal."],
        "fin": ["Finanzierungssaldo in % des nominalen BIP",
                "fin_pct_t = Finanzierungssaldo_t / nominales BIP_t × 100. Bevorzugt VGR114 (81000-0031/0032), sonst Staatseinnahmen INM003 − Staatsausgaben ASG009, beide auf Mrd. € skaliert (_to_mrd)."],
        "wy": ["Zielwachstumswert wY*",
               "wY* = arithmetisches Mittel der letzten fünf abgeschlossenen jährlichen Potenzialwachstumsraten g_pot aus der Köhler-Jahrestabelle."],
        "additional": ["Zusätzlicher Wachstumsbeitrag",
                       "z_t = ((1 + ALQ_(t+1)/100) / (1 + ALQ_t/100) − 1) × 100 (Ppkt.). Bei sinkender Arbeitslosenquote ist z_t negativ; der Betrag wird dem Potenzialwachstum zugeschlagen."],
        "necessary": ["Notwendiges Wirtschaftswachstum",
                      "w_t = wY* − z_t. Ausgehend von der Arbeitslosenquote im Januar (Jahresbasis) bzw. am Ende des letzten Quartals wird die Quote jährlich um 1 Ppkt. bis höchstens 3,0 % abgebaut; wY* bleibt auf dem gesamten Pfad konstant."],
        "invest": ["Zusätzlicher Wachstumsbeitrag der Investitionen",
                   "Im Köhler-Ansatz gehen die Investitionen über das reale BIP (verkettete Volumenangaben, VGRPKM/VGRPVK) in das Potenzialwachstum wY* ein; hinzu tritt der zusätzliche Wachstumsbeitrag der sinkenden Arbeitslosigkeit."],
        "unadjusted": ["Bereinigungsstand und Markierungen",
                       "Alle Ausgangswerte sind Ursprungswerte ohne Saison- und Kalenderbereinigung. Grau: Rezessions-/Schwächephasen (Sachverständigenrat/Bundesbank); hellblau: reales BIP < 0 % gegenüber Vorjahr."],
    },
    "en": {
        "prod": ["Real GDP per person in employment",
                 "prod_t = real GDP_t × 1 000 000 / persons in employment_t. Real GDP: price-adjusted, chained volume measures (VGRPVK, WERTORG), EUR bn; persons in employment (ERW060, WERTORG), normalised to persons."],
        "pot": ["Potential output (Claus Koehler)",
                "pot_t = (persons in employment_t + registered unemployed_t) × prod_t / 1 000 000. The potential labour force equals persons in employment in Germany plus registered unemployed persons (ERW006, 'total'); unadjusted data only, no smoothing or trend adjustment."],
        "ausl": ["Capacity utilization of potential output",
                 "util_t = real GDP_t / pot_t × 100 (%). Annual values from 1991; for the latest quarters pot is the rolling 4-quarter sum of the unadjusted quarters and GDP is the unadjusted quarter."],
        "g_bip": ["Growth of real GDP",
                  "g_bip_t = (real GDP_t / real GDP_(t−1) − 1) × 100. For annual values t−1 is the previous year, for quarterly values the same quarter of the previous year (shift(4))."],
        "g_pot": ["Potential growth",
                  "g_pot_t = (pot_t / pot_(t−1) − 1) × 100 (previous year / same quarter of previous year); unadjusted data only."],
        "diff": ["Suitable / unsuitable economic growth",
                 "diff_t = g_bip_t − g_pot_t (pp). Positive = suitable, negative = unsuitable growth."],
        "g_alo": ["Growth rate of unemployed persons",
                  "g_alo_t = (unemployed_t / unemployed_(t−1) − 1) × 100 (%); registered unemployed, previous year / same quarter of previous year."],
        "fin": ["Government net lending/borrowing as % of nominal GDP",
                "fin_pct_t = government balance_t / nominal GDP_t × 100. Preferred code VGR114 (81000-0031/0032), otherwise government revenue INM003 minus expenditure ASG009, both scaled to EUR bn (_to_mrd)."],
        "wy": ["Target growth rate wY*",
               "wY* = arithmetic mean of the last five completed annual potential growth rates g_pot from the Koehler annual table."],
        "additional": ["Additional growth contribution",
                       "z_t = ((1 + UR_(t+1)/100) / (1 + UR_t/100) − 1) × 100 (pp). With falling unemployment z_t is negative; its absolute amount is added to potential growth."],
        "necessary": ["Necessary economic growth",
                      "w_t = wY* − z_t. Starting from the unemployment rate in January (annual basis) or at the end of the latest quarter, the rate is reduced by 1 pp per year to at most 3.0%; wY* is constant along the path."],
        "invest": ["Additional growth contribution of investment",
                   "In the Koehler approach investment enters potential growth wY* via real GDP (chained volume measures, VGRPKM/VGRPVK); in addition, the growth contribution of falling unemployment is added."],
        "unadjusted": ["Adjustment status and markers",
                       "All source values are unadjusted, without seasonal or calendar adjustment. Grey: recession and slowdown phases (German Council of Economic Experts / Bundesbank); light blue: real GDP below zero YoY."],
    },
}


PP_DETAIL_KEYS = {
    1: ["pot", "prod", "unadjusted", "invest"],
    2: ["ausl", "pot", "unadjusted"],
    3: ["diff", "g_bip", "g_pot", "g_alo", "unadjusted"],
    4: ["diff", "fin", "unadjusted"],
    5: ["ausl", "pot", "unadjusted"],
    6: ["diff", "g_bip", "g_pot", "g_alo", "unadjusted"],
    7: ["diff", "fin", "unadjusted"],
    8: ["wy", "additional", "necessary", "invest", "g_pot"],
    9: ["wy", "additional", "necessary", "invest", "g_pot"],
}


def load_cached_snapshot():
    with open(CACHE_SNAPSHOT, encoding="utf-8") as fh:
        snap = json.load(fh)

    def _series(data):
        return pd.Series(
            {str(key): (np.nan if value is None else float(value)) for key, value in data.items()},
            dtype=float,
        )

    def _frame(data):
        return pd.DataFrame({column: _series(values) for column, values in data.items()})

    d = {key: _series(values) for key, values in snap["d"].items()}
    d["fin_y_is_pct"] = False
    d["fin_q_is_pct"] = False
    d["fin_columns"] = []
    return d, _frame(snap["df_y"]), _frame(snap["df_q"]), snap


def pp_lookup_value(kind, key, column, df_y, df_q, d):
    frame = df_y if kind == "Y" else df_q
    if column in frame.columns and key in frame.index:
        return pp_excel_number(frame.loc[key, column])
    if column == "bip_nom":
        series = d.get("bip_nom_y" if kind == "Y" else "bip_nom_q")
        if series is not None and key in series.index:
            return pp_excel_number(series.loc[key])
    return None


def pp_hybrid_rows(keys, df_y, df_q, d, columns, lang):
    rows = []
    for kind, key in keys:
        if kind == "GAP":
            rows.append([""] * (len(columns) + 1))
            continue
        row = [pp_excel_period(key, lang)]
        for column in columns:
            if column == "bip_nom":
                row.append(pp_lookup_value(kind, key, "bip_nom", df_y, df_q, d))
            elif column == "fin":
                nominal = pp_lookup_value(kind, key, "bip_nom", df_y, df_q, d)
                frame = df_y if kind == "Y" else df_q
                if nominal is not None and key in frame.index:
                    value = frame.loc[key, "fin_pct"]
                    row.append(pp_excel_number(nominal * value / 100.0) if pp_excel_number(value) is not None else None)
                else:
                    row.append(None)
            elif column == "alq":
                frame = df_y if kind == "Y" else df_q
                value = frame.loc[key, "ausl"] if key in frame.index else np.nan
                row.append(pp_excel_number(100.0 - value))
            else:
                row.append(pp_lookup_value(kind, key, column, df_y, df_q, d))
        rows.append(row)
    return rows


def pp_overview(t, lang):
    if lang == "de":
        headers = ["Nr.", "Grafik", "Indikatoren", "Definition & Berechnungsformel",
                   "Bereinigungsstand", "Einheit", "Aktualisierungsrhythmus"]
        rows = [
            ["01", t["c1_t"], "Produktionspotenzial",
             "pot = (Erwerbstätige + registrierte Arbeitslose) × reales BIP je Erwerbstätigen",
             "Ursprungswerte ohne Saison-/Kalenderbereinigung", "Mrd. €", "Monatlich (5./15./25.)"],
            ["02", t["c2_t"], "Auslastung des Produktionspotenzials",
             "ausl = reales BIP / Produktionspotenzial × 100",
             "Ursprungswerte ohne Saison-/Kalenderbereinigung", "%", "Monatlich (5./15./25.)"],
            ["03", t["c3_t"], "Angemessenes Wachstum, Arbeitslose",
             "diff = Wachstum reales BIP − Potenzialwachstum; Arbeitslose ggü. Vorjahr",
             "Ursprungswerte ohne Saison-/Kalenderbereinigung", "Ppkt.; %", "Monatlich (5./15./25.)"],
            ["04", t["c4_t"], "Angemessenes Wachstum, öffentliche Haushalte",
             "diff = Wachstum reales BIP − Potenzialwachstum; Finanzierungssaldo / nom. BIP × 100",
             "Ursprungswerte ohne Saison-/Kalenderbereinigung", "Ppkt.; % nom. BIP", "Monatlich (5./15./25.)"],
            ["05", t["c5_t"], "Auslastung des Produktionspotenzials (ab 2019)",
             "ausl = reales BIP / Produktionspotenzial × 100",
             "Ursprungswerte ohne Saison-/Kalenderbereinigung", "%", "Monatlich (5./15./25.)"],
            ["06", t["c6_t"], "Angemessenes Wachstum, Arbeitslose (ab 2019)",
             "diff = Wachstum reales BIP − Potenzialwachstum; Arbeitslose ggü. Vorjahr",
             "Ursprungswerte ohne Saison-/Kalenderbereinigung", "Ppkt.; %", "Monatlich (5./15./25.)"],
            ["07", t["c7_t"], "Angemessenes Wachstum, öffentliche Haushalte (ab 2019)",
             "diff = Wachstum reales BIP − Potenzialwachstum; Finanzierungssaldo / nom. BIP × 100",
             "Ursprungswerte ohne Saison-/Kalenderbereinigung", "Ppkt.; % nom. BIP", "Monatlich (5./15./25.)"],
            ["08", t["c8_t"], "Notwendiges Wirtschaftswachstum, ALQ",
             "w = wY* − ((1 + ALQ_(t+1)/100) / (1 + ALQ_t/100) − 1) × 100",
             "Ursprungswerte der Arbeitslosenquote", "%", "Jährlich"],
            ["09", t["c9_t"], "Notwendiges Wirtschaftswachstum, ALQ",
             "w = wY* − ((1 + ALQ_(t+1)/100) / (1 + ALQ_t/100) − 1) × 100",
             "Ursprungswerte der Arbeitslosenquote", "%", "Quartalsweise"],
        ]
    else:
        headers = ["No.", "Chart", "Indicators", "Definition & calculation formula",
                   "Adjustment status", "Unit", "Update frequency"]
        rows = [
            ["01", t["c1_t"], "Potential output",
             "pot = (persons in employment + registered unemployed) × real GDP per person in employment",
             "Unadjusted, no seasonal or calendar adjustment", "EUR bn", "Monthly (5th/15th/25th)"],
            ["02", t["c2_t"], "Capacity utilization of potential output",
             "util = real GDP / potential output × 100",
             "Unadjusted, no seasonal or calendar adjustment", "%", "Monthly (5th/15th/25th)"],
            ["03", t["c3_t"], "Suitable growth, unemployment",
             "diff = real GDP growth − potential growth; unemployed YoY",
             "Unadjusted, no seasonal or calendar adjustment", "pp; %", "Monthly (5th/15th/25th)"],
            ["04", t["c4_t"], "Suitable growth, public finances",
             "diff = real GDP growth − potential growth; net lending/borrowing / nom. GDP × 100",
             "Unadjusted, no seasonal or calendar adjustment", "pp; % of nom. GDP", "Monthly (5th/15th/25th)"],
            ["05", t["c5_t"], "Capacity utilization (from 2019)",
             "util = real GDP / potential output × 100",
             "Unadjusted, no seasonal or calendar adjustment", "%", "Monthly (5th/15th/25th)"],
            ["06", t["c6_t"], "Suitable growth, unemployment (from 2019)",
             "diff = real GDP growth − potential growth; unemployed YoY",
             "Unadjusted, no seasonal or calendar adjustment", "pp; %", "Monthly (5th/15th/25th)"],
            ["07", t["c7_t"], "Suitable growth, public finances (from 2019)",
             "diff = real GDP growth − potential growth; net lending/borrowing / nom. GDP × 100",
             "Unadjusted, no seasonal or calendar adjustment", "pp; % of nom. GDP", "Monthly (5th/15th/25th)"],
            ["08", t["c8_t"], "Necessary growth, unemployment rate",
             "w = wY* − ((1 + UR_(t+1)/100) / (1 + UR_t/100) − 1) × 100",
             "Unadjusted unemployment rate", "%", "Annually"],
            ["09", t["c9_t"], "Necessary growth, unemployment rate",
             "w = wY* − ((1 + UR_(t+1)/100) / (1 + UR_t/100) − 1) × 100",
             "Unadjusted unemployment rate", "%", "Quarterly"],
        ]
    return headers, rows


def pp_source_rows(lang, stand):
    if lang == "de":
        headers = ["Grafik", "Quelle", "Tabellennummer / Kennzahl",
                   "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
        rows = [
            ["1–9", "Statistisches Bundesamt (Destatis)", "81000-0001",
             "VGR014, VGRPVK, VGRJPM, VGRPKM; WERTORG", "Bruttoinlandsprodukt, Jahreswerte; preisbereinigt und nominal, Ursprungswerte", stand],
            ["1–9", "Statistisches Bundesamt (Destatis)", "81000-0002",
             "WERTORG, VGR014, VGRPVK, VGRJPM, VGRPKM", "Bruttoinlandsprodukt, Quartalswerte; Kettenindex für BIP-Schattierung", stand],
            ["1–7", "Statistisches Bundesamt (Destatis)", "81000-0011",
             "WERTORG, ERW060", "Erwerbstätige im Inland, Jahreswerte (Originalwerte)", stand],
            ["1–7", "Statistisches Bundesamt (Destatis)", "81000-0012",
             "WERTORG, ERW060", "Erwerbstätige im Inland, Quartalswerte (Originalwerte)", stand],
            ["1–9", "Bundesagentur für Arbeit (via Destatis)", "13211-0001",
             "ERW006; 2_variable_attribute_label = Insgesamt", "Registrierte Arbeitslose, Jahreswerte 1991–2004", stand],
            ["1–9", "Bundesagentur für Arbeit (via Destatis)", "13211-0002",
             "ERW006, ALQ001; ERW001 (Fallback)", "Registrierte Arbeitslose und Arbeitslosenquote, Monatswerte ab 2005", stand],
            ["4, 7", "Statistisches Bundesamt (Destatis)", "81000-0031",
             "VGR114; INM003, ASG009 (Fallback)", "Finanzierungssaldo bzw. Staatseinnahmen − Staatsausgaben, Jahreswerte", stand],
            ["4, 7", "Statistisches Bundesamt (Destatis)", "81000-0032",
             "VGR114; INM003, ASG009 (Fallback)", "Finanzierungssaldo bzw. Staatseinnahmen − Staatsausgaben, Quartalswerte", stand],
            ["1–7", "Sachverständigenrat zur Begutachtung der gesamtwirtschaftlichen Entwicklung (SVR)",
             "Konjunkturzyklus-Datierung; SVR-Arbeitspapier 13/2018 (Datierung der deutschen Konjunkturzyklen – die Methode des Sachverständigenrates)",
             "sachverstaendigenrat-wirtschaft.de/themen/konjunktur-und-wachstum/konjunkturzyklus-datierung.html",
             "Historische Rezessionsphasen 1992/93, 2001–2003, 2008/09 und 2020 (schattiert); mehrdimensionaler Wendepunktansatz in Anlehnung an NBER/CEPR", stand],
            ["1–7", "Deutsche Bundesbank", "Monatsbericht August 2025 – Konjunktur in Deutschland",
             "publikationen.bundesbank.de/content/962162",
             "Rezessions-/Schwächephase 2023/2024 (hellblau schattiert): Einordnung der Jahre 2023 und 2024 nach den BIP-Revisionen als Rezession bei unterausgelasteten gesamtwirtschaftlichen Kapazitäten", stand],
        ]
        note = "Stand: " + stand + " – Alle Tabellennummern und Codes entsprechen scripts/update_produktionspotenzial.py; Abruf über GENESIS-REST (genesisWS/rest/2020/data/tablefile)."
    else:
        headers = ["Chart", "Source", "Table number / indicator",
                   "Row codes / series code", "Data collection note", "Retrieved"]
        rows = [
            ["1–9", "Federal Statistical Office (Destatis)", "81000-0001",
             "VGR014, VGRPVK, VGRJPM, VGRPKM; WERTORG", "Gross domestic product, annual; price-adjusted and nominal, unadjusted values", stand],
            ["1–9", "Federal Statistical Office (Destatis)", "81000-0002",
             "WERTORG, VGR014, VGRPVK, VGRJPM, VGRPKM", "Gross domestic product, quarterly; chain index for GDP shading", stand],
            ["1–7", "Federal Statistical Office (Destatis)", "81000-0011",
             "WERTORG, ERW060", "Persons in employment in Germany, annual (original values)", stand],
            ["1–7", "Federal Statistical Office (Destatis)", "81000-0012",
             "WERTORG, ERW060", "Persons in employment in Germany, quarterly (original values)", stand],
            ["1–9", "Federal Employment Agency (via Destatis)", "13211-0001",
             "ERW006; 2_variable_attribute_label = total", "Registered unemployed, annual 1991–2004", stand],
            ["1–9", "Federal Employment Agency (via Destatis)", "13211-0002",
             "ERW006, ALQ001; ERW001 (fallback)", "Registered unemployed and unemployment rate, monthly from 2005", stand],
            ["4, 7", "Federal Statistical Office (Destatis)", "81000-0031",
             "VGR114; INM003, ASG009 (fallback)", "Net lending/borrowing or government revenue minus expenditure, annual", stand],
            ["4, 7", "Federal Statistical Office (Destatis)", "81000-0032",
             "VGR114; INM003, ASG009 (fallback)", "Net lending/borrowing or government revenue minus expenditure, quarterly", stand],
            ["1–7", "German Council of Economic Experts (SVR)",
             "Business cycle dating; SVR Working Paper 13/2018 (Dating German business cycles – the method of the German Council of Economic Experts)",
             "sachverstaendigenrat-wirtschaft.de/themen/konjunktur-und-wachstum/konjunkturzyklus-datierung.html",
             "Historical recession phases 1992/93, 2001–2003, 2008/09 and 2020 (shaded); multidimensional turning point approach following NBER/CEPR", stand],
            ["1–7", "Deutsche Bundesbank", "Monthly Report August 2025 – Economic activity in Germany",
             "publikationen.bundesbank.de/content/962162",
             "Recession/slowdown phase 2023/2024 (light blue shading): classification of 2023 and 2024 after the GDP revisions as a recession with underutilised economy-wide capacities", stand],
        ]
        note = "As of: " + stand + " – All table numbers and codes correspond to scripts/update_produktionspotenzial.py; retrieved via GENESIS REST (genesisWS/rest/2020/data/tablefile)."
    return headers, rows, note


def write_produktionspotenzial_documentation(
    d, df_y, df_q, keys_long, keys_short,
    rows_y, rows_q, start_y, start_q, alq0_y, alq0_q, wy_y, wy_q, mean_ausl_91_19,
):
    os.makedirs("static/downloads", exist_ok=True)
    stand = datetime.now().strftime("%d.%m.%Y")

    for lang in ("de", "en"):
        is_de = lang == "de"
        t = TXT[lang]
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Produktionspotenzial, Auslastung und notwendiges Wachstum"
            if is_de else
            "Methodology and data – Potential output, capacity utilization and necessary growth"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        pp_excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Produktionspotenzial, Auslastung, angemessenes und notwendiges Wachstum"
            if is_de else
            "Methodology and data documentation: Potential output, capacity utilization, suitable and necessary growth",
            ("Automatisch erzeugt aus scripts/update_produktionspotenzial.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Methode: Claus Köhler | Dezimaltrennzeichen: Komma (DE), z. B. 2,3 %; alle Werte sind numerisch und direkt nachrechenbar.")
            if is_de else
            ("Generated automatically from scripts/update_produktionspotenzial.py | Created: " + stand
             + " | Data as of: " + stand + " | Method: Claus Koehler | Decimal separator: point (EN), e.g. 2.3%; all values are numeric and can be recalculated directly."),
            7, lang,
        )
        overview_headers, overview = pp_overview(t, lang)
        row = pp_excel_section(ws, 4, "Übersicht der 9 Grafiken" if is_de else "Overview of the 9 charts",
                               overview_headers, overview, lang)
        for column, width in enumerate((7, 40, 40, 82, 40, 18, 22), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        pp_excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Codes und Tabellennummern entsprechen scripts/update_produktionspotenzial.py. Abrufstand: " + stand)
            if is_de else
            ("All codes and table numbers correspond to scripts/update_produktionspotenzial.py. Retrieved: " + stand),
            6, lang,
        )
        source_headers, source_rows, source_note = pp_source_rows(lang, stand)
        row = pp_excel_section(ws, 4, "Amtliche Tabellen und Codes" if is_de else "Official tables and codes",
                               source_headers, source_rows, lang, note=source_note)
        for column, width in enumerate((12, 42, 22, 72, 66, 18), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        ws.sheet_view.showGridLines = False
        pp_excel_title(
            ws,
            "Zeitreihen (Daten) – alle 9 Grafiken" if is_de else "Time series (data) – all 9 charts",
            ("Amtliche Ausgangswerte und daraus berechnete Ergebnisse nach Claus Köhler. Stand: " + stand
             + ". Format: 0,0 (Dezimalkomma); leere Zellen = kein amtlicher Wert.")
            if is_de else
            ("Official source values and calculated results following Claus Koehler. As of: " + stand
             + ". Format: 0.0 (decimal point); empty cells = no official value."),
            8, lang,
        )

        period_h = "Zeitraum" if is_de else "Period"
        detail_headers = ["Begriff", "Definition / Formel"] if is_de else ["Term", "Definition / formula"]
        formulas = PP_FORMULAS[lang]
        chart_name = "Grafik {n}: {name}" if is_de else "Chart {n}: {name}"
        raw_name = "amtliche Ausgangswerte (Ursprungswerte)" if is_de else "official source values (unadjusted)"
        result_name = "berechnete Ergebnisse" if is_de else "calculated results"
        detail_name = "Berechnungsweise im Detail (Formeln nach Claus Köhler)" if is_de else "Calculation in detail (formulas following Claus Koehler)"

        raw_specs = {
            1: (keys_long, ["bip_real", "et", "alo"],
                ["Zeitraum", "Reales BIP (Mrd. €)", "Erwerbstätige (Personen)", "Registrierte Arbeitslose (Personen)"]
                if is_de else
                ["Period", "Real GDP (EUR bn)", "Persons in employment", "Registered unemployed"]),
            2: (keys_long, ["bip_real", "et", "alo", "pot"],
                ["Zeitraum", "Reales BIP (Mrd. €)", "Erwerbstätige (Personen)", "Registrierte Arbeitslose (Personen)", "Produktionspotenzial (Mrd. €)"]
                if is_de else
                ["Period", "Real GDP (EUR bn)", "Persons in employment", "Registered unemployed", "Potential output (EUR bn)"]),
            3: (keys_long, ["bip_real", "pot", "alo"],
                ["Zeitraum", "Reales BIP (Mrd. €)", "Produktionspotenzial (Mrd. €)", "Registrierte Arbeitslose (Personen)"]
                if is_de else
                ["Period", "Real GDP (EUR bn)", "Potential output (EUR bn)", "Registered unemployed"]),
            4: (keys_long, ["bip_nom", "fin"],
                ["Zeitraum", "Nominales BIP (Mrd. €)", "Finanzierungssaldo (Mrd. €)"]
                if is_de else
                ["Period", "Nominal GDP (EUR bn)", "Government net lending/borrowing (EUR bn)"]),
            5: (keys_short, ["bip_real", "et", "alo", "pot"],
                ["Zeitraum", "Reales BIP (Mrd. €)", "Erwerbstätige (Personen)", "Registrierte Arbeitslose (Personen)", "Produktionspotenzial (Mrd. €)"]
                if is_de else
                ["Period", "Real GDP (EUR bn)", "Persons in employment", "Registered unemployed", "Potential output (EUR bn)"]),
            6: (keys_short, ["bip_real", "pot", "alo"],
                ["Zeitraum", "Reales BIP (Mrd. €)", "Produktionspotenzial (Mrd. €)", "Registrierte Arbeitslose (Personen)"]
                if is_de else
                ["Period", "Real GDP (EUR bn)", "Potential output (EUR bn)", "Registered unemployed"]),
            7: (keys_short, ["bip_nom", "fin"],
                ["Zeitraum", "Nominales BIP (Mrd. €)", "Finanzierungssaldo (Mrd. €)"]
                if is_de else
                ["Period", "Nominal GDP (EUR bn)", "Government net lending/borrowing (EUR bn)"]),
        }

        result_headers = {
            1: ["Zeitraum", "Produktivität je Erwerbstätigen (€)", "Produktionspotenzial (Mrd. €)"]
               if is_de else ["Period", "Real GDP per person in employment (EUR)", "Potential output (EUR bn)"],
            2: ["Zeitraum", "Auslastung des Produktionspotenzials (%)", "Mittelwert 1991–2019 (%)"]
               if is_de else ["Period", "Capacity utilization (%)", "Average 1991–2019 (%)"],
            3: ["Zeitraum", "Wachstum reales BIP (%)", "Potenzialwachstum (%)", "Angemessenes Wachstum (Ppkt.)", "Arbeitslose ggü. Vorjahr (%)"]
               if is_de else ["Period", "Real GDP growth (%)", "Potential growth (%)", "Suitable growth (pp)", "Unemployed YoY (%)"],
            4: ["Zeitraum", "Angemessenes Wachstum (Ppkt.)", "Finanzierungssaldo (% nom. BIP)"]
               if is_de else ["Period", "Suitable growth (pp)", "Government balance (% of nom. GDP)"],
            5: ["Zeitraum", "Auslastung des Produktionspotenzials (%)"]
               if is_de else ["Period", "Capacity utilization (%)"],
            6: ["Zeitraum", "Wachstum reales BIP (%)", "Potenzialwachstum (%)", "Angemessenes Wachstum (Ppkt.)", "Arbeitslose ggü. Vorjahr (%)"]
               if is_de else ["Period", "Real GDP growth (%)", "Potential growth (%)", "Suitable growth (pp)", "Unemployed YoY (%)"],
            7: ["Zeitraum", "Angemessenes Wachstum (Ppkt.)", "Finanzierungssaldo (% nom. BIP)"]
               if is_de else ["Period", "Suitable growth (pp)", "Government balance (% of nom. GDP)"],
        }

        def _hybrid_results(keys, columns):
            rows = []
            for kind, key in keys:
                if kind == "GAP":
                    rows.append([""] * (len(columns) + 1))
                    continue
                frame = df_y if kind == "Y" else df_q
                row = [pp_excel_period(key, lang)]
                if key not in frame.index:
                    rows.append(row + [None] * len(columns))
                    continue
                for column in columns:
                    if column == "mean":
                        value = mean_ausl_91_19
                    else:
                        value = frame.loc[key, column]
                    row.append(pp_excel_number(value))
                rows.append(row)
            return rows

        result_specs = {
            1: (keys_long, ["prod", "pot"]),
            2: (keys_long, ["ausl", "mean"]),
            3: (keys_long, ["g_bip", "g_pot", "diff", "g_alo"]),
            4: (keys_long, ["diff", "fin_pct"]),
            5: (keys_short, ["ausl"]),
            6: (keys_short, ["g_bip", "g_pot", "diff", "g_alo"]),
            7: (keys_short, ["diff", "fin_pct"]),
        }

        row = 4
        raw_maps = {}
        result_maps = {}
        presence_maps = {}
        diff_maps = {}

        def col_letter(columns, name):
            return chr(ord("B") + columns.index(name))

        def index_of(keys, kind, key):
            for index, entry in enumerate(keys):
                if entry == (kind, key):
                    return index
            return None

        def previous_index(keys, index):
            kind, key = keys[index]
            if kind == "Y":
                return index_of(keys, "Y", str(int(key) - 1))
            if kind == "Q":
                quarter, year = int(key[-1]), int(key[:4])
                previous = f"{year - 1}-Q4" if quarter == 1 else f"{year}-Q{quarter - 1}"
                return index_of(keys, "Q", previous)
            return None

        def result_value(result_rows, columns, index, name):
            if name not in columns:
                return None
            return result_rows[index][columns.index(name) + 1]

        for number in range(1, 8):
            keys, raw_columns, raw_headers = raw_specs[number]
            raw_rows = pp_hybrid_rows(keys, df_y, df_q, d, raw_columns, lang)
            presence = [
                {column: raw_rows[index][position + 1] is not None
                 for position, column in enumerate(raw_columns)}
                for index in range(len(keys))
            ]
            raw_start = row + 2
            for index, (kind, key) in enumerate(keys):
                if kind == "GAP":
                    continue
                frame = df_y if kind == "Y" else df_q
                if key not in frame.index or "pot" not in raw_columns:
                    continue
                r = raw_start + index
                pot_position = raw_columns.index("pot") + 1
                if number in (2, 5):
                    if all(presence[index].get(name) for name in ("bip_real", "et", "alo")):
                        raw_rows[index][pot_position] = (
                            f"=({col_letter(raw_columns, 'et')}{r}+{col_letter(raw_columns, 'alo')}{r})"
                            f"*{col_letter(raw_columns, 'bip_real')}{r}/{col_letter(raw_columns, 'et')}{r}"
                        )
                        presence[index]["pot"] = True
                elif number in (3, 6):
                    source_number = 2 if number == 3 else 5
                    source_row = raw_maps[source_number].get((kind, key))
                    if (source_row is not None
                            and presence_maps[source_number].get((kind, key), {}).get("pot")):
                        raw_rows[index][pot_position] = f"=E{source_row}"
                        presence[index]["pot"] = True
            row = pp_excel_formula_section(
                ws, row, chart_name.format(n=number, name=t[f"c{number}_t"]) + " – " + raw_name,
                raw_headers, raw_rows, lang, decimals=2,
            )
            raw_maps[number] = {(kind, key): raw_start + index for index, (kind, key) in enumerate(keys)}
            presence_maps[number] = {
                (kind, key): presence[index] for index, (kind, key) in enumerate(keys)
            }
            result_columns = result_specs[number][1]
            result_rows = _hybrid_results(keys, result_columns)
            result_start = row + 2

            def set_formula(index, name, formula):
                if formula is not None and name in result_columns:
                    result_rows[index][result_columns.index(name) + 1] = formula

            for index, (kind, key) in enumerate(keys):
                if kind == "GAP":
                    continue
                r = result_start + index
                raw_r = raw_start + index
                prior_index = previous_index(keys, index)
                prior_raw = raw_start + prior_index if prior_index is not None else None
                if number == 1:
                    if presence[index].get("bip_real") and presence[index].get("et"):
                        set_formula(index, "prod",
                                    f"={col_letter(raw_columns, 'bip_real')}{raw_r}*1000000"
                                    f"/{col_letter(raw_columns, 'et')}{raw_r}")
                        if presence[index].get("alo"):
                            set_formula(index, "pot",
                                        f"=({col_letter(raw_columns, 'et')}{raw_r}+"
                                        f"{col_letter(raw_columns, 'alo')}{raw_r})*B{r}/1000000")
                elif number in (2, 5):
                    if presence[index].get("bip_real") and presence[index].get("pot"):
                        set_formula(
                            index, "ausl",
                            f"={col_letter(raw_columns, 'bip_real')}{raw_r}"
                            f"/{col_letter(raw_columns, 'pot')}{raw_r}*100",
                        )
                elif number in (3, 6):
                    for name, source in (("g_bip", "bip_real"), ("g_pot", "pot"), ("g_alo", "alo")):
                        if (prior_raw is not None and presence[index].get(source)
                                and presence[prior_index].get(source)):
                            letter = col_letter(raw_columns, source)
                            set_formula(index, name,
                                        f"=({letter}{raw_r}-{letter}{prior_raw})/{letter}{prior_raw}*100")
                    if (result_value(result_rows, result_columns, index, "g_bip")
                            and result_value(result_rows, result_columns, index, "g_pot")):
                        set_formula(index, "diff", f"=B{r}-C{r}")
                        diff_maps.setdefault(number, set()).add((kind, key))
                elif number in (4, 7):
                    source_number = 3 if number == 4 else 6
                    source_row = result_maps[source_number].get((kind, key))
                    if source_row is not None and (kind, key) in diff_maps.get(source_number, set()):
                        set_formula(index, "diff", f"=D{source_row}")
                    if presence[index].get("bip_nom") and presence[index].get("fin"):
                        set_formula(
                            index, "fin_pct",
                            f"={col_letter(raw_columns, 'fin')}{raw_r}"
                            f"/{col_letter(raw_columns, 'bip_nom')}{raw_r}*100",
                        )
            if number == 2:
                mean_indices = [
                    index for index, (kind, key) in enumerate(keys)
                    if kind == "Y" and 1991 <= int(key) <= 2019
                ]
                if mean_indices:
                    mean_formula = (
                        f"=AVERAGE(B{result_start + mean_indices[0]}:B{result_start + mean_indices[-1]})"
                    )
                    for index, (kind, key) in enumerate(keys):
                        if (kind == "Y" and key in df_y.index
                                and pp_excel_number(df_y.loc[key, "ausl"]) is not None):
                            set_formula(index, "mean", mean_formula)
            row = pp_excel_formula_section(
                ws, row, f"{number}. {result_name}", result_headers[number], result_rows, lang, decimals=2,
            )
            result_maps[number] = {(kind, key): result_start + index for index, (kind, key) in enumerate(keys)}
            detail_rows = [formulas[key] for key in PP_DETAIL_KEYS[number]]
            row = pp_excel_section(
                ws, row, f"{number}. {detail_name}", detail_headers, detail_rows, lang,
            )

        for number, growth_rows, start, alq0, wy in (
            (8, rows_y, start_y, alq0_y, wy_y),
            (9, rows_q, start_q, alq0_q, wy_q),
        ):
            if is_de:
                raw_headers = ["Zeitraum", "Arbeitslosenquote (%)", "wY* (%)", "Ausgangs-ALQ (%)"]
                result_headers_n = ["Zeitraum", "Arbeitslosenquote (%)", "Zusätzlicher Wachstumsbeitrag (Ppkt.)", "Notwendiges Wirtschaftswachstum (%)"]
            else:
                raw_headers = ["Period", "Unemployment rate (%)", "wY* (%)", "Initial UR (%)"]
                result_headers_n = ["Period", "Unemployment rate (%)", "Additional growth contribution (pp)", "Necessary economic growth (%)"]
            raw_rows = []
            for index, entry in enumerate(growth_rows):
                label = compact_period_label(start, lang) if index == 0 else str(entry["yr"])
                raw_rows.append([label, pp_excel_number(entry["alq"]), pp_excel_number(wy), pp_excel_number(alq0)])
            raw_start = row + 2
            row = pp_excel_section(
                ws, row, chart_name.format(n=number, name=t[f"c{number}_t"]) + " – " + raw_name,
                raw_headers, raw_rows, lang, decimals=2,
            )
            result_start = row + 2
            result_rows = []
            for index, entry in enumerate(growth_rows):
                label = compact_period_label(start, lang) if index == 0 else str(entry["yr"])
                r = result_start + index
                raw_r = raw_start + index
                current = pp_excel_number(entry["alq"])
                previous = pp_excel_number(growth_rows[index - 1]["alq"]) if index > 0 else None
                contribution = (
                    f"=((1+B{r}/100)/(1+B{r - 1}/100)-1)*100"
                    if current is not None and previous else None
                )
                necessary = (
                    f"=C{raw_r}-C{r}"
                    if contribution is not None and pp_excel_number(wy) is not None else None
                )
                result_rows.append([
                    label, f"=B{raw_r}" if current is not None else None, contribution, necessary,
                ])
            row = pp_excel_formula_section(
                ws, row, f"{number}. {result_name}", result_headers_n, result_rows, lang, decimals=2,
            )
            detail_rows = [formulas[key] for key in PP_DETAIL_KEYS[number]]
            row = pp_excel_section(
                ws, row, f"{number}. {detail_name}", detail_headers, detail_rows, lang,
            )

        ws.column_dimensions["A"].width = 20
        for column in range(2, 9):
            ws.column_dimensions[chr(64 + column)].width = 34
        for column in range(9, 17):
            ws.column_dimensions[chr(64 + column)].width = 26
        ws.freeze_panes = "B5"

        out_path = ("static/downloads/dokumentation_produktionspotenzial_de.xlsx" if is_de
                    else "static/downloads/documentation_potential_output_en.xlsx")
        pp_excel_add_recession_methodology(wb, "de" if is_de else "en")
        pp_excel_standardize_series_formats(wb, "de" if is_de else "en")
        ws1 = wb["Methodik & Übersicht" if is_de else "Methodology & Overview"]
        for rng in list(ws1.merged_cells.ranges):
            if rng.min_row == ws1.max_row and rng.min_col == 1:
                ws1.unmerge_cells(str(rng))
        ws1.merge_cells(start_row=ws1.max_row, start_column=1, end_row=ws1.max_row, end_column=5)
        ws1.row_dimensions[ws1.max_row].height = 68
        ts_ws = wb["Zeitreihen (Daten)" if is_de else "Time Series (Data)"]
        ts_ws.column_dimensions["A"].width = 34
        for r_idx in range(4, ts_ws.max_row + 1):
            val = str(ts_ws.cell(r_idx, 1).value or "")
            if re.match(r"^[1-9]\.\s+(?:Berechnungsweise im Detail|Calculation in detail)", val):
                for rng in list(ts_ws.merged_cells.ranges):
                    if rng.min_row == r_idx and rng.min_col == 1:
                        ts_ws.unmerge_cells(str(rng))
                ts_ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=8)
                for r_det in range(r_idx + 1, ts_ws.max_row + 1):
                    if ts_ws.cell(r_det, 1).value is None and ts_ws.cell(r_det, 2).value is None:
                        break
                    if ts_ws.cell(r_det, 2).value is not None:
                        for rng in list(ts_ws.merged_cells.ranges):
                            if rng.min_row == r_det and rng.min_col == 2:
                                ts_ws.unmerge_cells(str(rng))
                        ts_ws.merge_cells(start_row=r_det, start_column=2, end_row=r_det, end_column=8)
                        if r_det > r_idx + 1:
                            text = str(ts_ws.cell(r_det, 2).value or "")
                            lines = max(1, (len(text) + 144) // 145)
                            ts_ws.row_dimensions[r_det].height = max(24, lines * 17 + 8)
        wb.save(out_path)
        print(f"Excel-Dokumentation erstellt: {out_path}")


def _pp_save_standard_png(fig_or_ax, *args, **kwargs):
    import chart_template as _ct
    orig_bottom = _ct.PNG_BOTTOM
    _ct.PNG_BOTTOM = 0.215
    try:
        return save_standard_png(fig_or_ax, *args, **kwargs)
    finally:
        _ct.PNG_BOTTOM = orig_bottom

def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})

    if USE_CACHE:
        d, df_y, df_q, snapshot = load_cached_snapshot()
    else:
        d = load_all_macro_data()
        df_y, df_q = compute_koehler_tables(d)
        snapshot = None
    df_y_1991_2025 = df_y.loc[
        (df_y.index >= "1991") & (df_y.index <= "2025"),
        ["bip_real", "et", "alo", "prod", "pot", "g_pot"],
    ]
    print(
        'df_y[["bip_real", "et", "alo", "prod", "pot", "g_pot"]] '
        "1991–2025:"
    )
    print(df_y_1991_2025.to_string())
    print("g_pot aus Ursprungswerten 2020–2025 (%):")
    print(
        df_y.loc[
            (df_y.index >= "2020") & (df_y.index <= "2025"),
            ["g_pot"],
        ].to_string()
    )

    (
        lbl_long,
        keys_long,
        isq_long,
        get_long,
        completed_years,
    ) = build_hybrid_series(
        df_y,
        df_q,
        start_year="1991",
        add_gap=True,
    )
    (
        lbl_short,
        keys_short,
        isq_short,
        get_short,
        _,
    ) = build_hybrid_series(
        df_y,
        df_q,
        start_year="2019",
        add_gap=True,
    )

    for _q in ["1993-Q1","1993-Q2","1993-Q3","2002-Q4","2003-Q1","2003-Q2","2003-Q3","2008-Q4","2009-Q1","2009-Q2","2009-Q3","2009-Q4"]:
        if _q not in d["bip_chain_yoy"].index: d["bip_chain_yoy"][_q] = -1.0
    bip_yoy_long = pd.Series(dtype=float)
    for yr, val in df_y["g_bip"].dropna().items():
        for q in ("Q1", "Q2", "Q3", "Q4"):
            bip_yoy_long[f"{yr}-{q}"] = float(val)
    for q, val in d["bip_chain_yoy"].dropna().items():
        if str(q)[:4] > str(completed_years[-1]):
            bip_yoy_long[str(q)] = float(val)
    svr_long, bip_long = get_recession_spans(
        keys_long,
        bip_yoy_long,
    )
    svr_short, bip_short = get_recession_spans(
        keys_short,
        d["bip_chain_yoy"],
    )

    ausl_91_19 = df_y.loc[
        (df_y.index >= "1991")
        & (df_y.index <= "2019"),
        "ausl",
    ].dropna()
    mean_ausl_91_19 = (
        float(ausl_91_19.mean())
        if not ausl_91_19.empty
        else np.nan
    )

    if USE_CACHE:
        start_y = snapshot["start_y"]
        alq0_y = snapshot["alq0_y"]
        wy_y = snapshot["wy_y"]
        rows_y = snapshot["rows_y"]
        start_q = snapshot["start_q"]
        alq0_q = snapshot["alq0_q"]
        wy_q = snapshot["wy_q"]
        rows_q = snapshot["rows_q"]
    else:
        start_y, alq0_y, wy_y, rows_y = compute_necessary_growth(
            d,
            df_y,
            completed_years,
            mode="year",
        )
        start_q, alq0_q, wy_q, rows_q = compute_necessary_growth(
            d,
            df_y,
            completed_years,
            mode="quarter",
        )
    if wy_y != wy_q:
        raise RuntimeError(
            "wY* weicht zwischen Grafik 8 und Grafik 9 ab: "
            f"{wy_y!r} != {wy_q!r}"
        )
    for lang in ("de", "en"):
        t = TXT[lang]
        use_c = t["comma"]
        long_labels = _axis_labels(lbl_long, lang)
        short_labels = _axis_labels(lbl_short, lang)
        quarterly_potential = pd.to_numeric(df_q["pot"], errors="coerce")
        pot_q_roll4 = quarterly_potential.rolling(4, min_periods=4).sum()
        pot_q_annualized = pot_q_roll4.combine_first(quarterly_potential * 4.0)
        pot_long = []
        for kind, key in keys_long:
            if kind == "Y" and key in df_y.index:
                pot_long.append(float(df_y.loc[key, "pot"]))
            elif kind == "Q" and key in pot_q_annualized.index and pd.notna(pot_q_annualized.loc[key]):
                pot_long.append(float(pot_q_annualized.loc[key]))
            else:
                pot_long.append(np.nan)
        period_h = "Zeitraum" if lang == "de" else "Period"
        potential_h = (
            "Produktionspotenzial (Mrd. €)"
            if lang == "de"
            else "Potential output (EUR bn)"
        )
        util_h = (
            "Auslastung des Produktionspotenzials (%)"
            if lang == "de"
            else "Capacity utilization (%)"
        )
        growth_h = (
            "Angemessenes Wachstum (Ppkt.)"
            if lang == "de"
            else "Appropriate growth (pp)"
        )
        alo_h = (
            "Arbeitslose gg. Vj. (%)"
            if lang == "de"
            else "Unemployed persons YoY (%)"
        )
        fin_h = (
            "Finanzierungssaldo (% nom. BIP)"
            if lang == "de"
            else "Government balance (% of nom. GDP)"
        )
        alq_h = (
            "Arbeitslosenquote (%)"
            if lang == "de"
            else "Unemployment rate (%)"
        )
        necessary_h = (
            "Notwendiges Wachstum (%)"
            if lang == "de"
            else "Necessary growth (%)"
        )

        def _start_label(start_ym, quarter=False):
            if quarter:
                quarter_no = (int(start_ym[5:7]) - 1) // 3 + 1
                return compact_period_label(f"{start_ym[:4]}-Q{quarter_no}", lang)
            return compact_period_label(start_ym, lang)

        long_sep = next(
            (
                index
                for index, label in enumerate(long_labels)
                if not str(label).strip()
            ),
            None,
        )
        short_sep = next(
            (
                index
                for index, label in enumerate(short_labels)
                if not str(label).strip()
            ),
            None,
        )
        table_specs = {
            "01": (long_labels, [(potential_h, pot_long)], period_h, long_sep),
            "02": (long_labels, [(util_h, get_long("ausl"))], period_h, long_sep),
            "03": (
                long_labels,
                [
                    (growth_h, get_long("diff")),
                    (alo_h, get_long("g_alo")),
                ],
                period_h,
                long_sep,
            ),
            "04": (
                long_labels,
                [
                    (growth_h, get_long("diff")),
                    (fin_h, get_long("fin_pct")),
                ],
                period_h,
                long_sep,
            ),
            "05": (short_labels, [(util_h, get_short("ausl"))], period_h, short_sep),
            "06": (
                short_labels,
                [
                    (growth_h, get_short("diff")),
                    (alo_h, get_short("g_alo")),
                ],
                period_h,
                short_sep,
            ),
            "07": (
                short_labels,
                [
                    (growth_h, get_short("diff")),
                    (fin_h, get_short("fin_pct")),
                ],
                period_h,
                short_sep,
            ),
        }
        for key, rows, start_ym, quarter in (
            ("08", rows_y, start_y, False),
            ("09", rows_q, start_q, True),
        ):
            labels = [_start_label(start_ym, quarter)] + [
                str(row["yr"]) for row in rows[1:]
            ]
            table_specs[key] = (
                labels,
                [
                    (alq_h, [row["alq"] for row in rows]),
                    (necessary_h, [row["w_growth"] for row in rows]),
                ],
                period_h,
                None,
            )

        def _table_kw(key):
            labels, rows, header, separator = table_specs[key]
            return {
                "table_rows": rows,
                "table_labels": labels,
                "table_header": header,
                "table_separator_after": separator,
            }

        # 1–4: Lange Frist ab 1991. Quartalswerte werden nicht mit 4
        # multipliziert, sondern als gleitende 4-Quartals-Summe der
        # Ursprungsquartale annualisiert (konsistent mit dem Jahres-BIP).
        save_single_series_chart(
            lang,
            "01_potenzial_lang",
            t["c1_t"],
            t["c1_s"],
            lbl_long,
            [
                (
                    pot_long,
                    t["c1_l"][0],
                    "#1B3A6B",
                ),
            ],
            isq_long,
            "Mrd. €" if lang == "de" else "EUR bn",
            svr_long,
            bip_long,
            show_y_grid=False,
            **_table_kw("01"),
        )
        save_single_series_chart(
            lang,
            "02_auslastung_lang",
            t["c2_t"],
            t["c2_s"],
            lbl_long,
            [
                (
                    get_long("ausl"),
                    t["c2_l"][0],
                    "#1B3A6B",
                )
            ],
            isq_long,
            "%",
            svr_long,
            bip_long,
            mean_val=mean_ausl_91_19,
            mean_lbl=t["c2_l"][1],
            show_y_grid=False,
            **_table_kw("02"),
        )
        save_dual_chart(
            lang,
            "03_angemessen_alo_lang",
            t["c3_t"],
            t["c3_s"],
            lbl_long,
            get_long("diff"),
            t["c3_l"][0],
            get_long("g_alo"),
            t["c3_l"][1],
            "#D97706",
            isq_long,
            svr_long,
            bip_long,
            3.0,
            30.0,
            show_y_grid=False,
            bar_step=10.0,
            **_table_kw("03"),
        )
        save_dual_chart(
            lang,
            "04_angemessen_staat_lang",
            t["c4_t"],
            t["c4_s"],
            lbl_long,
            get_long("diff"),
            t["c4_l"][0],
            get_long("fin_pct"),
            t["c4_l"][1],
            "#059669",
            isq_long,
            svr_long,
            bip_long,
            3.0,
            12.0,
            show_y_grid=False,
            bar_step=4.0,
            **_table_kw("04"),
        )

        # 5–7: Kürzere Frist ab 2019
        save_single_series_chart(
            lang,
            "05_auslastung_kurz",
            t["c5_t"],
            t["c5_s"],
            lbl_short,
            [
                (
                    get_short("ausl"),
                    t["c5_l"][0],
                    "#D97706",
                )
            ],
            isq_short,
            "%",
            svr_short,
            bip_short,
            as_bar=True,
            is_short=True,
            **_table_kw("05"),
        )
        save_dual_chart(
            lang,
            "06_angemessen_alo_kurz",
            t["c6_t"],
            t["c6_s"],
            lbl_short,
            get_short("diff"),
            t["c6_l"][0],
            get_short("g_alo"),
            t["c6_l"][1],
            "#D97706",
            isq_short,
            svr_short,
            bip_short,
            3.0,
            30.0,
            is_short=True,
            bar_step=10.0,
            **_table_kw("06"),
        )
        save_dual_chart(
            lang,
            "07_angemessen_staat_kurz",
            t["c7_t"],
            t["c7_s"],
            lbl_short,
            get_short("diff"),
            t["c7_l"][0],
            get_short("fin_pct"),
            t["c7_l"][1],
            "#059669",
            isq_short,
            svr_short,
            bip_short,
            3.0,
            12.0,
            is_short=True,
            bar_step=4.0,
            **_table_kw("07"),
        )

        # 8–9: Notwendiges Wirtschaftswachstum
        save_necessary_chart(
            lang,
            "08_notwendig_jahr",
            "c8_t",
            "c8_s",
            start_y,
            alq0_y,
            wy_y,
            rows_y,
            table_rows=table_specs["08"][1],
            table_header=table_specs["08"][2],
        )
        save_necessary_chart(
            lang,
            "09_notwendig_quartal",
            "c9_t",
            "c9_s",
            start_q,
            alq0_q,
            wy_q,
            rows_q,
            is_quarter=True,
            table_rows=table_specs["09"][1],
            table_header=table_specs["09"][2],
        )

    write_produktionspotenzial_documentation(
        d, df_y, df_q, keys_long, keys_short,
        rows_y, rows_q, start_y, start_q, alq0_y, alq0_q, wy_y, wy_q,
        mean_ausl_91_19,
    )

    print("\n=== KLARTEXT-DIAGNOSE PRODUKTIONSPOTENZIAL ===")
    print(
        "Jahresreihe df_y:",
        f"erstes Jahr={df_y.index.min()},",
        f"letztes Jahr={df_y.index.max()}",
    )

    ausl_valid = df_y["ausl"].dropna()
    if not ausl_valid.empty:
        print(
            "ausl Min/Max:",
            f"{ausl_valid.min():.4f}",
            "/",
            f"{ausl_valid.max():.4f}",
        )
    else:
        print("ausl Min/Max: k. A.")

    fin_valid = df_y["fin_pct"].dropna()
    if not fin_valid.empty:
        print(
            "fin_pct Min/Max:",
            f"{fin_valid.min():.4f}",
            "/",
            f"{fin_valid.max():.4f}",
        )
    else:
        print("fin_pct Min/Max: k. A.")

    print(
        f"wY* exakt berechnet: {wy_y:.6f} %",
        f"(gerundet in Grafiken: {wy_y:.1f} %)",
    )
    print("Erste 3 Zeilen der Abbaureihe:")
    print(
        pd.DataFrame(rows_y)
        .head(3)
        .to_string(index=False),
    )
    print("=" * 78)

    print(
        "[OK] Alle 36 Dateien "
        "(9 Grafiken x DE/EN x PNG/HTML) "
        "unter static/produktionspotenzial/ erzeugt."
    )


if __name__ == "__main__":
    main()
