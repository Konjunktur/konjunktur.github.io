"""Zentraler Grafik- und Abstands-Standard für alle Rubriken (DE/EN).

Einzige Quelle für Layout-Konstanten, Header-/Abstandsgeometrie und die
Endwert-Entzerrung.  ``chart_layout`` re-exportiert dieses Modul aus
Kompatibilitätsgründen; alle Chart-Skripte importieren direkt von hier.
"""

import math
import re

MONTHS_SHORT = {
    "de": ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
}

# Verbindliche, streng getrennte vertikale Zonen fuer alle PNG-Grafiken.
# Haupttitel -> Untertitel -> horizontale Legende (ausserhalb des Plots)
# -> Plot-Fenster -> Fusszeile.  Keine Zone darf in die andere hineinragen.
PNG_LEFT = 0.09
PNG_RIGHT = 0.95
PNG_TOP = 0.79
PNG_BOTTOM = 0.14
PNG_TITLE_Y = 0.965
PNG_SUBTITLE_Y = 0.922
PNG_LEGEND_FIG_Y = 0.892
FOOTER_Y = 0.025
PNG_FOOTER_Y = FOOTER_Y

# Zentrale HTML-Geometrie (wird von fix_chart_layout.py auf alle HTML-Dateien
# angewandt): feste Abstaende zwischen Titeln, Legende und Plotrand.
HTML_MARGIN_TOP = 148
HTML_TITLE_TOP_PAD = 18
HTML_LEGEND_TOP_PAD = 84
HTML_MARGIN_BOTTOM = 72
HTML_FOOTER_HEIGHT = 22
HTML_FOOTER_Y = -0.16
LEGEND_ANCHOR = (-0.01, 1.02)

LEGEND_STYLE = dict(
    loc="lower left",
    bbox_to_anchor=LEGEND_ANCHOR,
    frameon=False,
    borderaxespad=0.0,
    labelspacing=0.25,
    handlelength=1.4,
)

# Schriftgroessen und historische Kompatibilitaetskonstanten.  Die Geometrie
# selbst liegt ausschliesslich in den Zonen-Konstanten oben.
PNG_TITLE_FONTSIZE = 10.6
PNG_SUBTITLE_FONTSIZE = 7.8
PNG_SUBTITLE_TOP_CAP = PNG_SUBTITLE_Y
PNG_TITLE_GAP = 0.012
PNG_HEADER_GAP = 0.012
PNG_LEGEND_FONTSIZE = 7.4
PNG_LEGEND_ROW_FACTOR = 1.25
PNG_AXES_TOP_MIN = 0.58
PNG_AXES_TOP_MAX = PNG_TOP
PNG_FIG_HEIGHT_IN = 5.2

HTML_TITLE_Y = 0.97
HTML_LEGEND_Y = 1.01


def lang_key(lang):
    return "en" if str(lang).lower().startswith("en") else "de"


def compact_period_label(period, lang="de"):
    text = str(period).strip()
    language = lang_key(lang)
    names = MONTHS_SHORT[language]
    match = re.fullmatch(r"(\d{4})-(\d{2})", text)
    if match:
        return f"{names[int(match.group(2)) - 1]} {match.group(1)[2:]}"
    match = re.fullmatch(r"(\d{4})-?Q([1-4])", text, flags=re.IGNORECASE)
    if not match:
        match = re.fullmatch(r"(\d{4})\s+(I{1,3}|IV)", text)
        if match:
            roman = {"I": "1", "II": "2", "III": "3", "IV": "4"}[match.group(2)]
            text = f"{match.group(1)}-Q{roman}"
            match = re.fullmatch(r"(\d{4})-Q([1-4])", text)
    if match:
        quarter, short_year = match.group(2), match.group(1)[2:]
        return f"{quarter}. Q {short_year}" if language == "de" else f"Q{quarter} {short_year}"
    return text


def compact_period_labels(periods, lang="de"):
    return [compact_period_label(period, lang) for period in periods]


def month_tick_positions(periods, months=(1, 5, 9)):
    positions = [
        index
        for index, period in enumerate(periods)
        if int(str(period)[5:7]) in months and str(period)[4:5] == "-"
    ]
    if len(positions) < 2:
        positions = list(range(0, len(periods), 4))
    return positions or [0]


def mobile_tick_positions(positions, max_ticks=6):
    if len(positions) <= max_ticks:
        step = 2
    else:
        step = 3
    step = max(2, min(3, step))
    return positions[::step] or [positions[0]]


def fmt_num_1(value, use_comma):
    if value is None:
        return ""
    number = float(value)
    if number != number:
        return ""
    text = f"{number:.1f}"
    return text.replace(".", ",") if use_comma else text


def fmt_r2(value, use_comma):
    text = f"{float(value):.4f}"
    return text.replace(".", ",") if use_comma else text


def add_png_footer(fig, source_text, now_str, left=PNG_LEFT, right=PNG_RIGHT):
    fig.text(left, FOOTER_Y, f"{source_text}{now_str}", fontsize=7.0, color="#64748B")
    fig.text(right, FOOTER_Y, "T.H.", fontsize=8.0, color="#94A3B8", ha="right")


def apply_standard_layout(fig, ax=None, *, title=None, subtitle=None,
                          source=None, now="", handles=None, legend=None,
                          end_labels=None, end_label_options=None,
                          left=None, right=None, title_fontsize=None,
                          subtitle_fontsize=None, adjust=True):
    """Einzige zentrale PNG-Layout-Schablone fuer alle Rubriken.

    Setzt die festen Zonen: Haupttitel (y=0.965), Untertitel (y=0.922),
    horizontale Legende ausserhalb des Plots (y=0.892, Figure-Koordinaten),
    Plot-Fenster (top=0.79, bottom=0.14), Fusszeile (Quelle links / T.H.
    rechts bei y=0.025) und entzerrt Endwert-Labels automatisch.

    ``legend`` ist ein Dict mit ``legend_kwargs``-Optionen (ncol, fontsize,
    columnspacing, ...).  ``handles=None`` bei angegebenem ``legend``
    uebernimmt die Handles automatisch aus ``ax``.  ``end_label_options``
    werden an ``place_end_labels`` weitergereicht.
    """
    left = PNG_LEFT if left is None else left
    right = PNG_RIGHT if right is None else right

    if adjust:
        fig.subplots_adjust(left=left, right=right, top=PNG_TOP, bottom=PNG_BOTTOM)

    if title is not None:
        fig.text(left, PNG_TITLE_Y, "\n".join(__import__("textwrap").wrap(str(title), 95)),
                 fontsize=title_fontsize or PNG_TITLE_FONTSIZE,
                 fontweight="bold", color="#0F172A", va="top")
    if subtitle is not None:
        fig.text(left, PNG_SUBTITLE_Y, "\n".join(__import__("textwrap").wrap(str(subtitle), 95)),
                 fontsize=subtitle_fontsize or PNG_SUBTITLE_FONTSIZE,
                 color="#475569", va="top")

    if legend is not None and ax is not None:
        opts = dict(legend)
        labels = opts.pop("labels", None)
        opts.pop("bbox_to_anchor", None)
        opts.pop("bbox_transform", None)
        ncol = opts.pop("ncol", 2)
        fontsize = opts.pop("fontsize", PNG_LEGEND_FONTSIZE)
        if handles is None:
            handles, auto_labels = ax.get_legend_handles_labels()
            if labels is None:
                labels = auto_labels
        if handles is not None and len(handles):
            kwargs = legend_kwargs(ncol=ncol, fontsize=fontsize, **opts)
            if len(fig.axes) > 2:
                # Mehrpanel-Grafiken: Legende gehoert zum jeweiligen Panel,
                # nicht zum Figure-Kopf (sonst ueberlagern sich alle Legenden).
                kwargs["loc"] = "lower left"
                kwargs["bbox_to_anchor"] = (-0.01, 1.02)
                kwargs.pop("bbox_transform", None)
            else:
                kwargs["loc"] = "upper left"
                kwargs["bbox_to_anchor"] = (left, PNG_LEGEND_FIG_Y)
                kwargs["bbox_transform"] = fig.transFigure
            if labels is not None:
                ax.legend(handles, labels, **kwargs)
            else:
                ax.legend(handles=handles, **kwargs)

    if end_labels and ax is not None:
        options = {"fig": fig}
        options.update(end_label_options or {})
        place_end_labels(ax, end_labels, **options)

    if source is not None:
        add_png_footer(fig, source, now, left=left, right=right)


def legend_kwargs(ncol=2, fontsize=PNG_LEGEND_FONTSIZE, **extra):
    kwargs = dict(LEGEND_STYLE, ncol=ncol, fontsize=fontsize)
    kwargs.update(extra)
    return kwargs


def png_subtitle_top(title_lines, fig_height_in=PNG_FIG_HEIGHT_IN):
    """Y-Position der Unterzeile direkt unter dem Haupttitel (ppp_cpi-Rhythmus)."""
    rows = title_lines if isinstance(title_lines, int) else len(title_lines)
    title_height = rows * PNG_TITLE_FONTSIZE * 1.18 / (72.0 * fig_height_in)
    return min(PNG_SUBTITLE_TOP_CAP, PNG_TITLE_Y - title_height - PNG_TITLE_GAP)


def png_legend_rows(handle_count, ncol=2):
    return max(1, int(math.ceil(handle_count / float(ncol))))


def png_axes_top(title_lines, subtitle_lines, handle_count, ncol=2, fig_height_in=PNG_FIG_HEIGHT_IN):
    """Oberer Plotrand, so dass Titel, Unterzeile und Legende collfrei darüber liegen."""
    png_pt = 1.0 / (72.0 * fig_height_in)
    sub_rows = subtitle_lines if isinstance(subtitle_lines, int) else len(subtitle_lines)
    sub_top = png_subtitle_top(title_lines, fig_height_in)
    sub_height = sub_rows * PNG_SUBTITLE_FONTSIZE * 1.18 * png_pt
    legend_height = (
        png_legend_rows(handle_count, ncol) * PNG_LEGEND_FONTSIZE * 1.18
        * PNG_LEGEND_ROW_FACTOR * png_pt
    )
    top = (sub_top - sub_height - PNG_HEADER_GAP - legend_height + 0.02 * PNG_BOTTOM) / 1.02
    return min(PNG_AXES_TOP_MAX, max(PNG_AXES_TOP_MIN, float(top)))


def _stack(preferred, min_gap):
    placed = [0.0] * len(preferred)
    previous = -math.inf
    for position in sorted(range(len(preferred)), key=lambda i: preferred[i]):
        placed[position] = max(preferred[position], previous + min_gap)
        previous = placed[position]
    return placed


def _clamp(placed, low, high):
    overflow = max(placed) - high
    if overflow > 0:
        shift = min(overflow, max(0.0, min(placed) - low))
        placed = [value - shift for value in placed]
    underflow = low - min(placed)
    if underflow > 0:
        shift = min(underflow, max(0.0, high - max(placed)))
        placed = [value + shift for value in placed]
    return placed


def place_end_labels(ax, labels, *, fig=None, space="display", strategy="stack",
                     min_gap=None, above=None, below=None, fontsize=7.0,
                     fontweight="bold", ha="center", va=None, bbox=None,
                     zorder=None, text_x=None, text_dx=0.0, scatter_size=None,
                     clamp=True, passes=6, xlim_extra=None):
    """Plaziert rechts stehende Endwerte im PNG und entzerrt Überlappungen.

    ``labels`` ist eine Folge von Dicts mit ``value``, ``color`` und ``text``;
    im display-Raum zusätzlich ``x`` und optional ``below``.  Es werden nur
    Text-/Punkt-Positionen gesetzt — Daten und Berechnungen bleiben unberührt.

    space="display"   Entzerrung in Pixeln (offset points), wie in ppp_cpi.png.
    space="data"/"stack"     Aufwärtsstapeln in Datenwerten mit Text rechts.
    space="data"/"symmetric" Symmetrisches Verschieben mit weißem Textfeld.
    """
    labels = list(labels)
    if not labels:
        return []

    if space == "display":
        dpi = float((fig or ax.figure).dpi)
        px_gap = (16.0 if min_gap is None else min_gap) * dpi / 72.0
        px_above = (12.0 if above is None else above) * dpi / 72.0
        px_below = (24.0 if below is None else below) * dpi / 72.0
        points = ax.transData.transform([(item["x"], item["value"]) for item in labels])
        preferred = [
            point[1] - px_below if item.get("below") else point[1] + px_above
            for item, point in zip(labels, points)
        ]
        placed = _stack(preferred, px_gap)
        if clamp:
            placed = _clamp(placed, ax.bbox.y0 + 4.0, ax.bbox.y1 - 4.0)
        extra = {}
        if bbox is not None:
            extra["bbox"] = bbox
        if zorder is not None:
            extra["zorder"] = zorder
        for item, point, label_y in zip(labels, points, placed):
            ax.annotate(
                item["text"],
                xy=(item["x"], item["value"]),
                xytext=(0, (label_y - point[1]) * 72.0 / dpi),
                textcoords="offset points",
                ha=ha,
                va=va or ("top" if item.get("below") else "bottom"),
                fontsize=fontsize,
                color=item["color"],
                fontweight=fontweight,
                **extra,
            )
        return placed

    ordered = sorted(labels, key=lambda item: float(item["value"]))
    values = [float(item["value"]) for item in ordered]
    y_limits = ax.get_ylim()
    gap = (y_limits[1] - y_limits[0]) * 0.05 if min_gap is None else min_gap
    extra = {}
    if zorder is not None:
        extra["zorder"] = zorder

    if strategy == "symmetric":
        text_y = list(values)
        for _ in range(passes):
            for index in range(1, len(text_y)):
                diff = text_y[index] - text_y[index - 1]
                if diff < gap:
                    shift = (gap - diff) / 2.0
                    text_y[index - 1] -= shift
                    text_y[index] += shift
        middle = sum(text_y) / float(len(text_y))
        box = bbox if bbox is not None else {
            "facecolor": "white", "alpha": 0.92, "edgecolor": "none", "pad": 1.2,
        }
        for item, orig_y, label_y in zip(ordered, values, text_y):
            upper = label_y >= middle
            ax.annotate(
                item["text"],
                xy=(item["x"], label_y),
                xytext=(5, 3 if upper else -3),
                textcoords="offset points",
                fontsize=fontsize,
                fontweight=fontweight,
                color=item["color"],
                ha=ha,
                va=va or ("bottom" if upper else "top"),
                bbox=box,
                **extra,
            )
        placed = text_y
    else:
        placed = []
        for value in values:
            placed.append(value if not placed else max(value, placed[-1] + gap))
        for item, value, label_y in zip(ordered, values, placed):
            if scatter_size is not None:
                ax.scatter([item["x"]], [value], color=item["color"], s=scatter_size, zorder=6)
            x_pos = text_x if text_x is not None else item["x"] + text_dx
            ax.text(
                x_pos, label_y, item["text"],
                fontsize=fontsize, fontweight=fontweight, color=item["color"],
                ha=ha, va=va or "center", **extra,
            )
    if xlim_extra is not None:
        current = ax.get_xlim()
        ax.set_xlim(current[0], max(current[1], max(item["x"] for item in ordered) + xlim_extra))
    return placed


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
    var layer = gd.querySelector('.xaxislayer-above');
    if (!layer) return;
    var ticks = Array.prototype.slice.call(layer.querySelectorAll('text.xtick'));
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
      var step = Math.max(1, Math.ceil(ticks.length / MAX_TICKS));
      for (var i = 0; i < ticks.length; i += step) keep[i] = true;
      keep[ticks.length - 1] = true;
    }
    var lastRight = -Infinity;
    ticks.forEach(function(t, index) {
      if (!keep[index] || rects[index].left < lastRight + MIN_GAP) {
        t.style.visibility = 'hidden';
      } else {
        lastRight = rects[index].right;
      }
    });
  }
  function wrapWords(text, maxChars) {
    var lines = [];
    String(text).replace(/<br\s*\/?>/gi, " ").split(/\s+/).filter(Boolean).forEach(function(word) {
      while (word.length > maxChars) {
        lines.push(word.slice(0, maxChars));
        word = word.slice(maxChars);
      }
      if (!lines.length || (lines[lines.length - 1] + " " + word).length > maxChars) lines.push(word);
      else lines[lines.length - 1] += " " + word;
    });
    return lines;
  }
  function splitTitle(text) {
    var match = String(text).match(/^(?:<b>([\s\S]*?)<\/b>)(?:<br\s*\/?>([\s\S]*))?$/i);
    if (!match) return { title: String(text).replace(/<[^>]*>/g, "").trim(), sub: "" };
    return {
      title: match[1].replace(/<br\s*\/?>/gi, " ").replace(/<[^>]*>/g, "").trim(),
      sub: (match[2] || "").replace(/<br\s*\/?>/gi, " ").replace(/<[^>]*>/g, "").trim()
    };
  }
  function mobileTitleHtml(text, width) {
    var parts = splitTitle(text);
    var titleChars = Math.max(14, Math.floor((width - 44) / 7.2));
    var titleLines = wrapWords(parts.title, titleChars);
    var subLines = parts.sub ? wrapWords(parts.sub, Math.max(22, titleChars + 8)) : [];
    var html = "<b>" + titleLines.join("<br>") + "</b>";
    if (subLines.length) html += "<br><span style='font-size:11.5px;color:#475569;'>" + subLines.join("<br>") + "</span>";
    return html;
  }
  function wrapTitle(gd) {
    if (!gd || !gd._fullLayout || !gd.layout || !gd.layout.title) return;
    if (!gd._titleWrapState) gd._titleWrapState = { original: gd.layout.title.text, applied: null, x: gd.layout.title.x, xanchor: gd.layout.title.xanchor };
    var state = gd._titleWrapState;
    var current = gd.layout.title.text;
    if (window.innerWidth >= MOBILE_BREAKPOINT) {
      if (state.applied !== null && current === state.applied) {
        Plotly.relayout(gd, { "title.text": state.original, "title.x": state.x, "title.xanchor": state.xanchor });
        state.applied = null;
      }
      return;
    }
    var html = mobileTitleHtml(current, window.innerWidth);
    if (current === html && gd.layout.title.x === 0.02) return;
    if (state.applied === null) {
      state.original = current;
      state.x = gd.layout.title.x;
      state.xanchor = gd.layout.title.xanchor;
    }
    state.applied = html;
    Plotly.relayout(gd, { "title.text": html, "title.x": 0.02, "title.xanchor": "left" });
  }
  function install(gd) {
    if (!gd || gd._xAxisSpacingGuard) return;
    gd._xAxisSpacingGuard = true;
    gd.on('plotly_afterplot', function() { window.setTimeout(function() { thin(gd); wrapTitle(gd); }, 0); });
    window.addEventListener('resize', function() { thin(gd); wrapTitle(gd); });
    thin(gd);
    wrapTitle(gd);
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
