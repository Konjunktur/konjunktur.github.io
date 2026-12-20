import re

from matplotlib.patches import Patch


SVR_PHASES = (
    ("1992-01", "1993-12"),
    ("2001-01", "2003-12"),
    ("2008-04", "2009-06"),
    ("2012-10", "2013-03"),
    ("2020-01", "2020-12"),
    ("2022-10", "2024-12"),
)
NEGATIVE_GDP_YEARS = (1993, 2002, 2003, 2009, 2020, 2023, 2024)

COLORS = {
    "svr": ("#CBD5E1", "rgba(203, 213, 225, 0.38)"),
    "gdp": ("#93C5FD", "rgba(147, 197, 253, 0.30)"),
}
LABELS = {
    "de": {
        "svr": "Rezession/Schwäche (SVR/BBK)",
        "gdp": "Reales BIP < 0 % gg. Vj. (Destatis)",
    },
    "en": {
        "svr": "Recession/weakness (GCEE/BBK)",
        "gdp": "Real GDP < 0% YoY (Destatis)",
    },
}


def _month_bounds(period):
    text = str(period)
    if match := re.fullmatch(r"(\d{4})-(\d{2})", text):
        month = int(match.group(2))
        value = int(match.group(1)) * 12 + month - 1
        return value, value
    if match := re.fullmatch(r"(\d{4})-Q([1-4])", text):
        first = int(match.group(1)) * 12 + (int(match.group(2)) - 1) * 3
        return first, first + 2
    if match := re.fullmatch(r"\d{4}", text):
        first = int(text) * 12
        return first, first + 11
    return None


def data_x_bounds(periods, x_min=None, x_max=None):
    """Index bounds of the first and last real observation of a series."""
    count = len(periods)
    low = 0 if x_min is None else max(0, x_min)
    high = count - 1 if x_max is None else min(count - 1, x_max)
    return low, high


def _clip_span(first, last, low, high):
    """Clamp a shading span strictly to the observed data range."""
    start = max(first - 0.5, low)
    end = min(last + 0.5, high)
    return (start, end) if start <= end else None


def recession_bands(periods, x_min=None, x_max=None):
    bounds = [_month_bounds(period) for period in periods]
    low, high = data_x_bounds(periods, x_min, x_max)
    intervals = [
        ("svr", start, end)
        for start, end in SVR_PHASES
    ] + [
        ("gdp", f"{year}-01", f"{year}-12")
        for year in NEGATIVE_GDP_YEARS
    ]
    bands = []
    for kind, start, end in intervals:
        start_bound = _month_bounds(start)[0]
        end_bound = _month_bounds(end)[1]
        indices = [
            index
            for index, period_bound in enumerate(bounds)
            if period_bound is not None
            and low <= index <= high
            and period_bound[0] <= end_bound
            and period_bound[1] >= start_bound
        ]
        if indices:
            bands.append((kind, max(low, min(indices)), min(high, max(indices))))
    return bands


def add_mpl_recession_bands(ax, periods, lang):
    bands = recession_bands(periods)
    low, high = data_x_bounds(periods)
    visible_kinds = set()
    for kind, first, last in bands:
        span = _clip_span(first, last, low, high)
        if span is None:
            continue
        color, _ = COLORS[kind]
        ax.axvspan(*span, color=color, alpha=0.38 if kind == "svr" else 0.30, zorder=0)
        visible_kinds.add(kind)
    return [
        Patch(
            facecolor=COLORS[kind][0],
            alpha=0.55 if kind == "svr" else 0.45,
            label=LABELS[lang][kind],
        )
        for kind in ("svr", "gdp")
        if kind in visible_kinds
    ]


def add_plotly_recession_bands(fig, periods, lang):
    bands = recession_bands(periods)
    low, high = data_x_bounds(periods)
    visible_kinds = set()
    for kind, first, last in bands:
        span = _clip_span(first, last, low, high)
        if span is None:
            continue
        _, fillcolor = COLORS[kind]
        fig.add_shape(
            type="rect",
            xref="x",
            yref="paper",
            x0=span[0],
            x1=span[1],
            y0=0,
            y1=1,
            fillcolor=fillcolor,
            line=dict(width=0),
            layer="below",
        )
        visible_kinds.add(kind)
    for kind in ("svr", "gdp"):
        if kind in visible_kinds:
            color, _ = COLORS[kind]
            fig.add_trace(
                dict(
                    type="scatter",
                    x=[None],
                    y=[None],
                    mode="markers",
                    marker=dict(symbol="square", size=10, color=color),
                    name=LABELS[lang][kind],
                    hoverinfo="skip",
                )
            )
    return bands


def recession_source_suffix(lang):
    if lang == "de":
        return (
            " | Konjunkturschattierungen: Statistisches Bundesamt (Destatis), "
            "Sachverständigenrat (SVR), Deutsche Bundesbank (BBK)"
        )
    return (
        " | Business-cycle shading: Federal Statistical Office (Destatis), "
        "German Council of Economic Experts (SVR), Deutsche Bundesbank (BBK)"
    )
