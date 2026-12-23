#!/usr/bin/env python3
"""Audit source caches, generators, rendered assets, Excel files and content links."""

import argparse
import ast
import html
import json
import math
import re
import struct
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlparse

import openpyxl
import requests

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
STATIC = ROOT / "static"
CONTENT = ROOT / "content"
CPI_URL = (
    "https://www.destatis.de/DE/Themen/Wirtschaft/Preise/"
    "Verbraucherpreisindex/Tabellen/Verbraucherpreise-12Kategorien.html"
)
BUNDESBANK_URL = (
    "https://api.statistiken.bundesbank.de/rest/data/"
    "BBFBOPV/M.N.DE.W1.S1.S1.T.B.CA._Z._Z._Z.EUR._T._X.N.ALL?format=sdmx_csv"
)

errors = []
warnings = []


def fail(message):
    errors.append(message)
    print(f"[FAIL] {message}")


def warn(message):
    warnings.append(message)
    print(f"[WARN] {message}")


def info(message):
    print(f"[OK] {message}")


def read_csv(path, separator=";"):
    import csv

    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=separator)
        return list(reader.fieldnames or []), list(reader)


def check_source_caches():
    required = {
        "Destatis wage-series cache": ROOT / "data/cache/loehne_serien.csv",
        "Destatis industry-turnover cache": ROOT / "data/cache/industrie_umsatz_serien.csv",
        "Destatis production-potential cache": ROOT / "data/cache/produktionspotenzial_snapshot.json",
        "OECD CPI cache": ROOT / "data/cache/oecd_g20_prices.csv",
        "OECD exchange-rate cache": ROOT / "data/cache/oecd_finmark_xdc_usd.csv",
    }
    for label, path in required.items():
        if not path.is_file() or path.stat().st_size == 0:
            fail(f"{label} is missing or empty: {path.relative_to(ROOT)}")
            continue
        info(f"{label}: {path.stat().st_size:,} bytes")

    for path in sorted((ROOT / "data/cache").glob("*.csv")):
        try:
            headers, rows = read_csv(path)
        except (OSError, UnicodeError, ValueError) as exc:
            fail(f"Unreadable cache {path.relative_to(ROOT)}: {exc}")
            continue
        if not headers or not rows:
            fail(f"Empty or headerless cache: {path.relative_to(ROOT)}")
            continue
        if {"period", "series", "value"}.issubset(headers):
            for index, row in enumerate(rows, start=2):
                try:
                    value = float(row["value"])
                except (TypeError, ValueError):
                    fail(f"Non-numeric observation in {path.relative_to(ROOT)}:{index}")
                    break
                if not math.isfinite(value):
                    fail(f"Non-finite observation in {path.relative_to(ROOT)}:{index}")
                    break

    wage_path = ROOT / "data/cache/loehne_serien.csv"
    if wage_path.exists():
        _, rows = read_csv(wage_path)
        wage = {(row["period"], row["series"]): float(row["value"]) for row in rows}
        cpi_2020 = wage.get(("2020", "vpi"), math.nan)
        cpi_2025 = wage.get(("2025", "vpi"), math.nan)
        if not math.isfinite(cpi_2020) or abs(cpi_2020 - 100.0) > 0.2:
            fail("Wage cache CPI anchor is not 2020=100.")
        if not math.isfinite(cpi_2025) or abs(cpi_2025 - 121.9) > 0.5:
            fail("Wage cache CPI 2025 anchor is not approximately 121.9.")
        for quarter in ("2026-Q1", "2026-Q2", "2026-Q3"):
            if (quarter, "q_vpi") not in wage:
                fail(f"Official quarterly CPI level is missing for {quarter}.")
        for series in ("q_comp_hour", "q_tariff", "q_minwage"):
            missing = [
                quarter for quarter in ("2026-Q1", "2026-Q2", "2026-Q3")
                if (quarter, series) not in wage
            ]
            if missing:
                warn(
                    f"Official {series} observations are not in the local cache yet: "
                    f"{', '.join(missing)}."
                )

    snapshot_path = ROOT / "data/cache/produktionspotenzial_snapshot.json"
    if snapshot_path.exists():
        try:
            snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
            quarterly = snapshot["df_q"]
            for key in ("pot", "ausl", "bip_real"):
                for quarter in ("2026-Q1", "2026-Q2", "2026-Q3"):
                    if quarter not in quarterly[key] or quarterly[key][quarter] is None:
                        fail(f"Production-potential cache lacks {key} for {quarter}.")
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
            fail(f"Invalid production-potential cache: {exc}")

    configured = {
        "Destatis": any("genesisWS/rest" in p.read_text(encoding="utf-8", errors="replace")
                        for p in SCRIPTS.glob("update_*.py")),
        "Bundesbank": any("bundesbank.de/rest/data" in p.read_text(encoding="utf-8", errors="replace")
                          for p in SCRIPTS.glob("update_*.py")),
        "OECD": any("sdmx.oecd.org" in p.read_text(encoding="utf-8", errors="replace")
                    for p in SCRIPTS.glob("update_*.py")),
        "ECB": any("data-api.ecb.europa.eu" in p.read_text(encoding="utf-8", errors="replace")
                   for p in SCRIPTS.glob("update_*.py")),
        "BLS": any("api.bls.gov" in p.read_text(encoding="utf-8", errors="replace")
                   for p in SCRIPTS.glob("update_*.py")),
        "FRED": any("api.stlouisfed.org" in p.read_text(encoding="utf-8", errors="replace")
                    for p in SCRIPTS.glob("update_*.py")),
    }
    for source, present in configured.items():
        if present:
            info(f"{source} source integration found.")
        else:
            warn(f"{source} source integration is not configured in this repository.")


def check_source_apis(offline):
    if offline:
        warn("Live source endpoints were skipped (--offline).")
        return
    checks = [
        ("Destatis published VPI table", CPI_URL, "2020=100"),
        ("Deutsche Bundesbank SDMX API", BUNDESBANK_URL, "OBS_VALUE"),
    ]
    for label, url, expected in checks:
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            if expected not in response.text:
                fail(f"{label} response does not contain expected marker {expected!r}.")
            else:
                info(f"{label}: HTTP {response.status_code}")
        except requests.RequestException as exc:
            fail(f"{label} is unavailable: {exc}")

    try:
        sys.path.insert(0, str(SCRIPTS))
        import update_wechselkurse

        for label, url in (
            ("OECD CPI SDMX", update_wechselkurse.PRICES_URL),
            ("OECD exchange-rate SDMX", update_wechselkurse.FX_URL),
        ):
            response = requests.get(url, timeout=45, stream=True)
            response.raise_for_status()
            first = next(response.iter_lines(decode_unicode=True), "")
            response.close()
            if not first or "TIME_PERIOD" not in first:
                fail(f"{label} did not return an SDMX CSV header.")
            else:
                info(f"{label}: HTTP {response.status_code}")
    except (ImportError, requests.RequestException, AttributeError) as exc:
        fail(f"OECD source check failed: {exc}")

    if not __import__("os").environ.get("DESTATIS_USER") or not __import__("os").environ.get("DESTATIS_PASS"):
        warn("GENESIS API calls requiring credentials were not tested; configure DESTATIS_USER/PASS.")


def check_generators():
    scripts = sorted(SCRIPTS.glob("update_*.py"))
    if not scripts:
        fail("No update generator scripts found.")
        return
    failed = False
    for path in scripts:
        try:
            ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError) as exc:
            fail(f"Generator does not parse ({path.name}): {exc}")
            failed = True
    wage_source = (SCRIPTS / "update_loehne.py").read_text(encoding="utf-8")
    prohibited = ("last_tariff", "fallback_prod", "fallback_infl")
    for token in prohibited:
        if token in wage_source:
            fail(f"Wage generator still contains a placeholder/fallback token: {token}")
    if not failed:
        info(f"Parsed {len(scripts)} update generators.")


def check_template_behavior():
    sys.path.insert(0, str(SCRIPTS))
    import matplotlib.pyplot as plt
    import plotly.graph_objects as go
    from chart_layout import standard_time_tick_positions
    from chart_template import save_standard_html, save_standard_png
    from recession_shading import add_plotly_recession_bands
    from matplotlib.table import Table

    with tempfile.TemporaryDirectory(prefix="audit-all-") as temp_dir:
        html_path = Path(temp_dir) / "probe.html"
        fig = go.Figure(
            go.Scatter(x=[0.1, 0.2], y=[1, 9], name="Series (dashed)", mode="lines")
        )
        fig.update_layout(
            xaxis={"type": "category"},
            annotations=[
                {"text": "Source: duplicate", "x": 0, "y": 0},
                {"text": "T.H.", "x": 1, "y": 0},
            ],
        )
        save_standard_html(fig, str(html_path), "Probe", "Subtitle", "Source: audit", "today")
        text = html_path.read_text(encoding="utf-8")
        if '"type":"linear"' not in text or "Series (dashed)" in text:
            fail("Standard HTML does not preserve numeric axes or clean style suffixes.")
        if (
            text.count("Quelle: audit") != 1
            or "Source: duplicate" in text
            or re.search(r'"text"\s*:\s*"T\.H\."', text)
        ):
            fail("Standard HTML contains duplicate source/signature annotations.")
        if '"tickformat":".0f"' not in text:
            fail("Standard HTML does not format broad Y-axis ranges as integers.")

        narrow_path = Path(temp_dir) / "probe-narrow.html"
        narrow = go.Figure(go.Scatter(x=["a", "b"], y=[1.0, 3.5], name="Narrow"))
        save_standard_html(narrow, str(narrow_path), "Narrow", "", "audit", "today")
        if '"tickformat":".1f"' not in narrow_path.read_text(encoding="utf-8"):
            fail("Standard HTML does not retain one decimal for Y spans below five units.")

        calendar_path = Path(temp_dir) / "calendar.html"
        calendar = go.Figure(go.Scatter(x=list(range(8)), y=list(range(8)), name="Calendar"))
        calendar.update_xaxes(
            tickmode="array",
            tickvals=list(range(8)),
            ticktext=["2019", "2020", "2021", "2022", "2023", "2024", "2025", "Q1 26"],
            tickangle=-45,
        )
        save_standard_html(calendar, str(calendar_path), "Calendar", "", "audit", "today")
        if '"tickangle":0' not in calendar_path.read_text(encoding="utf-8"):
            fail("Short annual/quarterly calendar ticks are not horizontal.")

        long_calendar_path = Path(temp_dir) / "calendar-long.html"
        long_calendar = go.Figure(go.Scatter(x=list(range(8)), y=list(range(8)), name="Long calendar"))
        long_calendar.update_xaxes(
            tickmode="array",
            tickvals=list(range(8)),
            ticktext=["1991", "1996", "2001", "2006", "2011", "2016", "2021", "Q1 26"],
            tickangle=-45,
        )
        save_standard_html(long_calendar, str(long_calendar_path), "Long calendar", "", "audit", "today")
        if '"tickangle":90' not in long_calendar_path.read_text(encoding="utf-8"):
            fail("Long annual/quarterly calendar ticks are not separated vertically.")

        periods = [
            f"{year:04d}-{month:02d}"
            for year in range(1991, 2025)
            for month in range(1, 13)
        ]
        recession_figure = go.Figure(go.Scatter(x=periods, y=list(range(len(periods)))))
        add_plotly_recession_bands(recession_figure, periods, "en")
        recession_bounds = {
            (shape.x0, shape.x1) for shape in recession_figure.layout.shapes
        }
        required_bands = {
            ("1992-01", "1994-01"),
            ("2001-01", "2004-01"),
            ("2009-01", "2010-01"),
            ("2020-01", "2021-01"),
        }
        if not required_bands.issubset(recession_bounds):
            fail(f"Monthly recession bands use invalid date-axis bounds: {recession_bounds!r}")

        png_path = Path(temp_dir) / "probe.png"
        fig, ax = plt.subplots()
        ax.plot([0, 1], [1, 2])
        label = ax.text(0.5, 1.5, "12,3")
        table = ax.table(cellText=[["internal table"]], colLabels=["data"])
        save_standard_png(
            ax, str(png_path), "Probe", "Subtitle", "audit", "today",
            end_labels=[{"x": 1, "value": 2, "text": "2,0"}],
        )
        if not png_path.is_file() or table in ax.get_children() or label in ax.texts:
            fail("Standard PNG retains an embedded table/value label or failed to render.")
        plt.close(fig)
    info("Chart-template behavior checks passed.")

    from update_loehne import chained_index

    quarterly = {
        "2019": 100.0,
        "2024": 150.0,
        "2025": 160.0,
        "2025-Q1": 150.0,
        "2026-Q1": 165.0,
    }
    indexed = chained_index(quarterly, 2019)
    if indexed.get("2026-Q1") != 176.0:
        fail("Quarterly indices are not anchored to the prior annual level using same-quarter growth.")
    monthly_periods = [
        f"{year:04d}-{month:02d}"
        for year in range(1991, 2027)
        for month in range(1, 13)
        if (year, month) <= (2026, 3)
    ]
    month_ticks = [monthly_periods[index] for index in standard_time_tick_positions(monthly_periods)]
    expected_ticks = [f"{year}-01" for year in range(1995, 2026, 5)] + ["2026-03"]
    if month_ticks != expected_ticks:
        fail(f"Long monthly series do not use five-year X ticks: {month_ticks!r}")
    short_periods = [f"{year}-01" for year in range(2019, 2026)]
    short_ticks = [short_periods[index] for index in standard_time_tick_positions(short_periods)]
    if short_ticks != short_periods:
        fail(f"Short monthly series do not show every year from 2019 through 2025: {short_ticks!r}")


def check_rendered_assets():
    html_files = sorted(STATIC.rglob("*.html"))
    png_files = sorted(STATIC.rglob("*.png"))
    if not html_files or not png_files:
        fail("Rendered HTML or PNG assets are missing.")
        return
    for path in html_files:
        if path.stat().st_size < 500:
            fail(f"HTML asset is empty or truncated: {path.relative_to(ROOT)}")
    for path in png_files:
        with path.open("rb") as stream:
            header = stream.read(24)
        if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
            fail(f"Invalid PNG asset: {path.relative_to(ROOT)}")
        elif struct.unpack(">II", header[16:24]) == (0, 0):
            fail(f"PNG has invalid dimensions: {path.relative_to(ROOT)}")
    info(f"Checked {len(html_files)} HTML and {len(png_files)} PNG assets.")


def _plotly_figure(path):
    source = path.read_text(encoding="utf-8")
    match = re.search(r"Plotly\.newPlot\(", source)
    if not match:
        return None, None
    position = match.end()
    decoder = json.JSONDecoder()
    arguments = []
    for _ in range(3):
        while source[position].isspace() or source[position] == ",":
            position += 1
        value, position = decoder.raw_decode(source, position)
        arguments.append(value)
    return arguments[1], arguments[2]


def _gap_value(value):
    text = "" if value is None else str(value).strip().lower()
    return not text or text.startswith("gap")


def _years(values):
    result = []
    for value in values:
        match = re.search(r"\b(?:19|20)\d{2}\b", str(value))
        if match:
            result.append(int(match.group(0)))
    return result


def check_chart_outputs():
    html_files = sorted(STATIC.rglob("*.html"))
    missing_pairs = []
    bad_titles = []
    overfilled_axes = []
    collapsed_long_axes = []
    divider_jumps = []
    chart_parse_errors = []
    dashboard_expenditure_gap_reported = False

    for path in html_files:
        png_path = path.with_suffix(".png")
        stem = path.stem
        table_name = f"{stem[:-3]}_tabelle_en.png" if stem.endswith("_en") else f"{stem}_tabelle.png"
        table_path = path.with_name(table_name)
        if not png_path.is_file() or not table_path.is_file():
            missing_pairs.append(path.relative_to(ROOT))
        try:
            traces, layout = _plotly_figure(path)
        except (IndexError, json.JSONDecodeError, OSError, TypeError, ValueError) as exc:
            chart_parse_errors.append(f"{path.relative_to(ROOT)}: {exc}")
            continue
        if traces is None or not isinstance(layout, dict):
            chart_parse_errors.append(f"{path.relative_to(ROOT)}: missing Plotly data/layout")
            continue

        xaxis = layout.get("xaxis") or {}
        title = xaxis.get("title") or {}
        title_text = title.get("text", "") if isinstance(title, dict) else str(title)
        if re.search(
            r"(?:Monatswerte|Monthly values|Quartalswerte|Quarterly values|"
            r"Jahreswerte|Annual values)",
            str(title_text),
            re.IGNORECASE,
        ):
            bad_titles.append(path.relative_to(ROOT))

        ticktext = xaxis.get("ticktext")
        tickvals = xaxis.get("tickvals")
        if isinstance(ticktext, list):
            visible_ticks = [str(label) for label in ticktext if not _gap_value(label)]
        elif isinstance(tickvals, list):
            visible_ticks = [str(label) for label in tickvals if not _gap_value(label)]
        else:
            visible_ticks = []
        if len(visible_ticks) > 15:
            overfilled_axes.append((path.relative_to(ROOT), len(visible_ticks)))

        if not isinstance(traces, list):
            continue
        x_to_label = {}
        if isinstance(tickvals, list) and isinstance(ticktext, list):
            x_to_label = {
                str(value): str(label)
                for value, label in zip(tickvals, ticktext)
            }
        if (
            path.parent.name == "dashboard"
            and path.stem.startswith("02_bip_verwendung")
            and isinstance(tickvals, list)
            and isinstance(ticktext, list)
        ):
            quarter_positions = {
                str(value)
                for value, label in zip(tickvals, ticktext)
                if re.search(r"(?:Q[1-4]|[1-4]\.\s*Q)", str(label), re.IGNORECASE)
            }
            has_quarter_values = any(
                isinstance(trace, dict)
                and isinstance(trace.get("x"), list)
                and isinstance(trace.get("y"), list)
                and any(
                    str(x_value) in quarter_positions and y_value is not None
                    for x_value, y_value in zip(trace["x"], trace["y"])
                )
                for trace in traces
            )
            if quarter_positions and not has_quarter_values and not dashboard_expenditure_gap_reported:
                warn(
                    "Dashboard GDP-expenditure chart has no cached quarterly component values "
                    "(table 81000-0020); its series cannot extend beyond the 2025 annual data."
                )
                dashboard_expenditure_gap_reported = True
        all_x = []
        for trace in traces:
            if not isinstance(trace, dict) or not isinstance(trace.get("x"), list):
                continue
            all_x.extend(
                str(value)
                for value in trace["x"]
                if value is not None and not _gap_value(value)
            )
        display_x = [x_to_label.get(value, value) for value in all_x]
        years = _years(display_x)
        if years and max(years) - min(years) >= 10 and len(set(all_x)) < 13:
            collapsed_long_axes.append((path.relative_to(ROOT), len(set(all_x))))
        if path.relative_to(STATIC).parts[0] == "dashboard" and len(set(all_x)) < 13:
            collapsed_long_axes.append((path.relative_to(ROOT), len(set(all_x))))

        for trace in traces:
            if not isinstance(trace, dict):
                continue
            xs, ys = trace.get("x"), trace.get("y")
            if not isinstance(xs, list) or not isinstance(ys, list):
                continue
            annual, quarterly = [], []
            for x_value, y_value in zip(xs, ys):
                label = x_to_label.get(str(x_value), str(x_value)).strip()
                try:
                    value = float(y_value)
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(value):
                    continue
                if re.fullmatch(r"(?:19|20)\d{2}", label):
                    annual.append((x_value, value))
                elif re.search(
                    r"(?:(?:19|20)\d{2}.*Q[1-4]|Q[1-4].*(?:19|20)\d{2}|"
                    r"[1-4]\.\s*Q\s*(?:19|20)?\d{2})",
                    label,
                    re.IGNORECASE,
                ):
                    quarterly.append((x_value, value))
            if annual and quarterly:
                annual_index = max(xs.index(item[0]) for item in annual)
                following_quarters = [
                    (xs.index(item[0]), item[1])
                    for item in quarterly
                    if xs.index(item[0]) > annual_index
                ]
                if following_quarters:
                    annual_value = annual[-1][1]
                    quarter_value = min(following_quarters, key=lambda item: item[0])[1]
                    if annual_value and quarter_value:
                        factor = max(
                            abs(quarter_value / annual_value),
                            abs(annual_value / quarter_value),
                        )
                        high, low = max(abs(annual_value), abs(quarter_value)), min(
                            abs(annual_value), abs(quarter_value)
                        )
                        factor_four = 3.5 <= factor <= 4.5 and low >= 10
                        factor_hundred = 80 <= factor <= 120 and high >= 10
                        if factor_four or factor_hundred:
                            divider_jumps.append(
                                (path.relative_to(ROOT), trace.get("name", "unnamed"), factor)
                            )

    if missing_pairs:
        for path in missing_pairs:
            fail(f"Chart is missing a paired PNG or table PNG: {path}")
    if bad_titles:
        for path in bad_titles:
            fail(f"Overlapping time-period X-axis title remains: {path}")
    if overfilled_axes:
        for path, count in overfilled_axes:
            fail(f"X-axis has {count} visible tick labels (>15): {path}")
    if collapsed_long_axes:
        for path, count in collapsed_long_axes:
            fail(f"Long-range chart has only {count} unique X values (<13): {path}")
    if divider_jumps:
        for path, series, factor in divider_jumps:
            fail(f"Annual-to-quarterly scale jump of {factor:.1f}x in {path} ({series}).")
    if chart_parse_errors:
        for error in chart_parse_errors:
            fail(f"Could not audit chart: {error}")
    if not any((missing_pairs, bad_titles, overfilled_axes, collapsed_long_axes, divider_jumps, chart_parse_errors)):
        info(
            f"Audited {len(html_files)} HTML chart layouts and paired table PNGs: "
            "tick density, long-series X values, time-axis titles and annual/quarterly transitions passed."
        )

    embed_re = re.compile(
        r'<iframe\b[^>]*\bsrc=["\']([^"\']+\.html)["\'][^>]*>.*?</iframe>'
        r'|{{<\s*plotly-iframe\s+src="([^"]+\.html)"[^>]*>}}',
        re.DOTALL,
    )
    link_re = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
    link_errors = []
    linked_charts = 0
    for page in sorted(CONTENT.rglob("*.md")):
        text = page.read_text(encoding="utf-8")
        embeds = list(embed_re.finditer(text))
        for index, embed in enumerate(embeds):
            chart_url = embed.group(1) or embed.group(2)
            parsed = urlparse(chart_url)
            if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
                continue
            end = embeds[index + 1].start() if index + 1 < len(embeds) else len(text)
            following = text[embed.end():end]
            labels = {label.casefold() for label, _ in link_re.findall(following)}
            english = page.name.endswith(".en.md")
            full_label = "view fullscreen" if english else "in vollbild anzeigen"
            table_label = "table as png" if english else "tabelle als png"
            paths = [target for _, target in link_re.findall(following)]
            normalized = {urlparse(target).path.lstrip("/") for target in paths}
            chart_path = Path(unquote(parsed.path).lstrip("/"))
            png_url = str(chart_path.with_suffix(".png"))
            table_name = (
                f"{chart_path.stem[:-3]}_tabelle_en.png"
                if chart_path.stem.endswith("_en")
                else f"{chart_path.stem}_tabelle.png"
            )
            table_url = str(chart_path.with_name(table_name))
            if full_label not in labels or table_label not in labels:
                link_errors.append(f"{page.relative_to(ROOT)}: missing standard chart links for {parsed.path}")
            if png_url.lstrip("/") not in normalized or table_url.lstrip("/") not in normalized:
                link_errors.append(f"{page.relative_to(ROOT)}: wrong asset paths for {parsed.path}")
            linked_charts += 1
    for error in link_errors:
        fail(error)
    if not link_errors:
        info(f"Verified fullscreen and table links for {linked_charts} embedded charts (DE/EN).")


def check_dashboard_expenditure():
    required = {
        "de": ("2. Q 25", "3. Q 25", "4. Q 25", "1. Q 26", "2. Q 26", "3. Q 26"),
        "en": ("Q2 25", "Q3 25", "Q4 25", "Q1 26", "Q2 26", "Q3 26"),
    }
    for language, suffix in (("de", ""), ("en", "_en")):
        path = STATIC / "dashboard" / f"02_bip_verwendung{suffix}.html"
        try:
            traces, layout = _plotly_figure(path)
        except (OSError, IndexError, json.JSONDecodeError, TypeError, ValueError) as exc:
            fail(f"Cannot audit dashboard GDP-expenditure chart {path.relative_to(ROOT)}: {exc}")
            continue
        axis = layout.get("xaxis", {})
        tickvals, ticktext = axis.get("tickvals", []), axis.get("ticktext", [])
        labels = {str(label).strip(): str(value) for value, label in zip(tickvals, ticktext)}
        missing = [label for label in required[language] if label not in labels]
        if missing:
            fail(f"Dashboard GDP-expenditure chart lacks quarterly axis labels: {missing}.")
        for year in range(2019, 2026):
            if str(year) not in labels:
                fail(f"Dashboard GDP-expenditure chart lacks annual tick {year}.")
        gap_values = {
            value for value, label in zip(tickvals, ticktext)
            if not str(label).strip()
        }
        gap_position = next(iter(gap_values), None)
        divider_present = any(
            shape.get("type") == "line"
            and abs(float(shape.get("x0", -1000)) - float(shape.get("x1", 1000))) < 1e-9
            for shape in layout.get("shapes", [])
        )
        if gap_position is None or not divider_present:
            fail("Dashboard GDP-expenditure chart is missing its annual/quarterly divider.")
        expected_x = {labels[label] for label in required[language] if label in labels}
        missing_series = []
        for trace in traces:
            if not isinstance(trace, dict):
                continue
            x_values, y_values = trace.get("x", []), trace.get("y", [])
            observed = {
                str(x_value) for x_value, y_value in zip(x_values, y_values)
                if y_value is not None
            }
            if not expected_x.issubset(observed):
                missing_series.append(trace.get("name", "unnamed"))
        if missing_series:
            fail(f"Dashboard GDP-expenditure quarterly values are incomplete: {missing_series}.")
        source = re.search(r'<div class="chart-footer">(.*?)</div>', path.read_text(encoding="utf-8"), re.DOTALL)
        footer = re.sub(r"<[^>]*>", " ", source.group(1)) if source else ""
        if re.search(r"Stand:\s*\|\s*Stand:", footer):
            fail(f"Dashboard GDP-expenditure footer duplicates 'Stand:' in {path.relative_to(ROOT)}.")
    if not errors:
        info("Dashboard GDP-expenditure values, 2019–2025 ticks, Q2 2025–Q3 2026 and divider passed.")


def check_short_series_requirements():
    specs = []
    for suffix in ("", "_en"):
        specs.extend(
            STATIC / "dashboard" / f"{stem}{suffix}.html"
            for stem in ("01_bip_entstehung", "02_bip_verwendung")
        )
        specs.extend(
            STATIC / "loehne" / f"{stem}{suffix}.html"
            for stem in (
                "05_reale_lohnentwicklung",
                "06_mindestlohn_real",
                "07_tarifverdienste_real",
            )
        )
        specs.extend(
            STATIC / "wechselkurse" / f"{stem}{suffix}.html"
            for stem in ("szr_korb", "szr_7laender")
        )

    expected = {str(year) for year in range(2019, 2026)}
    for path in specs:
        try:
            _traces, layout = _plotly_figure(path)
        except (OSError, IndexError, json.JSONDecodeError, TypeError, ValueError) as exc:
            fail(f"Cannot audit short-series X axis {path.relative_to(ROOT)}: {exc}")
            continue
        axis = layout.get("xaxis", {})
        labels = [str(label).strip() for label in axis.get("ticktext", [])]
        missing = sorted(expected - set(labels))
        if missing:
            fail(f"Short-series X axis lacks annual ticks {missing}: {path.relative_to(ROOT)}.")
        if axis.get("tickangle") != 0:
            fail(f"Short-series X-axis labels are not horizontal: {path.relative_to(ROOT)}.")
        if not any(
            shape.get("type") == "line"
            and abs(float(shape.get("x0", -1000)) - float(shape.get("x1", 1000))) < 1e-9
            for shape in layout.get("shapes", [])
        ):
            fail(f"Short-series X axis is missing its annual/quarterly divider: {path.relative_to(ROOT)}.")
    if not errors:
        info(f"Checked all {len(specs)} dashboard, wage and exchange-rate short-series axes for 2019–2025.")


def _first_observed_period(traces):
    observed = []
    for trace in traces or []:
        if not isinstance(trace, dict):
            continue
        xs, ys = trace.get("x"), trace.get("y")
        if not isinstance(xs, list) or not isinstance(ys, list):
            continue
        observed.extend(
            str(x)
            for x, y in zip(xs, ys)
            if x is not None and y is not None and not _gap_value(x)
        )
    return min(observed) if observed else None


def check_period_starts_and_recession_shading():
    industry_paths = sorted((STATIC / "umsatz-industrie").glob("*.html"))
    if not industry_paths:
        fail("No manufacturing-turnover charts found for start-period audit.")
    for path in industry_paths:
        try:
            traces, _layout = _plotly_figure(path)
        except (OSError, IndexError, json.JSONDecodeError, TypeError, ValueError) as exc:
            fail(f"Cannot audit manufacturing-turnover start {path.relative_to(ROOT)}: {exc}")
            continue
        first = _first_observed_period(traces)
        if not first or not first.startswith("2019-01"):
            fail(f"Manufacturing-turnover data does not start in January 2019: {path.relative_to(ROOT)} ({first}).")

    tension_paths = [
        path
        for stem in (
            "01_einfache_spannungszahl",
            "03_erweiterte_spannungszahl",
            "05_spannungszahl_bip",
        )
        for suffix in ("", "_en")
        for path in [(STATIC / "spannungszahl" / f"{stem}{suffix}.html")]
    ]
    for path in tension_paths:
        try:
            traces, _layout = _plotly_figure(path)
        except (OSError, IndexError, json.JSONDecodeError, TypeError, ValueError) as exc:
            fail(f"Cannot audit tension-index start {path.relative_to(ROOT)}: {exc}")
            continue
        first = _first_observed_period(traces)
        if not first or not first.startswith("2006-01"):
            fail(f"Long-term tension-index data does not start in January 2006: {path.relative_to(ROOT)} ({first}).")

    folders = {
        "aussenhandel-industrie": lambda _p: True,
        "beschaeftigte": lambda _p: True,
        "industrie": lambda _p: True,
        "kapazitaetsauslastung": lambda _p: True,
        "umsatz-industrie": lambda _p: True,
        "spannungszahl": lambda p: "_zoom" not in p.stem,
        "loehne": lambda _p: True,
        "produktionspotenzial": lambda p: not p.stem.startswith(("08_", "09_")),
        "konjunktur-arbeitsmarkt": lambda p: not p.stem.startswith("bev"),
    }
    checked = 0
    for folder, include in folders.items():
        paths = sorted(path for path in (STATIC / folder).glob("*.html") if include(path))
        for path in paths:
            try:
                _traces, layout = _plotly_figure(path)
            except (OSError, IndexError, json.JSONDecodeError, TypeError, ValueError) as exc:
                fail(f"Cannot audit recession bands in {path.relative_to(ROOT)}: {exc}")
                continue
            colors = " ".join(
                str(shape.get("fillcolor", "")).lower().replace(" ", "")
                for shape in layout.get("shapes", [])
            )
            has_svr = any(color in colors for color in ("203,213,225", "#cbd5e1"))
            has_destatis = any(color in colors for color in ("147,197,253", "#93c5fd"))
            if not has_svr or not has_destatis:
                fail(f"Both SVR/BBK and Destatis recession bands are not present in {path.relative_to(ROOT)}.")
            footer_match = re.search(
                r'<div class="chart-footer"><span class="chart-source">(.*?)</span>',
                path.read_text(encoding="utf-8"),
                re.DOTALL,
            )
            footer = html.unescape(re.sub(r"<[^>]*>", " ", footer_match.group(1))) if footer_match else ""
            if not all(name in footer for name in ("Destatis", "SVR", "Deutsche Bundesbank")):
                fail(f"Recession-shading sources are missing from the chart footer: {path.relative_to(ROOT)}.")
            checked += 1
    if not errors:
        info(
            f"Verified turnover/tension start periods and both recession-band colors/source footers "
            f"across {checked} long-term charts."
        )


def check_recession_methodology_workbooks():
    checked = 0
    for path in sorted(p for p in STATIC.rglob("*.xlsx") if p.is_file()):
        try:
            workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            fail(f"Cannot audit recession methodology in {path.relative_to(ROOT)}: {exc}")
            continue
        time_sheet = next(
            (s for s in workbook.worksheets if s.title in {"Zeitreihen (Daten)", "Time Series (Data)"}),
            None,
        )
        if time_sheet is None:
            workbook.close()
            continue
        time_text = " ".join(
            str(cell.value).casefold()
            for row in time_sheet.iter_rows()
            for cell in row
            if isinstance(cell.value, str)
        )
        if not any(term in time_text for term in ("rezessions", "recession", "business-cycle shading")):
            workbook.close()
            continue

        is_de = path.name.startswith("dokumentation_") or path.name.endswith("_de.xlsx")
        method_name = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        sources_name = "Amtliche Quellen" if is_de else "Official Sources"
        if method_name not in workbook.sheetnames or sources_name not in workbook.sheetnames:
            fail(f"Recession workbook lacks methodology/source sheets: {path.relative_to(ROOT)}.")
            workbook.close()
            continue
        method_text = " ".join(
            str(cell.value).casefold()
            for row in workbook[method_name].iter_rows()
            for cell in row
            if isinstance(cell.value, str)
        )
        source_text = " ".join(
            str(cell.value).casefold()
            for row in workbook[sources_name].iter_rows()
            for cell in row
            if isinstance(cell.value, str)
        )
        if not all(term in method_text for term in ("destatis", "svr", "bundesbank")):
            fail(f"Methodology sheet omits one or more recession-shading sources: {path.relative_to(ROOT)}.")
        if not all(term in source_text for term in ("destatis", "bundesbank")) or not any(
            term in source_text for term in ("sachverständigenrat", "german council")
        ):
            fail(f"Official sources sheet omits one or more recession-shading sources: {path.relative_to(ROOT)}.")
        checked += 1
        workbook.close()
    if not errors:
        info(f"Verified methodology/source-sheet recession documentation in {checked} Excel workbooks.")


def check_specific_chart_requirements():
    for language, suffix in (("de", ""), ("en", "_en")):
        path = STATIC / "produktionspotenzial" / f"01_potenzial_lang{suffix}.html"
        try:
            traces, _layout = _plotly_figure(path)
        except (OSError, IndexError, json.JSONDecodeError, TypeError, ValueError) as exc:
            fail(f"Cannot verify annualized potential output in {path.relative_to(ROOT)}: {exc}")
            continue
        name = "Produktionspotenzial" if language == "de" else "Potential output"
        trace = next((item for item in traces if item.get("name") == name), None)
        if trace is None:
            fail(f"Potential-output series is missing in {path.relative_to(ROOT)}.")
            continue
        values = dict(zip(map(str, trace.get("x", [])), trace.get("y", [])))
        quarter_keys = (
            ("1. Q 26", "2. Q 26", "3. Q 26")
            if language == "de" else ("Q1 26", "Q2 26", "Q3 26")
        )
        try:
            annual = float(values["2025"])
            quarters = [float(values[key]) for key in quarter_keys]
        except (KeyError, TypeError, ValueError):
            fail(f"Potential-output annual/quarterly observations are incomplete in {path.relative_to(ROOT)}.")
            continue
        if not (3800 <= annual <= 4000 and all(3800 <= value <= 4100 for value in quarters)):
            fail(f"Potential-output annualization is off-scale in {path.relative_to(ROOT)}.")
        elif max(abs(value / annual - 1) for value in quarters) > 0.06:
            fail(f"Potential-output quarterly series jumps at the divider in {path.relative_to(ROOT)}.")

        wage_path = STATIC / "loehne" / f"06_mindestlohn_real{suffix}.html"
        try:
            wage_traces, _layout = _plotly_figure(wage_path)
            source = wage_path.read_text(encoding="utf-8")
        except (OSError, IndexError, json.JSONDecodeError, TypeError, ValueError) as exc:
            fail(f"Cannot verify statutory minimum wage chart in {wage_path.relative_to(ROOT)}: {exc}")
            continue
        subtitle_match = re.search(
            r'<div class="chart-header".*?<h3>.*?</h3>.*?<p>(.*?)</p>',
            source,
            re.DOTALL,
        )
        subtitle = html.unescape(re.sub(r"<[^>]*>", "", subtitle_match.group(1))).strip() if subtitle_match else ""
        expected_subtitle = (
            "Gesetzlicher Mindestlohn, Jahres- und Quartalswerte"
            if language == "de"
            else "Statutory minimum wage, annual and quarterly values"
        )
        if subtitle != expected_subtitle:
            fail(f"Minimum-wage subtitle is not standardized in {wage_path.relative_to(ROOT)}.")
        wage_name = (
            "Gesetzlicher Mindestlohn (nominal)"
            if language == "de"
            else "Statutory minimum wage (nominal)"
        )
        wage_trace = next((item for item in wage_traces if item.get("name") == wage_name), None)
        if wage_trace is None:
            fail(f"Nominal minimum-wage series is missing in {wage_path.relative_to(ROOT)}.")
            continue
        if wage_trace.get("line", {}).get("dash") not in (None, "solid"):
            fail(f"Nominal minimum-wage series is not solid in {wage_path.relative_to(ROOT)}.")
        values = dict(zip(map(str, wage_trace.get("x", [])), wage_trace.get("y", [])))
        quarter_keys = (
            ("1. Q 26", "2. Q 26", "3. Q 26")
            if language == "de" else ("Q1 26", "Q2 26", "Q3 26")
        )
        try:
            if not all(math.isfinite(float(values[key])) for key in quarter_keys):
                raise ValueError("non-finite quarterly value")
        except (KeyError, TypeError, ValueError):
            fail(f"Minimum-wage line does not span Q1-Q3 2026 in {wage_path.relative_to(ROOT)}.")
    if not errors:
        info("Potential-output scale and minimum-wage subtitle/solid quarterly line checks passed.")


def check_workbooks():
    all_paths = sorted(
        path for path in ROOT.rglob("*.xlsx")
        if not any(part in {".git", ".venv", "node_modules"} for part in path.parts)
    )
    wage_paths = [
        path for path in all_paths
        if any(token in path.name.lower() for token in ("loehn", "wage"))
    ]
    documentation_paths = sorted(path for path in all_paths if STATIC in path.parents)
    paths = sorted(set(documentation_paths) | set(wage_paths))
    if not all_paths:
        fail("No Excel workbooks found in the repository.")
        return
    if not wage_paths:
        fail("No wage Excel workbooks found in the repository.")
    if not paths:
        fail("No Excel documentation workbooks found.")
        return
    for path in paths:
        try:
            workbook = openpyxl.load_workbook(path, data_only=False, read_only=False)
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            fail(f"Cannot open workbook {path.name}: {exc}")
            continue
        is_wage_workbook = any(
            token in path.name.lower() for token in ("loehn", "wage")
        )
        formula_count = 0
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    value = cell.value
                    if (
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and "%" in cell.number_format
                    ):
                        fail(
                            f"Percent number format remains in "
                            f"{path.relative_to(ROOT)}/{sheet.title}/{cell.coordinate}."
                        )
                    if cell.data_type == "e" or (
                        isinstance(value, str)
                        and value.upper() in {
                            "#REF!", "#VALUE!", "#DIV/0!", "#NAME?", "#N/A", "#NUM!", "#NULL!",
                        }
                    ):
                        fail(
                            f"Excel error value in "
                            f"{path.relative_to(ROOT)}/{sheet.title}/{cell.coordinate}: {value!r}."
                        )
                    if isinstance(value, str) and value.startswith("="):
                        formula_count += 1
                        if any(token in value.upper() for token in ("#REF!", "#VALUE!", "#DIV/0!", "#NAME?")):
                            fail(f"Broken formula in {path.name}/{sheet.title}/{cell.coordinate}.")
                        if re.search(r"=\s*[\d.,]+\s*/\s*[\d.,]+", value):
                            fail(f"Hard-coded helper division in {path.name}/{sheet.title}/{cell.coordinate}.")
            for row_index in range(1, sheet.max_row + 1):
                first = sheet.cell(row_index, 1).value
                if not isinstance(first, str) or first.strip().casefold() not in {
                    "period", "periode", "zeitraum", "year", "jahr",
                }:
                    continue
                last_header_column = 1
                for column in range(2, sheet.max_column + 1):
                    if sheet.cell(row_index, column).value is None:
                        break
                    last_header_column = column
                if last_header_column < 2:
                    continue
                end_row = sheet.max_row
                for candidate in range(row_index + 1, sheet.max_row + 1):
                    if all(sheet.cell(candidate, column).value is None for column in range(1, sheet.max_column + 1)):
                        end_row = candidate - 1
                        break
                is_de = path.name.startswith("dokumentation_") or path.name.endswith("_de.xlsx")
                expected_format = '0","0' if is_de else '0"."0'
                for column in range(2, last_header_column + 1):
                    for candidate in range(row_index + 1, end_row + 1):
                        cell = sheet.cell(candidate, column)
                        if (
                            isinstance(cell.value, (int, float))
                            and not isinstance(cell.value, bool)
                            and cell.number_format != expected_format
                        ):
                            fail(
                                f"Non-standard data number format in "
                                f"{path.relative_to(ROOT)}/{sheet.title}/{cell.coordinate}: "
                                f"{cell.number_format!r} (expected {expected_format!r})."
                            )
                    if not any(
                        sheet.cell(candidate, column).value is not None
                        for candidate in range(row_index + 1, end_row + 1)
                    ):
                        fail(
                            f"Empty data column in {path.relative_to(ROOT)}/"
                            f"{sheet.title}/{sheet.cell(row_index, column).coordinate}."
                        )
        has_time_series_sheet = any(
            sheet.title in {"Zeitreihen (Daten)", "Time Series (Data)"}
            for sheet in workbook.worksheets
        )
        if has_time_series_sheet and formula_count == 0:
            fail(f"No live Excel formulas in data workbook {path.relative_to(ROOT)}.")
        if is_wage_workbook:
            try:
                cached_workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
                for cached_sheet in cached_workbook.worksheets:
                    for row in cached_sheet.iter_rows():
                        for cell in row:
                            value = cell.value
                            if isinstance(value, (int, float)) and (
                                abs(value - 0.18) < 1e-9 or abs(value - 15.92) < 1e-9
                            ):
                                fail(
                                    f"Factor-100 wage value remains in "
                                    f"{path.relative_to(ROOT)}/{cached_sheet.title}/{cell.coordinate}."
                                )
                cached_workbook.close()
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                fail(f"Cannot scan cached wage values in {path.relative_to(ROOT)}: {exc}")
            sheet_name = "Zeitreihen (Daten)" if "Zeitreihen (Daten)" in workbook.sheetnames else "Time Series (Data)"
            if sheet_name in workbook.sheetnames:
                sheet = workbook[sheet_name]
                header_row = None
                headers = {}
                for row_index in range(1, min(15, sheet.max_row) + 1):
                    candidate = {
                        str(cell.value).strip().lower(): cell.column
                        for cell in sheet[row_index] if cell.value is not None
                    }
                    if (
                        any(name in candidate for name in ("vpi (2020=100)", "cpi (2020=100)", "vpi", "cpi"))
                        and any(name in candidate for name in ("periode", "period", "jahr", "year"))
                    ):
                        header_row, headers = row_index, candidate
                        break
                columns = {
                    "period": next(
                        (col for name, col in headers.items()
                         if name in ("periode", "period", "jahr", "year")),
                        None,
                    ),
                    "hourly": next(
                        (col for name, col in headers.items()
                         if "stundenentgelt" in name or "hourly compensation" in name),
                        None,
                    ),
                    "cpi": next(
                        (col for name, col in headers.items()
                         if name in ("vpi (2020=100)", "cpi (2020=100)", "vpi", "cpi")),
                        None,
                    ),
                    "gdp": next(
                        (col for name, col in headers.items()
                         if "nominales bip" in name or "nominal gdp" in name),
                        None,
                    ),
                }
                if header_row and all(columns.values()):
                    anchor = next(
                        (
                            row for row in range(header_row + 1, sheet.max_row + 1)
                            if sheet.cell(row, columns["period"]).value in (1991, "1991")
                        ),
                        None,
                    )
                    expected = {"hourly": 17.67554, "cpi": 62.1189676876, "gdp": 1591.61}
                    tolerances = {"hourly": 0.02, "cpi": 0.02, "gdp": 0.02}
                    if anchor is None:
                        fail(f"Workbook 1991 wage anchor row missing: {path.relative_to(ROOT)}")
                    else:
                        for key, target in expected.items():
                            value = sheet.cell(anchor, columns[key]).value
                            if not isinstance(value, (int, float)) or abs(value - target) > tolerances[key]:
                                fail(
                                    f"Workbook {key} anchor is incorrect for 1991: "
                                    f"{path.relative_to(ROOT)} has {value!r}."
                                )
                else:
                    fail(f"Wage workbook data sheet headers are incomplete: {path.relative_to(ROOT)}")
        workbook.close()
    info(
        f"Inventoried {len(all_paths)} repository Excel files; "
        f"opened {len(paths)} static documentation/wage workbooks and checked "
        f"{len(wage_paths)} wage workbooks for the 1991 anchors and factor-100 errors."
    )


def check_markdown_asset_links():
    pattern = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
    asset_extensions = {".png", ".html", ".xlsx", ".pdf", ".csv", ".jpg", ".jpeg", ".svg"}
    error_count = len(errors)
    for path in sorted(CONTENT.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for target in pattern.findall(text):
            target = target.strip().split()[0].strip("<>")
            parsed = urlparse(target)
            if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
                continue
            decoded = unquote(parsed.path)
            if Path(decoded).suffix.lower() not in asset_extensions:
                continue
            local = STATIC / decoded.lstrip("/")
            if not local.is_file():
                fail(f"Broken local asset link in {path.relative_to(ROOT)}: {decoded}")
    if len(errors) == error_count:
        info("All Markdown links to local assets resolve.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="skip live official API checks")
    args = parser.parse_args()
    print("Repository-wide audit: sources, caches, generators, charts, workbooks and links")
    check_source_caches()
    check_source_apis(args.offline)
    check_generators()
    check_template_behavior()
    check_rendered_assets()
    check_chart_outputs()
    check_dashboard_expenditure()
    check_short_series_requirements()
    check_period_starts_and_recession_shading()
    check_specific_chart_requirements()
    check_workbooks()
    check_recession_methodology_workbooks()
    check_markdown_asset_links()
    print(f"\nResult: {len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
