"""Zentraler HTML-Layout-Standard fuer alle Plotly-Grafiken.

Dieses Skript laeuft ueber saemtliche ``static/**/*.html`` und_normalisiert
die Darstellung unabhaengig davon, welches Update-Skript die Datei erzeugt
hat.  Es wird am Ende jedes Update-Skripts und in jedem GitHub-Action-
Workflow vor ``git add -A`` aufgerufen.

  * Quellenzeile und Signatur (T.H.) wandern aus den Plotly-Annotationen
    in einen sauberen HTML-Footer direkt unter den Plotly-Container.  Ein
    schraeges X-Achsen-Label kann dadurch nicht mehr mit der Quelle
    kollidieren.
  * Haupttitel, Unterzeile, horizontale Legende und oberer Plotrand
    erhalten feste, getrennte Abstaende (kein Beruehren, kein grosses Loch).
  * Kategorische X-Achsen bekommen ``type='category'``.

Die Platzhalter-Annotationen bleiben (leer und unsichtbar) erhalten, damit
die mobil-Post-Skripte der Update-Skripte ihre Indizes weiterhin sicher
lesen koennen.
"""

import glob
import html as html_lib
import json
import os
import re
import sys

from chart_style import (
    HTML_LEGEND_TOP_PAD,
    HTML_MARGIN_BOTTOM,
    HTML_MARGIN_TOP,
    HTML_TITLE_TOP_PAD,
)

FOOTER_CSS = (
    "<style>.chart-footer{display:flex;justify-content:space-between;"
    "align-items:center;gap:12px;box-sizing:border-box;padding:2px 4px 4px 0;"
    "font-family:Arial,'DejaVu Sans',sans-serif;font-size:10px;line-height:1.25;"
    "color:#64748B;}.chart-footer .chart-source{min-width:0;}"
    ".chart-footer .chart-signature{color:#94A3B8;font-size:10.5px;"
    "white-space:nowrap;}</style>"
)


def _scan(text, start, stop=None):
    """Findet das Ende einer Klammer (mit uebersprungenen Strings)."""
    stop = len(text) if stop is None else stop
    depth = 0
    quote = None
    escaped = False
    for index in range(start, stop):
        char = text[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in ('"', "'", "`"):
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth == 0:
                return index
    return -1


def _split_arguments(args, offset):
    """Zerlegt die Argumentliste in (Text, absolute_start, absolute_end)."""
    parts = []
    depth = 0
    quote = None
    escaped = False
    start = 0
    for index, char in enumerate(args):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in ('"', "'", "`"):
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append((args[start:index], offset + start, offset + index))
            start = index + 1
    parts.append((args[start:], offset + start, offset + len(args)))
    return parts


def _newplot_arguments(text):
    marker = "Plotly.newPlot("
    begin = text.find(marker)
    if begin < 0:
        return None
    open_paren = begin + len(marker) - 1
    close_paren = _scan(text, open_paren)
    if close_paren < 0:
        return None
    args = text[open_paren + 1:close_paren]
    return _split_arguments(args, open_paren + 1)


def _plain(text):
    text = re.sub(r"<br\s*/?>", " ", str(text))
    return re.sub(r"<[^>]*>", "", text).strip()


def _is_source(annotation):
    text = _plain(annotation.get("text", "")).lower()
    return text.startswith("quelle:") or text.startswith("source:")


def _is_signature(annotation):
    return _plain(annotation.get("text", "")) == "T.H."


def _paper_y(pixels_from_top, margin_top, plot_height):
    return 1.0 + (margin_top - pixels_from_top) / float(plot_height)


def _is_numeric_label(value):
    return bool(re.fullmatch(r"-?\d+(?:[.,]\d+)?", str(value).strip()))


def _normalize_axes(layout, data):
    for key, axis in layout.items():
        if not key.startswith("xaxis") or not isinstance(axis, dict):
            continue
        if axis.get("type") is not None:
            continue
        labels = axis.get("ticktext") or []
        if any(not _is_numeric_label(label) for label in labels):
            axis["type"] = "category"
    if isinstance(data, list) and isinstance(layout.get("xaxis"), dict):
        if layout["xaxis"].get("type") is None:
            for trace in data:
                if not isinstance(trace, dict):
                    continue
                sample = [value for value in (trace.get("x") or []) if value is not None][:5]
                if any(isinstance(value, str) for value in sample):
                    layout["xaxis"]["type"] = "category"
                    break


def _compact_json(value):
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )


def fix_html(path):
    """Normalisiert eine HTML-Datei.  Rueckgabe: True bei Veraenderung."""
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()

    if 'data-chart-template="standard"' in text:
        return False

    parts = _newplot_arguments(text)
    if parts is None or len(parts) < 3:
        return False
    try:
        layout = json.loads(parts[2][0])
        data = json.loads(parts[1][0])
    except (ValueError, TypeError):
        return False

    changed = False
    annotations = layout.get("annotations")
    source_text = ""
    signature_text = "T.H."
    if isinstance(annotations, list):
        for annotation in annotations:
            if not isinstance(annotation, dict):
                continue
            if _is_source(annotation) and not source_text:
                source_text = _plain(annotation.get("text", ""))
            elif _is_signature(annotation):
                signature_text = _plain(annotation.get("text", "")) or signature_text
        if source_text:
            for annotation in annotations:
                if isinstance(annotation, dict) and (_is_source(annotation) or _is_signature(annotation)):
                    if annotation.get("text") != "" or annotation.get("visible") is not False:
                        annotation["text"] = ""
                        annotation["visible"] = False
                        changed = True

    margin = layout.get("margin")
    if not isinstance(margin, dict):
        margin = {}
        layout["margin"] = margin
    height = layout.get("height") or 465
    plot_height = max(120.0, float(height) - HTML_MARGIN_TOP - HTML_MARGIN_BOTTOM)
    title_y = _paper_y(HTML_TITLE_TOP_PAD, HTML_MARGIN_TOP, plot_height)
    legend_y = _paper_y(HTML_LEGEND_TOP_PAD, HTML_MARGIN_TOP, plot_height)

    for key, value in (("t", HTML_MARGIN_TOP), ("b", HTML_MARGIN_BOTTOM)):
        if margin.get(key) != value:
            margin[key] = value
            changed = True

    title = layout.get("title")
    if isinstance(title, dict):
        if title.get("y") != title_y:
            title["y"] = title_y
            changed = True
        if title.get("yanchor") != "top":
            title["yanchor"] = "top"
            changed = True
    if isinstance(annotations, list):
        for annotation in annotations:
            if not isinstance(annotation, dict):
                continue
            if (
                annotation.get("yref") == "paper"
                and isinstance(annotation.get("y"), (int, float))
                and annotation["y"] >= 1.0
                and "<b>" in str(annotation.get("text", ""))
            ):
                if annotation["y"] != title_y:
                    annotation["y"] = title_y
                    changed = True
                if annotation.get("yanchor") != "top":
                    annotation["yanchor"] = "top"
                    changed = True

    legend = layout.get("legend")
    if isinstance(legend, dict):
        desired = {
            "orientation": "h", "y": legend_y,
            "xanchor": "left", "yanchor": "top",
        }
        for key, value in desired.items():
            if legend.get(key) != value:
                legend[key] = value
                changed = True

    before_axes = json.dumps(layout, sort_keys=True, default=str)
    _normalize_axes(layout, data)
    if json.dumps(layout, sort_keys=True, default=str) != before_axes:
        changed = True

    new_layout = _compact_json(layout)
    if parts[2][0] != new_layout:
        text = text[:parts[2][1]] + new_layout + text[parts[2][2]:]
        changed = True

    if source_text and 'class="chart-footer"' not in text:
        div_match = re.search(r'<div id="[^"]+" class="plotly-graph-div"[^>]*></div>', text)
        if div_match:
            footer = (
                '<div class="chart-footer">'
                f'<span class="chart-source">{html_lib.escape(source_text)}</span>'
                f'<span class="chart-signature">{html_lib.escape(signature_text)}</span>'
                '</div>'
            )
            insert_at = div_match.end()
            text = text[:insert_at] + footer + text[insert_at:]
            changed = True

    if "chart-footer{" not in text:
        if "</head>" in text:
            text = text.replace("</head>", FOOTER_CSS + "</head>", 1)
        else:
            text = FOOTER_CSS + text
        changed = True
    if 'style="margin:0;padding:0;overflow:hidden;"' in text:
        text = text.replace(
            'style="margin:0;padding:0;overflow:hidden;"',
            'style="margin:0;padding:0;overflow:visible;"', 1,
        )
        changed = True

    if changed:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    return changed


def fix_all_charts(root=None):
    """Zentrale Nachbearbeitung aller HTML-Grafiken unter ``static/``."""
    root = os.path.abspath(root or os.path.join(os.path.dirname(__file__), ".."))
    pattern = os.path.join(root, "static", "**", "*.html")
    paths = sorted(glob.glob(pattern, recursive=True))
    updated = sum(1 for path in paths if fix_html(path))
    print(f"[chart-layout] {updated}/{len(paths)} HTML-Dateien normalisiert.")
    return updated


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else None
    fix_all_charts(target)
