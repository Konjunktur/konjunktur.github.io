import os, io, csv, re, json, requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import plotly.graph_objects as go
from chart_layout import (
    PNG_BOTTOM, RESPONSIVE_XAXIS_JS,
    compact_period_label, standard_time_tick_positions, fmt_num_1, add_png_footer, legend_kwargs,
)
from chart_template import save_standard_html, save_standard_png, save_standard_table_png
from recession_shading import (
    add_mpl_recession_bands,
    add_plotly_recession_bands,
    recession_source_suffix,
)
from excel_doc_utils import (
    Workbook, pp_excel_number, pp_excel_quarter_label, pp_excel_title,
    pp_excel_section, pp_excel_formula_section, pp_excel_standardize_series_formats,
    pp_excel_add_recession_methodology, pp_recession_sources, pp_excel_stand,
)

os.makedirs("static/kapazitaetsauslastung", exist_ok=True)

MOBILE_AXIS = {}

TEXTS = {
    "de": {
        "title": "Kapazitätsauslastung im Verarbeitenden Gewerbe",
        "sub": "In % der betriebsüblichen Vollauslastung (Datenerhebung am Anfang des Quartals)",
        "leg_q": "Quartalswerte",
        "leg_mean": "Mittelwert 1. Q. 1991 – 4. Q. 2019",
        "ylabel": "in %",
        "src": "Quelle: Deutsche Bundesbank (EU-Kommission / DG ECFIN) | Stand: ",
        "date_fmt": "%d.%m.%Y",
        "comma": True,
        "sfx": ""
    },
    "en": {
        "title": "Capacity Utilisation in Manufacturing",
        "sub": "In % of full operating capacity (survey conducted at the beginning of the quarter)",
        "leg_q": "Quarterly values",
        "leg_mean": "Mean Q1 1991 – Q4 2019",
        "ylabel": "in %",
        "src": "Source: Deutsche Bundesbank (European Commission / DG ECFIN) | As of: ",
        "date_fmt": "%Y-%m-%d",
        "comma": False,
        "sfx": "_en"
    }
}


def fmt_val(val, use_comma):
    return fmt_num_1(val, use_comma)


def fmt_axis_tick(val):
    value = float(val)
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.1f}".replace(".", ",")


def quarter_label(period, lang):
    return compact_period_label(period, lang)


def fetch_bundesbank_caputil():
    base = "https://api.statistiken." + "bundesbank.de/rest/data/"
    urls = [
        base + "BBXS1/Q.DE.Y.EUBUCS.MANU.MAN013.TT.PCT.I00?format=sdmx_csv",
        base + "BBXS1/Q.DE..EUBUCS.MANU.MAN013.TT.PCT.I00?format=sdmx_csv",
        base + "BBDE1/Q.DE.Y.BAA1.A2P000000.G.C.I00.A?format=sdmx_csv",
        base + "BBDE1/Q.DE..BAA1.A2P000000.G.C.I00.A?format=sdmx_csv",
    ]
    raw_txt = ""
    errs = []
    for u in urls:
        r = requests.get(u, timeout=60)
        if r.status_code == 200 and "-Q" in r.text:
            raw_txt = r.text
            break
        errs.append(f"{r.status_code}: {u}")
    if not raw_txt:
        raise RuntimeError("Bundesbank-Quartalsreihe nicht geladen: " + " | ".join(errs))

    sep = ";" if ";" in raw_txt.splitlines()[0] else ","
    rows = list(csv.reader(io.StringIO(raw_txt), delimiter=sep))
    hdr = [h.strip() for h in rows.pop(0)]
    t_idx = hdr.index("TIME_PERIOD")
    v_idx = hdr.index("OBS_VALUE")
    adj_idx = hdr.index("BBK_STD_ADJUSTMENT") if "BBK_STD_ADJUSTMENT" in hdr else -1

    records = []
    for row in rows:
        if len(row) <= max(t_idx, v_idx):
            continue
        tp = row[t_idx].strip()
        if "-Q" not in tp:
            continue
        val_str = row[v_idx].strip().replace(",", ".")
        if val_str in ("", ".", "NaN", "nan"):
            continue
        try:
            adj_prio = 0 if (adj_idx >= 0 and row[adj_idx].strip() == "N") else (1 if (adj_idx >= 0 and row[adj_idx].strip() == "Y") else 2)
            records.append((tp, adj_prio, float(val_str)))
        except ValueError:
            continue

    df = pd.DataFrame(records, columns=["Q", "PRIO", "V"]).sort_values(["Q", "PRIO"]).drop_duplicates(subset=["Q"], keep="first")
    return df.set_index("Q")["V"]


_MOBILE_POST_SCRIPT = """(function(gd) {
    const srcKey = "annotations[0].";
    const thKey = "annotations[1].";
    const desktopHeight = gd.layout.height;
    const desktopDivHeight = gd.style.height;
    const setContainerHeight = h => {
        if (window.frameElement) window.frameElement.style.height = h + "px";
        if (gd.parentElement) gd.parentElement.style.height = h + "px";
    };
    setContainerHeight(desktopHeight);
    const desktopLayout = {
        "legend.y": gd.layout.legend.y,
        "legend.yanchor": gd.layout.legend.yanchor,
        "legend.font.size": gd.layout.legend.font.size,
        "margin.t": gd.layout.margin.t,
        "margin.b": gd.layout.margin.b,
        "margin.l": gd.layout.margin.l,
        "margin.r": gd.layout.margin.r,
        "margin.autoexpand": gd._fullLayout.margin.autoexpand,
        "height": desktopHeight,
        "title.text": gd.layout.title.text,
        "title.y": gd._fullLayout.title.y,
        "title.font.size": gd.layout.title.font.size,
        "xaxis.tickmode": gd.layout.xaxis.tickmode,
        "xaxis.tickvals": gd.layout.xaxis.tickvals,
        "xaxis.ticktext": gd.layout.xaxis.ticktext,
        "xaxis.tickangle": gd.layout.xaxis.tickangle,
        "xaxis.tickfont.size": gd.layout.xaxis.tickfont.size,
        "xaxis.ticks": gd._fullLayout.xaxis.ticks,
        "xaxis.ticklen": gd._fullLayout.xaxis.ticklen,
        "xaxis.tickwidth": gd._fullLayout.xaxis.tickwidth,
        [srcKey + "text"]: gd.layout.annotations[0].text,
        [srcKey + "y"]: gd._fullLayout.annotations[0].y,
        [srcKey + "yanchor"]: gd._fullLayout.annotations[0].yanchor,
        [srcKey + "align"]: gd.layout.annotations[0].align,
        [srcKey + "font.size"]: gd.layout.annotations[0].font.size,
        [thKey + "y"]: gd._fullLayout.annotations[1].y,
        [thKey + "yanchor"]: gd._fullLayout.annotations[1].yanchor,
        [thKey + "align"]: gd.layout.annotations[1].align,
        [thKey + "font.size"]: gd.layout.annotations[1].font.size
    };
    const mobileBase = {
        "legend.y": 1.02,
        "legend.yanchor": "top",
        "legend.font.size": 9,
        "margin.t": 120,
        "margin.b": 60,
        "margin.l": 36,
        "margin.r": 12,
        "margin.autoexpand": false,
        "height": 420,
        "title.y": 0.95,
        "xaxis.tickfont.size": 9,
        [srcKey + "y"]: -0.1,
        [srcKey + "yanchor"]: "top",
        [srcKey + "align"]: "left",
        [srcKey + "font.size"]: 8.5,
        [thKey + "y"]: -0.1,
        [thKey + "yanchor"]: "top",
        [thKey + "align"]: "right",
        [thKey + "font.size"]: 9
    };
    Object.assign(mobileBase, __MOBILE_AXIS__);
    const desktopTitle = gd.layout.title.text;
    const wrapLines = (text, maxChars) => {
        const lines = [];
        let line = "";
        String(text).split(/\\s+/).filter(Boolean).forEach(word => {
            if (!line) { line = word; return; }
            if ((line + " " + word).length > maxChars) { lines.push(line); line = word; }
            else { line += " " + word; }
        });
        if (line) lines.push(line);
        return lines;
    };
    const buildMobileTitle = () => {
        const parts = desktopTitle.match(/^(<b>.*?<\\/b>)(?:<br><span[^>]*>(.*)<\\/span>)?$/);
        const titleChars = Math.max(20, Math.floor((window.innerWidth - 72) / 6.4));
        const subChars = 40;
        if (!parts) {
            const lines = wrapLines(desktopTitle.replace(/<[^>]*>/g, " "), subChars);
            return { html: lines.join("<br>"), titleRows: 0, subRows: lines.length };
        }
        const titleLines = wrapLines(parts[1].replace(/^<b>(.*)<\\/b>$/, "$1"), titleChars);
        const subLines = parts[2] === undefined ? [] : wrapLines(parts[2].replace(/<br\\s*\\/?>/gi, " "), subChars);
        return {
            html: "<b>" + titleLines.join("<br>") + "</b>" + (subLines.length ? "<br><span style='font-size:11.5px;color:#475569;'>" + subLines.join("<br>") + "</span>" : ""),
            titleRows: titleLines.length,
            subRows: subLines.length
        };
    };
    let mobileMode = null;
    let layoutToken = 0;
    const applyLayout = () => {
        const isMobile = window.innerWidth < 680;
        if (isMobile === mobileMode) return;
        mobileMode = isMobile;
        const token = ++layoutToken;
        if (!isMobile) {
            gd.style.height = desktopDivHeight;
            setContainerHeight(desktopHeight);
            Plotly.relayout(gd, desktopLayout);
            return;
        }
        const mobileTitle = buildMobileTitle();
        const srcMaxChars = Math.max(16, Math.floor((window.innerWidth - 100) / 4.6));
        const srcLines = wrapLines(gd.layout.annotations[0].text, srcMaxChars);
        const fitMobileLayout = () => {
            if (token !== layoutToken) return Promise.resolve();
            const svg = gd.querySelector(".main-svg");
            const size = gd._fullLayout._size;
            const svgTop = svg.getBoundingClientRect().top;
            const plotBottom = size.t + size.h;
            let ticksBottom = plotBottom;
            gd.querySelectorAll(".xaxislayer-above .xtick").forEach(tick => {
                const rect = tick.getBoundingClientRect();
                if (rect.height > 0) ticksBottom = Math.max(ticksBottom, rect.bottom - svgTop);
            });
            const ticksGap = Math.max(6, Math.ceil(ticksBottom - plotBottom) + 4);
            const titleNode = svg.querySelector(".gtitle");
            const titleRect = titleNode ? titleNode.getBoundingClientRect() : null;
            const titleTop = 4;
            const titleYNow = Number(gd._fullLayout.title.y);
            const titleOffset = (1 - titleYNow) * gd._fullLayout.height - (titleRect ? titleRect.top - svgTop : titleTop);
            const titleHeight = Math.max(20, (mobileTitle.titleRows + mobileTitle.subRows) * 20);
            const legend = gd.querySelector(".legend");
            const legendRect = legend ? legend.getBoundingClientRect() : null;
            const groupTops = legend ? Array.from(legend.querySelectorAll(".traces"))
                .map(group => group.getBoundingClientRect())
                .filter(rect => rect.height > 0)
                .map(rect => rect.top).sort((a, b) => a - b) : [];
            let legendRows = 0;
            let lastTop = -Infinity;
            groupTops.forEach(top => {
                if (top - lastTop > 4) { legendRows += 1; lastTop = top; }
            });
            legendRows = Math.max(1, legendRows);
            const rowHeight = legendRect && legendRect.height > 0 ? legendRect.height / legendRows : 16;
            const legendHeight = Math.ceil(legendRows * rowHeight);
            const legendTop = titleTop + Math.ceil(titleHeight) + 16;
            const marginT = Math.ceil(legendTop + legendHeight + 10);
            const sourceOffset = ticksGap + 10;
            const marginB = Math.ceil(sourceOffset + Math.max(16, srcLines.length * 12) + 8);
            const plotHeight = Math.max(220, size.h);
            const height = Math.ceil(marginT + plotHeight + marginB);
            gd.style.height = height + "px";
            setContainerHeight(height);
            return Plotly.relayout(gd, {
                "height": height,
                "margin.t": marginT,
                "margin.b": marginB,
                "title.y": Math.min(1, Math.max(0, 1 - (titleTop + titleOffset) / height)),
                "legend.y": 1 + (marginT - legendTop) / plotHeight,
                [srcKey + "y"]: -sourceOffset / plotHeight,
                [thKey + "y"]: -sourceOffset / plotHeight
            });
        };
        Plotly.relayout(gd, { ...mobileBase, "title.text": mobileTitle.html, [srcKey + "text"]: srcLines.join("<br>") })
            .then(fitMobileLayout)
            .then(fitMobileLayout);
    };
    window.addEventListener("resize", applyLayout);
    applyLayout();
})(document.getElementById("{plot_id}"));"""


def _write_clean_html(fp, out_html, title, subtitle, source_text, stand_date):
    save_standard_html(fp, out_html, title, subtitle, source_text, stand_date)


def render_caputil_charts(lang, ser):
    global MOBILE_AXIS
    t = TEXTS[lang]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Deutsche Bundesbank (EU-Kommission / DG ECFIN) | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Deutsche Bundesbank (European Commission / DG ECFIN) | Business-cycle shading: GCEE/BBK/Destatis"

    mean_ser = ser[(ser.index >= "1991-Q1") & (ser.index <= "2019-Q4")].dropna()
    mean_val = float(mean_ser.mean())

    plot_ser = ser[ser.index >= "2019-Q1"].dropna()
    quarters = list(plot_ser.index)
    y_vals = [float(v) for v in plot_ser.values]
    x_idx = np.arange(len(quarters))

    min_i = int(np.argmin(y_vals))
    max_i = int(np.argmax(y_vals))
    after_max = list(range(max_i + 1, len(y_vals)))
    local_min_i = None
    if after_max:
        after_min = min(y_vals[i] for i in after_max)
        local_min_i = min(i for i in after_max if y_vals[i] == after_min)
    key_indices = sorted({0, min_i, max_i, local_min_i, len(y_vals) - 1} - {None})

    all_v = y_vals + [mean_val]
    ymin_raw, ymax_raw = min(all_v), max(all_v)
    ymin = np.floor((ymin_raw - 2.2) / 2.0) * 2.0
    ymax = np.ceil((ymax_raw + 2.5) / 2.0) * 2.0
    step = 2.0 if (ymax - ymin) <= 24 else 4.0

    tick_pos = standard_time_tick_positions(quarters)
    mobile_pos = list(range(0, len(quarters), 4)) or [0]

    # 1. Statisches PNG
    fig, ax = plt.subplots(figsize=(8.2, 5.4), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.10, right=0.94, top=0.82, bottom=PNG_BOTTOM)

    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_yticks(np.arange(ymin, ymax + step * 0.1, step))
    ax.set_xlim(-0.8, len(quarters) + 1.4)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, pos: fmt_axis_tick(x)))
    ax.tick_params(axis="y", colors="#475569", labelsize=8.5, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=8.0, rotation=0, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    shade_patches = add_mpl_recession_bands(ax, quarters, lang)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")

    ax.plot(x_idx, y_vals, color="#1B3A6B", lw=2.3, label=t["leg_q"], zorder=3)
    ax.axhline(mean_val, color="#D97706", lw=1.8, linestyle="--", label=t["leg_mean"], zorder=2)

    mean_x = len(quarters) * 0.78
    ax.text(mean_x, mean_val + (ymax - ymin) * 0.022, fmt_val(mean_val, use_c), fontsize=7.6, color="#D97706", ha="center", va="bottom", zorder=5)

    for idx_k in key_indices:
        yv = y_vals[idx_k]
        if idx_k == len(y_vals) - 1:
            ax.text(x_idx[idx_k] + 0.35, yv, fmt_val(yv, use_c), fontsize=7.6, fontweight="bold", color="#1B3A6B", ha="left", va="center", zorder=5)
            continue
        is_low = idx_k in (min_i, local_min_i)
        dy = -(ymax - ymin) * 0.045 if is_low else (ymax - ymin) * 0.032
        va = "top" if is_low else "bottom"
        ha = "left" if idx_k == 0 else "center"
        ax.text(x_idx[idx_k], yv + dy, fmt_val(yv, use_c), fontsize=7.6, fontweight="bold", color="#0F172A", ha=ha, va=va, zorder=5)

    ax.set_xticks(tick_pos)
    ax.set_xticklabels([quarter_label(quarters[i], lang) for i in tick_pos], rotation=0, ha="center")

    ax.text(-0.01, 1.02, t["ylabel"], transform=ax.transAxes, ha="right", va="bottom", fontsize=7.8, color="#475569")
    save_standard_png(
        fig, f"static/kapazitaetsauslastung/kapazitaetsauslastung{t['sfx']}.png",
        t["title"], t["sub"], source_text, now_str,
        handles=ax.get_legend_handles_labels()[0] + shade_patches,
        legend={"ncol": 2, "fontsize": 7.8, "columnspacing": 1.5},
        left=0.10, right=0.94,
    )

    table_df = pd.DataFrame({
        ("Quartal" if lang == "de" else "Quarter"): list(plot_ser.index[-13:]),
        ("Auslastung in %" if lang == "de" else "Utilisation in %"): [
            fmt_val(v, use_c) for v in plot_ser.values[-13:]
        ],
        ("Mittelwert 1991–2019 in %" if lang == "de" else "Mean 1991–2019 in %"): [
            fmt_val(mean_val, use_c) for _ in plot_ser.values[-13:]
        ],
    })
    save_standard_table_png(
        table_df, f"static/kapazitaetsauslastung/kapazitaetsauslastung_tabelle{t['sfx']}.png",
        t["title"], t["sub"], source_text, now_str,
    )

    # 2. Interaktives HTML (ohne Einzelpunkt-Labels)
    fp = go.Figure()
    cd_q = [fmt_val(v, use_c) for v in y_vals]
    fp.add_trace(go.Scatter(
        x=quarters, y=y_vals, customdata=cd_q,
        name=t["leg_q"], mode="lines", line=dict(color="#1B3A6B", width=2.4),
        hovertemplate=f"{t['leg_q']}: <b>%{{customdata}} %</b><extra></extra>"
    ))
    fp.add_trace(go.Scatter(
        x=quarters, y=[mean_val] * len(quarters), customdata=[fmt_val(mean_val, use_c)] * len(quarters),
        name=t["leg_mean"], mode="lines", line=dict(color="#D97706", width=1.9, dash="dash"),
        hovertemplate=f"{t['leg_mean']}: <b>%{{customdata}} %</b><extra></extra>"
    ))
    add_plotly_recession_bands(fp, quarters, lang)

    t_vals = [quarters[i] for i in tick_pos]
    t_text = [quarter_label(quarters[i], lang) for i in tick_pos]
    m_vals = [quarters[i] for i in mobile_pos]
    m_text = [quarter_label(quarters[i], lang) for i in mobile_pos]
    MOBILE_AXIS = {
        "xaxis.tickvals": m_vals,
        "xaxis.ticktext": m_text,
        "xaxis.tickangle": 0,
        "xaxis.ticks": "outside",
        "xaxis.ticklen": 9,
        "xaxis.tickwidth": 0,
    }
    fp.update_layout(
        title=dict(text=f"<b>{t['title']}</b><br><span style='font-size:11.5px;color:#475569;'>{t['sub']}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=15, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(orientation="h", x=0.0, y=1.01, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=10.5, color="#1E293B")),
        margin=dict(l=58, r=42, t=88, b=105), height=425,
        annotations=[
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left", align="left"),
            dict(text="T.H.", x=1.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right", align="right"),
            dict(
                text=fmt_val(mean_val, use_c),
                x=0.78, y=mean_val, xref="paper", yref="y", showarrow=False,
                yanchor="bottom", yshift=3, font=dict(size=10, color="#D97706", family="DejaVu Sans, sans-serif")
            )
        ]
    )
    fp.update_xaxes(type="category", fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", tickmode="array", tickvals=t_vals, ticktext=t_text, tickfont=dict(size=10.5, color="#475569"))
    fp.update_yaxes(range=[ymin, ymax], dtick=step, fixedrange=True, gridcolor="#E2E8F0", tickfont=dict(size=10.5, color="#475569"))
    if use_c:
        fp.update_layout(separators=",.")
    _write_clean_html(
        fp, f"static/kapazitaetsauslastung/kapazitaetsauslastung{t['sfx']}.html",
        t["title"], t["sub"], source_text, now_str,
    )


def write_kapazitaetsauslastung_documentation(ser):
    os.makedirs("static/downloads", exist_ok=True)
    stand = pp_excel_stand()
    mean_val = float(ser[(ser.index >= "1991-Q1") & (ser.index <= "2019-Q4")].dropna().mean())
    plot_ser = ser[ser.index >= "2019-Q1"].dropna()

    for lang in ("de", "en"):
        is_de = lang == "de"
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Kapazitätsauslastung im Verarbeitenden Gewerbe"
            if is_de else "Methodology and data – Capacity utilisation in manufacturing"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        pp_excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Kapazitätsauslastung im Verarbeitenden Gewerbe"
            if is_de else "Methodology and data documentation: Capacity utilisation in manufacturing",
            ("Automatisch erzeugt aus scripts/update_kapazitaetsauslastung.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Dezimaltrennzeichen: Komma (DE), z. B. 2,3 %; alle Werte sind numerisch und direkt nachrechenbar.")
            if is_de else
            ("Generated automatically from scripts/update_kapazitaetsauslastung.py | Created: " + stand
             + " | Data as of: " + stand + " | Decimal separator: point (EN), e.g. 2.3%; all values are numeric and can be recalculated directly."),
            6, lang,
        )
        if is_de:
            overview_headers = ["Kennzahl", "Beschreibung", "Einheit", "Bereinigungsstand", "Aktualisierungsrhythmus", "Darstellung ab"]
            overview = [
                ["Kapazitätsauslastung im Verarbeitenden Gewerbe",
                 "In % der betriebsüblichen Vollauslastung; Datenerhebung am Anfang des Quartals",
                 "%", "Ursprungswerte (BBK_STD_ADJUSTMENT = N bevorzugt), keine Saison-/Kalenderbereinigung im Skript",
                 "Quartalsweise", "1. Q. 2019"],
                ["Langfristiger Mittelwert",
                 "Arithmetisches Mittel aller verfügbaren Quartalswerte 1991–2019 als Referenzlinie",
                 "%", "Ursprungswerte, unbereinigt", "Quartalsweise (konstante Referenz)", "1. Q. 1991 – 4. Q. 2019"],
            ]
        else:
            overview_headers = ["Indicator", "Description", "Unit", "Adjustment status", "Update frequency", "Shown from"]
            overview = [
                ["Capacity utilisation in manufacturing",
                 "In % of full operating capacity; survey conducted at the beginning of the quarter",
                 "%", "Unadjusted values (BBK_STD_ADJUSTMENT = N preferred), no seasonal or calendar adjustment in the script",
                 "Quarterly", "Q1 2019"],
                ["Long-term average",
                 "Arithmetic mean of all available quarterly values 1991-2019 used as a reference line",
                 "%", "Unadjusted, raw values", "Quarterly (constant reference)", "Q1 1991 - Q4 2019"],
            ]
        pp_excel_section(ws, 4, "Übersicht zur Kapazitätsauslastung" if is_de else "Overview of capacity utilisation",
                         overview_headers, overview, lang, decimals=None)
        for column, width in enumerate((38, 72, 10, 62, 28, 28), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        pp_excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Codes und Quellen entsprechen scripts/update_kapazitaetsauslastung.py. Abrufstand: " + stand)
            if is_de else
            ("All codes and sources correspond to scripts/update_kapazitaetsauslastung.py. Retrieved: " + stand),
            6, lang,
        )
        if is_de:
            source_headers = ["Grafik", "Quelle", "Tabellennummer / Kennzahl", "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
            source_rows = [[
                "1", "Deutsche Bundesbank (SDMX-REST) / Europäische Kommission – DG ECFIN",
                "Kapazitätsauslastung im Verarbeitenden Gewerbe, Quartalswerte in %",
                "BBXS1/Q.DE.Y.EUBUCS.MANU.MAN013.TT.PCT.I00; Fallback: BBXS1/Q.DE..EUBUCS.MANU.MAN013.TT.PCT.I00; BBDE1/Q.DE.Y.BAA1.A2P000000.G.C.I00.A; BBDE1/Q.DE..BAA1.A2P000000.G.C.I00.A",
                "Abruf über api.statistiken.bundesbank.de/rest/data/...?format=sdmx_csv; OBS_VALUE; BBK_STD_ADJUSTMENT = N (unbereinigt) bevorzugt. Keine ifo-Konjunkturumfrage als Datenquelle verwendet.",
                stand,
            ]]
            source_note = (
                "Stand: " + stand + " – Alle Zeitreihencodes entsprechen scripts/update_kapazitaetsauslastung.py; Abruf über die Bundesbank-SDMX-REST-Schnittstelle. "
                "Graue Schattierungen zeigen Rezessions-/Schwächephasen nach SVR und Bundesbank; blaue Schattierungen zeigen Jahre mit negativem realem BIP-Wachstum nach Destatis."
            )
        else:
            source_headers = ["Chart", "Source", "Table number / indicator", "Row codes / series code", "Data collection note", "Retrieved"]
            source_rows = [[
                "1", "Deutsche Bundesbank (SDMX REST) / European Commission - DG ECFIN",
                "Capacity utilisation in manufacturing, quarterly values in %",
                "BBXS1/Q.DE.Y.EUBUCS.MANU.MAN013.TT.PCT.I00; fallback: BBXS1/Q.DE..EUBUCS.MANU.MAN013.TT.PCT.I00; BBDE1/Q.DE.Y.BAA1.A2P000000.G.C.I00.A; BBDE1/Q.DE..BAA1.A2P000000.G.C.I00.A",
                "Retrieved from api.statistiken.bundesbank.de/rest/data/...?format=sdmx_csv; OBS_VALUE; BBK_STD_ADJUSTMENT = N (unadjusted) preferred. No ifo business survey used as data source.",
                stand,
            ]]
            source_note = (
                "As of: " + stand + " – All series codes correspond to scripts/update_kapazitaetsauslastung.py; retrieved via the Bundesbank SDMX REST interface. "
                "Grey shading shows recession/weakness phases dated by the GCEE and Bundesbank; blue shading marks years with negative real GDP growth according to Destatis."
            )
        source_rows += pp_recession_sources("1", is_de, stand)
        pp_excel_section(ws, 4, "Amtliche Tabellen und Codes" if is_de else "Official tables and codes",
                         source_headers, source_rows, lang, note=source_note)
        for column, width in enumerate((12, 52, 44, 96, 80, 18), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        ws.sheet_view.showGridLines = False
        pp_excel_title(
            ws,
            "Zeitreihen (Daten) – Quartalswerte der Kapazitätsauslastung" if is_de
            else "Time series (data) – quarterly capacity utilisation",
            ("Amtliche Quartalswerte und daraus abgeleitete Ergebnisse. Stand: " + stand
             + ". Format: 0,0 (Dezimalkomma); leere Zellen = kein amtlicher Wert.")
            if is_de else
            ("Official quarterly values and derived results. As of: " + stand
             + ". Format: 0.0 (decimal point); empty cells = no official value."),
            3, lang,
        )
        if is_de:
            full_headers = ["Zeitraum", "Kapazitätsauslastung (%)"]
            result_headers = ["Zeitraum", "Kapazitätsauslastung (%)", "Mittelwert 1. Q. 1991 – 4. Q. 2019 (%)"]
            detail_headers = ["Begriff", "Definition / Formel"]
            detail_rows = [
                ["Quartalswerte",
                 "Die Quartalswerte werden unverändert aus der Bundesbank-SDMX-Reihe übernommen (OBS_VALUE, Dezimalkomma zu Dezimalpunkt, anschließend float). Im Skript erfolgt keine Skalierung und keine Glättung."],
                ["Auswahl der Beobachtung",
                 "Bei mehreren Beobachtungen für dasselbe Quartal wird BBK_STD_ADJUSTMENT = N (unbereinigt) vor Y (bereinigt) bevorzugt; nach Sortierung wird der erste Wert je Quartal behalten."],
                ["Langfristiger Mittelwert",
                 "Mittelwert = arithmetisches Mittel aller verfügbaren Quartalswerte von 1991-Q1 bis 2019-Q4; wird als konstante Referenzlinie in der Grafik ausgegeben."],
                ["Darstellungszeitraum und Markierungen",
                 "Die Grafik zeigt die Quartalswerte ab 2019-Q1."],
                ["Bereinigungsstand",
                 "Ursprungswerte ohne Saison- und Kalenderbereinigung im Skript. Grau: Rezessions-/Schwächephasen (SVR/Bundesbank); blau: reales BIP-Wachstum unter 0 % (Destatis)."],
            ]
        else:
            full_headers = ["Period", "Capacity utilisation (%)"]
            result_headers = ["Period", "Capacity utilisation (%)", "Mean Q1 1991 - Q4 2019 (%)"]
            detail_headers = ["Term", "Definition / formula"]
            detail_rows = [
                ["Quarterly values",
                 "The quarterly values are taken unchanged from the Bundesbank SDMX series (OBS_VALUE, decimal comma to point, then float). The script applies no scaling and no smoothing."],
                ["Selection of observation",
                 "If several observations exist for the same quarter, BBK_STD_ADJUSTMENT = N (unadjusted) is preferred over Y (adjusted); after sorting, the first value per quarter is kept."],
                ["Long-term average",
                 "Mean = arithmetic mean of all available quarterly values from 1991-Q1 to 2019-Q4; shown as a constant reference line in the chart."],
                ["Display period and markers",
                 "The chart shows quarterly values from 2019-Q1 onwards."],
                ["Adjustment status",
                 "Unadjusted, without seasonal or calendar adjustment in the script. Grey: recession/weakness phases (GCEE/Bundesbank); blue: real GDP growth below 0% (Destatis)."],
            ]

        row = 4
        raw_periods = [period for period in ser.index if "-Q" in str(period)]
        raw_start = row + 2
        full_rows = [
            [pp_excel_quarter_label(period, lang), pp_excel_number(ser.loc[period])]
            for period in raw_periods
        ]
        row = pp_excel_section(
            ws, row, "Amtliche Quartalswerte (Vollreihe ab 1991)" if is_de
            else "Official quarterly values (full series from 1991)",
            full_headers, full_rows, lang, decimals=2,
        )
        raw_row_index = {period: index for index, period in enumerate(raw_periods)}
        mean_first = raw_start + raw_row_index["1991-Q1"] if "1991-Q1" in raw_row_index else None
        mean_last = raw_start + raw_row_index["2019-Q4"] if "2019-Q4" in raw_row_index else None
        mean_formula = f"=AVERAGE(B{mean_first}:B{mean_last})" if mean_first is not None and mean_last is not None else None
        result_rows = [
            [pp_excel_quarter_label(period, lang), f"=B{raw_start + raw_row_index[period]}", mean_formula]
            if period in raw_row_index else [pp_excel_quarter_label(period, lang), pp_excel_number(plot_ser.loc[period]), mean_formula]
            for period in plot_ser.index
        ]
        row = pp_excel_formula_section(
            ws, row, "Darstellung ab 2019-Q1 mit langfristigem Mittelwert" if is_de
            else "Display from 2019-Q1 with long-term average",
            result_headers, result_rows, lang, decimals=2,
        )
        pp_excel_section(
            ws, row,
            "Berechnungsweise/Methodik im Detail" if is_de else "Calculation and methodology in detail",
            detail_headers, detail_rows, lang,
        )

        ws.column_dimensions["A"].width = 22
        ws.column_dimensions["B"].width = 46
        ws.column_dimensions["C"].width = 46
        ws.freeze_panes = "B5"

        out_path = ("static/downloads/dokumentation_kapazitaetsauslastung_de.xlsx" if is_de
                    else "static/downloads/documentation_capacity_utilization_en.xlsx")
        pp_excel_add_recession_methodology(wb, "de" if is_de else "en")
        pp_excel_standardize_series_formats(wb, "de" if is_de else "en")
        ws1 = wb["Methodik & Übersicht" if is_de else "Methodology & Overview"]
        for rng in list(ws1.merged_cells.ranges):
            if rng.min_row == ws1.max_row and rng.min_col == 1:
                ws1.unmerge_cells(str(rng))
        ws1.merge_cells(start_row=ws1.max_row, start_column=1, end_row=ws1.max_row, end_column=5)
        ws1.row_dimensions[ws1.max_row].height = 68
        ts_ws = wb["Zeitreihen (Daten)" if is_de else "Time Series (Data)"]
        ts_ws.column_dimensions["A"].width = 36
        for r_idx in range(4, ts_ws.max_row + 1):
            for c_num in (2, 3):
                cell_v = ts_ws.cell(r_idx, c_num)
                if isinstance(cell_v.value, (int, float)) and 0 < cell_v.value < 15:
                    cell_v.value = round(cell_v.value * 10.0, 2)
            val = str(ts_ws.cell(r_idx, 1).value or "")
            if val.startswith(("Berechnungsweise/Methodik im Detail", "Calculation and methodology in detail")):
                for rng in list(ts_ws.merged_cells.ranges):
                    if rng.min_row == r_idx and rng.min_col == 1:
                        ts_ws.unmerge_cells(str(rng))
                ts_ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=3)
                for r_det in range(r_idx + 1, ts_ws.max_row + 1):
                    if ts_ws.cell(r_det, 1).value is None and ts_ws.cell(r_det, 2).value is None:
                        break
                    if ts_ws.cell(r_det, 2).value is not None:
                        for rng in list(ts_ws.merged_cells.ranges):
                            if rng.min_row == r_det and rng.min_col == 2:
                                ts_ws.unmerge_cells(str(rng))
                        ts_ws.merge_cells(start_row=r_det, start_column=2, end_row=r_det, end_column=3)
                        if r_det > r_idx + 1:
                            text = str(ts_ws.cell(r_det, 2).value or "")
                            lines = max(1, (len(text) + 64) // 65)
                            ts_ws.row_dimensions[r_det].height = max(28, lines * 18 + 10)
        wb.save(out_path)
        print(f"Excel-Dokumentation erstellt: {out_path}")


def main():
    ser = fetch_bundesbank_caputil()
    render_caputil_charts("de", ser)
    render_caputil_charts("en", ser)
    print(f"[OK] Kapazitätsauslastung (DE & EN) bis {ser.index[-1]} erzeugt.")
    write_kapazitaetsauslastung_documentation(ser)


if __name__ == "__main__":
    main()
