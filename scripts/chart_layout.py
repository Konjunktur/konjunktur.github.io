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
    fig.text(x, XLABEL_Y, text, ha="center", va="top", fontsize=8.3, color="#475569")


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
