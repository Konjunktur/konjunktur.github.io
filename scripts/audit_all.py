#!/usr/bin/env python3
"""Audit source caches, generators, rendered assets, Excel files and content links."""

import argparse
import ast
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
    prohibited = ("last_tariff", "fallback_prod", "fallback_infl", "mw_nom")
    for token in prohibited:
        if token in wage_source:
            fail(f"Wage generator still contains a placeholder/fallback token: {token}")
    if not failed:
        info(f"Parsed {len(scripts)} update generators.")


def check_template_behavior():
    sys.path.insert(0, str(SCRIPTS))
    import matplotlib.pyplot as plt
    import plotly.graph_objects as go
    from chart_template import save_standard_html, save_standard_png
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

        png_path = Path(temp_dir) / "probe.png"
        fig, ax = plt.subplots()
        ax.plot([0, 1], [1, 2])
        table = ax.table(cellText=[["internal table"]], colLabels=["data"])
        save_standard_png(ax, str(png_path), "Probe", "Subtitle", "audit", "today")
        if not png_path.is_file() or table in ax.get_children():
            fail("Standard PNG retains an embedded table or failed to render.")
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


def check_workbooks():
    paths = sorted(STATIC.joinpath("downloads").glob("*okumentation*.xlsx"))
    paths += sorted(STATIC.joinpath("downloads").glob("documentation_*.xlsx"))
    paths = sorted(set(paths))
    if not paths:
        fail("No Excel documentation workbooks found.")
        return
    for path in paths:
        try:
            workbook = openpyxl.load_workbook(path, data_only=False, read_only=False)
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            fail(f"Cannot open workbook {path.name}: {exc}")
            continue
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    value = cell.value
                    if isinstance(value, str) and value.startswith("="):
                        if any(token in value.upper() for token in ("#REF!", "#VALUE!", "#DIV/0!", "#NAME?")):
                            fail(f"Broken formula in {path.name}/{sheet.title}/{cell.coordinate}.")
                        if re.search(r"=\s*[\d.,]+\s*/\s*[\d.,]+", value):
                            fail(f"Hard-coded helper division in {path.name}/{sheet.title}/{cell.coordinate}.")
        if "loehne" in path.name or "wages" in path.name:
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
                cpi_col = next(
                    (col for name, col in headers.items()
                     if name in ("vpi", "cpi", "vpi (2020=100)", "cpi (2020=100)")),
                    None,
                )
                if cpi_col and header_row:
                    values = {
                        sheet.cell(row, 1).value: sheet.cell(row, cpi_col).value
                        for row in range(header_row + 1, sheet.max_row + 1)
                        if isinstance(sheet.cell(row, 1).value, int)
                        and isinstance(sheet.cell(row, cpi_col).value, (int, float))
                    }
                    cpi_2020 = values.get(2020, math.nan)
                    cpi_2025 = values.get(2025, math.nan)
                    if not math.isfinite(cpi_2020) or abs(cpi_2020 - 100.0) > 0.2:
                        fail(f"Workbook CPI 2020=100 anchor missing: {path.name}")
                    if not math.isfinite(cpi_2025) or abs(cpi_2025 - 121.9) > 0.5:
                        fail(f"Workbook CPI 2025≈121.9 anchor missing: {path.name}")
        workbook.close()
    info(f"Opened and checked {len(paths)} Excel documentation workbooks.")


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
    check_workbooks()
    check_markdown_asset_links()
    print(f"\nResult: {len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
