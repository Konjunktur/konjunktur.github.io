import os, io, csv, re, json, requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import plotly.graph_objects as go

os.makedirs("static/kapazitaetsauslastung", exist_ok=True)

MOBILE_AXIS = {}

TEXTS = {
    "de": {
        "title": "Kapazitätsauslastung im Verarbeitenden Gewerbe",
        "sub": "In % der betriebsüblichen Vollauslastung (Datenerhebung am Anfang des Quartals)",
        "leg_q": "Quartalswerte",
        "leg_mean": "Mittelwert 1. Q. 1991 – 4. Q. 2019",
        "ylabel": "in %",
        "xlabel": "Quartalswerte",
        "src": "Quelle: Deutsche Bundesbank (EU-Kommission / DG ECFIN) | Stand: ",
        "date_fmt": "%d.%m.%Y",
        "comma": True,
        "sfx": "",
        "table_header": "Kennzahl",
        "util_h": "Kapazitätsauslastung (%)"
    },
    "en": {
        "title": "Capacity Utilisation in Manufacturing",
        "sub": "In % of full operating capacity (survey conducted at the beginning of the quarter)",
        "leg_q": "Quarterly values",
        "leg_mean": "Mean Q1 1991 – Q4 2019",
        "ylabel": "in %",
        "xlabel": "Quarterly values",
        "src": "Source: Deutsche Bundesbank (European Commission / DG ECFIN) | As of: ",
        "date_fmt": "%Y-%m-%d",
        "comma": False,
        "sfx": "_en",
        "table_header": "Indicator",
        "util_h": "Capacity utilisation (%)"
    }
}


def fmt_val(val, use_comma):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    s = f"{float(val):.1f}"
    return s.replace(".", ",") if use_comma else s


def fmt_axis_tick(val):
    value = float(val)
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.1f}".replace(".", ",")


def quarter_label(period, lang):
    match = re.fullmatch(r"(\d{4})-Q([1-4])", str(period))
    if not match:
        return str(period)
    year, quarter = match.group(1)[2:], match.group(2)
    return f"Q{quarter} {year}" if lang == "en" else f"{quarter}. Q {year}"


def add_png_data_table(fig, period_labels, rows, indicator_header, use_comma, max_cols=13):
    labels = list(period_labels)
    chunks = [labels[i:i + max_cols] for i in range(0, len(labels), max_cols)] or [labels]
    chunk_height = 0.62
    chunk_gap = 0.07
    label_gap = 0.06
    bottom_margin = 0.34
    source_y_inches = 0.10
    original_height = fig.get_figheight()
    fig.canvas.draw()
    label_bottoms = [
        label.get_window_extent().y0 / float(fig.dpi)
        for ax in fig.axes
        for label in ax.get_xticklabels()
        if str(label.get_text()).strip()
    ]
    label_bottom = min(label_bottoms) if label_bottoms else 0.27 * original_height
    table_height = chunk_height + (len(chunks) - 1) * (chunk_height + chunk_gap)
    extra = max(0.0, bottom_margin + label_gap + table_height - label_bottom)
    new_height = original_height + extra
    fig.set_size_inches(fig.get_figwidth(), new_height)
    for ax, (x, y, width, height) in [(a, a.get_position().bounds) for a in list(fig.axes)]:
        ax.set_position((x, (y * original_height + extra) / new_height, width, height * original_height / new_height))
    for text in list(fig.texts):
        x, y = text.get_position()
        text.set_position((x, (y * original_height + extra) / new_height if y > 0.05 else source_y_inches / new_height))
    table_top = label_bottom + extra - label_gap
    for chunk_index, chunk_labels in enumerate(chunks):
        bottom = table_top - chunk_height - chunk_index * (chunk_height + chunk_gap)
        table_ax = fig.add_axes((0.09, bottom / new_height, 0.90, chunk_height / new_height))
        table_ax.axis("off")
        cell_text = []
        for label, values in rows:
            values = list(values)[chunk_index * max_cols:(chunk_index + 1) * max_cols][:len(chunk_labels)]
            values += [np.nan] * (len(chunk_labels) - len(values))
            cell_text.append([label, *[
                "" if value is None or not np.isfinite(value) else fmt_val(value, use_comma)
                for value in values
            ]])
        indicator_width = 0.30
        period_width = (1.0 - indicator_width) / max(1, len(chunk_labels))
        table = table_ax.table(
            cellText=cell_text,
            colLabels=[indicator_header, *chunk_labels],
            colWidths=[indicator_width] + [period_width] * len(chunk_labels),
            cellLoc="center", colLoc="center", bbox=(0, 0, 1, 1),
        )
        table.auto_set_font_size(False)
        table.set_fontsize(6.2)
        header_row_height = table[0, 0].get_height() * 1.35
        body_row_height = table[1, 0].get_height()
        for (row, column), cell in table.get_celld().items():
            cell.set_height(header_row_height if row == 0 else body_row_height)
            cell.set_edgecolor("#E2E8F0")
            cell.set_linewidth(0.35)
            cell.get_text().set_ha("left" if column == 0 else "center")
            if column > 0 and re.search(r"Q\s*\d", str(chunk_labels[column - 1])):
                cell.PAD = 0.03
                if row == 0:
                    cell.get_text().set_fontsize(5.4)
            if row == 0:
                cell.set_facecolor("#E2E8F0")
                cell.get_text().set_weight("bold")
            elif column == 0:
                cell.set_facecolor("#F8FAFC")
                cell.get_text().set_weight("bold")
            else:
                cell.set_facecolor("white")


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
        "title.text": gd.layout.title.text,
        "title.y": gd._fullLayout.title.y,
        "title.font.size": gd.layout.title.font.size,
        "margin.t": gd.layout.margin.t,
        "margin.b": gd.layout.margin.b,
        "margin.l": gd.layout.margin.l,
        "margin.r": gd.layout.margin.r,
        "margin.autoexpand": gd._fullLayout.margin.autoexpand,
        "height": desktopHeight,
        "xaxis.tickmode": gd.layout.xaxis.tickmode,
        "xaxis.tickvals": gd.layout.xaxis.tickvals,
        "xaxis.ticktext": gd.layout.xaxis.ticktext,
        "xaxis.tickangle": gd.layout.xaxis.tickangle,
        "xaxis.tickfont.size": gd.layout.xaxis.tickfont.size,
        "xaxis.ticks": gd._fullLayout.xaxis.ticks,
        "xaxis.ticklen": gd._fullLayout.xaxis.ticklen,
        "xaxis.tickwidth": gd._fullLayout.xaxis.tickwidth,
        "legend.font.size": gd.layout.legend.font.size,
        [srcKey + "text"]: gd.layout.annotations[0].text,
        [srcKey + "y"]: gd._fullLayout.annotations[0].y,
        [srcKey + "yanchor"]: gd._fullLayout.annotations[0].yanchor,
        [srcKey + "font.size"]: gd.layout.annotations[0].font.size,
        [thKey + "y"]: gd._fullLayout.annotations[1].y,
        [thKey + "yanchor"]: gd._fullLayout.annotations[1].yanchor,
        [thKey + "font.size"]: gd.layout.annotations[1].font.size
    };
    const mobileBase = {
        "margin.t": 74, "margin.b": 60, "margin.l": 34, "margin.r": 20,
        "margin.autoexpand": false, "height": 430, "title.font.size": 12, "title.y": 0.986,
        "xaxis.tickfont.size": 9, "legend.font.size": 9,
        [srcKey + "yanchor"]: "top", [srcKey + "font.size"]: 8.5,
        [thKey + "yanchor"]: "top", [thKey + "font.size"]: 9
    };
    Object.assign(mobileBase, __MOBILE_AXIS__);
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
        const parts = gd.layout.title.text.match(/^(<b>.*?<\\/b>)(?:<br><span[^>]*>(.*)<\\/span>)?$/);
        const titleChars = Math.max(18, Math.floor((window.innerWidth - 64) / 8.5));
        const subChars = Math.max(26, titleChars + 16);
        if (!parts) {
            const lines = wrapLines(gd.layout.title.text.replace(/<[^>]*>/g, " "), subChars);
            return { html: lines.join("<br>"), rows: lines.length };
        }
        const titleLines = wrapLines(parts[1].replace(/^<b>(.*)<\\/b>$/, "$1"), titleChars);
        const subLines = parts[2] === undefined ? [] : wrapLines(parts[2].replace(/<br\\s*\\/?>/gi, " "), subChars);
        return {
            html: "<b>" + titleLines.join("<br>") + "</b>" + (subLines.length ? "<br><span style='font-size:11.5px;color:#475569;'>" + subLines.join("<br>") + "</span>" : ""),
            rows: titleLines.length + subLines.length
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
        const mTitle = buildMobileTitle();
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
            const titleEl = gd.querySelector(".gtitle");
            const legendEl = gd.querySelector(".legend");
            const titleH = titleEl ? titleEl.getBoundingClientRect().height : mTitle.rows * 17;
            const legendH = legendEl ? legendEl.getBoundingClientRect().height : 80;
            const marginT = Math.max(74, Math.ceil(titleH + legendH + 24));
            const sourceOffset = ticksGap + 12;
            const marginB = Math.ceil(sourceOffset + Math.max(39, srcLines.length * 11 + 21));
            const plotHeight = Math.max(220, size.h);
            const height = Math.ceil(marginT + plotHeight + marginB);
            gd.style.height = height + "px";
            setContainerHeight(height);
            return Plotly.relayout(gd, {
                "height": height,
                "margin.t": marginT,
                "margin.b": marginB,
                [srcKey + "y"]: -sourceOffset / plotHeight,
                [thKey + "y"]: -sourceOffset / plotHeight
            });
        };
        Plotly.relayout(gd, { ...mobileBase, "title.text": mTitle.html, [srcKey + "text"]: srcLines.join("<br>") })
            .then(fitMobileLayout)
            .then(fitMobileLayout);
    };
    window.addEventListener("resize", applyLayout);
    applyLayout();
})(document.getElementById("{plot_id}"));"""


def _write_clean_html(fp, out_html):
    fp.write_html(
        out_html,
        include_plotlyjs="cdn",
        config={"displayModeBar": False, "responsive": True},
        post_script=_MOBILE_POST_SCRIPT.replace("__MOBILE_AXIS__", json.dumps(MOBILE_AXIS, ensure_ascii=False)),
    )
    with open(out_html, "r", encoding="utf-8") as fh:
        html_s = fh.read().replace("<body>", '<body style="margin:0;padding:0;overflow:hidden;">')
    with open(out_html, "w", encoding="utf-8") as fh:
        fh.write(html_s)


def render_caputil_charts(lang, ser):
    global MOBILE_AXIS
    t = TEXTS[lang]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])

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
        local_min_i = max(i for i in after_max if y_vals[i] == after_min)
    key_indices = sorted({0, min_i, max_i, local_min_i, len(y_vals) - 1} - {None})

    all_v = y_vals + [mean_val]
    ymin_raw, ymax_raw = min(all_v), max(all_v)
    ymin = np.floor((ymin_raw - 2.2) / 2.0) * 2.0
    ymax = np.ceil((ymax_raw + 2.5) / 2.0) * 2.0
    step = 2.0 if (ymax - ymin) <= 24 else 4.0

    tick_pos = [i for i in range(len(quarters)) if i % 2 == 0]
    mobile_pos = list(range(0, len(quarters), 4))
    if mobile_pos and len(quarters) - 1 - mobile_pos[-1] < 4:
        mobile_pos[-1] = len(quarters) - 1
    elif not mobile_pos:
        mobile_pos = [0]

    # 1. Statisches PNG
    fig, ax = plt.subplots(figsize=(8.2, 5.4), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.10, right=0.94, top=0.82, bottom=0.25)
    fig.suptitle(t["title"], x=0.10, y=0.96, ha="left", fontsize=11.5, fontweight="bold", color="#0F172A")
    fig.text(0.10, 0.915, t["sub"], ha="left", fontsize=8.0, color="#64748B")

    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_yticks(np.arange(ymin, ymax + step * 0.1, step))
    ax.set_xlim(-0.8, len(quarters) + 1.4)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, pos: fmt_axis_tick(x)))
    ax.tick_params(axis="y", colors="#475569", labelsize=8.5, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=8.0, rotation=45, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")

    ax.plot(x_idx, y_vals, color="#1B3A6B", lw=2.3, label=t["leg_q"], zorder=3)
    ax.axhline(mean_val, color="#D97706", lw=1.8, linestyle="--", label=t["leg_mean"], zorder=2)
    ax.scatter([x_idx[i] for i in key_indices], [y_vals[i] for i in key_indices], color="#1B3A6B", s=22, zorder=4)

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
    ax.set_xticklabels([quarter_label(quarters[i], lang) for i in tick_pos], ha="right")

    ax.text(-0.01, 1.02, t["ylabel"], transform=ax.transAxes, ha="right", va="bottom", fontsize=7.8, color="#475569")
    ax.text(0.5, -0.24, t["xlabel"], transform=ax.transAxes, ha="center", va="top", fontsize=8.3, color="#475569")
    ax.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.01), ncol=2, frameon=False, fontsize=7.8, columnspacing=1.5)
    fig.text(0.10, 0.015, f"{t['src']}{now_str}", fontsize=7.2, color="#64748B")
    fig.text(0.94, 0.015, "T.H.", fontsize=8.0, color="#94A3B8", ha="right")
    add_png_data_table(
        fig,
        [quarter_label(q, lang) for q in quarters],
        [(t["util_h"], y_vals)],
        t["table_header"],
        use_c,
        max_cols=13,
    )
    plt.savefig(f"static/kapazitaetsauslastung/kapazitaetsauslastung{t['sfx']}.png", dpi=300)
    plt.close()

    # 2. Interaktives HTML (ohne Einzelpunkt-Labels)
    fp = go.Figure()
    cd_q = [fmt_val(v, use_c) for v in y_vals]
    fp.add_trace(go.Scatter(
        x=quarters, y=[round(v, 1) for v in y_vals], customdata=cd_q,
        name=t["leg_q"], mode="lines", line=dict(color="#1B3A6B", width=2.4),
        hovertemplate=f"{t['leg_q']}: <b>%{{customdata}} %</b><extra></extra>"
    ))
    fp.add_trace(go.Scatter(
        x=quarters, y=[round(mean_val, 1)] * len(quarters), customdata=[fmt_val(mean_val, use_c)] * len(quarters),
        name=t["leg_mean"], mode="lines", line=dict(color="#D97706", width=1.9, dash="dash"),
        hovertemplate=f"{t['leg_mean']}: <b>%{{customdata}} %</b><extra></extra>"
    ))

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
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left"),
            dict(text="T.H.", x=1.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right"),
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
    _write_clean_html(fp, f"static/kapazitaetsauslastung/kapazitaetsauslastung{t['sfx']}.html")


def main():
    ser = fetch_bundesbank_caputil()
    render_caputil_charts("de", ser)
    render_caputil_charts("en", ser)
    print(f"[OK] Kapazitätsauslastung (DE & EN) bis {ser.index[-1]} erzeugt.")


if __name__ == "__main__":
    main()
