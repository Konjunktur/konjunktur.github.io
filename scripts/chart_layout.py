import re

MONTHS_SHORT = {
    "de": ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
}

PNG_LEFT = 0.09
PNG_RIGHT = 0.95
PNG_BOTTOM = 0.24
FOOTER_Y = 0.015
XLABEL_Y = 0.075
LEGEND_ANCHOR = (-0.01, 1.02)

LEGEND_STYLE = dict(
    loc="lower left",
    bbox_to_anchor=LEGEND_ANCHOR,
    frameon=False,
    borderaxespad=0.0,
    labelspacing=0.25,
    handlelength=1.4,
)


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


def standard_time_tick_positions(periods):
    """Return annual or five-year ticks and the latest observation."""
    parsed = []
    for index, period in enumerate(periods):
        text = str(period)
        month = re.fullmatch(r"(\d{4})-(\d{2})", text)
        quarter = re.fullmatch(r"(\d{4})-Q([1-4])", text, flags=re.IGNORECASE)
        if month:
            year, first_period = int(month.group(1)), month.group(2) == "01"
        elif quarter:
            year, first_period = int(quarter.group(1)), quarter.group(2) == "1"
        elif re.fullmatch(r"\d{4}", text):
            year, first_period = int(text), True
        else:
            continue
        parsed.append((index, year, first_period))

    if not parsed:
        return []
    interval = 5 if parsed[-1][1] - parsed[0][1] >= 10 else 1
    positions = [
        index for index, year, first_period in parsed
        if first_period and year % interval == 0
    ]
    latest = parsed[-1][0]
    if latest not in positions:
        positions.append(latest)
    return positions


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


def add_png_xlabel(fig, text, x=0.5):
    fig.text(x, XLABEL_Y, "\n".join(__import__("textwrap").wrap(str(text), 95)), ha="center", va="top", fontsize=8.3, color="#475569")


def legend_kwargs(ncol=2, fontsize=7.4, **extra):
    kwargs = dict(LEGEND_STYLE, ncol=ncol, fontsize=fontsize)
    kwargs.update(extra)
    return kwargs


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
