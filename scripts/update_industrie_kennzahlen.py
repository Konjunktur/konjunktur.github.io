import os, io, re, csv, json, sys, time, zipfile, textwrap, requests
from operator import itemgetter
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import plotly.graph_objects as go
from chart_layout import (
    PNG_BOTTOM, RESPONSIVE_XAXIS_JS,
    compact_period_labels, standard_time_tick_positions, add_png_footer, legend_kwargs,
)
from chart_template import save_standard_html, save_standard_png, save_standard_table_png
from plotly.subplots import make_subplots
from recession_shading import (
    add_mpl_recession_bands,
    add_plotly_recession_bands,
    recession_source_suffix,
)
from excel_doc_utils import (
    Workbook, pp_excel_number, pp_excel_month_label, pp_excel_title,
    pp_excel_section, pp_excel_formula_section, pp_excel_standardize_series_formats,
    pp_excel_add_recession_methodology, pp_recession_sources, pp_excel_stand,
)

os.makedirs("static/industrie", exist_ok=True)

D_USER = os.environ.get("DESTATIS_USER", "")
D_PASS = os.environ.get("DESTATIS_PASS", "")
G_BASE = "https://www-genesis." + "destatis.de/genesisWS/rest/2020/data"
CACHE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "cache", "industrie_kennzahlen_42111-0004.csv")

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
        "table_header": "Kennzahl",
        "total_name": "Verarbeitendes Gewerbe insgesamt",
        "title_sub": "Umsatz, Arbeitsstunden, Beschäftigte, Löhne – Veränderung gegenüber Vorjahr in %",
        "leg": (
            "Umsatz (linke Skala)",
            "Geleistete Arbeitsstunden (linke Skala)",
            "Bruttolöhne/-gehälter je Beschäftigten (linke Skala)",
            "Beschäftigte (rechte Skala)"
        ),
        "src": "Quelle: Statistisches Bundesamt, eigene Berechnungen | Stand: ",
        "date_fmt": "%d.%m.%Y",
        "comma": True,
        "sfx": ""
    },
    "en": {
        "m": MONATE_EN,
        "m_short": MONATE_KURZ_EN,
        "table_header": "Indicator",
        "total_name": "Manufacturing total",
        "title_sub": "Turnover, Hours Worked, Employees, Wages – Year-on-year change in %",
        "leg": (
            "Turnover (left scale)",
            "Hours worked (left scale)",
            "Gross wages and salaries per employee (left scale)",
            "Employees (right scale)"
        ),
        "src": "Source: Federal Statistical Office, own calculations | As of: ",
        "date_fmt": "%Y-%m-%d",
        "comma": False,
        "sfx": "_en"
    }
}


def fmt_rate(val, use_comma):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    s = f"{float(val):.1f}"
    return s.replace(".", ",") if use_comma else s


def fmt_axis(val, use_comma):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    v = round(float(val), 1)
    if v == 0:
        v = 0.0
    s = f"{v:.1f}".rstrip("0").rstrip(".")
    return s.replace(".", ",") if use_comma else s


def compact_month_labels(months, m_short):
    return compact_period_labels(months, "de" if m_short[0] == "Jan" and m_short[2] == "Mrz" else "en")


def draw_compact_month_ticks(ax, months, m_short):
    ticks = standard_time_tick_positions(months)
    ax.set_xticks(ticks)
    ax.set_xticklabels(compact_period_labels([months[i] for i in ticks], "de" if m_short[2] == "Mrz" else "en"), rotation=0, ha="center")


def add_png_data_table(fig, period_labels, rows, indicator_header, use_comma, max_cols=13):
    labels = list(period_labels)
    chunks = [labels[i:i + max_cols] for i in range(0, len(labels), max_cols)] or [labels]
    chunk_height = 0.62
    chunk_gap = 0.07
    label_gap = 0.06
    bottom_margin = 0.48
    source_y_inches = 0.10
    original_height = fig.get_figheight()
    fig.canvas.draw()
    label_bottoms = [
        label.get_window_extent().y0 / float(fig.dpi)
        for ax in fig.axes
        for label in ax.get_xticklabels()
        if str(label.get_text()).strip()
    ]
    label_bottom = min(label_bottoms) if label_bottoms else PNG_BOTTOM * original_height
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
        table_ax = fig.add_axes((0.11, bottom / new_height, 0.77, chunk_height / new_height))
        table_ax.axis("off")
        cell_text = []
        for label, values in rows:
            values = list(values)[chunk_index * max_cols:(chunk_index + 1) * max_cols][:len(chunk_labels)]
            values += [np.nan] * (len(chunk_labels) - len(values))
            cell_text.append([label, *["" if value is None or not np.isfinite(value) else fmt_rate(value, use_comma) for value in values]])
        indicator_width = 0.30 if max(len(str(label)) for label, _ in rows) > 20 else 0.24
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
            if row == 0:
                cell.set_facecolor("#E2E8F0")
                cell.get_text().set_weight("bold")
            elif column == 0:
                cell.set_facecolor("#F8FAFC")
                cell.get_text().set_weight("bold")
            else:
                cell.set_facecolor("white")


def _normalized_label(value):
    s = str(value).strip().lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def verify_wage_calculation(df, wage_per_emp):
    label_col = next((c for c in df.columns if str(c).endswith("value_variable_label")), None)
    if label_col is not None:
        wage_labels = " ".join(_normalized_label(v) for v in df.loc[df["VAR"] == "VST003", label_col].dropna().unique())
        emp_labels = " ".join(_normalized_label(v) for v in df.loc[df["VAR"] == "ERW012", label_col].dropna().unique())
        wage_ok = ("bruttolohn" in wage_labels and "gehalt" in wage_labels) or "bruttoloehne" in wage_labels
        if not wage_ok or "beschaeftigt" not in emp_labels:
            raise RuntimeError(f"Destatis-Prüfung fehlgeschlagen: VST003={wage_labels!r}, ERW012={emp_labels!r}")
    source = df[df["VAR"].isin(["VST003", "ERW012"])].pivot_table(index="ZEIT", columns=["WZ", "VAR"], values="V", aggfunc="first")
    for wz in wage_per_emp.columns:
        if (wz, "VST003") not in source.columns or (wz, "ERW012") not in source.columns:
            continue
        sub = source.xs(wz, level="WZ", axis=1)[["VST003", "ERW012"]].dropna()
        if sub.empty:
            continue
        expected = sub["VST003"] / sub["ERW012"]
        actual = wage_per_emp[wz].reindex(sub.index)
        if not np.allclose(expected.values, actual.values, rtol=1e-9, atol=1e-9, equal_nan=True):
            raise RuntimeError(f"Bruttolöhne/-gehälter je Beschäftigten ({wz}) weichen vom Quotienten der Ausgangsdaten ab.")
        return "VST003 / ERW012"
    raise RuntimeError("Keine Ausgangsdaten für die Prüfung der Bruttolöhne/-gehälter je Beschäftigten gefunden.")


def _extract_payload(resp):
    if resp.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            return zf.read(next(n for n in zf.namelist() if n.endswith(".csv"))).decode("utf-8", errors="replace")
    return resp.text


def derive_industrie_kennzahlen(df):
    target_vars = ("UMS002", "ARBST1", "ERW012", "VST003")
    wz_codes = [c for c, _, _ in WZ_META]
    raw_piv = {}
    for var_code in target_vars:
        sub = df[df["VAR"] == var_code]
        piv = sub.pivot_table(index="ZEIT", columns="WZ", values="V", aggfunc="first").sort_index()
        avail = [c for c in wz_codes if c in piv.columns]
        piv = piv[avail].dropna(how="all")
        piv["WZ08-C"] = piv[avail].sum(axis=1, min_count=len(avail))
        raw_piv[var_code] = piv
    common_idx = raw_piv["ERW012"].index.intersection(raw_piv["UMS002"].index).intersection(raw_piv["ARBST1"].index).intersection(raw_piv["VST003"].index).sort_values()
    for var_code in target_vars:
        raw_piv[var_code] = raw_piv[var_code].reindex(common_idx)
    wage_per_emp = raw_piv["VST003"] / raw_piv["ERW012"]
    wage_check = verify_wage_calculation(df, wage_per_emp)
    yoy = {}
    for key, mat in (("ums", raw_piv["UMS002"]), ("hrs", raw_piv["ARBST1"]), ("emp", raw_piv["ERW012"]), ("wag", wage_per_emp)):
        yoy_mat = (mat / mat.shift(12) - 1.0) * 100.0
        yoy[key] = yoy_mat[yoy_mat.index >= "2019-01"]
    yoy["emp_lvl"] = raw_piv["ERW012"][raw_piv["ERW012"].index >= "2019-01"]
    return yoy, wage_check, raw_piv, wage_per_emp


def save_kennzahlen_cache(df):
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    label_col = next((c for c in df.columns if str(c).endswith("value_variable_label")), None)
    out = df[["ZEIT", "WZ", "VAR", "V"]].copy()
    out["value_variable_label"] = df[label_col].astype(str) if label_col is not None else df["VAR"].astype(str)
    out.to_csv(CACHE_PATH, sep=";", index=False)
    print(f"[OK] Rohdaten-Cache gespeichert: {CACHE_PATH}")


def load_cached_kennzahlen():
    if not os.path.isfile(CACHE_PATH):
        raise FileNotFoundError(f"Destatis-Cache fehlt: {CACHE_PATH}")
    df = pd.read_csv(CACHE_PATH, sep=";", dtype=str, keep_default_na=False)
    df["V"] = pd.to_numeric(df["V"], errors="coerce")
    df = df.dropna(subset=["V"]).copy()
    return derive_industrie_kennzahlen(df)


def fetch_42111_0004_multi():
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER oder DESTATIS_PASS fehlt.")
    headers = {"username": D_USER, "password": D_PASS, "Content-Type": "application/x-www-form-urlencoded"}
    data = {"name": "42111-0004", "area": "all", "compress": "false", "format": "ffcsv", "language": "de", "startyear": "2018"}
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
    target_vars = {"UMS002", "ARBST1", "ERW012", "VST003"}
    df = df[
        (df["2_variable_attribute_code"].astype(str).str.strip() == "DG") &
        (df["3_variable_attribute_code"].astype(str).str.strip() == "BETRIEBE") &
        (df["value_variable_code"].astype(str).str.strip().isin(target_vars))
    ].copy()
    m_num = df["1_variable_attribute_code"].astype(str).str.extract(r"(\d+)", expand=False).str.zfill(2)
    df["ZEIT"] = df["time"].astype(str).str.strip() + "-" + m_num
    df["WZ"] = df["4_variable_attribute_code"].astype(str).str.strip()
    df["VAR"] = df["value_variable_code"].astype(str).str.strip()
    df["V"] = pd.to_numeric(df["value"].astype(str).str.replace(",", "."), errors="coerce")
    df = df.dropna(subset=["V"])
    df = df[df["ZEIT"] >= "2018-01"].copy()
    save_kennzahlen_cache(df)
    return derive_industrie_kennzahlen(df)


def nice_sym_range(vals):
    clean = [abs(float(v)) for v in vals if v is not None and not np.isnan(v)]
    m = max(clean) if clean else 10.0
    m = max(m * 1.15, 2.0)
    for step in (1.0, 2.0, 5.0, 10.0, 20.0, 25.0, 50.0, 100.0, 150.0, 200.0):
        lim = np.ceil(m / step) * step
        if lim / step <= 6:
            return -lim, lim, step
    step = 250.0
    lim = np.ceil(m / step) * step
    return -lim, lim, step


def render_multi_charts(lang, slug, code, title_name, s_ums, s_hrs, s_wag, s_emp):
    t = TEXTS[lang]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Federal Statistical Office | Business-cycle shading: GCEE/BBK/Destatis"
    months = list(s_emp.dropna().index)
    v_ums = [float(s_ums.get(m, np.nan)) for m in months]
    v_hrs = [float(s_hrs.get(m, np.nan)) for m in months]
    v_wag = [float(s_wag.get(m, np.nan)) for m in months]
    v_emp = [float(s_emp.get(m, np.nan)) for m in months]
    x_idx = np.arange(len(months))
    l_min, l_max, l_step = nice_sym_range(v_ums + v_hrs + v_wag)
    r_min, r_max, r_step = nice_sym_range(v_emp)
    c_ums, c_hrs, c_wag, c_emp = "#1B3A6B", "#7FA6C9", "#5C9E31", "#E03C31"
    full_title = f"{title_name} ({code})"

    # 1. PNG-Grafik (ohne Y-Achsenbeschriftung über den vertikalen Achsen)
    fig, ax1 = plt.subplots(figsize=(8.2, 5.8), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.11, right=0.88, top=0.74, bottom=PNG_BOTTOM)
    ax1.set_facecolor("#F8FAFC")
    ax1.set_ylim(l_min, l_max)
    ax1.set_yticks(np.arange(l_min, l_max + l_step * 0.1, l_step))
    ax1.set_xlim(-1.0, len(months) + 2.8)
    ax1.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, pos: fmt_axis(x, use_c)))
    ax1.tick_params(axis="y", colors="#475569", labelsize=8.5, length=0)
    ax1.tick_params(axis="x", colors="#475569", labelsize=8.0, rotation=90, length=3, color="#CBD5E1")
    ax1.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax1.axhline(0, color="#64748B", linewidth=0.9, zorder=1)
    ax1.set_axisbelow(True)
    shade_patches = add_mpl_recession_bands(ax1, months, lang)
    for s in ("top", "right", "left"):
        ax1.spines[s].set_visible(False)
    ax1.spines["bottom"].set_color("#94A3B8")

    ax2 = ax1.twinx()
    ax2.set_ylim(r_min, r_max)
    ax2.set_yticks(np.arange(r_min, r_max + r_step * 0.1, r_step))
    ax2.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, pos: fmt_axis(x, use_c)))
    ax2.tick_params(axis="y", colors="#475569", labelsize=8.5, length=0)
    for s in ("top", "right", "left", "bottom"):
        ax2.spines[s].set_visible(False)

    l1, = ax1.plot(x_idx, v_ums, color=c_ums, lw=2.1, label=t["leg"][0], zorder=3)
    l2, = ax1.plot(x_idx, v_hrs, color=c_hrs, lw=1.9, label=t["leg"][1], zorder=3)
    l3, = ax1.plot(x_idx, v_wag, color=c_wag, lw=1.9, label=t["leg"][2], zorder=3)
    l4, = ax2.plot(x_idx, v_emp, color=c_emp, lw=2.2, label=t["leg"][3], zorder=4)

    end_items = []
    for val, col, y0, y1 in (
        (v_ums[-1], c_ums, l_min, l_max),
        (v_hrs[-1], c_hrs, l_min, l_max),
        (v_wag[-1], c_wag, l_min, l_max),
        (v_emp[-1], c_emp, r_min, r_max),
    ):
        if not np.isnan(val):
            norm_y = (val - y0) / (y1 - y0)
            end_items.append([norm_y, val, col])
    end_items.sort(key=itemgetter(0))
    for k in range(1, len(end_items)):
        if end_items[k][0] - end_items[k - 1][0] < 0.055:
            end_items[k][0] = min(0.97, end_items[k - 1][0] + 0.055)
    for norm_y, orig_val, col in end_items:
        ax1.text(
            x_idx[-1] + 0.7, norm_y, fmt_rate(orig_val, use_c),
            transform=ax1.get_xaxis_transform(), fontsize=7.4, fontweight="bold",
            color=col, ha="left", va="center", zorder=6
        )

    draw_compact_month_ticks(ax1, months, t["m_short"])
    save_standard_png(
        fig, f"static/industrie/{slug}{t['sfx']}.png",
        full_title, t["title_sub"], source_text, now_str,
        handles=[l1, l2, l3, l4, *shade_patches],
        legend={"ncol": 2, "fontsize": 7.4, "columnspacing": 1.2, "handlelength": 1.8},
        left=0.11, right=0.88,
    )

    tbl_months = list(s_emp.dropna().index[-13:])
    tbl_labels = list(tbl_months)
    if lang == "de":
        tbl_rows = [
            ("Umsatz", v_ums[-len(tbl_months):]),
            ("Arbeitsstunden", v_hrs[-len(tbl_months):]),
            ("Löhne je Beschäftigten", v_wag[-len(tbl_months):]),
            ("Beschäftigte", v_emp[-len(tbl_months):]),
        ]
    else:
        tbl_rows = [
            ("Turnover", v_ums[-len(tbl_months):]),
            ("Hours worked", v_hrs[-len(tbl_months):]),
            ("Wages per employee", v_wag[-len(tbl_months):]),
            ("Employees", v_emp[-len(tbl_months):]),
        ]
    table_df = pd.DataFrame(
        [[fmt_rate(value, use_c) for value in values] for _, values in tbl_rows],
        index=[name for name, _ in tbl_rows],
        columns=tbl_labels,
    )
    table_df.insert(0, t["table_header"], table_df.index)
    save_standard_table_png(
        table_df, f"static/industrie/{slug}_tabelle{t['sfx']}.png",
        full_title, t["title_sub"], source_text, now_str,
    )

    # 2. Interaktive Plotly-HTML-Grafik
    fp = make_subplots(specs=[[{"secondary_y": True}]])
    for vals, name, col, sec_y in (
        (v_ums, t["leg"][0], c_ums, False),
        (v_hrs, t["leg"][1], c_hrs, False),
        (v_wag, t["leg"][2], c_wag, False),
        (v_emp, t["leg"][3], c_emp, True),
    ):
        cd = [fmt_rate(v, use_c) for v in vals]
        fp.add_trace(
            go.Scatter(
                x=months, y=[float(v) if not np.isnan(v) else None for v in vals],
                customdata=cd, name=name, mode="lines", line=dict(color=col, width=2.2),
                hovertemplate=f"{name.split(' (')[0]}:<br><b>%{{customdata}} %</b><extra></extra>"
            ),
            secondary_y=sec_y
        )
    add_plotly_recession_bands(fp, months, lang)
    t_pos = standard_time_tick_positions(months)
    t_vals = [months[i] for i in t_pos]
    t_text = compact_month_labels(t_vals, t["m_short"])
    m_vals = [m for m in t_vals if m.endswith("-01")]
    m_text = compact_month_labels(m_vals, t["m_short"])
    l_ticks = list(np.arange(l_min, l_max + l_step * 0.1, l_step))
    r_ticks = list(np.arange(r_min, r_max + r_step * 0.1, r_step))
    fp.update_layout(
        title=dict(text=f"<b>{full_title}</b><br><span style='font-size:11.5px;color:#475569;'>{t['title_sub']}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=15, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(orientation="h", x=0.0, y=1.03, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=10, color="#1E293B")),
        margin=dict(l=58, r=58, t=115, b=82), height=470,
        annotations=[
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.27, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left", align="left"),
            dict(text="T.H.", x=1.0, y=-0.27, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right", align="right")
        ]
    )
    fp.update_xaxes(type="category", fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", tickmode="array", tickvals=t_vals, ticktext=t_text, tickfont=dict(size=10.5, color="#475569"))
    fp.update_yaxes(range=[l_min, l_max], tickmode="array", tickvals=l_ticks, ticktext=[fmt_axis(v, use_c) for v in l_ticks], fixedrange=True, gridcolor="#E2E8F0", zeroline=True, zerolinecolor="#64748B", tickfont=dict(size=10.5, color="#475569"), secondary_y=False)
    fp.update_yaxes(range=[r_min, r_max], tickmode="array", tickvals=r_ticks, ticktext=[fmt_axis(v, use_c) for v in r_ticks], fixedrange=True, showgrid=False, zeroline=False, tickfont=dict(size=10.5, color="#475569"), secondary_y=True)
    if use_c:
        fp.update_layout(separators=",.")
    mobile_axis = {"xaxis.tickvals": m_vals, "xaxis.ticktext": m_text, "xaxis.tickangle": 0, "xaxis.ticks": "outside", "xaxis.ticklen": 9, "xaxis.tickwidth": 0}
    post_script = """(function(gd) {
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
        "margin.t": 95,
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
                const marginB = Math.ceil(sourceOffset + Math.max(48, srcLines.length * 12 + 28));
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
    out_html = f"static/industrie/{slug}{t['sfx']}.html"
    save_standard_html(fp, out_html, full_title, t["title_sub"], source_text, now_str)


def write_industrie_kennzahlen_documentation(yoy_data, raw_piv, wage_per_emp, ordered_items):
    os.makedirs("static/downloads", exist_ok=True)
    stand = pp_excel_stand()

    for lang in ("de", "en"):
        is_de = lang == "de"
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Umsatz, Arbeitsstunden, Beschäftigte, Löhne im Verarbeitenden Gewerbe"
            if is_de else
            "Methodology and data – Turnover, hours worked, employees and wages in manufacturing"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        pp_excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Umsatz, Arbeitsstunden, Beschäftigte, Löhne im Verarbeitenden Gewerbe nach Wirtschaftszweigen"
            if is_de else
            "Methodology and data documentation: Turnover, hours worked, employees and wages in manufacturing by economic sector",
            ("Automatisch erzeugt aus scripts/update_industrie_kennzahlen.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Dezimaltrennzeichen: Komma (DE), z. B. 2,3 %; alle Werte sind numerisch und direkt nachrechenbar.")
            if is_de else
            ("Generated automatically from scripts/update_industrie_kennzahlen.py | Created: " + stand
             + " | Data as of: " + stand + " | Decimal separator: point (EN), e.g. 2.3%; all values are numeric and can be recalculated directly."),
            10, lang,
        )
        if is_de:
            overview_headers = [
                "Nr.", "WZ-Code", "Wirtschaftszweig", "1. Umsatz", "2. Geleistete Arbeitsstunden",
                "3. Beschäftigte", "4. Bruttolöhne/-gehälter je Beschäftigten",
                "Einheit", "Bereinigungsstand", "Aktualisierungsrhythmus",
            ]
            overview = [
                [slug[:2], code, de_lbl,
                 "Veränderung ggü. Vorjahresmonat in % (UMS002)",
                 "Veränderung ggü. Vorjahresmonat in % (ARBST1)",
                 "Veränderung ggü. Vorjahresmonat in % (ERW012)",
                 "VST003 / ERW012; Veränderung ggü. Vorjahresmonat in %",
                 "%", "Ursprungswerte, unbereinigt", "Monatlich"]
                for slug, code, de_lbl, _ in ordered_items
            ]
        else:
            overview_headers = [
                "No.", "WZ code", "Industry", "1. Turnover", "2. Hours worked",
                "3. Employees", "4. Gross wages and salaries per employee",
                "Unit", "Adjustment status", "Update frequency",
            ]
            overview = [
                [slug[:2], code, en_lbl,
                 "Year-on-year change in % (UMS002)",
                 "Year-on-year change in % (ARBST1)",
                 "Year-on-year change in % (ERW012)",
                 "VST003 / ERW012; year-on-year change in %",
                 "%", "Unadjusted, raw values", "Monthly"]
                for slug, _, _, en_lbl in ordered_items
            ]
        pp_excel_section(
            ws, 4, "Übersicht der 25 Wirtschaftszweige und der 4 Kennzahlen" if is_de
            else "Overview of the 25 industries and the 4 indicators",
            overview_headers, overview, lang, decimals=None,
        )
        for column, width in enumerate((7, 14, 52, 34, 36, 34, 44, 10, 30, 20), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        pp_excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Tabellennummern und Codes entsprechen scripts/update_industrie_kennzahlen.py. Abrufstand: " + stand)
            if is_de else
            ("All table numbers and codes correspond to scripts/update_industrie_kennzahlen.py. Retrieved: " + stand),
            6, lang,
        )
        if is_de:
            source_headers = ["Grafik", "Quelle", "Tabellennummer", "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
            source_rows = [[
                "1–25", "Statistisches Bundesamt (Destatis)", "42111-0004",
                "UMS002 (Umsatz); ARBST1 (geleistete Arbeitsstunden); ERW012 (Beschäftigte); VST003 (Bruttolöhne und -gehälter insgesamt); 2_variable_attribute_code = DG; 3_variable_attribute_code = BETRIEBE; 4_variable_attribute_code = WZ-Code; 1_variable_attribute_code = Monat",
                "Monatliche Ursprungswerte für Betriebe des Verarbeitenden Gewerbes; WZ08-C = Summe der 24 Branchen; Bruttolöhne/-gehälter je Beschäftigten = VST003 / ERW012 (vom Skript geprüft)",
                stand,
            ]]
            source_note = (
                "Stand: " + stand + " – Alle Tabellennummern und Codes entsprechen scripts/update_industrie_kennzahlen.py; Abruf über GENESIS-REST (genesisWS/rest/2020/data/tablefile). "
                "Graue Schattierungen zeigen Rezessions-/Schwächephasen nach SVR und Bundesbank; blaue Schattierungen zeigen Jahre mit negativem realem BIP-Wachstum nach Destatis."
            )
        else:
            source_headers = ["Chart", "Source", "Table number", "Row codes / series code", "Data collection note", "Retrieved"]
            source_rows = [[
                "1-25", "Federal Statistical Office (Destatis)", "42111-0004",
                "UMS002 (turnover); ARBST1 (hours worked); ERW012 (employees); VST003 (gross wages and salaries, total); 2_variable_attribute_code = DG; 3_variable_attribute_code = BETRIEBE; 4_variable_attribute_code = WZ code; 1_variable_attribute_code = month",
                "Monthly unadjusted data for manufacturing local units; WZ08-C = sum of the 24 sectors; gross wages and salaries per employee = VST003 / ERW012 (verified by the script)",
                stand,
            ]]
            source_note = (
                "As of: " + stand + " – All table numbers and codes correspond to scripts/update_industrie_kennzahlen.py; retrieved via GENESIS REST (genesisWS/rest/2020/data/tablefile). "
                "Grey shading shows recession/weakness phases dated by the GCEE and Bundesbank; blue shading marks years with negative real GDP growth according to Destatis."
            )
        source_rows += pp_recession_sources("1–25" if is_de else "1-25", is_de, stand)
        pp_excel_section(ws, 4, "Amtliche Tabellen und Codes" if is_de else "Official tables and codes",
                         source_headers, source_rows, lang, note=source_note)
        for column, width in enumerate((12, 46, 20, 90, 76, 18), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        ws.sheet_view.showGridLines = False
        pp_excel_title(
            ws,
            "Zeitreihen (Daten) – alle 25 Wirtschaftszweige" if is_de else "Time series (data) – all 25 industries",
            ("Amtliche Ausgangswerte und daraus berechnete Ergebnisse. Stand: " + stand
             + ". Format: 0,0 (Dezimalkomma); leere Zellen = kein amtlicher Wert.")
            if is_de else
            ("Official source values and calculated results. As of: " + stand
             + ". Format: 0.0 (decimal point); empty cells = no official value."),
            6, lang,
        )
        if is_de:
            raw_headers = ["Zeitraum", "WZ-Code", "Wirtschaftszweig", "Umsatz (1.000 €)",
                           "Geleistete Arbeitsstunden (1.000 Std.)", "Beschäftigte (Personen)",
                           "Bruttolöhne und -gehälter insgesamt (1.000 €)"]
            result_headers = ["Zeitraum", "Bruttolöhne/-gehälter je Beschäftigten (1.000 € je Person)",
                              "Umsatz ggü. Vj. (%)", "Arbeitsstunden ggü. Vj. (%)",
                              "Beschäftigte ggü. Vj. (%)", "Löhne je Beschäftigten ggü. Vj. (%)"]
            detail_headers = ["Begriff", "Definition / Formel"]
            detail_rows = [
                ["Amtliche Ausgangswerte",
                 "Monatliche Ursprungswerte aus Tabelle 42111-0004: UMS002 (Umsatz, 1.000 €), ARBST1 (geleistete Arbeitsstunden, 1.000 Std.), ERW012 (Beschäftigte, Personen), VST003 (Bruttolöhne und -gehälter insgesamt, 1.000 €)."],
                ["Bruttolöhne/-gehälter je Beschäftigten",
                 "wage_t = VST003_t / ERW012_t (1.000 € je Beschäftigten). Das Skript prüft diesen Quotienten anhand der Ausgangsdaten (verify_wage_calculation), bevor die Veränderungsrate gebildet wird."],
                ["Veränderungsrate ggü. Vorjahr",
                 "g_t = (Wert_t / Wert_(t-12) - 1) x 100 in %; t-12 ist der Vorjahresmonat. Berechnet für Umsatz, Arbeitsstunden, Beschäftigte und Bruttolöhne/-gehälter je Beschäftigten."],
                ["Gesamtreihe WZ08-C",
                 "WZ08-C_t = Summe der 24 WZ08-Branchenwerte je Kennzahl (nur wenn alle 24 Branchen einen Wert haben); keine amtliche Einzelreihe, sondern eine Berechnung des Skripts."],
                ["Bereinigungsstand und Markierungen",
                 "Alle Ausgangswerte sind Ursprungswerte ohne Saison- und Kalenderbereinigung. Grau: Rezessions-/Schwächephasen (SVR/Bundesbank); blau: reales BIP-Wachstum unter 0 % (Destatis)."],
            ]
        else:
            raw_headers = ["Period", "WZ code", "Industry", "Turnover (EUR thousands)",
                           "Hours worked (thousands of hours)", "Employees (persons)",
                           "Gross wages and salaries, total (EUR thousands)"]
            result_headers = ["Period", "Gross wages and salaries per employee (EUR thousands per employee)",
                              "Turnover YoY (%)", "Hours worked YoY (%)",
                              "Employees YoY (%)", "Wages per employee YoY (%)"]
            detail_headers = ["Term", "Definition / formula"]
            detail_rows = [
                ["Official source values",
                 "Monthly unadjusted values from table 42111-0004: UMS002 (turnover, EUR thousands), ARBST1 (hours worked, thousands of hours), ERW012 (employees, persons), VST003 (gross wages and salaries, total, EUR thousands)."],
                ["Gross wages and salaries per employee",
                 "wage_t = VST003_t / ERW012_t (EUR thousands per employee). The script verifies this quotient against the source values (verify_wage_calculation) before calculating the year-on-year rate."],
                ["Year-on-year change",
                 "g_t = (value_t / value_(t-12) - 1) x 100 in %; t-12 is the same month of the previous year. Calculated for turnover, hours worked, employees and gross wages and salaries per employee."],
                ["Total series WZ08-C",
                 "WZ08-C_t = sum of the 24 WZ08 industry values for each indicator (computed only if all 24 sectors have a value); not an official individual series but a calculation of the script."],
                ["Adjustment status and markers",
                 "All source values are unadjusted, without seasonal or calendar adjustment. Grey: recession/weakness phases (GCEE/Bundesbank); blue: real GDP growth below 0% (Destatis)."],
            ]

        row = 4
        for slug, code, de_lbl, en_lbl in ordered_items:
            name = de_lbl if is_de else en_lbl
            rank = slug[:2]
            raw_months = list(raw_piv["UMS002"].index)
            raw_month_rows = {period: index for index, period in enumerate(raw_months)}
            raw_start = row + 2
            raw_rows = []
            for period in raw_months:
                raw_rows.append([
                    pp_excel_month_label(period, lang), code, name,
                    pp_excel_number(raw_piv["UMS002"].loc[period, code]),
                    pp_excel_number(raw_piv["ARBST1"].loc[period, code]),
                    pp_excel_number(raw_piv["ERW012"].loc[period, code]),
                    pp_excel_number(raw_piv["VST003"].loc[period, code]),
                ])
            row = pp_excel_section(
                ws, row, (f"Grafik {rank}: {name} – amtliche Ausgangswerte aus der Statistik" if is_de
                          else f"Chart {rank}: {name} – official source values from the statistics"),
                raw_headers, raw_rows, lang, decimals=None,
            )
            result_start = row + 2
            result_rows = []
            for i, period in enumerate(yoy_data["ums"].index):
                r = result_start + i
                raw_r = raw_start + raw_month_rows[period]
                prior = f"{int(period[:4]) - 1:04d}-{period[5:7]}"
                prior_r = (raw_start + raw_month_rows[prior]) if prior in raw_month_rows else None

                def source(column):
                    return pp_excel_number(raw_piv[column].loc[period, code])

                def prior_source(column):
                    return pp_excel_number(raw_piv[column].loc[prior, code]) if prior_r is not None else None

                wage = (f"=G{raw_r}/F{raw_r}"
                        if source("VST003") is not None and source("ERW012") else None)
                ums_yoy = (f"=(D{raw_r}-D{prior_r})/D{prior_r}*100"
                           if prior_r is not None and source("UMS002") is not None
                           and prior_source("UMS002") else None)
                hrs_yoy = (f"=(E{raw_r}-E{prior_r})/E{prior_r}*100"
                           if prior_r is not None and source("ARBST1") is not None
                           and prior_source("ARBST1") else None)
                emp_yoy = (f"=(F{raw_r}-F{prior_r})/F{prior_r}*100"
                           if prior_r is not None and source("ERW012") is not None
                           and prior_source("ERW012") else None)
                wage_yoy = (f"=(B{r}-B{r-12})/B{r-12}*100"
                            if i >= 12 and wage is not None and prior in raw_month_rows
                            and source("VST003") is not None and prior_source("VST003") is not None
                            and prior_source("ERW012") else None)
                result_rows.append([
                    pp_excel_month_label(period, lang),
                    wage, ums_yoy, hrs_yoy, emp_yoy, wage_yoy,
                ])
            row = pp_excel_formula_section(
                ws, row, f"{rank}. " + ("daraus berechnete Ergebnisse" if is_de else "calculated results derived from them"),
                result_headers, result_rows, lang, decimals=2,
            )
        row = pp_excel_section(
            ws, row,
            "Berechnungsweise im Detail (Formeln und Herleitung)" if is_de
            else "Calculation in detail (formulas and derivation)",
            detail_headers, detail_rows, lang,
        )

        ws.column_dimensions["A"].width = 22
        for column in range(2, 8):
            ws.column_dimensions[chr(64 + column)].width = 46
        ws.freeze_panes = "B5"

        out_path = ("static/downloads/dokumentation_industrie_kennzahlen_de.xlsx" if is_de
                    else "static/downloads/documentation_manufacturing_indicators_en.xlsx")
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
            for c_num in (4, 5, 6, 7):
                cell_v = ts_ws.cell(r_idx, c_num)
                if isinstance(cell_v.value, (int, float)):
                    cell_v.number_format = "#,##0.0"
            val = str(ts_ws.cell(r_idx, 1).value or "")
            if val.startswith(("Berechnungsweise im Detail", "Calculation in detail")):
                for rng in list(ts_ws.merged_cells.ranges):
                    if rng.min_row == r_idx and rng.min_col == 1:
                        ts_ws.unmerge_cells(str(rng))
                ts_ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=6)
                for r_det in range(r_idx + 1, ts_ws.max_row + 1):
                    if ts_ws.cell(r_det, 1).value is None and ts_ws.cell(r_det, 2).value is None:
                        break
                    if ts_ws.cell(r_det, 2).value is not None:
                        for rng in list(ts_ws.merged_cells.ranges):
                            if rng.min_row == r_det and rng.min_col == 2:
                                ts_ws.unmerge_cells(str(rng))
                        ts_ws.merge_cells(start_row=r_det, start_column=2, end_row=r_det, end_column=6)
                        if r_det > r_idx + 1:
                            text = str(ts_ws.cell(r_det, 2).value or "")
                            lines = max(1, (len(text) + 144) // 145)
                            ts_ws.row_dimensions[r_det].height = max(24, lines * 17 + 8)
        wb.save(out_path)
        print(f"Excel-Dokumentation erstellt: {out_path}")


def main(cache=False):
    if cache:
        yoy_data, wage_check, raw_piv, wage_per_emp = load_cached_kennzahlen()
    else:
        try:
            yoy_data, wage_check, raw_piv, wage_per_emp = fetch_42111_0004_multi()
        except RuntimeError:
            yoy_data, wage_check, raw_piv, wage_per_emp = load_cached_kennzahlen()
    emp_lvl = yoy_data["emp_lvl"]
    latest_row = emp_lvl.iloc[-1]
    ranked_wz = sorted(
        [(code, de_lbl, en_lbl, float(latest_row.get(code, 0.0))) for code, de_lbl, en_lbl in WZ_META if code in emp_lvl.columns],
        key=itemgetter(3),
        reverse=True
    )
    ordered_items = [("00_wz08_c_gesamt", "WZ08-C", TEXTS["de"]["total_name"], TEXTS["en"]["total_name"])]
    for rank_idx, (code, de_lbl, en_lbl, _) in enumerate(ranked_wz, start=1):
        slug = f"{rank_idx:02d}_{code.lower().replace('-', '_')}"
        ordered_items.append((slug, code, de_lbl, en_lbl))
    meta_out = []
    for slug, code, de_lbl, en_lbl in ordered_items:
        render_multi_charts(
            "de", slug, code, de_lbl,
            yoy_data["ums"][code], yoy_data["hrs"][code], yoy_data["wag"][code], yoy_data["emp"][code]
        )
        render_multi_charts(
            "en", slug, code, en_lbl,
            yoy_data["ums"][code], yoy_data["hrs"][code], yoy_data["wag"][code], yoy_data["emp"][code]
        )
        meta_out.append({"slug": slug, "code": code, "de": de_lbl, "en": en_lbl})
    with open("static/industrie/order.json", "w", encoding="utf-8") as fh:
        json.dump(meta_out, fh, ensure_ascii=False, indent=2)
    print(f"[OK] Bruttolöhne/-gehälter je Beschäftigten geprüft ({wage_check}) vor der Veränderungsrate.")
    print(f"[OK] {len(ordered_items)} Industrie-Kennzahlen-Grafiken (DE & EN) bis {emp_lvl.index[-1]} erzeugt.")
    write_industrie_kennzahlen_documentation(yoy_data, raw_piv, wage_per_emp, ordered_items)


if __name__ == "__main__":
    main(cache="--cache" in sys.argv)
