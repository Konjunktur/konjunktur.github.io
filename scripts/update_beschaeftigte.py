import os, io, re, csv, json, sys, time, textwrap, zipfile, requests
from operator import itemgetter
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import plotly.graph_objects as go
from chart_layout import (
    PNG_BOTTOM, RESPONSIVE_XAXIS_JS,
    compact_period_labels, month_tick_positions, add_png_footer,
)
from excel_doc_utils import (
    Workbook, pp_excel_number, pp_excel_month_label, pp_excel_title,
    pp_excel_section, pp_excel_formula_section, pp_recession_sources, pp_excel_stand,
)

os.makedirs("static/beschaeftigte", exist_ok=True)
D_USER = os.environ.get("DESTATIS_USER", "")
D_PASS = os.environ.get("DESTATIS_PASS", "")
G_BASE = "https://www-genesis." + "destatis.de/genesisWS/rest/2020/data"
CACHE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "cache", "42111-0004.csv")

MONATE_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
MONATE_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
MONATE_KURZ_DE = ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")
MONATE_KURZ_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

WZ_META = [
    ("WZ08-10", "Herstellung von Nahrungs- und Futtermitteln", "Manufacture of food products"),
    ("WZ08-11", "Getränkeherstellung", "Manufacture of beverages"),
    ("WZ08-12", "Tabakverarbeitung", "Manufacture of tobacco products"),
    ("WZ08-13", "Herstellung von Textilien", "Manufacture of textiles"),
    ("WZ08-14", "Herstellung von Bekleidung", "Manufacture of wearing apparel"),
    ("WZ08-15", "Herstellung von Leder, Lederwaren und Schuhen", "Manufacture of leather and related products"),
    ("WZ08-16", "Herstellung von Holz-, Flecht-, Korb- und Korkwaren (ohne Möbel)", "Manufacture of wood and of products of wood and cork (except furniture)"),
    ("WZ08-17", "Herstellung von Papier, Pappe und Waren daraus", "Manufacture of paper and paper products"),
    ("WZ08-18", "Herstellung von Druckerzeugnissen, Vervielfältigung von Ton-, Bild- und Datenträgern", "Printing and reproduction of recorded media"),
    ("WZ08-19", "Kokerei und Mineralölverarbeitung", "Manufacture of coke and refined petroleum products"),
    ("WZ08-20", "Herstellung von chemischen Erzeugnissen", "Manufacture of chemicals and chemical products"),
    ("WZ08-21", "Herstellung von pharmazeutischen Erzeugnissen", "Manufacture of basic pharmaceutical products and pharmaceutical preparations"),
    ("WZ08-22", "Herstellung von Gummi- und Kunststoffwaren", "Manufacture of rubber and plastic products"),
    ("WZ08-23", "Herstellung von Glas und Glaswaren, Keramik, Verarbeitung von Steinen und Erden", "Manufacture of other non-metallic mineral products"),
    ("WZ08-24", "Metallerzeugung und -bearbeitung", "Manufacture of basic metals"),
    ("WZ08-25", "Herstellung von Metallerzeugnissen", "Manufacture of fabricated metal products (except machinery and equipment)"),
    ("WZ08-26", "Herstellung von DV-Geräten, elektronischen und optischen Erzeugnissen", "Manufacture of computer, electronic and optical products"),
    ("WZ08-27", "Herstellung von elektrischen Ausrüstungen", "Manufacture of electrical equipment"),
    ("WZ08-28", "Maschinenbau", "Manufacture of machinery and equipment n.e.c."),
    ("WZ08-29", "Herstellung von Kraftwagen und Kraftwagenteilen", "Manufacture of motor vehicles, trailers and semi-trailers"),
    ("WZ08-30", "Sonstiger Fahrzeugbau", "Manufacture of other transport equipment"),
    ("WZ08-31", "Herstellung von Möbeln", "Manufacture of furniture"),
    ("WZ08-32", "Herstellung von sonstigen Waren", "Other manufacturing"),
    ("WZ08-33", "Reparatur und Installation von Maschinen und Ausrüstungen", "Repair and installation of machinery and equipment"),
]

TEXTS = {
    "de": {
        "m": MONATE_DE,
        "m_short": MONATE_KURZ_DE,
        "total_code": "WZ08-C",
        "total_name": "Verarbeitendes Gewerbe insgesamt",
        "title_prefix": "Beschäftigte",
        "sub": "Tätige Personen in Betrieben mit 20 und mehr tätigen Personen (Ursprungswerte)",
        "diff_title": "Differenz",
        "diff_unit": "Beschäftigte",
        "src": "Quelle: Statistisches Bundesamt | Stand: ",
        "date_fmt": "%d.%m.%Y",
        "comma": True,
        "sfx": ""
    },
    "en": {
        "m": MONATE_EN,
        "m_short": MONATE_KURZ_EN,
        "total_code": "WZ08-C",
        "total_name": "Manufacturing total",
        "title_prefix": "Employees",
        "sub": "Persons employed in local units with 20 or more persons employed (unadjusted data)",
        "diff_title": "Change",
        "diff_unit": "employees",
        "src": "Source: Federal Statistical Office | As of: ",
        "date_fmt": "%Y-%m-%d",
        "comma": False,
        "sfx": "_en"
    }
}

def fmt_num(val, use_comma, dec=1):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    s = f"{float(val):,.{dec}f}"
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".") if use_comma else s

def fmt_int(val, use_comma):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    s = f"{int(round(float(val))):,}"
    return s.replace(",", ".") if use_comma else s

def fmt_signed_int(val, use_comma):
    iv = int(round(float(val)))
    sign = "+" if iv > 0 else ("-" if iv < 0 else "±")
    s = f"{abs(iv):,}"
    if use_comma:
        s = s.replace(",", ".")
    return f"{sign}{s}"

def fmt_signed_pct(val, use_comma):
    fv = float(val)
    sign = "+" if fv > 0.005 else ("-" if fv < -0.005 else "±")
    s = f"{abs(fv):.1f}"
    if use_comma:
        s = s.replace(".", ",")
    return f"{sign}{s} %"

def _extract_payload(resp):
    if resp.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            return zf.read(next(n for n in zf.namelist() if n.endswith(".csv"))).decode("utf-8", errors="replace")
    return resp.text

def fetch_42111_0004():
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER oder DESTATIS_PASS fehlt.")
    headers = {"username": D_USER, "password": D_PASS, "Content-Type": "application/x-www-form-urlencoded"}
    data = {"name": "42111-0004", "area": "all", "compress": "false", "format": "ffcsv", "language": "de", "startyear": "2019"}
    r = requests.post(f"{G_BASE}/tablefile", headers=headers, data=data, timeout=60)
    r.raise_for_status()
    raw = _extract_payload(r)
    if raw.lstrip().startswith("{"):
        rj = requests.post(f"{G_BASE}/tablefile", headers=headers, data={**data, "job": "true"}, timeout=60)
        rj.raise_for_status()
        m = re.search(r"([0-9A-Z\-]+_[0-9]+)", str(json.loads(rj.text).get("Status", {}).get("Content", "")))
        if not m:
            raise RuntimeError("Destatis Job-ID nicht gefunden für 42111-0004")
        raw = ""
        for _ in range(24):
            time.sleep(2.5)
            txt = _extract_payload(requests.post(f"{G_BASE}/resultfile", headers=headers, data={"name": m.group(1), "area": "all", "compress": "false", "language": "de"}, timeout=60))
            if not txt.lstrip().startswith("{"):
                raw = txt
                break
        if not raw:
            raise RuntimeError("Destatis Job für 42111-0004 nicht rechtzeitig fertig.")

    rows = [row for row in csv.reader(io.StringIO(raw), delimiter=";", quotechar='"') if len(row) >= 5]
    hdr = [str(h).strip() for h in rows.pop(0)]
    df = pd.DataFrame([row[:len(hdr)] for row in rows if len(row) >= len(hdr)], columns=hdr)

    df = df[
        (df["2_variable_attribute_code"].astype(str).str.strip() == "DG") &
        (df["3_variable_attribute_code"].astype(str).str.strip() == "BETRIEBE") &
        (df["value_variable_code"].astype(str).str.strip() == "ERW012")
    ].copy()

    m_num = df["1_variable_attribute_code"].astype(str).str.extract(r"(\d+)", expand=False).str.zfill(2)
    df["ZEIT"] = df["time"].astype(str).str.strip() + "-" + m_num
    df["WZ"] = df["4_variable_attribute_code"].astype(str).str.strip()
    df["V"] = pd.to_numeric(df["value"].astype(str).str.replace(",", "."), errors="coerce")
    df = df.dropna(subset=["V"])
    df = df[df["ZEIT"] >= "2019-01"].copy()

    piv = df.pivot_table(index="ZEIT", columns="WZ", values="V", aggfunc="first").sort_index()
    wz_codes = [c for c, _, _ in WZ_META if c in piv.columns]
    piv = piv[wz_codes].dropna(how="all")
    piv["WZ08-C"] = piv[wz_codes].sum(axis=1, min_count=len(wz_codes))
    return piv

def load_cached_pivot():
    if not os.path.isfile(CACHE_PATH):
        raise FileNotFoundError(f"Destatis-Cache fehlt: {CACHE_PATH}")
    df = pd.read_csv(CACHE_PATH, sep=";", dtype=str, keep_default_na=False)
    piv = df.set_index("ZEIT").apply(pd.to_numeric, errors="coerce").sort_index()
    return piv

def detect_peaks_and_lows(y_vals):
    n = len(y_vals)
    if n == 0:
        return []
    if n <= 3:
        return list(range(n))
    pts = {0, n - 1}
    w = max(5, n // 12)
    for i in range(1, n - 1):
        left = max(0, i - w)
        right = min(n, i + w + 1)
        win = y_vals[left:right]
        if y_vals[i] == max(win) and y_vals[i] > y_vals[i - 1] and y_vals[i] >= y_vals[i + 1]:
            pts.add(i)
        elif y_vals[i] == min(win) and y_vals[i] < y_vals[i - 1] and y_vals[i] <= y_vals[i + 1]:
            pts.add(i)
    sorted_pts = sorted(pts)
    filtered = [next(iter(sorted_pts))]
    min_gap = max(8, n // 10)
    for idx in sorted_pts[1:-1]:
        if idx - filtered[-1] >= min_gap and (n - 1 - idx) >= min_gap:
            filtered.append(idx)
    if sorted_pts[-1] != filtered[-1]:
        filtered.append(sorted_pts[-1])
    return filtered

def compact_month_labels(months, m_short):
    return compact_period_labels(months, "de" if m_short == MONATE_KURZ_DE else "en")


def draw_compact_month_ticks(ax, months, m_short, step=4):
    ticks = month_tick_positions(months) if step != 1 else list(range(len(months)))
    labels = compact_period_labels([months[i] for i in ticks], "de" if m_short == MONATE_KURZ_DE else "en")
    ax.set_xticks(ticks)
    ax.set_xticklabels(labels, rotation=45, ha="right")

def choose_box_corner(y_vals, ymin, ymax):
    n = len(y_vals)
    y_norm = [(v - ymin) / (ymax - ymin) for v in y_vals]
    left_slice = y_norm[:max(1, int(n * 0.48))]
    right_slice = y_norm[min(n - 1, int(n * 0.52)):]

    scores = {
        "bl": min(left_slice),
        "tl": 1.0 - max(left_slice),
        "br": min(right_slice),
        "tr": 1.0 - max(right_slice),
    }
    scores["bl"] += 0.04
    scores["tl"] += 0.02
    return max(scores, key=scores.get)

def render_series_charts(lang, slug, code, title_name, ser):
    t = TEXTS[lang]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])

    s_clean = ser.dropna()
    months = list(s_clean.index)
    y_vals = [float(v) for v in s_clean.values]
    x_idx = np.arange(len(months))

    latest_ym = months[-1]
    latest_val = y_vals[-1]
    ref_2019_ym = f"2019-{latest_ym[5:7]}"
    has_ref = ref_2019_ym in s_clean.index
    ref_2019_val = float(s_clean.loc[ref_2019_ym]) if has_ref else next(iter(y_vals))
    ref_used_ym = ref_2019_ym if has_ref else next(iter(months))

    diff_abs = latest_val - ref_2019_val
    diff_pct = ((latest_val / ref_2019_val) - 1.0) * 100.0 if ref_2019_val != 0 else 0.0

    m_ref_name = t["m"][int(ref_used_ym[5:7]) - 1]
    m_cur_name = t["m"][int(latest_ym[5:7]) - 1]
    diff_line_1 = f"{t['diff_title']} {m_cur_name} {latest_ym[:4]} – {m_ref_name} {ref_used_ym[:4]}:"
    diff_line_2 = f"{fmt_signed_int(diff_abs, use_c)} {t['diff_unit']} ({fmt_signed_pct(diff_pct, use_c)})"

    full_title = f"{t['title_prefix']} – {title_name} ({code})"
    key_indices = detect_peaks_and_lows(y_vals)

    ymin_raw, ymax_raw = min(y_vals), max(y_vals)
    span = max(ymax_raw - ymin_raw, ymax_raw * 0.05, 50.0)
    ymin = ymin_raw - span * 0.28
    ymax = ymax_raw + span * 0.30

    corner = choose_box_corner(y_vals, ymin, ymax)
    box_pos = {
        "bl": (0.02, 0.05, "left", "bottom"),
        "tl": (0.02, 0.95, "left", "top"),
        "br": (0.98, 0.05, "right", "bottom"),
        "tr": (0.98, 0.95, "right", "top"),
    }[corner]

    # 1. Statisches PNG (kompakt ohne Legende)
    title_lines = textwrap.wrap(full_title, width=72, break_long_words=False, break_on_hyphens=False)
    title_rows = max(1, len(title_lines))
    sub_y = 0.905 if title_rows == 1 else 0.905 - (title_rows - 1) * 0.045
    fig, ax = plt.subplots(figsize=(8.2, 5.2), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.95, top=0.86 - (title_rows - 1) * 0.055, bottom=PNG_BOTTOM)
    fig.suptitle("\n".join(title_lines), x=0.09, y=0.96, ha="left", va="top", linespacing=1.0, fontsize=12.5, fontweight="bold", color="#0F172A")
    fig.text(0.09, sub_y, t["sub"], ha="left", fontsize=8.0, color="#64748B")

    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(-1.5, len(months) + 2.5)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, pos: fmt_int(x, use_c)))
    ax.tick_params(axis="y", colors="#475569", labelsize=8.8, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=8.0, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")

    ax.plot(x_idx, y_vals, color="#1B3A6B", lw=2.3, zorder=3)
    ax.scatter([x_idx[i] for i in key_indices], [y_vals[i] for i in key_indices], color="#1B3A6B", s=22, zorder=4)

    for idx_k in key_indices:
        yv = y_vals[idx_k]
        if idx_k == len(y_vals) - 1:
            headroom = ymax - yv
            dy = min(span * 0.055, max(span * 0.02, headroom * 0.35))
            ax.text(
                x_idx[idx_k], yv + dy, fmt_int(yv, use_c),
                fontsize=8.2, fontweight="bold", color="#1B3A6B",
                ha="center", va="bottom", zorder=5,
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=0.5),
            )
            continue
        is_peak = (idx_k == 0 and y_vals[1] <= yv) or (0 < idx_k < len(y_vals) - 1 and yv >= y_vals[idx_k - 1] and yv >= y_vals[idx_k + 1])
        dy = span * 0.048 if is_peak else -span * 0.058
        va = "bottom" if is_peak else "top"
        ha = "left" if idx_k == 0 else "center"
        ax.text(x_idx[idx_k], yv + dy, fmt_int(yv, use_c), fontsize=7.3, fontweight="bold", color="#0F172A", ha=ha, va=va, zorder=5)

    bx_m, by_m, ha_m, va_m = box_pos
    ax.text(
        bx_m, by_m, f"{diff_line_1}\n{diff_line_2}",
        transform=ax.transAxes, ha=ha_m, va=va_m, fontsize=7.8, fontweight="bold", color="#0F172A",
        bbox=dict(boxstyle="round,pad=0.45", facecolor="white", edgecolor="#CBD5E1", linewidth=1.0), zorder=6
    )

    draw_compact_month_ticks(ax, months, t["m_short"], step=4)
    add_png_footer(fig, t["src"], now_str)
    plt.savefig(f"static/beschaeftigte/{slug}{t['sfx']}.png", dpi=300)
    plt.close()

    # 2. Interaktives HTML (kompakt ohne Legende & ohne Scrollbalken)
    fp = go.Figure()
    custom_y = [fmt_num(v, use_c) for v in y_vals]
    fp.add_trace(go.Scatter(
        x=months, y=y_vals, customdata=custom_y,
        name=t["title_prefix"], mode="lines", line=dict(color="#1B3A6B", width=2.4), showlegend=False,
        hovertemplate=f"{t['title_prefix']}: <b>%{{customdata}}</b><extra></extra>"
    ))
    t_vals = [m for m in months if int(m[5:7]) in (1, 5, 9)]
    t_text = compact_month_labels(t_vals, t["m_short"])
    m_vals = [m for m in t_vals if m.endswith("-01")]
    m_text = compact_month_labels(m_vals, t["m_short"])
    fp.update_layout(
        title=dict(text=f"<b>{full_title}</b><br><span style='font-size:11.5px;color:#475569;'>{t['sub']}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=16, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False, showlegend=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        margin=dict(l=52, r=24, t=68, b=95), height=430,
        annotations=[
            dict(
                text=f"<b>{diff_line_1}</b><br><b>{diff_line_2}</b>",
                x=bx_m, y=by_m, xref="paper", yref="paper", showarrow=False, align="left",
                xanchor=ha_m, yanchor=va_m,
                font=dict(size=11, color="#0F172A"),
                bgcolor="white", bordercolor="#CBD5E1", borderwidth=1, borderpad=6
            ),
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.30, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left", align="left"),
            dict(text="T.H.", x=1.0, y=-0.30, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right")
        ]
    )
    fp.update_xaxes(type="category", fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", tickmode="array", tickvals=t_vals, ticktext=t_text, tickfont=dict(size=10.5, color="#475569"))
    fp.update_yaxes(range=[ymin, ymax], fixedrange=True, gridcolor="#E2E8F0", tickformat=",.0f", separatethousands=True, tickfont=dict(size=10.5, color="#475569"))
    if use_c:
        fp.update_layout(separators=",.")

    mobile_axis = {"xaxis.tickvals": m_vals, "xaxis.ticktext": m_text, "xaxis.tickangle": 0}
    post_script = """(function(gd) {
    const srcKey = "annotations[1].";
    const thKey = "annotations[2].";
    const desktopHeight = gd.layout.height;
    const desktopDivHeight = gd.style.height;
    const setContainerHeight = h => {
        if (window.frameElement) window.frameElement.style.height = h + "px";
        if (gd.parentElement) gd.parentElement.style.height = h + "px";
    };
    setContainerHeight(desktopHeight);
    const desktopLegend = gd.layout.legend || { y: 1.02, yanchor: "top", font: { size: 9 } };
    const desktopLayout = {
        "legend.y": desktopLegend.y,
        "legend.yanchor": desktopLegend.yanchor,
        "legend.font.size": desktopLegend.font.size,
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
        [srcKey + "text"]: gd.layout.annotations[1].text,
        [srcKey + "y"]: gd._fullLayout.annotations[1].y,
        [srcKey + "yanchor"]: gd._fullLayout.annotations[1].yanchor,
        [srcKey + "align"]: gd.layout.annotations[1].align,
        [srcKey + "font.size"]: gd.layout.annotations[1].font.size,
        [thKey + "y"]: gd._fullLayout.annotations[2].y,
        [thKey + "yanchor"]: gd._fullLayout.annotations[2].yanchor,
        [thKey + "align"]: gd.layout.annotations[2].align,
        [thKey + "font.size"]: gd.layout.annotations[2].font.size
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
        const srcLines = wrapLines(gd.layout.annotations[1].text, srcMaxChars);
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
            const legendTop = titleTop + Math.ceil(titleHeight) + 18;
            const marginT = Math.ceil(legendTop + legendHeight + 14);
            const sourceOffset = ticksGap + 10;
            const marginB = Math.ceil(sourceOffset + Math.max(16, srcLines.length * 12) + 12);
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
})(document.getElementById("{plot_id}"));""" + json.dumps(mobile_axis, ensure_ascii=False) + """);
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
            const titleChars = Math.max(20, Math.floor((window.innerWidth - 72) / 6.4));
            const subChars = Math.max(28, titleChars + 18);
            if (!parts) {
                const lines = wrapLines(gd.layout.title.text.replace(/<[^>]*>/g, ""), subChars);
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
                if (textTrace >= 0) Plotly.restyle(gd, {"text": [fullText], "textfont.size": [10]}, textTrace);
                Plotly.relayout(gd, desktopLayout);
                return;
            }
            if (textTrace >= 0) Plotly.restyle(gd, {"text": [mobileText], "textfont.size": [8]}, textTrace);
            const mTitle = buildMobileTitle();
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
                const marginT = Math.max(56, Math.ceil(mTitle.rows * 17 + 14));
                const sourceOffset = ticksGap + 12;
                const marginB = Math.ceil(sourceOffset + 24);
                const plotHeight = Math.max(220, size.h);
                const height = Math.ceil(marginT + plotHeight + marginB);
                gd.style.height = height + "px";
                setContainerHeight(height);
                return Plotly.relayout(gd, {
                    "height": height,
                    "margin.t": marginT,
                    "margin.b": marginB,
                    [srcKey + "y"]: -sourceOffset / plotHeight,
                    [thKey + "y"]: -(sourceOffset + 14) / plotHeight
                });
            };
            Plotly.relayout(gd, { ...mobileBase, "title.text": mTitle.html })
                .then(fitMobileLayout)
                .then(fitMobileLayout);
        };
        window.addEventListener("resize", applyLayout);
        applyLayout();
    })(document.getElementById("{plot_id}"));"""
    out_html = f"static/beschaeftigte/{slug}{t['sfx']}.html"
    post_script = post_script.replace("__MOBILE_AXIS__", json.dumps(mobile_axis, ensure_ascii=False))
    fp.write_html(out_html, include_plotlyjs="cdn", config={"displayModeBar": False, "responsive": True}, post_script=post_script + "\n" + RESPONSIVE_XAXIS_JS)
    with open(out_html, "r", encoding="utf-8") as fh:
        html_s = fh.read().replace("<body>", '<body style="margin:0;padding:0;overflow:hidden;">')
    with open(out_html, "w", encoding="utf-8") as fh:
        fh.write(html_s)

def write_beschaeftigte_documentation(piv, ordered_items):
    os.makedirs("static/downloads", exist_ok=True)
    stand = pp_excel_stand()

    for lang in ("de", "en"):
        is_de = lang == "de"
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Beschäftigte im Verarbeitenden Gewerbe nach Wirtschaftszweigen"
            if is_de else
            "Methodology and data – Manufacturing employment by economic sector"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        pp_excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Beschäftigte im Verarbeitenden Gewerbe nach Wirtschaftszweigen"
            if is_de else
            "Methodology and data documentation: Manufacturing employment by economic sector",
            ("Automatisch erzeugt aus scripts/update_beschaeftigte.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Dezimaltrennzeichen: Komma (DE), z. B. 2,3 %; alle Werte sind numerisch und direkt nachrechenbar.")
            if is_de else
            ("Generated automatically from scripts/update_beschaeftigte.py | Created: " + stand
             + " | Data as of: " + stand + " | Decimal separator: point (EN), e.g. 2.3%; all values are numeric and can be recalculated directly."),
            6, lang,
        )
        if is_de:
            overview_headers = ["Nr.", "WZ-Code", "Bezeichnung", "Einheit", "Bereinigungsstand", "Aktualisierungsrhythmus"]
        else:
            overview_headers = ["No.", "WZ code", "Designation", "Unit", "Adjustment status", "Update frequency"]
        overview = [
            [slug[:2], code, de_lbl if is_de else en_lbl,
             "Personen" if is_de else "Persons",
             "Ursprungswerte, unbereinigt" if is_de else "Unadjusted, raw values",
             "Monatlich" if is_de else "Monthly"]
            for slug, code, de_lbl, en_lbl in ordered_items
        ]
        pp_excel_section(
            ws, 4, "Übersicht der 25 Wirtschaftszweige/Grafiken" if is_de else "Overview of the 25 industries/charts",
            overview_headers, overview, lang, decimals=None,
        )
        for column, width in enumerate((7, 14, 66, 16, 34, 24), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        pp_excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Tabellennummern und Codes entsprechen scripts/update_beschaeftigte.py. Abrufstand: " + stand)
            if is_de else
            ("All table numbers and codes correspond to scripts/update_beschaeftigte.py. Retrieved: " + stand),
            6, lang,
        )
        if is_de:
            source_headers = ["Grafik", "Quelle", "Tabellennummer", "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
            source_rows = [[
                "1–25", "Statistisches Bundesamt (Destatis)", "42111-0004",
                "ERW012; 2_variable_attribute_code = DG; 3_variable_attribute_code = BETRIEBE; 4_variable_attribute_code = WZ-Code; 1_variable_attribute_code = Monat",
                "Tätige Personen in Betrieben mit 20 und mehr tätigen Personen (Ursprungswerte); WZ08-C = Summe der 24 Branchen",
                stand,
            ]]
            source_note = (
                "Stand: " + stand + " – Alle Tabellennummern und Codes entsprechen scripts/update_beschaeftigte.py; Abruf über GENESIS-REST (genesisWS/rest/2020/data/tablefile). "
                "Die Grafiken zeigen keine Rezessionsschattierung; die SVR-/Bundesbank-Quellen dienen der Einordnung der Schwächephase 2023/2024."
            )
        else:
            source_headers = ["Chart", "Source", "Table number", "Row codes / series code", "Data collection note", "Retrieved"]
            source_rows = [[
                "1-25", "Federal Statistical Office (Destatis)", "42111-0004",
                "ERW012; 2_variable_attribute_code = DG; 3_variable_attribute_code = BETRIEBE; 4_variable_attribute_code = WZ code; 1_variable_attribute_code = month",
                "Persons employed in local units with 20 or more persons employed (unadjusted data); WZ08-C = sum of the 24 sectors",
                stand,
            ]]
            source_note = (
                "As of: " + stand + " – All table numbers and codes correspond to scripts/update_beschaeftigte.py; retrieved via GENESIS REST (genesisWS/rest/2020/data/tablefile). "
                "The charts show no recession shading; the SVR/Bundesbank sources serve to classify the 2023/2024 slowdown."
            )
        source_rows += pp_recession_sources("1–25" if is_de else "1-25", is_de, stand)
        pp_excel_section(ws, 4, "Amtliche Tabellen und Codes" if is_de else "Official tables and codes",
                         source_headers, source_rows, lang, note=source_note)
        for column, width in enumerate((12, 46, 20, 76, 72, 18), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        ws.sheet_view.showGridLines = False
        pp_excel_title(
            ws,
            "Zeitreihen (Daten) – alle 25 Wirtschaftszweige" if is_de else "Time series (data) – all 25 industries",
            ("Amtliche Beschäftigtenzahlen aller 25 Wirtschaftszweige und daraus berechnete Ergebnisse. Stand: " + stand
             + ". Format: 0,0 (Dezimalkomma); leere Zellen = kein amtlicher Wert.")
            if is_de else
            ("Official employment figures for all 25 industries and calculated results. As of: " + stand
             + ". Format: 0.0 (decimal point); empty cells = no official value."),
            5, lang,
        )
        if is_de:
            raw_headers = ["Zeitraum", "WZ-Code", "Bezeichnung", "Beschäftigte (Personen)"]
            result_headers = ["Zeitraum", "Veränderung ggü. Vorjahresmonat (%)", "Veränderung ggü. gleichem Monat 2019 (%)"]
            detail_headers = ["Begriff", "Definition / Formel"]
            detail_rows = [
                ["Monatlicher amtlicher Wert",
                 "Wert_t = ERW012-Wert des WZ-Codes für Monat t (tätige Personen in Betrieben mit 20 und mehr tätigen Personen, Ursprungswerte, keine Saison- oder Kalenderbereinigung)."],
                ["Gesamtreihe WZ08-C",
                 "WZ08-C_t = Summe der 24 WZ08-Branchenwerte im Monat t (nur berechnet, wenn alle 24 Branchen einen Wert haben)."],
                ["Veränderung ggü. Vorjahresmonat",
                 "g_t = (Wert_t / Wert_(t-12) - 1) x 100 in %; t-12 ist derselbe Monat des Vorjahres."],
                ["Veränderung ggü. 2019",
                 "d_t = (Wert_t / Wert_(t-12 im Jahr 2019) - 1) x 100 in %; entspricht der in der Grafik ausgewiesenen Differenz zum gleichen Monat 2019."],
                ["Bereinigungsstand und Markierungen",
                 "Alle Ausgangswerte sind Ursprungswerte ohne Saison- und Kalenderbereinigung. Die Grafiken enthalten keine Rezessionsschattierung."],
            ]
        else:
            raw_headers = ["Period", "WZ code", "Designation", "Employees (persons)"]
            result_headers = ["Period", "Year-on-year change (%)", "Change vs. the same month of 2019 (%)"]
            detail_headers = ["Term", "Definition / formula"]
            detail_rows = [
                ["Monthly official value",
                 "value_t = ERW012 value of the WZ code for month t (persons employed in local units with 20 or more persons employed, unadjusted data, no seasonal or calendar adjustment)."],
                ["Total series WZ08-C",
                 "WZ08-C_t = sum of the 24 WZ08 industry values in month t (computed only if all 24 sectors have a value)."],
                ["Year-on-year change",
                 "g_t = (value_t / value_(t-12) - 1) x 100 in %; t-12 is the same month of the previous year."],
                ["Change vs. 2019",
                 "d_t = (value_t / value_(same month in 2019) - 1) x 100 in %; corresponds to the change vs. the same month of 2019 shown in the chart."],
                ["Adjustment status and markers",
                 "All source values are unadjusted, without seasonal or calendar adjustment. The charts contain no recession shading."],
            ]

        row = 4
        months = list(piv.index)
        month_rows = {month: index for index, month in enumerate(months)}
        for slug, code, de_lbl, en_lbl in ordered_items:
            name = de_lbl if is_de else en_lbl
            rank = slug[:2]
            raw_start = row + 2
            raw_rows = [
                [pp_excel_month_label(month, lang), code, name, pp_excel_number(piv.loc[month, code])]
                for month in months
            ]
            row = pp_excel_section(
                ws, row, (f"Grafik {rank}: {name} – amtliche Ausgangswerte (Ursprungswerte)" if is_de
                          else f"Chart {rank}: {name} – official source values (unadjusted)"),
                raw_headers, raw_rows, lang, decimals=None,
            )
            result_rows = []
            for month in months:
                raw_r = raw_start + month_rows[month]
                prior = f"{int(month[:4]) - 1:04d}-{month[5:7]}"
                ref_2019 = f"2019-{month[5:7]}"
                prior_r = (raw_start + month_rows[prior]) if prior in month_rows else None
                ref_r = (raw_start + month_rows[ref_2019]) if ref_2019 in month_rows else None
                current = pp_excel_number(piv.loc[month, code])
                yoy = (f"=(D{raw_r}-D{prior_r})/D{prior_r}*100"
                       if current is not None and prior_r is not None
                       and pp_excel_number(piv.loc[prior, code]) else None)
                change_2019 = (f"=(D{raw_r}-D{ref_r})/D{ref_r}*100"
                               if current is not None and ref_r is not None
                               and pp_excel_number(piv.loc[ref_2019, code]) else None)
                result_rows.append([
                    pp_excel_month_label(month, lang),
                    yoy, change_2019,
                ])
            row = pp_excel_formula_section(
                ws, row, f"{rank}. " + ("berechnete Ergebnisse" if is_de else "calculated results"),
                result_headers, result_rows, lang, decimals=2,
            )
        row = pp_excel_section(
            ws, row,
            "Berechnungsweise im Detail (Formeln und Herleitung)" if is_de
            else "Calculation in detail (formulas and derivation)",
            detail_headers, detail_rows, lang,
        )

        ws.column_dimensions["A"].width = 22
        for column in range(2, 6):
            ws.column_dimensions[chr(64 + column)].width = 42
        ws.freeze_panes = "B5"

        out_path = ("static/downloads/dokumentation_beschaeftigte_industrie_de.xlsx" if is_de
                    else "static/downloads/documentation_manufacturing_employment_en.xlsx")
        wb.save(out_path)
        print(f"Excel-Dokumentation erstellt: {out_path}")


def main(cache=False):
    if cache:
        piv = load_cached_pivot()
    else:
        try:
            piv = fetch_42111_0004()
        except RuntimeError:
            piv = load_cached_pivot()
    latest_row = piv.iloc[-1]

    ranked_wz = sorted(
        [(code, de_lbl, en_lbl, float(latest_row.get(code, 0.0))) for code, de_lbl, en_lbl in WZ_META if code in piv.columns],
        key=itemgetter(3),
        reverse=True
    )

    ordered_items = [("00_wz08_c_gesamt", "WZ08-C", TEXTS["de"]["total_name"], TEXTS["en"]["total_name"])]
    for rank_idx, (code, de_lbl, en_lbl, _) in enumerate(ranked_wz, start=1):
        slug = f"{rank_idx:02d}_{code.lower().replace('-', '_')}"
        ordered_items.append((slug, code, de_lbl, en_lbl))

    meta_out = []
    for slug, code, de_lbl, en_lbl in ordered_items:
        render_series_charts("de", slug, code, de_lbl, piv[code])
        render_series_charts("en", slug, code, en_lbl, piv[code])
        meta_out.append({"slug": slug, "code": code, "de": de_lbl, "en": en_lbl})

    with open("static/beschaeftigte/order.json", "w", encoding="utf-8") as fh:
        json.dump(meta_out, fh, ensure_ascii=False, indent=2)
    print(f"[OK] {len(ordered_items)} Grafiken (DE & EN) bis {piv.index[-1]} erzeugt.")
    write_beschaeftigte_documentation(piv, ordered_items)

if __name__ == "__main__":
    main(cache="--cache" in sys.argv)
