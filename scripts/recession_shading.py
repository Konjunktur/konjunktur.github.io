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


def recession_bands(periods):
    bounds = [_month_bounds(period) for period in periods]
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
            and period_bound[0] <= end_bound
            and period_bound[1] >= start_bound
        ]
        if indices:
            bands.append((kind, min(indices), max(indices)))
    return bands


def add_mpl_recession_bands(ax, periods, lang):
    bands = recession_bands(periods)
    visible_kinds = set()
    for kind, first, last in bands:
        color, _ = COLORS[kind]
        ax.axvspan(first - 0.5, last + 0.5, color=color, alpha=0.38 if kind == "svr" else 0.30, zorder=0)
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
    visible_kinds = set()
    has_monthly_date_x = False
    for trace in fig.data:
        trace_x = getattr(trace, "x", None)
        if trace_x is not None and any(
            isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}", value)
            for value in trace_x
        ):
            has_monthly_date_x = True
            break
    for kind, first, last in bands:
        _, fillcolor = COLORS[kind]
        if has_monthly_date_x:
            last_period = str(periods[last])
            year, month = map(int, last_period.split("-"))
            if month == 12:
                next_period = f"{year + 1:04d}-01"
            else:
                next_period = f"{year:04d}-{month + 1:02d}"
            x0, x1 = periods[first], next_period
        else:
            x0, x1 = first - 0.5, last + 0.5
        fig.add_shape(
            type="rect",
            xref="x",
            yref="paper",
            x0=x0,
            x1=x1,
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
