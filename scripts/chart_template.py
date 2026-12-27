"""Zentrales, unveraenderliches Layout-System fuer alle Charts (HTML und PNG).

Die beiden einzigen oeffentlichen Einstiegspunkte sind ``save_standard_html``
und ``save_standard_png``.  Sie erzeugen exakt dieselbe vierzonige Architektur:

    1. linksbuendiger Haupttitel (h3) + Untertitel (p) ausserhalb Plotly
    2. horizontale Legende oberhalb des Plots (y=1.02, yanchor=bottom)
    3. Plot (kategoriale Achse fuer Text-/Zeitlabels, numerische Achse linear)
    4. schlanke Fusszeile (Quelle | Stand links, T.H. rechts)

Das HTML meldet seine Gesamthoehe per ResizeObserver + postMessage an das
Elternfenster; der Hugo-Shortcode hoert darauf und setzt die Iframe-Hoehe
exakt - ohne Scrollbalken auf Desktop und Smartphone.
"""

import datetime
import html as html_lib
import math
import numbers
import os
import re
import textwrap

import matplotlib.pyplot as plt
import plotly.graph_objects as go
from matplotlib.ticker import FuncFormatter
from matplotlib.table import Table

from chart_style import (
    PNG_AXES_TOP_MAX,
    PNG_AXES_TOP_MIN,
    PNG_BOTTOM,
    PNG_FIG_HEIGHT_IN,
    PNG_LEGEND_FIG_Y,
    PNG_LEGEND_FONTSIZE,
    PNG_LEFT,
    PNG_RIGHT,
    PNG_SUBTITLE_FONTSIZE,
    PNG_TITLE_FONTSIZE,
    PNG_TITLE_Y,
    add_png_footer,
    legend_kwargs,
    png_axes_top,
    png_subtitle_top,
)

MARKER = 'data-chart-template="standard"'

CHART_CSS = (
    "<style>"
    ".chart-shell{width:100%;box-sizing:border-box;overflow:hidden;"
    "font-family:Arial,'DejaVu Sans',sans-serif;}"
    ".chart-header{margin:0;padding:2px 4px 0 0;text-align:left;line-height:1.25;}"
    ".chart-header h3{margin:0;color:#0F172A;font-size:15px;font-weight:700;}"
    ".chart-header p{margin:3px 0 0;color:#475569;font-size:11.5px;}"
    ".chart-shell .plotly-graph-div{width:100%!important;}"
    ".chart-footer{display:flex;justify-content:space-between;align-items:center;"
    "gap:12px;box-sizing:border-box;padding:2px 4px 4px 0;color:#64748B;"
    "font-size:10px;line-height:1.25;}"
    ".chart-footer .chart-source{min-width:0;}"
    ".chart-footer .chart-signature{color:#94A3B8;font-size:10.5px;white-space:nowrap;}"
    "</style>"
)

CHART_JS = r"""
(function() {
  var gd = document.getElementById("{plot_id}");
  if (!gd) return;
  var shell = gd.closest(".chart-shell") || gd.parentElement;
  var lastHeight = 0;
  var mobileMode = null;
  var originalNames = null;

  function report() {
    if (!shell) return;
    document.documentElement.style.overflow = "hidden";
    document.body.style.overflow = "hidden";
    var height = Math.max(1, Math.ceil(shell.getBoundingClientRect().height));
    if (height === lastHeight) return;
    lastHeight = height;
    if (window.frameElement) window.frameElement.style.height = height + "px";
    try {
      window.parent.postMessage({ type: "chart-resize", height: height }, "*");
    } catch (e) {}
  }

  function wrapName(name, maxChars) {
    var words = String(name).split(/\s+/).filter(Boolean);
    var lines = [];
    var current = "";
    words.forEach(function(word) {
      while (word.length > maxChars) {
        if (current) { lines.push(current); current = ""; }
        lines.push(word.slice(0, maxChars));
        word = word.slice(maxChars);
      }
      if (!current) current = word;
      else if ((current + " " + word).length <= maxChars) current += " " + word;
      else { lines.push(current); current = word; }
    });
    if (current) lines.push(current);
    return lines.join("<br>");
  }

  function fit() {
    var mobile = window.innerWidth < 680;
    if (mobile === mobileMode) { report(); return; }
    mobileMode = mobile;
    if (gd.data && gd.data.length) {
      if (originalNames === null) {
        originalNames = gd.data.map(function(trace) { return trace.name; });
      }
      var maxChars = mobile ? Math.max(16, Math.floor((window.innerWidth - 60) / 7)) : 0;
      var names = originalNames.map(function(name) {
        if (!mobile || typeof name !== "string" || name.length <= maxChars) return name;
        return wrapName(name, maxChars);
      });
      Plotly.restyle(gd, { "name": names }).then(function() { lastHeight = 0; report(); });
    }
    report();
  }

  if (window.ResizeObserver && shell) {
    new ResizeObserver(function() { report(); }).observe(shell);
  }
  window.addEventListener("load", function() { lastHeight = 0; report(); });
  window.addEventListener("resize", fit);
  gd.on("plotly_afterplot", function() { window.setTimeout(report, 0); });
  fit();
  report();
})();
"""

RESPONSIVE_XAXIS_JS = r"""
(function() {
  var MIN_GAP = 10;
  var MAX_TICKS = 8;
  var MOBILE_BREAKPOINT = 680;
  var JAN_RE = /^Jan/;

  function isNumericX(gd) {
    var axis = gd && gd._fullLayout && gd._fullLayout.xaxis;
    return !!(axis && axis.type === "linear" && (!axis.ticktext || !axis.ticktext.length));
  }

  function thin(gd) {
    if (!gd || !gd._fullLayout) return;
    var layer = gd.querySelector('.xaxislayer-above, .xaxislayer') || gd;
    if (!layer) return;
    var ticks = Array.prototype.slice.call(layer.querySelectorAll('.xtick text, text.xtick'));
    if (!ticks.length) return;
    ticks.forEach(function(t) { t.style.visibility = 'visible'; });
    if (window.innerWidth >= MOBILE_BREAKPOINT) return;
    if (isNumericX(gd)) return;
    var rects = ticks.map(function(t) { return t.getBoundingClientRect(); });
    var labels = ticks.map(function(t) { return (t.textContent || '').trim(); });
    var keep = {};
    var januaries = [];
    labels.forEach(function(label, index) { if (JAN_RE.test(label)) januaries.push(index); });
    if (januaries.length >= 2) {
      var yearStep = Math.ceil(januaries.length / MAX_TICKS);
      for (var y = 0; y < januaries.length; y += yearStep) keep[januaries[y]] = true;
      if (januaries.length % yearStep !== 0) keep[januaries[januaries.length - 1]] = true;
    } else {
      var step = Math.max(1, Math.ceil(ticks.length / (window.innerWidth <= 480 ? 4 : MAX_TICKS)));
      for (var i = 0; i < ticks.length; i += step) keep[i] = true;
      keep[ticks.length - 1] = true;
    }
    var lastRight = -Infinity;
    ticks.forEach(function(t, index) {
      if (!keep[index] || rects[index].left < lastRight + (window.innerWidth <= 480 ? 16 : MIN_GAP)) {
        t.style.visibility = 'hidden';
      } else {
        lastRight = rects[index].right;
      }
    });
  }

  function install(gd) {
    if (!gd || gd._xAxisSpacingGuard) return;
    gd._xAxisSpacingGuard = true;
    gd.on('plotly_afterplot', function() { window.setTimeout(function() { thin(gd); }, 0); });
    window.addEventListener('resize', function() { thin(gd); });
    thin(gd);
  }

  function bootstrap() {
    Array.prototype.forEach.call(document.querySelectorAll('.js-plotly-plot'), install);
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootstrap);
  } else {
    bootstrap();
  }
  window.PlotlyXAxisSpacingGuard = bootstrap;
})();
"""

FOOTER_RE = re.compile(r"^(quelle|source)\s*:", re.IGNORECASE)


def _plain(text):
    return re.sub(r"<[^>]*>", "", str(text or "")).strip()


def _is_footer_annotation(annotation):
    value = annotation.get("text", "") if isinstance(annotation, dict) else getattr(annotation, "text", "")
    value = _plain(value)
    return any(token in value.casefold() for token in ("quelle:", "source:", "t.h."))


def _without_line_style_note(text):
    return re.sub(
        r"\s*\((?:gestrichelt|gepunktet|dashed|dotted)\)",
        "",
        str(text or ""),
        flags=re.IGNORECASE,
    )


def _plotly_yaxis_format(figure, axis_name):
    axis = getattr(figure.layout, axis_name)
    axis_range = axis.range
    values = []
    axis_ref = "y" + axis_name[5:]
    for trace in figure.data:
        if (getattr(trace, "yaxis", None) or "y") != axis_ref:
            continue
        trace_values = getattr(trace, "y", None)
        if trace_values is None:
            continue
        for value in trace_values:
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(number):
                values.append(number)
    if axis_range and len(axis_range) == 2:
        try:
            span = abs(float(axis_range[1]) - float(axis_range[0]))
        except (TypeError, ValueError):
            span = max(values) - min(values) if values else math.inf
    else:
        span = max(values) - min(values) if values else math.inf
    axis.tickformat = ".1f" if span < 5 else ".0f"


def _short_calendar_ticks(figure):
    axis = figure.layout.xaxis
    labels = list(axis.ticktext or axis.tickvals or [])
    if not labels:
        return
    year_pattern = re.compile(r"^(?:19|20)\d{2}$")
    quarter_pattern = re.compile(
        r"^(?:(?:[1-4]\.\s*Q|Q[1-4])\s*(?:19|20)?\d{2}|(?:19|20)\d{2}[- ]Q[1-4])$",
        re.IGNORECASE,
    )
    years = []
    for label in labels:
        text = str(label).strip()
        match = re.search(r"\b(?:19|20)\d{2}\b", text)
        if match:
            years.append(int(match.group(0)))
        elif year_pattern.fullmatch(text):
            years.append(int(text))
        elif text and not quarter_pattern.fullmatch(text):
            return
    has_quarter_labels = any(quarter_pattern.fullmatch(str(label).strip()) for label in labels)
    if has_quarter_labels and len(set(years)) >= 2 and max(years) - min(years) > 10:
        figure.update_xaxes(tickangle=-45)
    elif len(set(years)) >= 2 and max(years) - min(years) <= 10:
        figure.update_xaxes(tickangle=0)


_VALUE_LABEL_RE = re.compile(
    r"^[+-]?(?:\d{1,3}(?:[.,\s]\d{3})+|\d+)(?:[.,]\d+)?$"
)


def _remove_value_labels(fig):
    for axis in fig.axes:
        for artist in list(axis.texts):
            text = artist.get_text().strip()
            if _VALUE_LABEL_RE.fullmatch(text):
                artist.remove()


def format_plotly_yaxes(figure):
    axis_names = {"yaxis"}
    axis_names.update(
        "yaxis" + (trace.yaxis or "y")[1:]
        for trace in figure.data
        if hasattr(trace, "yaxis")
    )
    axis_names.update(
        axis_name for axis_name in figure.layout.to_plotly_json()
        if axis_name == "yaxis" or re.fullmatch(r"yaxis\d+", axis_name)
    )
    for axis_name in axis_names:
        _plotly_yaxis_format(figure, axis_name)


def _remove_embedded_tables(fig):
    for axis in list(fig.axes):
        tables = [artist for artist in axis.get_children() if isinstance(artist, Table)]
        if not tables:
            continue
        for table in tables:
            table.remove()
        if not (axis.lines or axis.patches or axis.collections or axis.images or axis.has_data()):
            axis.remove()


def _source_prefix(source_text):
    source = str(source_text or "").strip()
    source = re.sub(
        r"\s*\|\s*(?:stand|as of)\s*:\s*\|\s*",
        " | ",
        source,
        flags=re.IGNORECASE,
    )
    source = re.sub(
        r"\s*\|\s*(?:stand|as of)\s*:\s*$",
        "",
        source,
        flags=re.IGNORECASE,
    )
    source = re.split(r"\s*\|\s*(?:stand|as of)\s*:", source, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    source = re.sub(r"^(quelle|source)\s*:\s*", "", source, flags=re.IGNORECASE)
    return f"Quelle: {source}"


def _recession_source_text(source_text, labels, is_english=False, has_recession_bands=False):
    has_recession_legend = any(
        re.search(r"(?:SVR|Rezession|Recession|Schwäche|weakness)", str(label), re.IGNORECASE)
        for label in labels
    )
    if not has_recession_legend and not has_recession_bands:
        return source_text
    if re.search(r"(?:Konjunkturschattierungen|Business-cycle shading)", str(source_text), re.IGNORECASE):
        return source_text
    citation = (
        "Business-cycle shading: Federal Statistical Office (Destatis), German Council of Economic Experts (SVR), Deutsche Bundesbank (BBK)"
        if is_english else
        "Konjunkturschattierungen: Statistisches Bundesamt (Destatis), Sachverständigenrat (SVR), Deutsche Bundesbank (BBK)"
    )
    source = re.split(
        r"\s*\|\s*(?:stand|as of)\s*:", str(source_text or ""),
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0].strip()
    return f"{source} | {citation}"


def _source_line(source_text, stand_date):
    return f"{_source_prefix(source_text)} | Stand: {stand_date}"


def _legend_items(fig):
    items = []
    for trace in fig.data:
        if trace.showlegend is False:
            continue
        name = _without_line_style_note(trace.name).strip()
        if not name:
            continue
        if trace.type == "bar":
            color = trace.marker.color if trace.marker else "#1B3A6B"
            dash = "solid"
        else:
            color = trace.line.color if trace.line else "#1B3A6B"
            dash = {"dash": "dashed", "dot": "dotted", "dashdot": "dotted"}.get(trace.line.dash, "solid")
        items.append({"name": name, "color": color or "#1B3A6B", "dash": dash})
    return items


def _header_html(title, subtitle):
    return (
        '<div class="chart-header">'
        f"<h3>{html_lib.escape(str(title))}</h3>"
        f"<p>{html_lib.escape(str(subtitle))}</p>"
        "</div>"
    )


def _footer_html(source_text, stand_date):
    return (
        '<div class="chart-footer">'
        f'<span class="chart-source">{html_lib.escape(_source_line(source_text, stand_date))}</span>'
        '<span class="chart-signature">T.H.</span>'
        "</div>"
    )


def _legend_columns(count):
    if count <= 4:
        return 2
    if count <= 9:
        return 3
    return 4


_TIME_STRING_RE = re.compile(r"^\d{4}-\d{2}(?:-\d{2})?(?:[T ]\d{2}:\d{2}(?::\d{2})?)?$")


def _is_time_value(value):
    if isinstance(value, (datetime.datetime, datetime.date)):
        return True
    if type(value).__name__ in ("datetime64", "NaTType"):
        return True
    return isinstance(value, str) and bool(_TIME_STRING_RE.match(value.strip()))


def save_standard_html(fig, output_path, title, subtitle, source_text, stand_date):
    """Schreibt eine Plotly-Grafik im verbindlichen Standard-Layout.

    Titel und Untertitel stehen als echte HTML-Bloecke oberhalb des Plotly-
    Containers.  Die Legende liegt horizontal ueber dem Plot, die Fusszeile
    direkt darunter.  Die Gesamthoehe wird via ResizeObserver/postMessage
    an das Elternfenster gemeldet.
    """
    figure = go.Figure(fig)
    title = _without_line_style_note(title)
    subtitle = _without_line_style_note(subtitle)
    for trace in figure.data:
        if trace.name:
            trace.name = _without_line_style_note(trace.name)
    source_text = _recession_source_text(
        source_text,
        [trace.name for trace in figure.data if trace.name],
        is_english="_en" in os.path.basename(output_path).lower(),
        has_recession_bands=(
            any(
                color in str(shape.fillcolor).lower().replace(" ", "")
                for shape in figure.layout.shapes or []
                for color in ("203,213,225", "#cbd5e1")
            )
            and any(
                color in str(shape.fillcolor).lower().replace(" ", "")
                for shape in figure.layout.shapes or []
                for color in ("147,197,253", "#93c5fd")
            )
        ),
    )
    items = _legend_items(figure)
    columns = _legend_columns(len(items))
    rows = max(1, int(math.ceil(len(items) / float(columns)))) if items else 1
    has_axis_top = any(getattr(a, "y", None) == 1.005 for a in (figure.layout.annotations or []))
    margin_top = 4 + rows * 18 + (46 if has_axis_top else 0)
    margin_bottom = 64
    plot_height = 360

    annotations = [
        annotation
        for annotation in (figure.layout.annotations or [])
        if not _is_footer_annotation(annotation)
    ]
    figure.layout.annotations = annotations
    layout = {
        "title": None,
        "legend": {
            "orientation": "h",
            "x": 0.0,
            "y": 1.16 if has_axis_top else 1.02,
            "xanchor": "left",
            "yanchor": "bottom",
            "bgcolor": "rgba(255,255,255,0)",
            "font": {"size": 10.0, "color": "#1E293B"},
        },
        "margin": {"l": 48, "r": 20, "t": margin_top, "b": margin_bottom},
        "height": margin_top + plot_height + margin_bottom,
    }
    figure.update_layout(**layout)
    format_plotly_yaxes(figure)
    xaxis_type = figure.layout.xaxis.type
    has_numeric_x = False
    has_time_x = False
    for trace in figure.data:
        trace_x = getattr(trace, "x", None)
        if trace_x is None:
            continue
        for value in trace_x:
            if _is_time_value(value):
                has_time_x = True
            elif isinstance(value, numbers.Real) and not isinstance(value, bool):
                has_numeric_x = True
    if has_numeric_x:
        figure.update_xaxes(type="linear", autorange=True)
    elif has_time_x or xaxis_type == "date":
        figure.update_xaxes(
            type="date", tickformat="%Y", dtick="M12", autorange=True,
        )
    elif xaxis_type in ("linear", "log"):
        figure.update_xaxes(autorange=True)
    else:
        figure.update_xaxes(type="category", autorange=True)
    _short_calendar_ticks(figure)

    figure.write_html(
        output_path,
        include_plotlyjs="cdn",
        config={"displayModeBar": False, "responsive": True},
        post_script=[CHART_JS, RESPONSIVE_XAXIS_JS],
    )

    with open(output_path, "r", encoding="utf-8") as handle:
        text = handle.read()

    pattern = re.compile(r'(<div id="[^"]+" class="plotly-graph-div"[^>]*></div>)')
    match = pattern.search(text)
    if match:
        shell = (
            f'<div class="chart-shell" {MARKER}>'
            + _header_html(title, subtitle)
            + match.group(1)
            + _footer_html(source_text, stand_date)
            + "</div>"
        )
        text = text[: match.start()] + shell + text[match.end() :]

    if CHART_CSS not in text:
        if "</head>" in text:
            text = text.replace("</head>", CHART_CSS + "</head>", 1)
        else:
            text = CHART_CSS + text
    text = text.replace("<body>", '<body style="margin:0;padding:0;overflow:hidden;">', 1)
    text = "\n".join(line.rstrip() for line in text.splitlines()) + "\n"

    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(f"[OK] {os.path.basename(output_path)}")


def _wrap_png_source(src):
    import textwrap
    parts = []
    for seg in str(src).split("\n"):
        parts.extend(textwrap.wrap(seg, width=102) or [""])
    return "\n".join(parts)

def save_standard_png(
    fig_or_ax,
    output_path,
    title,
    subtitle,
    source_text,
    stand_date,
    *,
    handles=None,
    legend=None,
    end_labels=None,
    end_label_options=None,
    left=None,
    right=None,
    dpi=300,
    preserve_tables=False,
):
    """Schreibt eine Matplotlib-Grafik in derselben vierzonigen Architektur.

    ``fig_or_ax`` darf eine Figure oder ein Axes-Objekt sein.  Optionen von
    ``legend`` werden an ``legend_kwargs`` weitergereicht, ``end_labels`` an
    ``place_end_labels`` (space="display": exakte Endpunkt-Hoehe, minimale
    Entzerrung nur bei Kollision, kein Leerraum rechts).
    """
    if hasattr(fig_or_ax, "savefig"):
        fig = fig_or_ax
        ax = fig.axes[0] if fig.axes else None
    else:
        ax = fig_or_ax
        fig = ax.figure

    if not preserve_tables:
        _remove_embedded_tables(fig)
    _remove_value_labels(fig)
    left = PNG_LEFT if left is None else left
    right = PNG_RIGHT if right is None else right
    figure_height = fig.get_size_inches()[1] or PNG_FIG_HEIGHT_IN
    title_width = max(48, int(fig.get_size_inches()[0] * 10))
    title = _without_line_style_note(title)
    subtitle = _without_line_style_note(subtitle)
    title_lines = textwrap.wrap(str(title), width=title_width, break_long_words=False) or [str(title)]
    subtitle_lines = textwrap.wrap(str(subtitle), width=title_width + 24, break_long_words=False) or [str(subtitle)]

    legend_options = dict(legend or {})
    ncol = int(legend_options.pop("ncol", 2))
    fontsize = legend_options.pop("fontsize", PNG_LEGEND_FONTSIZE)
    if handles is None and ax is not None:
        handles, labels = ax.get_legend_handles_labels()
    else:
        handles = list(handles or [])
        labels = legend_options.pop("labels", None)
    handle_count = len(handles)
    if handle_count == 3 and ncol == 2:
        ncol = 3
    if handles and ax is not None:
        source_text = _recession_source_text(
            source_text,
            [handle.get_label() for handle in handles],
            is_english="_en" in os.path.basename(output_path).lower(),
        )
    if source_text:
        source_text = "\n".join(
            line
            for seg in str(source_text).splitlines()
            for line in (__import__("textwrap").wrap(seg, width=88, break_long_words=False) or [""])
        )

    sub_top = png_subtitle_top(len(title_lines), figure_height)
    axes_top = png_axes_top(
        len(title_lines), len(subtitle_lines), handle_count,
        ncol=ncol, fig_height_in=figure_height,
    )
    axes_top = min(PNG_AXES_TOP_MAX, max(PNG_AXES_TOP_MIN, axes_top))
    fig.subplots_adjust(left=left, right=right, top=axes_top, bottom=PNG_BOTTOM)

    fig.text(
        left, PNG_TITLE_Y, "\n".join(title_lines),
        fontsize=PNG_TITLE_FONTSIZE, fontweight="bold", color="#0F172A", va="top",
    )
    fig.text(
        left, sub_top, "\n".join(subtitle_lines),
        fontsize=PNG_SUBTITLE_FONTSIZE, color="#475569", va="top",
    )

    if handle_count and ax is not None:
        kwargs = legend_kwargs(ncol=ncol, fontsize=fontsize, **legend_options)
        kwargs["loc"] = "upper left"
        kwargs["bbox_to_anchor"] = (left, PNG_LEGEND_FIG_Y - 0.034 * max(0, len(subtitle_lines) - 1))
        kwargs["bbox_transform"] = fig.transFigure
        if labels is not None:
            ax.legend(handles, labels, **kwargs)
        else:
            ax.legend(handles=handles, **kwargs)
        legend_artist = ax.get_legend()
        if legend_artist is not None:
            for label in legend_artist.get_texts():
                label.set_text(_without_line_style_note(label.get_text()))

    for axis in fig.axes:
        span = abs(axis.get_ylim()[1] - axis.get_ylim()[0])
        decimals = 1 if span < 5 else 0
        axis.yaxis.set_major_formatter(
            FuncFormatter(lambda value, _position, digits=decimals: f"{value:.{digits}f}")
        )

    add_png_footer(
        fig,
        f"{_source_prefix(source_text)} | Stand: ",
        stand_date,
        left=left,
        right=right,
    )
    fig.savefig(output_path, dpi=dpi)
    plt.close(fig)
    print(f"[OK] {os.path.basename(output_path)}")


def save_standard_table_png(
    df,
    output_path,
    title,
    subtitle,
    source_text,
    stand_date,
    *,
    fontsize=8.0,
    dpi=300,
):
    source_text = re.sub(r'\s*\|\s*(?:Konjunkturschattierungen|Business-cycle shading):.*$', '', str(source_text))
    """Schreibt eine eigenstaendige, gestochen scharfe Tabelle im Standard-Design.

    Vier Zonen wie bei ``save_standard_png``: Titel, Untertitel, Zebrastreifen-
    Tabelle und Fusszeile mit Quelle/Stand und T.H.  Die Tabelle liegt als
    eigenes Axes-Objekt in fester Position, damit die Zonen nicht kollidieren.
    """
    columns = [str(column) for column in df.columns]
    cell_text = []
    for row in df.itertuples(index=False, name=None):
        cell_text.append([
            "" if value is None or (isinstance(value, float) and math.isnan(value)) else str(value)
            for value in row
        ])
    row_count = len(cell_text)
    column_count = len(columns)
    char_width = fontsize * 0.52 / 72
    longest_label = max((len(row[0]) for row in cell_text if row), default=0)
    first_column_width = max(2.6, min(5.8, 0.45 + min(longest_label, 52) * char_width))
    wrap_width = max(28, min(52, int((first_column_width - 0.35) / char_width)))
    for row in cell_text:
        if row:
            row[0] = textwrap.fill(row[0], width=wrap_width, break_long_words=True)

    column_widths = [first_column_width]
    for column in range(1, column_count):
        longest_value = max(
            [len(columns[column])]
            + [len(row[column]) for row in cell_text if len(row) > column]
        )
        column_widths.append(max(0.85, min(1.65, 0.35 + longest_value * char_width)))

    total_width = sum(column_widths)
    width = max(9.0, total_width / (PNG_RIGHT - PNG_LEFT))
    row_lines = [
        max(1, cell_text_row[0].count("\n") + 1) if cell_text_row else 1
        for cell_text_row in cell_text
    ]
    height = max(
        3.4,
        PNG_BOTTOM + 0.84 + (1 + sum(row_lines)) * 0.24,
    )

    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes(
        [PNG_LEFT, PNG_BOTTOM + 0.03, PNG_RIGHT - PNG_LEFT, 0.80 - PNG_BOTTOM]
    )
    ax.axis("off")
    table = ax.table(
        cellText=cell_text,
        colLabels=columns,
        cellLoc="left",
        colLoc="left",
        loc="upper left",
        bbox=[0, 0, 1, 1],
        colWidths=[column_width / total_width for column_width in column_widths],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(fontsize)
    row_heights = [1] + row_lines
    for (row, column), cell in table.get_celld().items():
        cell.set_height(row_heights[row])
        cell.set_edgecolor("#E2E8F0")
        cell.set_linewidth(0.5)
        cell.get_text().set_wrap(True)
        if row == 0:
            cell.set_facecolor("#1E3A8A")
            cell.set_text_props(color="white", weight="bold", fontsize=fontsize)
        else:
            cell.set_facecolor("#F8FAFC" if row % 2 == 0 else "white")
            cell.set_text_props(color="#1E293B", fontsize=fontsize)

    save_standard_png(
        fig, output_path, title, subtitle, source_text, stand_date,
        dpi=dpi, preserve_tables=True,
    )
