#!/usr/bin/env python3
"""Refresh standalone chart tables and standard Markdown links for embedded charts."""

import html
import json
import math
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

import pandas as pd

from chart_template import save_standard_table_png

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
CONTENT = ROOT / "content"
EMBED_RE = re.compile(
    r'<iframe\b[^>]*\bsrc=["\']([^"\']+\.html)["\'][^>]*>.*?</iframe>'
    r'|{{<\s*plotly-iframe\s+src="([^"]+\.html)"[^>]*>}}',
    re.DOTALL,
)
TITLE_RE = re.compile(
    r'<div class="chart-header".*?<h3>(.*?)</h3>.*?<p>(.*?)</p>',
    re.DOTALL,
)
FOOTER_RE = re.compile(
    r'<span class="chart-source">(.*?)</span>',
    re.DOTALL,
)


def _plain(value):
    return html.unescape(re.sub(r"<[^>]*>", "", str(value or ""))).strip()


def _load_figure(path):
    source = path.read_text(encoding="utf-8")
    match = re.search(r"Plotly\.newPlot\(", source)
    if not match:
        raise ValueError(f"No Plotly figure found in {path.relative_to(ROOT)}")
    position = match.end()
    decoder = json.JSONDecoder()
    arguments = []
    for _ in range(3):
        while source[position].isspace() or source[position] == ",":
            position += 1
        value, position = decoder.raw_decode(source, position)
        arguments.append(value)
    return source, arguments[1], arguments[2]


def _asset_paths(chart_url):
    parsed = urlparse(chart_url)
    relative = Path(unquote(parsed.path).lstrip("/"))
    chart = STATIC / relative
    stem = chart.stem
    if stem.endswith("_en"):
        table_name = f"{stem[:-3]}_tabelle_en.png"
    else:
        table_name = f"{stem}_tabelle.png"
    return chart, chart.with_suffix(".png"), chart.with_name(table_name)


def _table_data(traces, layout, path):
    xaxis = layout.get("xaxis") or {}
    def axis_key(value):
        return str(float(value)) if isinstance(value, (int, float)) else str(value)

    tick_labels = dict(zip(
        (axis_key(value) for value in xaxis.get("tickvals", [])),
        (str(value) for value in xaxis.get("ticktext", [])),
    ))
    periods = []
    series = []
    for trace in traces:
        name = _plain(trace.get("name"))
        raw_x, raw_y = trace.get("x"), trace.get("y")
        if not name or not isinstance(raw_x, list) or not isinstance(raw_y, list):
            continue
        points = {}
        for x_value, y_value in zip(raw_x, raw_y):
            if x_value is None:
                continue
            key = axis_key(x_value)
            label = tick_labels.get(key, str(x_value))
            if not label.strip() or label.lower().startswith("gap"):
                continue
            try:
                number = float(y_value)
            except (TypeError, ValueError):
                number = math.nan
            if key not in periods:
                periods.append(key)
            points[key] = number
        if points:
            series.append((name, points))
    if not periods or not series:
        raise ValueError(f"No chart observations found in {path.relative_to(ROOT)}")

    periods = periods[-13:]
    english = path.stem.endswith("_en")
    columns = [tick_labels.get(period, period) for period in periods]
    rows = []
    for name, points in series:
        values = []
        for period in periods:
            value = points.get(period, math.nan)
            if not math.isfinite(value):
                values.append("")
            else:
                number = f"{value:.1f}"
                values.append(number if english else number.replace(".", ","))
        rows.append([name, *values])
    return pd.DataFrame(
        rows,
        columns=[("Series" if english else "Reihe"), *columns],
    )


def _metadata(source, layout, path):
    title_match = TITLE_RE.search(source)
    if title_match:
        title, subtitle = map(_plain, title_match.groups())
    else:
        raw_title = (layout.get("title") or {}).get("text", "")
        parts = re.split(r"<br\s*/?>", str(raw_title), maxsplit=1, flags=re.IGNORECASE)
        title = _plain(parts[0])
        subtitle = _plain(parts[1]) if len(parts) > 1 else ""
    footer_match = FOOTER_RE.search(source)
    footer = _plain(footer_match.group(1)) if footer_match else ""
    stand_match = re.search(r"(?:Stand|As of):\s*([^|<]+)", footer, re.IGNORECASE)
    stand = stand_match.group(1).strip() if stand_match else "latest available data"
    source_text = re.sub(
        r"\s*\|\s*(?:Stand|As of):.*$",
        "",
        footer,
        flags=re.IGNORECASE,
    )
    source_text = re.sub(r"^(?:Quelle|Source):\s*", "", source_text, flags=re.IGNORECASE)
    if not title:
        title = path.stem.replace("_", " ")
    if not source_text:
        source_text = "Chart data"
    return title, subtitle, source_text, stand


def _render_table(chart_path, png_path, table_path):
    source, traces, layout = _load_figure(chart_path)
    frame = _table_data(traces, layout, chart_path)
    title, subtitle, source_text, stand = _metadata(source, layout, chart_path)
    save_standard_table_png(
        frame,
        str(table_path),
        title,
        subtitle,
        source_text,
        stand,
    )
    return png_path, table_path


def _markdown_links(page):
    text = page.read_text(encoding="utf-8")
    matches = list(EMBED_RE.finditer(text))
    if not matches:
        return 0
    english = page.name.endswith(".en.md")
    full_label = "View fullscreen" if english else "In Vollbild anzeigen"
    table_label = "Table as PNG" if english else "Tabelle als PNG"

    for index in range(len(matches) - 1, -1, -1):
        match = matches[index]
        chart_url = match.group(1) or match.group(2)
        parsed = urlparse(chart_url)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
            continue
        chart_path, png_path, table_path = _asset_paths(chart_url)
        if not chart_path.is_file() or not png_path.is_file() or not table_path.is_file():
            raise FileNotFoundError(
                f"Chart assets missing for {chart_url} referenced by {page.relative_to(ROOT)}"
            )

        png_url = str(Path(parsed.path).with_suffix(".png"))
        table_url = str(Path(parsed.path).with_name(table_path.name))
        next_match = EMBED_RE.search(text, match.end())
        end = next_match.start() if next_match else len(text)
        segment = text[match.end():end]
        patterns = (
            re.compile(r"(?im)^.*(?:In Vollbild anzeigen|View fullscreen|Grafik in Vollbild anzeigen|Open full-screen chart).*\n?"),
            re.compile(r"(?im)^.*(?:Tabelle als PNG|Table as PNG).*\n?"),
            re.compile(r"(?im)^.*" + re.escape(png_url) + r".*\n?"),
            re.compile(r"(?im)^.*" + re.escape(table_url) + r".*\n?"),
        )
        for pattern in patterns:
            segment = pattern.sub("", segment)
        links = (
            f"\n\n- [{full_label}]({png_url})\n"
            f"- [{table_label}]({table_url})\n\n"
        )
        text = text[:match.end()] + links + segment.lstrip("\n") + text[end:]

    page.write_text(text, encoding="utf-8")
    return len(matches)


def main():
    html_files = sorted(STATIC.rglob("*.html"))
    png_count = 0
    for chart_path in html_files:
        if chart_path.parent.name in {"beschaeftigte", "industrie", "kapazitaetsauslastung", "aussenhandel-industrie", "umsatz-industrie", "loehne"}:
            continue
        if chart_path.parent.name == "beschaeftigte":
            continue
        if chart_path.stem in {"bev", "bev_en"}:
            continue
        png_path = chart_path.with_suffix(".png")
        if not png_path.is_file():
            raise FileNotFoundError(f"Matching PNG missing: {png_path.relative_to(ROOT)}")
        _, table_path = _render_table(chart_path, png_path, _asset_paths("/" + chart_path.relative_to(STATIC).as_posix())[2])
        if not table_path.is_file():
            raise FileNotFoundError(f"Table PNG was not written: {table_path.relative_to(ROOT)}")
        png_count += 1

    linked_charts = sum(_markdown_links(page) for page in sorted(CONTENT.rglob("*.md")))
    print(f"[OK] Refreshed {png_count} standalone table PNGs for {len(html_files)} HTML charts.")
    print(f"[OK] Verified fullscreen and table links for {linked_charts} embedded charts.")


if __name__ == "__main__":
    main()
