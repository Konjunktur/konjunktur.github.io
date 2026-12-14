#!/usr/bin/env python3
"""Wechselkurse / Exchange Rates: OECD-SDMX-Daten, SZR- und PPP-Grafiken, Excel-Dokumentationen."""

import argparse
import io
import json
import os
import re
import sys
import textwrap
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
from openpyxl import Workbook

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from chart_layout import (
    PNG_BOTTOM,
    PNG_TOP,
    HTML_MARGIN_BOTTOM,
    HTML_FOOTER_Y,
    RESPONSIVE_XAXIS_JS,
    add_png_footer,
    compact_period_label,
    compact_period_labels,
    fmt_num_1,
    legend_kwargs,
    mobile_tick_positions,
    month_tick_positions,
)
from excel_doc_utils import (
    pp_excel_formula_section,
    pp_excel_month_label,
    pp_excel_section,
    pp_excel_stand,
    pp_excel_title,
)
from update_industrie_umsatz import _MOBILE_POST_SCRIPT

OUT_DIR = os.path.join(ROOT, "static", "wechselkurse")
DOWNLOADS_DIR = os.path.join(ROOT, "static", "downloads")
CACHE_DIR = os.path.join(ROOT, "data", "cache")
INDEX_FILES = {
    "de": os.path.join(ROOT, "content", "wechselkurse", "_index.md"),
    "en": os.path.join(ROOT, "content", "wechselkurse", "_index.en.md"),
}
MONTHS_DE = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)
MONTHS_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

PRICES_URL = (
    "https://sdmx.oecd.org/public/rest/data/"
    "OECD.SDD.TPS,DSD_G20_PRICES@DF_G20_PRICES,1.0/"
    "USA+DEU+EA+CHN.M.N+HICP.CPI.IX+PA._T.N._Z+GY/"
    "?startPeriod=1999-01&format=csvfile"
)
FX_URL = (
    "https://sdmx.oecd.org/public/rest/data/"
    "OECD.SDD.STES,DSD_STES@DF_FINMARK/"
    "EA20+CHN+JPN+GBR+BRA+MEX+RUS.M.CC.XDC_USD._Z._Z._Z._Z.N/"
    "?startPeriod=1999-01&format=csvfile"
)
PRICES_CACHE = os.path.join(CACHE_DIR, "oecd_g20_prices.csv")
FX_CACHE = os.path.join(CACHE_DIR, "oecd_finmark_xdc_usd.csv")

SDR_BASKETS = (
    ("1999-01", "2016-09-30", {"USD": 0.660, "EUR": 0.423, "JPY": 12.1, "GBP": 0.111}),
    ("2016-10-01", "2022-07-31", {"USD": 0.58252, "EUR": 0.38671, "CNY": 1.0174, "JPY": 11.9, "GBP": 0.085946}),
    ("2022-08-01", None, {"USD": 0.57813, "EUR": 0.37379, "CNY": 1.0993, "JPY": 13.452, "GBP": 0.080870}),
)

SDR_BASKET_REVIEW_NOTE = {
    "de": "Der IWF überprüft die Währungen und Gewichte des SZR-Korbs alle fünf Jahre; die Korbbeträge gelten ab dem jeweils genannten Datum.",
    "en": "The IMF reviews the currencies and weights of the SDR basket every five years; the amounts apply from the date shown.",
}


def sdr_basket_excel_rows(lang):
    if lang == "de":
        return [
            ["bis 30.09.2016", "0,660 USD + 0,423 EUR + 12,1 JPY + 0,111 GBP", "5-Jahres-Überprüfung"],
            ["01.10.2016–31.07.2022", "0,58252 USD + 0,38671 EUR + 1,0174 CNY + 11,9 JPY + 0,085946 GBP", "CNY erstmals im Korb"],
            ["seit 01.08.2022", "0,57813 USD + 0,37379 EUR + 1,0993 CNY + 13,452 JPY + 0,080870 GBP", "5-Jahres-Überprüfung"],
        ]
    return [
        ["until 30 Sep 2016", "0.660 USD + 0.423 EUR + 12.1 JPY + 0.111 GBP", "five-year review"],
        ["01 Oct 2016–31 Jul 2022", "0.58252 USD + 0.38671 EUR + 1.0174 CNY + 11.9 JPY + 0.085946 GBP", "CNY included for the first time"],
        ["since 01 Aug 2022", "0.57813 USD + 0.37379 EUR + 1.0993 CNY + 13.452 JPY + 0.080870 GBP", "five-year review"],
    ]


SDR_UNITS = SDR_BASKETS[-1][2]

SDR_BASKET_COLUMNS = {
    "USD": "USD_per_USD",
    "EUR": "USD_per_EUR",
    "CNY": "USD_per_CNY",
    "JPY": "USD_per_JPY",
    "GBP": "USD_per_GBP",
}


def sdr_basket(period):
    month = str(period)[:7]
    for start, end, weights in SDR_BASKETS:
        if month >= start[:7] and (end is None or month <= end[:7]):
            return weights
    return SDR_BASKETS[-1][2]

FX_COUNTRIES = {
    "EA20": ("EWU (Euro, 21 Mitgliedstaaten)", "Euro area (Euro, 21 member states)"),
    "USA": ("USA (US-Dollar)", "USA (US dollar)"),
    "CHN": ("China (Yuan)", "China (yuan)"),
    "JPN": ("Japan (Yen)", "Japan (yen)"),
    "GBR": ("Großbritannien (Pfund)", "United Kingdom (pound)"),
    "BRA": ("Brasilien (Real)", "Brazil (real)"),
    "MEX": ("Mexiko (Peso)", "Mexico (peso)"),
    "RUS": ("Russland (Rubel)", "Russia (ruble)"),
}

COLORS = {
    "EA20": "#1B3A6B",
    "USA": "#D97706",
    "CHN": "#059669",
    "JPN": "#7C3AED",
    "GBR": "#DC2626",
    "BRA": "#0D9488",
    "MEX": "#0891B2",
    "RUS": "#B45309",
    "SDR": "#64748B",
    "nominal": "#1B3A6B",
    "ppp": "#D97706",
    "ppp_de": "#7C3AED",
    "DEU": "#64748B",
    "target": "#DC2626",
}

TEXTS = {
    "de": {
        "comma": True,
        "sfx": "",
        "date_fmt": "%d.%m.%Y",
        "src": "Quelle: OECD, eigene Berechnungen",
        "stand_prefix": " | Stand: ",
        "src_short": "Quelle: OECD, eigene Berechnungen",
        "lang": "de",
    },
    "en": {
        "comma": False,
        "sfx": "_en",
        "date_fmt": "%Y-%m-%d",
        "src": "Source: OECD, own calculations",
        "stand_prefix": " | As of: ",
        "src_short": "Source: OECD, own calculations",
        "lang": "en",
    },
}

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False


def fmt_axis(value, use_comma):
    text = f"{float(value):.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") if use_comma else text


def bounds(*arrays):
    parts = []
    for array in arrays:
        values = np.asarray(array, dtype=float)
        parts.append(values[np.isfinite(values)])
    if not any(len(part) for part in parts):
        return 0.0, 1.0
    joined = np.concatenate(parts)
    return float(joined.min()), float(joined.max())


def nice_ticks(lo, hi, target=6):
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        return np.array([0.0, 1.0])
    raw = (hi - lo) / target
    magnitude = 10.0 ** np.floor(np.log10(raw))
    step = magnitude * 10.0
    for factor in (1.0, 2.0, 2.5, 5.0, 10.0):
        candidate = factor * magnitude
        if candidate >= raw:
            step = candidate
            break
    start = np.floor(lo / step) * step
    end = np.ceil(hi / step) * step
    ticks = np.arange(start, end + step / 2.0, step)
    return np.round(ticks, 6)


def fetch_csv(url, cache_path):
    try:
        response = requests.get(url, timeout=90)
        response.raise_for_status()
        text = response.text
        first = text.splitlines()[0] if text else ""
        if "DATAFLOW" not in first:
            raise RuntimeError(f"unexpected CSV header: {first[:80]}")
        with open(cache_path, "w", encoding="utf-8") as handle:
            handle.write(text)
        print(f"[OK] OECD-SDMX heruntergeladen: {os.path.basename(cache_path)} ({len(text)} Zeichen)")
        return text
    except Exception as exc:
        print(f"[WARN] Download fehlgeschlagen ({exc}); verwende Cache {cache_path}")
        if not os.path.isfile(cache_path):
            raise
        with open(cache_path, "r", encoding="utf-8") as handle:
            return handle.read()


def load_prices():
    frame = pd.read_csv(io.StringIO(fetch_csv(PRICES_URL, PRICES_CACHE)))
    frame = frame[frame["FREQ"] == "M"]
    index = frame[
        (frame["MEASURE"] == "CPI")
        & (frame["UNIT_MEASURE"] == "IX")
        & (frame["TRANSFORMATION"] == "_Z")
    ]
    yoy = frame[
        (frame["MEASURE"] == "CPI")
        & (frame["UNIT_MEASURE"] == "PA")
        & (frame["TRANSFORMATION"] == "GY")
    ]
    cpi = index.pivot_table(index="TIME_PERIOD", columns="REF_AREA", values="OBS_VALUE")
    infl = yoy.pivot_table(index="TIME_PERIOD", columns="REF_AREA", values="OBS_VALUE")
    cpi = cpi.rename(columns={"EA": "EA20"})
    infl = infl.rename(columns={"EA": "EA20"})
    columns = ["CHN", "USA", "EA20", "DEU"]
    cpi = cpi.reindex(columns=columns).sort_index()
    infl = infl.reindex(columns=columns).sort_index()
    cpi = cpi[cpi.index >= "1999-01"]
    infl = infl[infl.index >= "1999-01"]
    base = cpi.loc["1999-01"]
    rebased = cpi.div(base).mul(100.0)
    print(f"[OK] Verbraucherpreise (IX,INDEX, Jan 1999 = 100): {len(cpi)} Monate ab {cpi.index[0]}")
    return cpi, rebased, infl


def load_fx():
    frame = pd.read_csv(io.StringIO(fetch_csv(FX_URL, FX_CACHE)))
    frame = frame[
        (frame["FREQ"] == "M")
        & (frame["MEASURE"] == "CC")
        & (frame["UNIT_MEASURE"] == "XDC_USD")
    ]
    fx = frame.pivot_table(index="TIME_PERIOD", columns="REF_AREA", values="OBS_VALUE")
    fx = fx.reindex(columns=["EA20", "CHN", "JPN", "GBR", "BRA", "MEX", "RUS"])
    fx = fx[fx.index >= "1999-01"].sort_index()
    print(f"[OK] Wechselkurse: {len(fx)} Monate ab {fx.index[0]}")
    return fx


def build_derived(fx, rebased):
    data = pd.DataFrame(index=fx.index)
    data["USD_per_EUR"] = 1.0 / fx["EA20"]
    data["USD_per_CNY"] = 1.0 / fx["CHN"]
    data["USD_per_JPY"] = 1.0 / fx["JPN"]
    data["USD_per_GBP"] = 1.0 / fx["GBR"]
    data["USD_per_BRL"] = 1.0 / fx["BRA"]
    data["USD_per_MXN"] = 1.0 / fx["MEX"]
    data["USD_per_RUB"] = 1.0 / fx["RUS"]
    data["USD_per_USD"] = 1.0

    sdr_usd = pd.Series(0.0, index=data.index, dtype=float)
    for code, column in SDR_BASKET_COLUMNS.items():
        for basket_start, basket_end, weights in SDR_BASKETS:
            mask = data.index >= basket_start[:7]
            if basket_end is not None:
                mask &= data.index <= basket_end[:7]
            if code in weights:
                sdr_usd.loc[mask] += weights[code] * data.loc[mask, column]
    data["SDR_USD"] = sdr_usd
    sdr_columns = {
        "USD": "USD_per_USD",
        "EUR": "USD_per_EUR",
        "CNY": "USD_per_CNY",
        "JPY": "USD_per_JPY",
        "GBP": "USD_per_GBP",
        "BRA": "USD_per_BRL",
        "MEX": "USD_per_MXN",
        "RUS": "USD_per_RUB",
    }
    for code, column in sdr_columns.items():
        data[f"SDR_per_{code}"] = data[column] / data["SDR_USD"]

    base_mask = data.index.str.startswith("2010-")
    for code in sdr_columns:
        column = f"SDR_per_{code}"
        base = data.loc[base_mask, column].mean()
        data[f"IDX_{code}"] = 100.0 * data[column] / base
    data["IDX_SDR"] = 100.0

    data["USD/CNY"] = fx["CHN"]
    data["EUR/CNY"] = fx["CHN"] * data["USD_per_EUR"]
    data["EUR/USD"] = data["USD_per_EUR"]

    anchor = "1999-01"
    usd_cny_0 = float(data.loc[anchor, "USD/CNY"])
    eur_cny_0 = float(data.loc[anchor, "EUR/CNY"])
    eur_usd_0 = float(data.loc[anchor, "EUR/USD"])

    data["PPP_USD/CNY"] = usd_cny_0 * rebased["CHN"] / rebased["USA"]
    data["PPP_EUR/CNY"] = eur_cny_0 * rebased["CHN"] / rebased["EA20"]
    data["PPP_EUR/USD"] = eur_usd_0 * rebased["USA"] / rebased["EA20"]
    data["PPP_DE_EUR/USD"] = eur_usd_0 * rebased["USA"] / rebased["DEU"]

    for key, nominal, ppp in (
        ("USD/CNY", "USD/CNY", "PPP_USD/CNY"),
        ("EUR/CNY", "EUR/CNY", "PPP_EUR/CNY"),
        ("EUR/USD", "EUR/USD", "PPP_EUR/USD"),
        ("DE", "EUR/USD", "PPP_DE_EUR/USD"),
    ):
        data[f"DEV_{key}"] = (data[nominal] / data[ppp] - 1.0) * 100.0

    data["DE_vs_EA"] = rebased["DEU"] / rebased["EA20"] * 100.0
    return data


def update_index_texts(data):
    series = data["EUR/USD"]
    periods = [period for period in series.index if np.isfinite(series[period])]
    if not periods:
        print("[WARN] Kein jüngster EUR/USD-Monatswert für die Lesehilfe vorhanden")
        return
    period = periods[-1]
    value = float(series[period])
    inverse = 1.0 / value
    month = int(period[5:7])
    year = period[:4]
    replacements = {
        "de": {
            "WK_MONAT_DE": f"{MONTHS_DE[month - 1]} {year}",
            "WK_EURUSD_DE": f"{value:.2f}".replace(".", ","),
            "WK_EURUSD_INV_DE": f"{inverse:.2f}".replace(".", ","),
        },
        "en": {
            "WK_MONAT_EN": f"{MONTHS_EN[month - 1]} {year}",
            "WK_EURUSD_EN": f"{value:.2f}",
            "WK_EURUSD_INV_EN": f"{inverse:.2f}",
        },
    }
    for lang, values in replacements.items():
        path = INDEX_FILES[lang]
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        for key, new_value in values.items():
            pattern = re.compile(
                r"(<!--" + key + r"-->).*?(<!--/" + key + r"-->)", re.DOTALL
            )
            text, count = pattern.subn(
                lambda match: match.group(1) + new_value + match.group(2), text
            )
            if count == 0:
                print(f"[WARN] {os.path.basename(path)}: Marker {key} nicht gefunden")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        print(f"[OK] {os.path.basename(path)}: Lesehilfe auf {period} aktualisiert")


def make_hybrid(series, from_year="2019", last_n=12):
    periods = list(series.index)
    values = [float(v) if np.isfinite(v) else np.nan for v in series.tolist()]
    by_year = {}
    for position, period in enumerate(periods):
        year = period[:4]
        if period[4:5] == "-" and np.isfinite(values[position]):
            by_year.setdefault(year, []).append(values[position])
    complete = sorted(
        year for year, vals in by_year.items() if len(vals) == 12 and year >= "1999"
    )
    candidates = [year for year in complete if year >= from_year]
    if not candidates:
        candidates = complete[-5:] if len(complete) >= 5 else complete
    annual_years = candidates
    last_completed = annual_years[-1] if annual_years else None

    annual_labels, annual_values, keys = [], [], []
    for year in annual_years:
        annual_labels.append(year)
        annual_values.append(float(np.mean(by_year[year])))
        keys.append(("Y", year))

    monthly_periods = [period for period in periods if last_completed is None or period[:4] > last_completed]
    if len(monthly_periods) < last_n:
        monthly_periods = periods[-last_n:]
    monthly_periods = monthly_periods[-last_n:]
    position = {period: i for i, period in enumerate(periods)}

    labels = annual_labels + [""] + monthly_periods
    vals = annual_values + [np.nan] + [values[position[p]] for p in monthly_periods]
    keys = keys + [("GAP", "")] + [("M", p) for p in monthly_periods]
    return {
        "labels": labels,
        "values": np.asarray(vals, dtype=float),
        "keys": keys,
        "gap_index": len(annual_years) - 0.5 if annual_years else None,
        "annual": annual_years,
        "monthly": monthly_periods,
    }


def display_labels(hybrid, lang):
    result = []
    for kind, key in hybrid["keys"]:
        if kind == "Y":
            result.append(key)
        elif kind == "M":
            result.append(compact_period_label(key, lang))
        else:
            result.append("")
    return result


def tick_positions(hybrid):
    positions = [
        index
        for index, (kind, _) in enumerate(hybrid["keys"])
        if kind in ("Y", "M")
    ]
    if len(positions) <= 11:
        return positions
    step = int(np.ceil(len(positions) / 10.0))
    selected = positions[::step]
    if selected[-1] != positions[-1]:
        selected.append(positions[-1])
    return selected


def plotly_dash(style):
    return {"--": "dash", ":": "dot", "-.": "dashdot"}.get(style, "solid")


def wrap_figure_text(text, width=104):
    return "\n".join(
        textwrap.wrap(
            str(text),
            width=width,
            break_long_words=False,
            break_on_hyphens=False,
        )
    )


def mark_ends(ax, x_values, items, use_comma, fig=None):
    candidates = []
    for item in items:
        values = np.asarray(item["values"], dtype=float)
        valid = np.where(np.isfinite(values))[0]
        if not len(valid) or np.nanstd(values[valid]) < 1e-9:
            continue
        index = int(valid[-1])
        label = str(item.get("label", ""))
        candidates.append(
            {
                "x": float(x_values[index]),
                "value": float(values[index]),
                "color": item["color"],
                "text": fmt_axis(values[index], use_comma),
                "below": bool(item.get("end_below", False))
                or label.startswith("EWU")
                or label.startswith("Euro area"),
            }
        )
    if not candidates:
        return
    dpi = float((fig or ax.figure).dpi)
    points = ax.transData.transform([(c["x"], c["value"]) for c in candidates])
    above_offset = 12.0 * dpi / 72.0
    below_offset = 24.0 * dpi / 72.0
    min_gap = 16.0 * dpi / 72.0
    preferred = [
        point[1] + (-below_offset if candidate["below"] else above_offset)
        for candidate, point in zip(candidates, points)
    ]
    placed = [0.0] * len(candidates)
    previous = -np.inf
    for position in sorted(range(len(candidates)), key=lambda i: preferred[i]):
        placed[position] = max(preferred[position], previous + min_gap)
        previous = placed[position]
    top_limit = ax.bbox.y1 - 4.0
    bottom_limit = ax.bbox.y0 + 4.0
    overflow = max(placed) - top_limit
    if overflow > 0:
        shift = min(overflow, max(0.0, min(placed) - bottom_limit))
        placed = [value - shift for value in placed]
    underflow = bottom_limit - min(placed)
    if underflow > 0:
        shift = min(underflow, max(0.0, top_limit - max(placed)))
        placed = [value + shift for value in placed]
    for candidate, point, label_y in zip(candidates, points, placed):
        ax.annotate(
            candidate["text"],
            xy=(candidate["x"], candidate["value"]),
            xytext=(0, (label_y - point[1]) * 72.0 / dpi),
            textcoords="offset points",
            ha="center",
            va="top" if candidate["below"] else "bottom",
            fontsize=7.0,
            color=candidate["color"],
            fontweight="bold",
        )


def save_chart(
    lang,
    filename,
    title,
    subtitle,
    items,
    x_labels,
    height=500,
    y_ticks=None,
    gap_index=None,
    end_labels=False,
    extra_lines=None,
    y_label="",
    x_tick_positions=None,
    secondary=None,
):
    text = TEXTS[lang]
    use_comma = text["comma"]
    now_str = text["stand_prefix"] + datetime.now().strftime(text["date_fmt"])
    source_line = text["src"] + now_str
    x_values = np.arange(len(x_labels), dtype=float)
    tick_positions_list = x_tick_positions
    if tick_positions_list is None and gap_index is not None:
        tick_positions_list = list(range(len(x_labels)))
    if tick_positions_list is not None:
        tick_positions_list = [p for p in tick_positions_list if 0 <= p < len(x_labels) and x_labels[p] != ""]

    fig, ax = plt.subplots(figsize=(8.2, 5.2))
    for item in items:
        values = np.asarray(item["values"], dtype=float)
        ax.plot(
            x_values,
            values,
            label=item["label"],
            color=item["color"],
            linewidth=1.9,
            linestyle=item.get("style", "-"),
            zorder=3,
        )
    ax2 = None
    if secondary is not None:
        ax2 = ax.twinx()
        ax2.plot(
            x_values,
            np.asarray(secondary["values"], dtype=float),
            label=secondary["label"],
            color=secondary["color"],
            linewidth=1.9,
            linestyle="--",
            zorder=3,
        )
        ax2.set_ylabel(secondary.get("y_label", ""), fontsize=8.5, color="#475569")
        ax2.tick_params(axis="y", labelsize=8.5, colors="#475569")
        ax2.set_facecolor("none")
    if gap_index is not None:
        ax.axvline(gap_index + 0.5, color="#94A3B8", linewidth=0.9, linestyle="--", zorder=1)
    if extra_lines:
        for value, label, color, style in extra_lines:
            ax.axhline(value, color=color, linewidth=1.1, linestyle=style, zorder=2)
    if tick_positions_list is None:
        positions = month_tick_positions(x_labels)
        positions = positions if len(positions) >= 2 else list(range(0, len(x_labels), max(1, len(x_labels) // 8)))
    else:
        positions = tick_positions_list
    positions = [p for p in positions if 0 <= p < len(x_labels)]
    ax.set_xticks([x_values[p] for p in positions])
    ax.set_xticklabels([x_labels[p] for p in positions], rotation=-45, ha="left", fontsize=8.5, color="#475569")
    if y_ticks is not None:
        ax.set_yticks(y_ticks)
        ax.set_yticklabels([fmt_axis(v, use_comma) for v in y_ticks], fontsize=8.5, color="#475569")
    if secondary is not None and ax2 is not None and secondary.get("ticks") is not None:
        ax2.set_yticks(secondary["ticks"])
        ax2.set_yticklabels([fmt_axis(v, use_comma) for v in secondary["ticks"]], fontsize=8.5, color="#475569")
    if y_label:
        ax.set_ylabel(y_label, fontsize=8.5, color="#475569")
    png_title_lines = wrap_figure_text(title, width=72).splitlines() or [str(title)]
    png_sub_lines = wrap_figure_text(subtitle).splitlines() or [str(subtitle)]
    png_pt = 1.0 / (72.0 * 5.2)
    title_height = len(png_title_lines) * 10.6 * 1.18 * png_pt
    sub_top = min(0.905, 0.965 - title_height - 0.012)
    sub_height = len(png_sub_lines) * 7.8 * 1.18 * png_pt
    fig.text(0.09, 0.965, "\n".join(png_title_lines), fontsize=10.6, fontweight="bold", color="#0F172A", va="top")
    fig.text(0.09, sub_top, "\n".join(png_sub_lines), fontsize=7.8, color="#475569", va="top")
    ax.set_xlim(-0.5, len(x_labels) - 0.5)
    ax.margins(y=0.12)
    ax.set_facecolor("#F8FAFC")
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8)
    ax.grid(axis="x", visible=False)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    handles, labels = ax.get_legend_handles_labels()
    if ax2 is not None:
        handles2, labels2 = ax2.get_legend_handles_labels()
        handles += handles2
        labels += labels2
    ax.legend(handles, labels, **legend_kwargs(ncol=2, fontsize=7.4))
    legend_rows = max(1, int(np.ceil(len(handles) / 2.0)))
    legend_height = legend_rows * 7.4 * 1.18 * 1.25 * png_pt
    axes_top = (sub_top - sub_height - 0.012 - legend_height + 0.02 * PNG_BOTTOM) / 1.02
    axes_top = float(np.clip(axes_top, 0.58, 0.80))
    fig.subplots_adjust(left=0.09, right=0.95, bottom=PNG_BOTTOM, top=axes_top)
    if end_labels:
        mark_ends(ax, x_values, items, use_comma, fig)
    add_png_footer(fig, text["src_short"], now_str)
    png_path = os.path.join(OUT_DIR, f"{filename}{text['sfx']}.png")
    fig.savefig(png_path, dpi=300)
    plt.close(fig)

    figure = go.Figure()
    for item in items:
        values = np.asarray(item["values"], dtype=float)
        customdata = [fmt_num_1(v, use_comma) if np.isfinite(v) else "" for v in values]
        figure.add_scatter(
            x=x_labels,
            y=[float(v) if np.isfinite(v) else None for v in values],
            customdata=customdata,
            name=item["label"],
            mode="lines",
            connectgaps=False,
            line={
                "color": item["color"],
                "width": 2.1,
                "dash": plotly_dash(item.get("style")),
            },
            hovertemplate=f"{item['label']}: <b>%{{customdata}}</b><extra></extra>",
        )
    if secondary is not None:
        sec_values = np.asarray(secondary["values"], dtype=float)
        figure.add_scatter(
            x=x_labels,
            y=[float(v) if np.isfinite(v) else None for v in sec_values],
            customdata=[fmt_num_1(v, use_comma) if np.isfinite(v) else "" for v in sec_values],
            name=secondary["label"],
            mode="lines",
            yaxis="y2",
            connectgaps=False,
            line={"color": secondary["color"], "width": 2.1, "dash": "dash"},
            hovertemplate=f"{secondary['label']}: <b>%{{customdata}}</b><extra></extra>",
        )
    if extra_lines:
        for value, label, color, style in extra_lines:
            figure.add_shape(
                type="line",
                x0=0,
                x1=1,
                y0=value,
                y1=value,
                xref="paper",
                yref="y",
                line={"color": color, "width": 1.2, "dash": "dash" if style == "--" else "dot"},
            )
    if gap_index is not None:
        gap_position = gap_index + 0.5
        figure.add_shape(
            type="line",
            x0=gap_position,
            x1=gap_position,
            y0=0,
            y1=1,
            xref="x",
            yref="paper",
            line={"color": "#94A3B8", "width": 1, "dash": "dash"},
        )
    figure.update_layout(
        title={
            "text": f"<b>{title}</b><br><span style='font-size:11.5px;color:#334155;font-weight:normal'>{subtitle}</span>",
            "x": 0.02,
            "y": 0.97,
            "yanchor": "top",
            "font": {"size": 14.5, "color": "#0F172A", "family": "DejaVu Sans, sans-serif"},
        },
        paper_bgcolor="white",
        plot_bgcolor="#F8FAFC",
        hovermode="x unified",
        dragmode=False,
        hoverlabel={"bgcolor": "white", "bordercolor": "#CBD5E1", "font": {"size": 10.5, "color": "#0F172A"}, "namelength": 0},
        legend={
            "orientation": "h",
            "x": 0.0,
            "y": 1.01,
            "xanchor": "left",
            "yanchor": "bottom",
            "bgcolor": "rgba(255,255,255,0)",
            "font": {"size": 10.0, "color": "#1E293B"},
        },
        margin={"l": 48, "r": 20, "t": 135, "b": HTML_MARGIN_BOTTOM},
        height=height,
        separators=",." if use_comma else ".,",
        annotations=[
            {"text": source_line, "x": 0.0, "y": HTML_FOOTER_Y, "xref": "paper", "yref": "paper", "showarrow": False, "font": {"size": 9.8, "color": "#64748B"}, "xanchor": "left", "align": "left"},
            {"text": "T.H.", "x": 1.0, "y": HTML_FOOTER_Y, "xref": "paper", "yref": "paper", "showarrow": False, "font": {"size": 10.2, "color": "#94A3B8"}, "xanchor": "right", "align": "right"},
        ],
    )
    if secondary is not None:
        figure.update_layout(
            yaxis2={
                "overlaying": "y",
                "side": "right",
                "showgrid": False,
                "zeroline": False,
                "fixedrange": True,
                "tickfont": {"size": 10.0, "color": "#475569"},
                "tickvals": [float(v) for v in secondary["ticks"]] if secondary.get("ticks") is not None else None,
                "ticktext": [fmt_axis(v, use_comma) for v in secondary["ticks"]] if secondary.get("ticks") is not None else None,
            }
        )
    if tick_positions_list is None:
        primary = [p for p in month_tick_positions(x_labels) if 0 <= p < len(x_labels)]
    else:
        primary = [p for p in tick_positions_list if 0 <= p < len(x_labels)]
    mobile = [p for p in mobile_tick_positions(primary) if 0 <= p < len(x_labels)]
    mobile_axis = {
        "xaxis.tickvals": [x_labels[p] for p in mobile],
        "xaxis.ticktext": [x_labels[p] for p in mobile],
        "xaxis.tickangle": 0,
        "xaxis.ticks": "outside",
        "xaxis.ticklen": 9,
        "xaxis.tickwidth": 0,
    }
    figure.update_xaxes(
        type="category",
        fixedrange=True,
        tickangle=-45,
        showgrid=False,
        linecolor="#94A3B8",
        tickmode="array",
        tickvals=[x_labels[p] for p in primary],
        ticktext=[x_labels[p] for p in primary],
        tickfont={"size": 10.0, "color": "#475569"},
    )
    yaxis_kwargs = {
        "fixedrange": True,
        "gridcolor": "#E2E8F0",
        "zeroline": True,
        "zerolinecolor": "#64748B",
        "zerolinewidth": 1.1,
        "tickfont": {"size": 10.0, "color": "#475569"},
    }
    if y_ticks is not None:
        yaxis_kwargs.update(
            tickmode="array",
            tickvals=[float(v) for v in y_ticks],
            ticktext=[fmt_axis(v, use_comma) for v in y_ticks],
        )
    figure.update_yaxes(**yaxis_kwargs)

    html_path = os.path.join(OUT_DIR, f"{filename}{text['sfx']}.html")
    post_script = _MOBILE_POST_SCRIPT.replace(
        "__MOBILE_AXIS__", json.dumps(mobile_axis, ensure_ascii=False)
    ) + "\n" + RESPONSIVE_XAXIS_JS
    figure.write_html(
        html_path,
        include_plotlyjs="cdn",
        config={"displayModeBar": False, "responsive": True},
        post_script=post_script,
    )
    with open(html_path, "r", encoding="utf-8") as handle:
        html = handle.read().replace("<body>", '<body style="margin:0;padding:0;overflow:hidden;">')
    with open(html_path, "w", encoding="utf-8") as handle:
        handle.write(html)
    print(f"[OK] {os.path.basename(png_path)} / {os.path.basename(html_path)}")


def render_szr(data, lang):
    t = TEXTS[lang]
    bundle = [("EUR", "EA20"), ("USD", "USA"), ("CNY", "CHN"), ("JPY", "JPN"), ("GBP", "GBR")]
    wide = [("USD", "USA"), ("EUR", "EA20"), ("CNY", "CHN"), ("JPY", "JPN"), ("BRA", "BRA"), ("MEX", "MEX"), ("RUS", "RUS")]
    title1 = (
        "IWF-Sonderziehungsrechte: Leitwährungen im multilateralen Vergleich"
        if lang == "de"
        else "IMF Special Drawing Rights: Major Currencies in a Multilateral Comparison"
    )
    sub1 = (
        "Wert einer Währungseinheit in SZR, Index 2010 = 100 · Jahresdurchschnitte ab 2019 und jüngste 12 Monate"
        if lang == "de"
        else "Value of one currency unit in SDR, index 2010 = 100 · annual averages from 2019 and latest 12 months"
    )
    items = [
        {
            "label": FX_COUNTRIES[display][0 if lang == "de" else 1],
            "color": COLORS[display],
            "values": make_hybrid(data[f"IDX_{code}"])["values"],
            "style": "--" if display == "USA" else "-",
            "end_below": display == "EA20",
        }
        for code, display in bundle
    ]
    hybrid = make_hybrid(data["IDX_SDR"])
    items.append({"label": "IWF-SZR (Basislinie)" if lang == "de" else "IMF SDR (baseline)", "color": COLORS["SDR"], "values": hybrid["values"], "style": "--"})
    labels = display_labels(hybrid, lang)
    all_values = [np.asarray(item["values"], dtype=float) for item in items]
    ticks = nice_ticks(*bounds(*all_values))
    save_chart(
        lang, "szr_korb", title1, sub1, items, labels,
        y_ticks=ticks, gap_index=hybrid["gap_index"], end_labels=True,
        y_label="Index (2010 = 100)",
    )

    title2 = (
        "Erweiterter Kreis: USA, EWU, China, Japan, Brasilien, Mexiko, Russland gegenüber dem IWF-SZR"
        if lang == "de"
        else "Extended group: USA, Euro area, China, Japan, Brazil, Mexico, Russia versus the IMF SDR"
    )
    sub2 = (
        "Wert einer Währungseinheit in SZR (Cross-Rates), Index 2010 = 100 · Jahresdurchschnitte ab 2019 und jüngste 12 Monate"
        if lang == "de"
        else "Value of one currency unit in SDR (cross rates), index 2010 = 100 · annual averages from 2019 and latest 12 months"
    )
    items2 = []
    for code, display in wide:
        hybrid_code = make_hybrid(data[f"IDX_{code}"])
        items2.append({
            "label": FX_COUNTRIES[display][0 if lang == "de" else 1],
            "color": COLORS[display],
            "values": hybrid_code["values"],
            "style": "--" if display == "USA" else "-",
            "end_below": display == "EA20",
        })
    hybrid2 = make_hybrid(data["IDX_SDR"])
    items2.append({"label": "IWF-SZR (Basislinie)" if lang == "de" else "IMF SDR (baseline)", "color": COLORS["SDR"], "values": hybrid2["values"], "style": "--"})
    labels2 = display_labels(hybrid2, lang)
    values2 = [np.asarray(item["values"], dtype=float) for item in items2]
    ticks2 = nice_ticks(*bounds(*values2))
    save_chart(
        lang, "szr_7laender", title2, sub2, items2, labels2,
        y_ticks=ticks2, gap_index=hybrid2["gap_index"], end_labels=True,
        y_label="Index (2010 = 100)",
    )


def render_ppp(cpi, rebased, infl, data, lang):
    periods = list(rebased.index)
    labels = compact_period_labels(periods, lang)
    raw_ticks = month_tick_positions(periods)
    tick_step = max(1, int(np.ceil(len(raw_ticks) / 14.0)))
    primary_ticks = raw_ticks[::tick_step]

    title = "Verbraucherpreisindizes im Vergleich" if lang == "de" else "Consumer price indices in comparison"
    sub = ("Januar 1999 = 100 · China, USA, EWU und Deutschland (gestrichelt)"
           if lang == "de" else "January 1999 = 100 · China, USA, Euro area and Germany (dashed)")
    items = [
        {"label": "China" if lang == "de" else "China", "color": COLORS["CHN"], "values": rebased["CHN"].values},
        {"label": "USA", "color": COLORS["USA"], "values": rebased["USA"].values},
        {"label": "EWU (21 Mitgliedstaaten)" if lang == "de" else "Euro area (21 member states)", "color": COLORS["EA20"], "values": rebased["EA20"].values},
        {"label": "Deutschland" if lang == "de" else "Germany", "color": COLORS["DEU"], "values": rebased["DEU"].values, "style": "--"},
    ]
    values = [np.asarray(item["values"], dtype=float) for item in items]
    ticks = nice_ticks(*bounds(*values))
    save_chart(lang, "ppp_cpi", title, sub, items, labels, y_ticks=ticks, x_tick_positions=primary_ticks, y_label="Index (Jan 1999 = 100)")

    title = "Inflationsraten im Vergleich" if lang == "de" else "Inflation rates in comparison"
    sub = ("Veränderung gegenüber Vorjahr in % · 2 %-Zielmarke gestrichelt"
           if lang == "de" else "Year-on-year change in % · dashed 2% target")
    items = [
        {"label": "China", "color": COLORS["CHN"], "values": infl["CHN"].values},
        {"label": "USA", "color": COLORS["USA"], "values": infl["USA"].values},
        {"label": "EWU (21 Mitgliedstaaten)" if lang == "de" else "Euro area (21 member states)", "color": COLORS["EA20"], "values": infl["EA20"].values},
        {"label": "Deutschland" if lang == "de" else "Germany", "color": COLORS["DEU"], "values": infl["DEU"].values, "style": "--"},
    ]
    values = [np.asarray(item["values"], dtype=float) for item in items]
    lo, hi = bounds(*values)
    ticks = nice_ticks(min(-2.0, lo), max(8.0, hi))
    save_chart(
        lang, "ppp_inflation", title, sub, items, labels, y_ticks=ticks, x_tick_positions=primary_ticks,
        extra_lines=[(2.0, "2 %" if lang == "de" else "2%", COLORS["target"], "--")],
        y_label="% gegenüber Vorjahr" if lang == "de" else "% year on year",
    )

    charts = [
        (
            "ppp_usd_cny",
            "China – USA: USD/CNY",
            "China – USA: USD/CNY",
            "Chinesische Yuan je 1 US-Dollar"
            if lang == "de" else
            "Chinese yuan per 1 US dollar",
            "USD/CNY", "PPP_USD/CNY",
        ),
        (
            "ppp_eur_cny",
            "China – EWU: EUR/CNY",
            "China – Euro area: EUR/CNY",
            "Chinesische Yuan je 1 Euro"
            if lang == "de" else
            "Chinese yuan per 1 Euro",
            "EUR/CNY", "PPP_EUR/CNY",
        ),
        (
            "ppp_eur_usd",
            "EWU – USA: EUR/USD",
            "Euro area – USA: EUR/USD",
            "US-Dollar je 1 Euro"
            if lang == "de" else
            "US dollars per 1 Euro",
            "EUR/USD", "PPP_EUR/USD",
        ),
    ]
    for filename, de_title, en_title, subtitle, nominal, ppp in charts:
        items = [
            {"label": "Nominalkurs" if lang == "de" else "Nominal rate", "color": COLORS["nominal"], "values": data[nominal].values},
            {"label": "KKP-Wechselkurs" if lang == "de" else "PPP exchange rate", "color": COLORS["ppp"], "values": data[ppp].values, "style": "--"},
        ]
        values = [np.asarray(item["values"], dtype=float) for item in items]
        ticks = nice_ticks(*bounds(*values))
        save_chart(
            lang, filename, de_title if lang == "de" else en_title, subtitle, items, labels,
            y_ticks=ticks, x_tick_positions=primary_ticks,
            y_label="Währungseinheiten je 1 Einheit der Basiswährung" if lang == "de" else "Currency units per unit of base currency",
        )

    title = "Preisniveau Deutschland vs. EWU (Jan 1999 = 100)" if lang == "de" else "Price level Germany vs. Euro area (Jan 1999 = 100)"
    sub = ("Deutscher Verbraucherpreisindex (gestrichelt) vs. EWU-Durchschnitt (durchgezogene Linie), ab Januar 1999"
           if lang == "de" else
           "German consumer price index (dashed) vs. Euro-area average (solid line), from January 1999")
    items = [
        {"label": "Deutschland (DEU)" if lang == "de" else "Germany (DEU)", "color": COLORS["DEU"], "values": rebased["DEU"].values, "style": "--"},
        {"label": "EWU (21 Mitgliedstaaten)" if lang == "de" else "Euro area (21 member states)", "color": COLORS["EA20"], "values": rebased["EA20"].values},
    ]
    price_values = [np.asarray(item["values"], dtype=float) for item in items]
    price_ticks = nice_ticks(*bounds(*price_values))
    save_chart(
        lang, "ppp_deu_real", title, sub, items, labels, y_ticks=price_ticks,
        x_tick_positions=primary_ticks, y_label="Index (Jan 1999 = 100)",
    )

    title = ("Hypothetischer KKP-Wechselkurs EUR/USD auf Basis deutscher Preise"
             if lang == "de" else "Hypothetical PPP exchange rate EUR/USD based on German prices")
    sub = ("US-Dollar je 1 Euro · nominal, EWU-KKP und KKP auf Basis deutscher Preise"
           if lang == "de" else
           "US dollars per 1 Euro · nominal, Euro-area PPP and PPP based on German prices")
    items = [
        {"label": "Nominalkurs EUR/USD" if lang == "de" else "Nominal EUR/USD rate", "color": COLORS["nominal"], "values": data["EUR/USD"].values},
        {"label": "KKP-Wechselkurs EWU" if lang == "de" else "PPP exchange rate Euro area", "color": COLORS["ppp"], "values": data["PPP_EUR/USD"].values, "style": "--"},
        {"label": "KKP-Wechselkurs auf Basis deutscher Preise (DEU)" if lang == "de" else "PPP exchange rate based on German prices (DEU)", "color": COLORS["ppp_de"], "values": data["PPP_DE_EUR/USD"].values, "style": ":"},
    ]
    ppp_values = [np.asarray(item["values"], dtype=float) for item in items]
    ppp_ticks = nice_ticks(*bounds(*ppp_values))
    save_chart(
        lang, "ppp_deu_ppp", title, sub, items, labels, y_ticks=ppp_ticks,
        x_tick_positions=primary_ticks, y_label="US-Dollar je 1 Euro" if lang == "de" else "US dollars per 1 Euro",
    )


def excel_style_sheet(ws, widths=None, row_height=None, first_row=4, number_formats=None, last_data_row=None):
    if widths:
        for column, width in widths.items():
            ws.column_dimensions[column].width = width
    if row_height is not None:
        for row in range(first_row, ws.max_row + 1):
            ws.row_dimensions[row].height = row_height
    if number_formats:
        for row in range(first_row, (last_data_row or ws.max_row) + 1):
            for column, decimals in number_formats.items():
                cell = ws[f"{column}{row}"]
                value = cell.value
                is_formula = isinstance(value, str) and value.startswith("=")
                if not is_formula and (
                    not isinstance(value, (int, float)) or isinstance(value, bool)
                ):
                    continue
                cell.number_format = "0" + ("." + "0" * decimals if decimals else "")


METHOD_WIDTHS = {"A": 30, "B": 90, "C": 25, "D": 90, "E": 25}


def workbook_szr(lang, data, fx, stand):
    is_de = lang == "de"
    wb = Workbook()
    ws = wb.active
    ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
    ws.sheet_properties.tabColor = "1E3A8A"
    pp_excel_title(
        ws,
        "Wechselkurse: IWF-Sonderziehungsrechte (SZR)" if is_de else "Exchange rates: IMF Special Drawing Rights (SDR)",
        "Nach Claus Köhler, Wirtschaftspolitisches Umdenken in der globalen Welt, Berlin 2019, Kapitel „Handelsneutralität und Kapitalverkehrsneutralität der Wechselkurse“, S. 77 ff."
        if is_de else
        "Following Claus Köhler, Wirtschaftspolitisches Umdenken in der globalen Welt, Berlin 2019, chapter on trade and capital-flow neutrality of exchange rates, pp. 77 ff.",
        6, lang,
    )
    rows = [
        ["SZR-Korb (seit 01.08.2022)", "1 SZR = 0,57813 USD + 0,37379 EUR + 1,0993 CNY + 13,452 JPY + 0,080870 GBP", "SDR basket (since 01 Aug 2022)", "1 SDR = 0.57813 USD + 0.37379 EUR + 1.0993 CNY + 13.452 JPY + 0.080870 GBP"],
        ["Basis", "Index 2010 = 100 (arithmetisches Mittel 2010)", "Base", "Index 2010 = 100 (arithmetic mean of 2010)"],
        ["Darstellung", "Links Jahresdurchschnitte ab 2019, rechts jüngste 12 Monatswerte", "Presentation", "Annual averages from 2019 on the left, latest 12 monthly values on the right"],
        ["Richtung", "Indexanstieg = Aufwertung gegenüber dem SZR", "Direction", "Rising index = appreciation against the SDR"],
    ]
    section_rows = [[r[0], r[1]] if is_de else [r[2], r[3]] for r in rows]
    next_row = pp_excel_section(ws, 4, "Methodik" if is_de else "Methodology", ["Aspekt" if is_de else "Aspect", "Beschreibung" if is_de else "Description"], section_rows, lang, None, stand)
    pp_excel_section(
        ws, next_row,
        "Offizielle IWF-SZR-Währungskorb-Beträge" if is_de else "Official IMF SDR currency basket amounts",
        ["Gültigkeitszeitraum" if is_de else "Period of validity", "SZR-Korbbeträge" if is_de else "SDR basket amounts", "Hinweis" if is_de else "Note"],
        sdr_basket_excel_rows(lang), lang, None, SDR_BASKET_REVIEW_NOTE[lang],
    )
    excel_style_sheet(ws, METHOD_WIDTHS, row_height=32)

    src = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
    src.sheet_properties.tabColor = "059669"
    pp_excel_title(src, "Amtliche Quellen" if is_de else "Official Sources", "OECD SDMX CSV; offizielle IWF-SZR-Korbbeträge" if is_de else "OECD SDMX CSV; official IMF SDR basket amounts", 5, lang)
    source_rows = (
        [["Wechselkurse", "OECD.SDD.STES:DSD_STES@DF_FINMARK", "Monatliche Nominalkurse, XDC_USD", FX_URL, stand],
         ["Preise", "OECD.SDD.TPS:DSD_G20_PRICES@DF_G20_PRICES", "Verbraucherpreisindizes ab 1999-01", PRICES_URL, stand]]
        if is_de else
        [["Exchange rates", "OECD.SDD.STES:DSD_STES@DF_FINMARK", "Monthly nominal rates, XDC_USD", FX_URL, stand],
         ["Prices", "OECD.SDD.TPS:DSD_G20_PRICES@DF_G20_PRICES", "Consumer price indices from 1999-01", PRICES_URL, stand]]
    )
    next_src_row = pp_excel_section(src, 4, "Datensätze" if is_de else "Datasets", ["Rubrik" if is_de else "Topic", "Dataflow", "Inhalt" if is_de else "Content", "URL", "Stand" if is_de else "As of"], source_rows, lang, None)
    pp_excel_section(
        src, next_src_row,
        "Offizielle IWF-SZR-Währungskorb-Beträge" if is_de else "Official IMF SDR currency basket amounts",
        ["Gültigkeitszeitraum" if is_de else "Period of validity", "SZR-Korbbeträge" if is_de else "SDR basket amounts", "Hinweis" if is_de else "Note"],
        sdr_basket_excel_rows(lang), lang, None, SDR_BASKET_REVIEW_NOTE[lang],
    )
    excel_style_sheet(src, METHOD_WIDTHS, row_height=32)

    sheet = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
    sheet.sheet_properties.tabColor = "0284C7"
    pp_excel_title(
        sheet,
        "Zeitreihen und Formeln" if is_de else "Time series and formulas",
        "Amtliche Ausgangsreihen und berechnete Kennzahlen (mit hinterlegten Zellformeln)"
        if is_de else "Official source series and calculated indicators (with embedded cell formulas)",
        29, lang,
    )
    headers = [
        "Periode", "EWU EUR/USD", "CNY/USD", "JPY/USD", "GBP/USD", "BRL/USD", "MXN/USD", "RUB/USD",
        "SZR in USD", "SZR je USD", "SZR je EUR", "SZR je CNY", "SZR je JPY", "SZR je GBP", "SZR je BRL", "SZR je MXN", "SZR je RUB",
        "Index USD", "Index EUR", "Index CNY", "Index JPY", "Index GBP", "Index BRL", "Index MXN", "Index RUB",
        "SZR-Basis", "EUR/USD Cross", "EUR/CNY Cross", "USD/CNY Cross", "Abw. SZR/USD (%)",
    ] if is_de else [
        "Period", "EMU EUR/USD", "CNY/USD", "JPY/USD", "GBP/USD", "BRL/USD", "MXN/USD", "RUB/USD",
        "SDR in USD", "SDR per USD", "SDR per EUR", "SDR per CNY", "SDR per JPY", "SDR per GBP", "SDR per BRL", "SDR per MXN", "SDR per RUB",
        "Index USD", "Index EUR", "Index CNY", "Index JPY", "Index GBP", "Index BRL", "Index MXN", "Index RUB",
        "SDR baseline", "EUR/USD cross", "EUR/CNY cross", "USD/CNY cross", "Dev. SDR/USD (%)",
    ]
    periods = list(fx.index)
    start = 7
    base_rows = [start + i for i, p in enumerate(periods) if p.startswith("2010-")]
    first_base, last_base = base_rows[0], base_rows[-1]
    rows = []
    for offset, period in enumerate(periods):
        row = start + offset
        weights = sdr_basket(period)
        basket_cells = {"USD": None, "EUR": "B", "CNY": "C", "JPY": "D", "GBP": "E"}
        parts = []
        for code, cell in basket_cells.items():
            if code not in weights:
                continue
            parts.append(
                f"{weights[code]}" if cell is None else f"{weights[code]}/{cell}{row}"
            )
        sdr_usd = "=" + "+".join(parts)
        values = [
            period,
            float(fx.loc[period, "EA20"]), float(fx.loc[period, "CHN"]), float(fx.loc[period, "JPN"]),
            float(fx.loc[period, "GBR"]), float(fx.loc[period, "BRA"]), float(fx.loc[period, "MEX"]),
            float(fx.loc[period, "RUS"]),
            sdr_usd,
            f"=1/I{row}",
            f"=B{row}/I{row}",
            f"=C{row}/I{row}",
            f"=D{row}/I{row}",
            f"=E{row}/I{row}",
            f"=F{row}/I{row}",
            f"=G{row}/I{row}",
            f"=H{row}/I{row}",
        ]
        for letter in ("J", "K", "L", "M", "N", "O", "P", "Q"):
            values.append(f"={letter}{row}/AVERAGE({letter}{first_base}:{letter}{last_base})*100")
        values += [
            "=100",
            f"=B{row}",
            f"=C{row}*B{row}",
            f"=C{row}",
            f"=(J{row}/AVERAGE(J{first_base}:J{last_base})-1)*100",
        ]
        rows.append(values)
    final_rows = rows
    pp_excel_formula_section(
        sheet, 4, "SZR- und Cross-Rate-Formeln" if is_de else "SDR and cross-rate formulas",
        headers, final_rows, lang, 4,
        "Index 2010 = 100; SZR-Korb laut IWF; Cross-Rates über USD.",
    )
    excel_style_sheet(
        sheet,
        number_formats={
            **{column: 4 for column in "BCDEFGHIJKLMNOPQ"},
            **{column: 1 for column in "RSTUVWXYZ"},
            "AA": 4, "AB": 4, "AC": 4, "AD": 1,
        },
        first_row=start,
        last_data_row=start + len(periods) - 1,
    )
    path = os.path.join(DOWNLOADS_DIR, "dokumentation_wechselkurse_szr_de.xlsx" if is_de else "documentation_exchange_rates_sdr_en.xlsx")
    wb.save(path)
    print(f"[OK] {os.path.basename(path)}")


def workbook_ppp(lang, rebased, infl, data, stand):
    is_de = lang == "de"
    wb = Workbook()
    ws = wb.active
    ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
    ws.sheet_properties.tabColor = "1E3A8A"
    pp_excel_title(
        ws,
        "Wechselkurse: Nominal- vs. Kaufkraftparitätenkurse" if is_de else "Exchange rates: Nominal versus purchasing power parity rates",
        "Nach Gustav Cassel, The World's Monetary Problems, Two Memoranda, First published 1921.", 6, lang,
    )
    method = [
        ["Basis", "Januar 1999 = 100 (Beginn der EWU); Verbraucherpreisindex-Niveau, MEASURE = CPI, UNIT_MEASURE = IX", "Base", "January 1999 = 100 (start of the Euro area); consumer price index level, MEASURE = CPI, UNIT_MEASURE = IX"],
        ["Cassel-Formel", "KKP(t) = Nominalkurs(Jan 1999) × VPI(t)/VPI(Jan 1999) des Auslands ÷ VPI(t)/VPI(Jan 1999) des Inlands", "Cassel formula", "PPP(t) = nominal rate (Jan 1999) × CPI(t)/CPI(Jan 1999) abroad ÷ CPI(t)/CPI(Jan 1999) at home"],
        ["KKP USD/CNY", "USD/CNY(Jan 1999) × (VPI CN/VPI CN,1999) ÷ (VPI US/VPI US,1999)", "PPP USD/CNY", "USD/CNY (Jan 1999) × (CPI CN/CPI CN,1999) ÷ (CPI US/CPI US,1999)"],
        ["KKP EUR/CNY", "EUR/CNY(Jan 1999) × (VPI CN/VPI CN,1999) ÷ (VPI EWU/VPI EWU,1999)", "PPP EUR/CNY", "EUR/CNY (Jan 1999) × (CPI CN/CPI CN,1999) ÷ (CPI EMU/CPI EMU,1999)"],
        ["KKP EUR/USD", "EUR/USD(Jan 1999) × (VPI US/VPI US,1999) ÷ (VPI EWU/VPI EWU,1999)", "PPP EUR/USD", "EUR/USD (Jan 1999) × (CPI US/CPI US,1999) ÷ (CPI EMU/CPI EMU,1999)"],
        ["KKP DE EUR/USD", "EUR/USD(Jan 1999) × (VPI US/VPI US,1999) ÷ (VPI DEU/VPI DEU,1999)", "PPP DE EUR/USD", "EUR/USD (Jan 1999) × (CPI US/CPI US,1999) ÷ (CPI DEU/CPI DEU,1999)"],
        ["Handelsneutralität", "8 % Inflation USA vs. 5 % EWU → +3 % Kaufkraftgewinn und Aufwertungsbedarf des Euro", "Trade neutrality", "8% inflation US vs. 5% Euro area → +3% purchasing power gain and Euro appreciation"],
        ["Zinsparität", "Die KKP-Aufwertung des Euro zehrt den Zinsvorteil beim Rücktausch exakt auf (Köhler, S. 91 ff.)", "Interest parity", "PPP appreciation of the Euro exactly offsets the interest advantage on reconversion (Köhler, pp. 91 ff.)"],
    ]
    pp_excel_section(ws, 4, "Methodik" if is_de else "Methodology", ["Aspekt" if is_de else "Aspect", "Formel / Erläuterung" if is_de else "Formula / explanation"], [[r[0], r[1]] if is_de else [r[2], r[3]] for r in method], lang, None, stand)
    excel_style_sheet(ws, METHOD_WIDTHS, row_height=32)

    src = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
    src.sheet_properties.tabColor = "059669"
    pp_excel_title(src, "Amtliche Quellen" if is_de else "Official Sources", "OECD SDMX CSV", 5, lang)
    source_rows = (
        [["Preise", "OECD.SDD.TPS:DSD_G20_PRICES@DF_G20_PRICES", "Verbraucherpreisindizes (IX, Niveau, Jan 1999 = 100) und Inflationsraten CHN, USA, EWU, DEU ab 1999-01", PRICES_URL, stand],
         ["Wechselkurse", "OECD.SDD.STES:DSD_STES@DF_FINMARK", "Monatliche Nominalkurse XDC_USD", FX_URL, stand]]
        if is_de else
        [["Prices", "OECD.SDD.TPS:DSD_G20_PRICES@DF_G20_PRICES", "Consumer price indices (IX, level, Jan 1999 = 100) and inflation CHN, USA, EMU, DEU from 1999-01", PRICES_URL, stand],
         ["Exchange rates", "OECD.SDD.STES:DSD_STES@DF_FINMARK", "Monthly nominal rates XDC_USD", FX_URL, stand]]
    )
    pp_excel_section(src, 4, "Datensätze" if is_de else "Datasets", ["Rubrik" if is_de else "Topic", "Dataflow", "Inhalt" if is_de else "Content", "URL", "Stand" if is_de else "As of"], source_rows, lang, None)
    excel_style_sheet(src, METHOD_WIDTHS, row_height=32)

    sheet = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
    sheet.sheet_properties.tabColor = "0284C7"
    pp_excel_title(
        sheet, "Zeitreihen und Formeln" if is_de else "Time series and formulas",
        "Amtliche Ausgangsreihen und berechnete Kennzahlen (mit hinterlegten Zellformeln)"
        if is_de else "Official source series and calculated indicators (with embedded cell formulas)",
        21, lang,
    )
    headers = [
        "Periode", "VPI CHN", "VPI USA", "VPI EWU", "VPI DEU", "Infl. CHN", "Infl. USA", "Infl. EWU", "Infl. DEU",
        "USD/CNY", "EUR/CNY", "EUR/USD", "KKP USD/CNY", "KKP EUR/CNY", "KKP EUR/USD", "KKP DE EUR/USD",
        "Abw. USD/CNY (%)", "Abw. EUR/CNY (%)", "Abw. EUR/USD (%)", "DE real vs. EWU (%)", "DEU/EWU (%)",
    ] if is_de else [
        "Period", "CPI CHN", "CPI USA", "CPI EMU", "CPI DEU", "Infl. CHN", "Infl. USA", "Infl. EMU", "Infl. DEU",
        "USD/CNY", "EUR/CNY", "EUR/USD", "PPP USD/CNY", "PPP EUR/CNY", "PPP EUR/USD", "PPP DE EUR/USD",
        "Dev. USD/CNY (%)", "Dev. EUR/CNY (%)", "Dev. EUR/USD (%)", "DE real vs. EMU (%)", "DEU/EMU (%)",
    ]
    periods = list(rebased.index)
    start = 7
    rows = []
    for offset, period in enumerate(periods):
        row = start + offset
        values = [
            period,
            float(rebased.loc[period, "CHN"]), float(rebased.loc[period, "USA"]),
            float(rebased.loc[period, "EA20"]), float(rebased.loc[period, "DEU"]),
            float(infl.loc[period, "CHN"]) if np.isfinite(infl.loc[period, "CHN"]) else None,
            float(infl.loc[period, "USA"]) if np.isfinite(infl.loc[period, "USA"]) else None,
            float(infl.loc[period, "EA20"]) if np.isfinite(infl.loc[period, "EA20"]) else None,
            float(infl.loc[period, "DEU"]) if np.isfinite(infl.loc[period, "DEU"]) else None,
            float(data.loc[period, "USD/CNY"]), float(data.loc[period, "EUR/CNY"]), float(data.loc[period, "EUR/USD"]),
            f"=$J${start}*B{row}/$B${start}/(C{row}/$C${start})",
            f"=$K${start}*B{row}/$B${start}/(D{row}/$D${start})",
            f"=$L${start}*C{row}/$C${start}/(D{row}/$D${start})",
            f"=$L${start}*C{row}/$C${start}/(E{row}/$E${start})",
            f"=(J{row}/M{row}-1)*100",
            f"=(K{row}/N{row}-1)*100",
            f"=(L{row}/O{row}-1)*100",
            f"=(O{row}/P{row}-1)*100",
            f"=E{row}/D{row}*100",
        ]
        rows.append(values)
    pp_excel_formula_section(
        sheet, 4, "KKP- und Abweichungsformeln" if is_de else "PPP and deviation formulas",
        headers, rows, lang, 3,
        "Basis Jan 1999 = 100; Cassel-KKP-Kurse mit dem Nominalkurs vom Jan 1999 als Anker; Abweichungen als Berechnungen."
        if is_de else "Base January 1999 = 100; Cassel PPP rates anchored to the January 1999 nominal rate; deviations as Calculations.",
    )
    excel_style_sheet(
        sheet,
        number_formats={
            **{column: 1 for column in "BCDEFGHI"},
            **{column: 4 for column in "JKLMNOP"},
            **{column: 1 for column in "QRSTU"},
        },
        first_row=start,
        last_data_row=start + len(periods) - 1,
    )
    path = os.path.join(DOWNLOADS_DIR, "dokumentation_wechselkurse_ppp_de.xlsx" if is_de else "documentation_exchange_rates_ppp_en.xlsx")
    wb.save(path)
    print(f"[OK] {os.path.basename(path)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="store_true", help="nur lokale OECD-Caches verwenden")
    args = parser.parse_args()
    for directory in (OUT_DIR, DOWNLOADS_DIR, CACHE_DIR):
        os.makedirs(directory, exist_ok=True)
    if args.cache:
        global PRICES_URL, FX_URL
        PRICES_URL = PRICES_CACHE
        FX_URL = FX_CACHE
    cpi, rebased, infl = load_prices()
    fx = load_fx()
    data = build_derived(fx, rebased)
    print(f"[OK] Abgeleitete Reihen: {len(data)} Monate, SZR 2010-Basis geprüft")
    update_index_texts(data)
    for lang in ("de", "en"):
        render_szr(data, lang)
        render_ppp(cpi, rebased, infl, data, lang)
        stand = pp_excel_stand()
        workbook_szr(lang, data, fx, stand)
        workbook_ppp(lang, rebased, infl, data, stand)
    print("[OK] Wechselkurse: alle Grafiken und Excel-Dokumentationen erzeugt")


if __name__ == "__main__":
    main()
