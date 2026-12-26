import os, io, re, csv, json, time, sys, argparse, zipfile, requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import openpyxl
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from chart_layout import (
    PNG_BOTTOM, LEGEND_ANCHOR, RESPONSIVE_XAXIS_JS,
    compact_period_labels, fmt_num_1, add_png_footer, legend_kwargs,
)
from chart_template import save_standard_html, save_standard_png
from excel_doc_utils import (
    pp_excel_add_recession_methodology,
    pp_excel_standardize_series_formats,
    pp_recession_sources,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BA_DIR = os.path.join(ROOT, "data", "ba")
CACHE_DIR = os.path.join(ROOT, "data", "cache")
os.makedirs("static/spannungszahl", exist_ok=True)
os.makedirs("static/downloads", exist_ok=True)

D_USER = os.environ.get("DESTATIS_USER", "")
D_PASS = os.environ.get("DESTATIS_PASS", "")
G_BASE = "https://www-genesis.destatis.de/genesisWS/rest/2020/data"

MONATE_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
MONATE_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
MONATE_KURZ_DE = ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")
MONATE_KURZ_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

DE_RECESSIONS = [
    ("1992-01", "1993-12"),
    ("2001-01", "2003-12"),
    ("2008-04", "2009-06"),
    ("2012-10", "2013-03"),
    ("2020-02", "2020-04"),
    ("2022-10", "2024-12"),
]

QUARTER_END_STYLES = {
    "03": ("#059669", ":"),
    "06": ("#7C3AED", "-."),
    "09": ("#DC2626", "--"),
    "12": ("#0284C7", ":"),
}

TEXTS = {
    "de": {
        "m": MONATE_DE,
        "m_short": MONATE_KURZ_DE,
        "p1_t": "Einfache Spannungszahl (in Tsd., Gesamtzeitraum)",
        "p1_l": "Einfache Spannungszahl",
        "p2_t": "Einfache Spannungszahl (in Tsd., aktueller 13-Monats-Verlauf)",
        "p2_l1": "Einfache Spannungszahl",
        "p2_l_vj": "bei unveränderter Aktivität gg. Vorjahresmonat",
        "p2_l_prefix": "bei unveränderter Aktivität ab ",
        "p3_t": "Erweiterte Spannungszahl (in Tsd., Gesamtzeitraum)",
        "p3_l": "Erweiterte Spannungszahl",
        "p4_t": "Erweiterte Spannungszahl (in Tsd., aktueller 13-Monats-Verlauf)",
        "p4_l1": "Erweiterte Spannungszahl",
        "p4_l_vj": "bei unveränderter Aktivität gg. Vorjahresmonat",
        "p5_t": "Einfache und erweiterte Spannungszahl sowie reales BIP",
        "p5_yl": "Reales BIP gg. Vj. (%)",
        "p5_yr": "Spannungszahl (in Tsd.)",
        "p5_yl_top": "BIP (% gg. Vj.)",
        "p5_yr_top": "Spannungszahl (in Tsd.)",
        "p5_l": (
            "Reales BIP gg. Vj. (%, linke Achse)",
            "Einfache Spannungszahl (in Tsd., rechte Achse)",
            "Erweiterte Spannungszahl (in Tsd., rechte Achse)",
        ),
        "rec_svr": "Rezession/Schwäche (SVR/BBK)",
        "rec_bip": "Reales BIP < 0 % gg. Vj.",
        "src_ba": "Quelle: Statistisches Bundesamt (BA-Daten) | Stand: ",
        "src_all": "Quelle: Statistisches Bundesamt (BA-Daten, VGR) | Stand: ",
        "date_fmt": "%d.%m.%Y",
        "comma": True,
        "sfx": "",
    },
    "en": {
        "m": MONATE_EN,
        "m_short": MONATE_KURZ_EN,
        "p1_t": "Simple Economic Tension Number (in thousands, full history)",
        "p1_l": "Simple Economic Tension Number",
        "p2_t": "Simple Economic Tension Number (in thousands, 13-month view)",
        "p2_l1": "Simple Economic Tension Number",
        "p2_l_vj": "unchanged activity vs. prior-year month",
        "p2_l_prefix": "unchanged activity from ",
        "p3_t": "Extended Economic Tension Number (in thousands, full history)",
        "p3_l": "Extended Economic Tension Number",
        "p4_t": "Extended Economic Tension Number (in thousands, 13-month view)",
        "p4_l1": "Extended Economic Tension Number",
        "p4_l_vj": "unchanged activity vs. prior-year month",
        "p5_t": "Simple and Extended Economic Tension Number and Real GDP",
        "p5_yl": "Real GDP YoY (%)",
        "p5_yr": "Economic Tension Number (in thousands)",
        "p5_yl_top": "GDP (% YoY)",
        "p5_yr_top": "Tension Index (in thous.)",
        "p5_l": (
            "Real GDP YoY (%, left axis)",
            "Simple Economic Tension Number (in thousands, right axis)",
            "Extended Economic Tension Number (in thousands, right axis)",
        ),
        "rec_svr": "Recession/Slowdown (GCEE/BBK)",
        "rec_bip": "Real GDP < 0% YoY",
        "src_ba": "Source: Federal Statistical Office (Federal Employment Agency data) | As of: ",
        "src_all": "Source: Federal Statistical Office (Federal Employment Agency data, National Accounts) | As of: ",
        "date_fmt": "%Y-%m-%d",
        "comma": False,
        "sfx": "_en",
    },
}


def fmt_num(val, use_comma, dec=1):
    return fmt_num_1(val, use_comma)


MONTH_NUM_DE = {
    "januar": 1, "februar": 2, "märz": 3, "april": 4, "mai": 5, "juni": 6,
    "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12,
}


def _ba_month(label):
    match = re.match(r"([A-Za-zÄÖÜäöüß]+)\s+(\d{4})", str(label).strip())
    if not match:
        return None
    month = MONTH_NUM_DE.get(match.group(1).lower())
    return f"{match.group(2)}-{month:02d}" if month else None


def _ba_number(value):
    if value is None:
        return None
    text = str(value).strip().replace("\xa0", "")
    if not text or text in {"…", ".", ". ", "-", "*", "x"}:
        return None
    try:
        return float(text.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _shift_month(period, months):
    year, month = int(period[:4]), int(period[5:7]) + months
    year += (month - 1) // 12
    month = (month - 1) % 12 + 1
    return f"{year:04d}-{month:02d}"


def load_plotly_traces(path):
    with open(path, "r", encoding="utf-8") as fh:
        html = fh.read()
    match = re.search(r"Plotly\.newPlot\(", html)
    if not match:
        raise RuntimeError(f"Plotly-Daten in {path} nicht gefunden")
    decoder, position, arguments = json.JSONDecoder(), match.end(), []
    for _ in range(3):
        while position < len(html) and (html[position].isspace() or html[position] == ","):
            position += 1
        value, position = decoder.raw_decode(html, position)
        arguments.append(value)
    return arguments[1] if len(arguments) > 1 else []


def _load_ba_stellen():
    wb = openpyxl.load_workbook(os.path.join(BA_DIR, "gemeldete-arbeitsstellen-d-0-xlsx.xlsx"), read_only=True, data_only=True)
    try:
        ws = wb["1_1"]
        dates = [cell.value for cell in ws[6]]
        values = [cell.value for cell in ws[9]]
        series = {}
        for date, value in zip(dates[1:], values[1:]):
            number = _ba_number(value)
            if hasattr(date, "strftime") and number is not None:
                series[date.strftime("%Y-%m")] = number / 1000.0
        return pd.Series(series, dtype=float).sort_index()
    finally:
        wb.close()


def _load_ba_arbeitslose():
    wb = openpyxl.load_workbook(os.path.join(BA_DIR, "zr-alo-bl-dwolr-0-xlsx.xlsx"), read_only=True, data_only=True)
    try:
        ws = wb["1.1"]
        series = {}
        for row in ws.iter_rows(min_row=9, values_only=True):
            period, number = _ba_month(row[0]), _ba_number(row[1])
            if period and number is not None:
                series[period] = number / 1000.0
        return pd.Series(series, dtype=float).sort_index()
    finally:
        wb.close()


def _load_ba_kurzarbeiter():
    wb = openpyxl.load_workbook(os.path.join(BA_DIR, "kurzarbeit-zr2-dwolkraa-0-xlsm.xlsm"), read_only=True, data_only=True)
    try:
        ws = wb["Ab1992"]
        series = {}
        for row in ws.iter_rows(min_row=3, values_only=True):
            period, number = _ba_month(row[0]), _ba_number(row[20])
            if period and number is not None:
                series[period] = number / 1000.0
        return pd.Series(series, dtype=float).sort_index()
    finally:
        wb.close()


def _reconstruct_year_ago_changes(series, known):
    reconstructed = {period: float(value) for period, value in known.items()}
    for _ in range(2):
        for period in sorted(series.index, reverse=True):
            value = series[period]
            if period in reconstructed and np.isfinite(value):
                previous = _shift_month(period, -12)
                if previous not in reconstructed:
                    reconstructed[previous] = reconstructed[period] - float(value)
        for period in sorted(series.index):
            value = series[period]
            if np.isfinite(value):
                previous = _shift_month(period, -12)
                if previous in reconstructed and period not in reconstructed:
                    reconstructed[period] = reconstructed[previous] + float(value)
    return reconstructed


def load_cached_plotly_series():
    base = os.path.join(ROOT, "static", "spannungszahl")
    simple = load_plotly_traces(os.path.join(base, "01_einfache_spannungszahl.html"))[0]
    extended = load_plotly_traces(os.path.join(base, "03_erweiterte_spannungszahl.html"))[0]
    combined = load_plotly_traces(os.path.join(base, "05_spannungszahl_bip.html"))[0]
    sz_einf = pd.Series([float(v) if v is not None else np.nan for v in simple["y"]], index=list(simple["x"]), dtype=float).dropna()
    sz_erw = pd.Series([float(v) if v is not None else np.nan for v in extended["y"]], index=list(extended["x"]), dtype=float).dropna()
    quarter_by_month = {"02": "Q1", "05": "Q2", "08": "Q3", "11": "Q4"}
    bip_q = {}
    for period, value in zip(combined["x"], combined["y"]):
        quarter = quarter_by_month.get(str(period)[5:7])
        if value is not None and quarter:
            bip_q[f"{str(period)[:4]}-{quarter}"] = float(value)
    return sz_einf, sz_erw, pd.Series(bip_q, dtype=float).sort_index()


def load_cached_labor_market():
    sz_einf, sz_erw, bip_q = load_cached_plotly_series()
    arbeitslose = _load_ba_arbeitslose()
    kurzarbeiter_known = _load_ba_kurzarbeiter()
    stellen_recent = _load_ba_stellen()
    anchors = {period: stellen_recent[period] - arbeitslose[period] for period in stellen_recent.index if period in arbeitslose.index}
    differences = _reconstruct_year_ago_changes(sz_einf, anchors)
    months = sorted(period for period in differences if period in arbeitslose.index)
    s_alo = arbeitslose.reindex(months).dropna()
    s_stellen = pd.Series({period: differences[period] + s_alo[period] for period in s_alo.index}, dtype=float).sort_index()
    delta = (sz_einf.subtract(sz_erw, fill_value=np.nan)).dropna()
    kug_values = _reconstruct_year_ago_changes(delta, kurzarbeiter_known)
    kug_months = sorted(period for period in kug_values if period in s_stellen.index)
    s_kug = pd.Series({period: kug_values[period] for period in kug_months}, dtype=float).sort_index()
    return s_stellen, s_alo, s_kug, bip_q


def _destatis_ffcsv(table, startyear="2005"):
    if not D_USER or not D_PASS:
        return pd.DataFrame()
    headers = {"username": D_USER, "password": D_PASS, "Content-Type": "application/x-www-form-urlencoded"}
    data = {"name": table, "area": "all", "compress": "false", "format": "ffcsv", "language": "de", "startyear": startyear}

    def _unpack(resp):
        if resp.content[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                return zf.read(next(n for n in zf.namelist() if n.endswith(".csv"))).decode("utf-8", errors="replace")
        return resp.text

    r = requests.post(f"{G_BASE}/tablefile", headers=headers, data=data, timeout=60)
    raw = _unpack(r)
    if raw.lstrip().startswith("{"):
        rj = requests.post(f"{G_BASE}/tablefile", headers=headers, data={**data, "job": "true"}, timeout=60)
        m = re.search(r"([0-9A-Z\-]+_[0-9]+)", str(json.loads(rj.text).get("Status", {}).get("Content", "")))
        if not m:
            return pd.DataFrame()
        raw = ""
        for _ in range(24):
            time.sleep(2.5)
            txt = _unpack(
                requests.post(
                    f"{G_BASE}/resultfile",
                    headers=headers,
                    data={"name": m.group(1), "area": "all", "compress": "false", "language": "de"},
                    timeout=60,
                )
            )
            if not txt.lstrip().startswith("{"):
                raw = txt
                break

    rows = [row for row in csv.reader(io.StringIO(raw), delimiter=";", quotechar='"') if len(row) >= 5]
    if len(rows) < 3:
        return pd.DataFrame()
    hdr = [str(h).strip() for h in rows.pop(0)]
    df = pd.DataFrame([row[: len(hdr)] for row in rows if len(row) >= len(hdr)], columns=hdr)
    col_map = {c.lower(): c for c in df.columns}
    t_col = col_map.get("time") or col_map.get("zeit")
    v_col = col_map.get("value") or col_map.get("wert")
    zeit_s = df[t_col].astype(str).str.strip()

    for c in df.columns:
        if c in (t_col, v_col) or "label" in c.lower():
            continue
        s_code = df[c].astype(str).str.strip()
        if s_code.str.match(r"^QUART0?[1-4]$", case=False).any():
            q_ext = s_code.str.extract(r"([1-4])", expand=False)
            zeit_s = pd.Series(np.where(q_ext.notna(), zeit_s + "-Q" + q_ext.fillna(""), zeit_s), index=df.index)
            break
        if s_code.str.match(r"^MONAT0?(?:[1-9]|1[0-2])$", case=False).any():
            m_ext = s_code.str.extract(r"([0-9]+)", expand=False).str.zfill(2)
            zeit_s = pd.Series(np.where(m_ext.notna(), zeit_s + "-" + m_ext.fillna(""), zeit_s), index=df.index)
            break

    df["ZEIT"], df["WERT"] = zeit_s, df[v_col]
    code_cols = [c for c in df.columns if c.endswith("_code") and c not in {"statistics_code", "time_code"}]
    df["_CODES"] = df.loc[:, code_cols].fillna("").astype(str).apply(lambda r: set(x.strip() for x in r if x.strip()), axis=1)
    return df


def load_labor_market():
    s_alo = pd.Series(dtype=float)
    s_ste = pd.Series(dtype=float)
    s_kug = pd.Series(dtype=float)

    df_ba = _destatis_ffcsv("13211-0002", "2005")
    if not df_ba.empty and "2_variable_attribute_label" in df_ba.columns:
        df_ba = df_ba[df_ba["2_variable_attribute_label"].astype(str).str.strip() == "Insgesamt"].copy()
    if not df_ba.empty:
        for code_v, target_s in (("ERW007", "ste"), ("ERW006", "alo"), ("ERW064", "kug")):
            sub = df_ba[df_ba["_CODES"].apply(lambda s: code_v in s)].copy()
            sub["V"] = pd.to_numeric(sub["WERT"].astype(str).str.replace(",", "."), errors="coerce")
            sub = sub.dropna(subset=["V"]).drop_duplicates(subset=["ZEIT"], keep="first").sort_values("ZEIT")
            if not sub.empty:
                vals = sub["V"].values
                scale = 0.001 if np.nanmedian(vals) > 20000 else 1.0
                ser = pd.Series(vals * scale, index=sub["ZEIT"].astype(str).str.strip().values).sort_index()
                if target_s == "ste":
                    s_ste = ser
                elif target_s == "alo":
                    s_alo = ser
                else:
                    s_kug = ser
    return s_ste, s_alo, s_kug


def get_destatis_bip_q():
    try:
        df = _destatis_ffcsv("81000-0002", "2004")
        if df.empty:
            return pd.Series(dtype=float)
        req = {"WERTORG", "VGR014", "VGRPKM"}
        sub = df[df["_CODES"].apply(lambda s: req.issubset(s))].copy()
        if sub.empty:
            lbl_cols = [c for c in df.columns if "label" in c.lower()]
            if lbl_cols:
                row_txt = df[lbl_cols].fillna("").astype(str).agg(" | ".join, axis=1).str.lower()
                mask = (
                    row_txt.str.contains("originalwerte")
                    & row_txt.str.contains("preisbereinigt")
                    & row_txt.str.contains("bruttoinlandsprodukt")
                )
                sub = df[mask].copy()
        sub["V"] = pd.to_numeric(sub["WERT"].astype(str).str.replace(",", "."), errors="coerce")
        sub = sub.dropna(subset=["V"]).drop_duplicates(subset=["ZEIT"], keep="first").sort_values("ZEIT")
        idx_map = dict(zip(sub["ZEIT"].astype(str).str.strip(), sub["V"]))
        out = {}
        for z, vc in idx_map.items():
            if "-Q" not in z:
                continue
            prev_z = f"{int(z[:4]) - 1}{z[4:]}"
            vp = idx_map.get(prev_z, np.nan)
            if not np.isnan(vp) and vp != 0:
                out[z] = (vc / vp - 1.0) * 100.0
        return pd.Series(out).sort_index()
    except Exception:
        return pd.Series(dtype=float)


def get_bip_neg_intervals(bip_q, months):
    if bip_q.empty or not months:
        return []
    q_months = {"Q1": ("01", "03"), "Q2": ("04", "06"), "Q3": ("07", "09"), "Q4": ("10", "12")}
    raw_spans = []
    for k, v in bip_q.items():
        if not np.isnan(v) and float(v) < 0.0 and "-Q" in k:
            yr, qp = k.split("-")
            if qp in q_months:
                m_start, m_end = q_months[qp]
                raw_spans.append((f"{yr}-{m_start}", f"{yr}-{m_end}"))
    raw_spans.sort()
    merged = []
    for s_ym, e_ym in raw_spans:
        if not merged:
            merged.append([s_ym, e_ym])
        else:
            prev_e = merged[-1][1]
            py, pm = int(prev_e[:4]), int(prev_e[5:7])
            ny, nm = (py + 1, 1) if pm == 12 else (py, pm + 1)
            next_ym = f"{ny:04d}-{nm:02d}"
            if s_ym <= next_ym:
                merged[-1][1] = max(prev_e, e_ym)
            else:
                merged.append([s_ym, e_ym])
    m_min, m_max = months[0], months[-1]
    clipped = []
    for s_ym, e_ym in merged:
        cs, ce = max(s_ym, m_min), min(e_ym, m_max)
        if cs <= ce:
            clipped.append((cs, ce))
    return clipped


def add_recession_shading_mpl(ax, months, bip_intervals, t):
    m_min, m_max = months[0], months[-1]
    has_svr = False
    for s_ym, e_ym in DE_RECESSIONS:
        cs, ce = max(s_ym, m_min), min(e_ym, m_max)
        if cs <= ce:
            idxs = [i for i, ym in enumerate(months) if cs <= ym <= ce]
            if idxs:
                ax.axvspan(min(idxs) - 0.5, max(idxs) + 0.5, color="#E2E8F0", alpha=0.85, zorder=0)
                has_svr = True
    has_bip = False
    for s_ym, e_ym in bip_intervals:
        idxs = [i for i, ym in enumerate(months) if s_ym <= ym <= e_ym]
        if idxs:
            ax.axvspan(min(idxs) - 0.5, max(idxs) + 0.5, color="#93C5FD", alpha=0.45, zorder=0.5)
            has_bip = True
    patches = []
    if has_svr:
        patches.append(mpatches.Patch(color="#E2E8F0", label=t["rec_svr"]))
    if has_bip:
        patches.append(mpatches.Patch(color="#93C5FD", alpha=0.55, label=t["rec_bip"]))
    return patches


def add_recession_shading_plotly(fp, months, bip_intervals, t):
    m_min, m_max = months[0], months[-1]
    has_svr = False
    for s_ym, e_ym in DE_RECESSIONS:
        cs, ce = max(s_ym, m_min), min(e_ym, m_max)
        if cs <= ce:
            idxs = [i for i, ym in enumerate(months) if cs <= ym <= ce]
            if idxs:
                fp.add_vrect(
                    x0=months[min(idxs)],
                    x1=months[max(idxs)],
                    fillcolor="rgba(203, 213, 225, 0.45)",
                    layer="below",
                    line_width=0,
                )
                has_svr = True
    has_bip = False
    for s_ym, e_ym in bip_intervals:
        idxs = [i for i, ym in enumerate(months) if s_ym <= ym <= e_ym]
        if idxs:
            fp.add_vrect(
                x0=months[min(idxs)],
                x1=months[max(idxs)],
                fillcolor="rgba(147, 197, 253, 0.40)",
                layer="below",
                line_width=0,
            )
            has_bip = True
    if has_svr:
        fp.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(size=10, symbol="square", color="rgba(203, 213, 225, 0.85)"),
                name=t["rec_svr"],
                showlegend=True,
                hoverinfo="skip",
            )
        )
    if has_bip:
        fp.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(size=10, symbol="square", color="rgba(147, 197, 253, 0.75)"),
                name=t["rec_bip"],
                showlegend=True,
                hoverinfo="skip",
            )
        )


def style_sz_ax(fig, ax, title, ymin, ymax, yticks, x_rotation=90):
    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_yticks(yticks)
    ax.tick_params(axis="y", colors="#475569", labelsize=8.8, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=8.0, rotation=x_rotation, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.axhline(0, color="#64748B", linewidth=1.0, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")


def compact_month_labels(months, lang):
    return tuple(compact_period_labels(months, lang))


def draw_year_ticks(ax, months, step=1):
    years = sorted({ym[:4] for ym in months})
    shown = set(years[::step])
    ticks, labels = [], []
    for i, ym in enumerate(months):
        if ym[5:7] == "01" and ym[:4] in shown:
            ticks.append(i)
            labels.append(ym[:4])
    ax.set_xticks(ticks)
    ax.set_xticklabels(labels, rotation=0, ha="center")


def draw_compact_month_ticks(ax, months, lang):
    ax.set_xticks(list(range(len(months))))
    ax.set_xticklabels(compact_month_labels(months, lang), rotation=45, ha="right")


def line_unv(diff_series, anchor_ym, months):
    if anchor_ym not in diff_series.index:
        return pd.Series(dtype=float)
    d_t0 = float(diff_series.loc[anchor_ym])
    out = {}
    for ym in months:
        if ym < anchor_ym:
            continue
        y_num = int(ym[:4])
        m_num = int(ym[5:7])
        vj = f"{y_num - 1:04d}-{m_num:02d}"
        if vj in diff_series.index:
            out[ym] = d_t0 - float(diff_series.loc[vj])
    return pd.Series(out)


def build_quarter_end_anchors(months_z, t):
    anchors = [(months_z[0], t["p2_l_vj"], "#D97706", "--")]
    for ym in months_z[1:-1]:
        m_str = ym[5:7]
        if m_str in QUARTER_END_STYLES:
            col, ls = QUARTER_END_STYLES[m_str]
            lbl = f"{t['p2_l_prefix']}{t['m_short'][int(m_str) - 1]} {ym[:4]}"
            anchors.append((ym, lbl, col, ls))
    return anchors


def save_sz_plotly(fig_p, title_p, src_text, now_str, fname_p, sfx, height_p=460, top_m=145,
                   tick_step=1, tick_labels=None, year_ticks=False, mobile_tick_step=None,
                   axis_top_labels=None, legend_y=1.01):
    annotations = [
        dict(
            text=f"{src_text}{now_str}",
            x=0.0,
            y=-0.30,
            xref="paper",
            yref="paper",
            showarrow=False,
            font=dict(size=10, color="#64748B"),
            xanchor="left",
            align="left",
        ),
        dict(
            text="T.H.",
            x=1.0,
            y=-0.30,
            xref="paper",
            yref="paper",
            showarrow=False,
            font=dict(size=10.5, color="#94A3B8"),
            xanchor="right",
        ),
    ]
    if axis_top_labels:
        annotations.extend([
            dict(text=axis_top_labels[0], x=0.01, y=1.005, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#475569"), xanchor="left", yanchor="bottom"),
            dict(text=axis_top_labels[1], x=0.99, y=1.005, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#475569"), xanchor="right", yanchor="bottom"),
        ])
    fig_p.update_traces(hovertemplate="%{x}: %{y:.1f}<extra>%{fullData.name}</extra>")
    fig_p.update_traces(hovertemplate="%{x}: %{y:.1f}<extra>%{fullData.name}</extra>")
    fig_p.update_layout(
        title=dict(
            text=f"<b>{title_p}</b>",
            x=0.03,
            y=0.96,
            yanchor="top",
            font=dict(size=16, color="#0F172A", family="DejaVu Sans, sans-serif"),
        ),
        plot_bgcolor="#F8FAFC",
        paper_bgcolor="white",
        hovermode="x unified",
        dragmode=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(
            orientation="h",
            x=0.0,
            y=legend_y,
            xanchor="left",
            yanchor="bottom",
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=10.0, color="#1E293B"),
        ),
        margin=dict(l=52, r=24, t=top_m, b=95),
        height=height_p,
        annotations=annotations,
    )
    all_x = list(fig_p.data[0].x) if fig_p.data and fig_p.data[0].x is not None else []
    xaxis_kw = dict(
        type="category",
        fixedrange=True,
        tickangle=-45,
        showgrid=False,
        linecolor="#94A3B8",
        tickfont=dict(size=10.5, color="#475569"),
    )
    if tick_labels is not None:
        xaxis_kw.update(tickmode="array", tickvals=all_x, ticktext=list(tick_labels))
    elif tick_step > 1 and all_x:
        t_vals = [x for i, x in enumerate(all_x) if i % tick_step == 0]
        t_txt = [str(x)[:4] if year_ticks else str(x) for x in t_vals]
        xaxis_kw.update(tickmode="array", tickvals=t_vals, ticktext=t_txt, tickangle=0 if year_ticks else -45)
    fig_p.update_xaxes(**xaxis_kw)
    fig_p.update_yaxes(
        fixedrange=True,
        gridcolor="#E2E8F0",
        zeroline=True,
        zerolinecolor="#64748B",
        zerolinewidth=1.2,
        tickfont=dict(size=10.5, color="#475569"),
    )

    mobile_top = 120
    mobile_base = {
        "legend.y": -0.25,
        "legend.yanchor": "top",
        "legend.font.size": 8.5,
        "margin.t": mobile_top,
        "margin.b": 300,
        "margin.l": 36,
        "margin.r": 12,
        "margin.autoexpand": False,
        "height": max(height_p, mobile_top + 300),
        "title.y": 0.95,
        "title.x": 0.02,
        "title.xanchor": "left",
        "annotations[0].y": -0.5,
        "annotations[0].yanchor": "top",
        "annotations[0].align": "left",
        "annotations[0].font.size": 8.5,
        "annotations[1].y": -0.5,
        "annotations[1].yanchor": "top",
        "annotations[1].align": "right",
        "annotations[1].font.size": 9,
    }
    desktop_axis_restore = ""
    if year_ticks and mobile_tick_step and all_x:
        mobile_vals = [x for i, x in enumerate(all_x) if i % mobile_tick_step == 0]
        mobile_base.update({
            "xaxis.tickvals": mobile_vals,
            "xaxis.ticktext": [str(x)[:4] for x in mobile_vals],
        })
        desktop_axis_restore = (
            ', "xaxis.tickvals": gd.layout.xaxis.tickvals,'
            ' "xaxis.ticktext": gd.layout.xaxis.ticktext,'
            ' "xaxis.tickangle": gd.layout.xaxis.tickangle'
        )
    post_script = """(function(gd) {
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
            "title.x": gd.layout.title.x,
            "title.xanchor": gd.layout.title.xanchor,
            "title.y": gd._fullLayout.title.y,
            "title.font.size": gd.layout.title.font.size,
            "annotations[0].text": gd.layout.annotations[0].text,
            "annotations[0].y": gd._fullLayout.annotations[0].y,
            "annotations[0].yanchor": gd._fullLayout.annotations[0].yanchor,
            "annotations[0].font.size": gd.layout.annotations[0].font.size,
            "annotations[1].y": gd._fullLayout.annotations[1].y,
            "annotations[1].yanchor": gd._fullLayout.annotations[1].yanchor,
            "annotations[1].font.size": gd.layout.annotations[1].font.size""" + desktop_axis_restore + """
        };
        const mobileBase = """ + json.dumps(mobile_base, ensure_ascii=False) + """;
        const wrapWords = (text, maxChars) => {
            const lines = [];
            String(text).replace(/<br\\s*\\/?>/gi, " ").split(/\\s+/).filter(Boolean).forEach(word => {
                while (word.length > maxChars) {
                    lines.push(word.slice(0, maxChars));
                    word = word.slice(maxChars);
                }
                if (!lines.length || (lines[lines.length - 1] + " " + word).length > maxChars) lines.push(word);
                else lines[lines.length - 1] += " " + word;
            });
            return lines;
        };
        const buildMobileTitle = () => {
            const raw = gd.layout.title.text.replace(/<[^>]*>/g, "").trim();
            const maxChars = Math.max(14, Math.floor((window.innerWidth - 44) / 7.2));
            return "<b>" + wrapWords(raw, maxChars).join("<br>") + "</b>";
        };
        const buildMobileSource = () => {
            const raw = gd.layout.annotations[0].text.replace(/<br\\s*\\/?>/gi, " ");
            return wrapWords(raw, Math.max(22, Math.floor((window.innerWidth - 40) / 6.2))).join("<br>");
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
            Plotly.relayout(gd, {
                ...mobileBase,
                "title.text": buildMobileTitle(),
                "annotations[0].text": buildMobileSource()
            }).then(() => {
                if (token !== layoutToken) return;
                const svg = gd.querySelector(".main-svg");
                const size = gd._fullLayout._size;
                const svgTop = svg.getBoundingClientRect().top;
                const plotBottom = size.t + size.h;
                let ticksBottom = plotBottom;
                gd.querySelectorAll(".xaxislayer-above .xtick").forEach(tick => {
                    const rect = tick.getBoundingClientRect();
                    if (rect.height > 0) ticksBottom = Math.max(ticksBottom, rect.bottom - svgTop);
                });
                const xGap = Math.max(28, Math.ceil(ticksBottom - plotBottom) + 8);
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
                const footerTop = xGap + legendHeight + 20;
                const marginB = Math.ceil(footerTop + 18 + 8);
                const plotHeight = Math.max(220, size.h);
                const height = Math.ceil(mobileBase["margin.t"] + plotHeight + marginB);
                const titleRect = svg.querySelector(".gtitle") ? svg.querySelector(".gtitle").getBoundingClientRect() : null;
                const titleYNow = Number(gd._fullLayout.title.y);
                const titleOffset = (1 - titleYNow) * gd._fullLayout.height - (titleRect ? titleRect.top - svgTop : 4);
                gd.style.height = height + "px";
                setContainerHeight(height);
                Plotly.relayout(gd, {
                    "height": height,
                    "margin.b": marginB,
                    "title.y": Math.min(1, Math.max(0, 1 - (4 + titleOffset) / height)),
                    "legend.y": -xGap / plotHeight,
                    "annotations[0].y": -footerTop / plotHeight,
                    "annotations[1].y": -footerTop / plotHeight
                });
            });
        };
        window.addEventListener("resize", applyLayout);
        applyLayout();
    })(document.getElementById("{plot_id}"));"""
    out_path = f"static/spannungszahl/{fname_p}{sfx}.html"
    source_text = re.sub(r"^(Quelle|Source):\s*", "", str(src_text).split(" | Stand: ")[0])
    save_standard_html(fig_p, out_path, title_p, "", source_text, now_str)


def build_charts_for_lang(lang, d_einf, d_erw, sz_einf, sz_erw, bip_q):
    t = TEXTS[lang]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])
    fmt_arr = lambda seq: [fmt_num(v, use_c) for v in seq]

    months_all = [ym for ym in sz_einf.index if ym >= "2006-01"]
    if len(months_all) < 2:
        months_all = list(sz_einf.index)
    x_all = np.arange(len(months_all))
    y_einf = [float(sz_einf.loc[ym]) for ym in months_all]
    y_erw = [float(sz_erw.loc[ym]) if ym in sz_erw.index else np.nan for ym in months_all]
    bip_int_all = get_bip_neg_intervals(bip_q, months_all)

    def save_fig(fig, src_text, fname, title, handles, legend_fontsize=7.4, left=None, right=None):
        source_text = re.sub(r"^(Quelle|Source):\s*", "", str(src_text).split(" | Stand: ")[0])
        save_standard_png(
            fig, f"static/spannungszahl/{fname}{t['sfx']}.png",
            title, "", source_text, now_str,
            handles=handles, legend={"ncol": 3, "fontsize": legend_fontsize}, left=left, right=right,
        )

    # 1. Einfache Spannungszahl (Gesamtzeitraum ab 2006, ohne Trendlinien)
    fig, ax = plt.subplots(figsize=(8.4, 5.5), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.95, top=0.77, bottom=PNG_BOTTOM)
    ymin_1 = min(-1500, int(np.floor((min(y_einf) - 300) / 300.0) * 300))
    ymax_1 = max(1500, int(np.ceil((max(y_einf) + 300) / 300.0) * 300))
    style_sz_ax(fig, ax, t["p1_t"], ymin_1, ymax_1, range(ymin_1, ymax_1 + 300, 300), x_rotation=0)
    sh1 = add_recession_shading_mpl(ax, months_all, bip_int_all, t)
    l1_line, = ax.plot(x_all, y_einf, color="#1B3A6B", lw=2.1, label=t["p1_l"], zorder=3)
    draw_year_ticks(ax, months_all, step=5)
    save_fig(fig, t["src_ba"], "01_einfache_spannungszahl", t["p1_t"], [l1_line] + sh1, 7.4)

    fp1 = go.Figure()
    fp1.add_trace(
        go.Scatter(
            x=months_all,
            y=y_einf,
            customdata=fmt_arr(y_einf),
            name=t["p1_l"],
            mode="lines",
            line=dict(color="#1B3A6B", width=2.2),
            hovertemplate=f"{t['p1_l']}: <b>%{{customdata}}</b><extra></extra>",
        )
    )
    add_recession_shading_plotly(fp1, months_all, bip_int_all, t)
    save_sz_plotly(fp1, t["p1_t"], t["src_ba"], now_str, "01_einfache_spannungszahl", t["sfx"], height_p=490, top_m=105, tick_step=60, year_ticks=True, mobile_tick_step=60)

    # 2. Einfache Spannungszahl (Aktueller 13-Monats-Verlauf mit festen Quartalsend-Stichtagen 03, 06, 09, 12)
    months_z = months_all[-13:]
    xz = np.arange(len(months_z))
    yz = [float(sz_einf.loc[ym]) for ym in months_z]
    bip_int_z = get_bip_neg_intervals(bip_q, months_z)
    anchors_z = build_quarter_end_anchors(months_z, t)

    all_z_vals = list(yz)
    for anc_ym, _, _, _ in anchors_z:
        su_tmp = line_unv(d_einf, anc_ym, months_z)
        if len(su_tmp) >= 2:
            all_z_vals.extend([float(v) for v in su_tmp.values])
    ymin_z = int(np.floor((min(all_z_vals) - 100) / 100.0) * 100)
    ymax_z = int(np.ceil((max(all_z_vals) + 100) / 100.0) * 100)

    fig, ax = plt.subplots(figsize=(8.4, 5.8), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.95, top=0.70, bottom=PNG_BOTTOM)
    style_sz_ax(fig, ax, t["p2_t"], ymin_z, ymax_z, range(ymin_z, ymax_z + 100, 100))
    sh2 = add_recession_shading_mpl(ax, months_z, bip_int_z, t)
    l2_main, = ax.plot(xz, yz, color="#1B3A6B", lw=2.4, marker="o", ms=3.5, label=t["p2_l1"], zorder=4)

    fp2 = go.Figure()
    fp2.add_trace(
        go.Scatter(
            x=months_z,
            y=yz,
            customdata=fmt_arr(yz),
            name=t["p2_l1"],
            mode="lines+markers",
            marker=dict(size=5),
            line=dict(color="#1B3A6B", width=2.4),
            hovertemplate=f"{t['p2_l1']}: <b>%{{customdata}}</b><extra></extra>",
        )
    )

    extra_handles = []
    for anc_ym, anc_lbl, anc_col, anc_ls in anchors_z:
        su = line_unv(d_einf, anc_ym, months_z)
        if len(su) >= 2:
            xsu = [months_z.index(ym) for ym in su.index]
            ln, = ax.plot(xsu, su.values, color=anc_col, lw=1.7, ls=anc_ls, label=anc_lbl, zorder=3)
            extra_handles.append(ln)
            ysu = [float(v) for v in su.values]
            p_dash = "dash" if anc_ls == "--" else ("dot" if anc_ls == ":" else "dashdot")
            fp2.add_trace(
                go.Scatter(
                    x=list(su.index),
                    y=ysu,
                    customdata=fmt_arr(ysu),
                    name=anc_lbl,
                    mode="lines",
                    line=dict(color=anc_col, width=1.8, dash=p_dash),
                    hovertemplate=f"{anc_lbl}: <b>%{{customdata}}</b><extra></extra>",
                )
            )

    add_recession_shading_plotly(fp2, months_z, bip_int_z, t)
    draw_compact_month_ticks(ax, months_z, lang)
    save_fig(fig, t["src_ba"], "02_einfache_spannungszahl_zoom", t["p2_t"], [l2_main] + extra_handles + sh2, 6.8)
    save_sz_plotly(fp2, t["p2_t"], t["src_ba"], now_str, "02_einfache_spannungszahl_zoom", t["sfx"], height_p=550, top_m=165, tick_labels=compact_month_labels(months_z, lang))

    # 3. Erweiterte Spannungszahl (Gesamtzeitraum ab 2006, ohne Trendlinien)
    months_erw = [ym for ym in sz_erw.index if ym >= "2006-01"]
    if len(months_erw) < 2:
        months_erw = list(sz_erw.index)
    x_erw = np.arange(len(months_erw))
    y_erw_v = [float(sz_erw.loc[ym]) for ym in months_erw]
    bip_int_erw = get_bip_neg_intervals(bip_q, months_erw)

    fig, ax = plt.subplots(figsize=(8.4, 5.5), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.95, top=0.77, bottom=PNG_BOTTOM)
    ymin_3 = min(-8000, int(np.floor((min(y_erw_v) - 500) / 1000.0) * 1000))
    ymax_3 = max(5000, int(np.ceil((max(y_erw_v) + 500) / 1000.0) * 1000))
    style_sz_ax(fig, ax, t["p3_t"], ymin_3, ymax_3, range(ymin_3, ymax_3 + 1000, 1000), x_rotation=0)
    sh3 = add_recession_shading_mpl(ax, months_erw, bip_int_erw, t)
    l3_line, = ax.plot(x_erw, y_erw_v, color="#D97706", lw=2.1, label=t["p3_l"], zorder=3)
    draw_year_ticks(ax, months_erw, step=5)
    save_fig(fig, t["src_ba"], "03_erweiterte_spannungszahl", t["p3_t"], [l3_line] + sh3, 7.4)

    fp3 = go.Figure()
    fp3.add_trace(
        go.Scatter(
            x=months_erw,
            y=y_erw_v,
            customdata=fmt_arr(y_erw_v),
            name=t["p3_l"],
            mode="lines",
            line=dict(color="#D97706", width=2.2),
            hovertemplate=f"{t['p3_l']}: <b>%{{customdata}}</b><extra></extra>",
        )
    )
    add_recession_shading_plotly(fp3, months_erw, bip_int_erw, t)
    save_sz_plotly(fp3, t["p3_t"], t["src_ba"], now_str, "03_erweiterte_spannungszahl", t["sfx"], height_p=490, top_m=105, tick_step=60, year_ticks=True, mobile_tick_step=60)

    # 4. Erweiterte Spannungszahl (Aktueller 13-Monats-Verlauf mit Vorjahresmonat-Referenzlinie)
    months_ez = months_erw[-13:]
    xez = np.arange(len(months_ez))
    yez = [float(sz_erw.loc[ym]) for ym in months_ez]
    bip_int_ez = get_bip_neg_intervals(bip_q, months_ez)
    su4 = line_unv(d_erw, months_ez[0], months_ez)
    all_ez_vals = list(yez) + ([float(v) for v in su4.values] if len(su4) >= 2 else [])
    ymin_4 = int(np.floor((min(all_ez_vals) - 100) / 100.0) * 100)
    ymax_4 = int(np.ceil((max(all_ez_vals) + 100) / 100.0) * 100)

    fig, ax = plt.subplots(figsize=(8.4, 5.5), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.95, top=0.75, bottom=PNG_BOTTOM)
    style_sz_ax(fig, ax, t["p4_t"], ymin_4, ymax_4, range(ymin_4, ymax_4 + 100, 100))
    sh4 = add_recession_shading_mpl(ax, months_ez, bip_int_ez, t)
    l4_main, = ax.plot(xez, yez, color="#D97706", lw=2.4, marker="o", ms=3.5, label=t["p4_l1"], zorder=4)

    fp4 = go.Figure()
    fp4.add_trace(
        go.Scatter(
            x=months_ez,
            y=yez,
            customdata=fmt_arr(yez),
            name=t["p4_l1"],
            mode="lines+markers",
            marker=dict(size=5),
            line=dict(color="#D97706", width=2.4),
            hovertemplate=f"{t['p4_l1']}: <b>%{{customdata}}</b><extra></extra>",
        )
    )
    ez_handles = [l4_main]
    if len(su4) >= 2:
        xsu4 = [months_ez.index(ym) for ym in su4.index]
        l4_vj, = ax.plot(xsu4, su4.values, color="#1B3A6B", lw=1.7, ls="--", label=t["p4_l_vj"], zorder=3)
        ez_handles.append(l4_vj)
        ysu4 = [float(v) for v in su4.values]
        fp4.add_trace(
            go.Scatter(
                x=list(su4.index),
                y=ysu4,
                customdata=fmt_arr(ysu4),
                name=t["p4_l_vj"],
                mode="lines",
                line=dict(color="#1B3A6B", width=1.8, dash="dash"),
                hovertemplate=f"{t['p4_l_vj']}: <b>%{{customdata}}</b><extra></extra>",
            )
        )
    add_recession_shading_plotly(fp4, months_ez, bip_int_ez, t)
    draw_compact_month_ticks(ax, months_ez, lang)
    save_fig(fig, t["src_ba"], "04_erweiterte_spannungszahl_zoom", t["p4_t"], ez_handles + sh4, 7.2)
    save_sz_plotly(fp4, t["p4_t"], t["src_ba"], now_str, "04_erweiterte_spannungszahl_zoom", t["sfx"], height_p=505, top_m=120, tick_labels=compact_month_labels(months_ez, lang))

    # 5. Spannungszahl und reales BIP (Gesamtzeitraum ab 2006, Dual-Achse)
    fig, ax1 = plt.subplots(figsize=(8.4, 5.6), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.10, right=0.88, top=0.72, bottom=PNG_BOTTOM)
    style_sz_ax(fig, ax1, t["p5_t"], -12, 12, range(-12, 16, 4), x_rotation=0)
    ax1.text(0.0, 1.01, t["p5_yl_top"], transform=ax1.transAxes, ha="left", va="bottom", fontsize=8.0, color="#475569")
    sh5 = add_recession_shading_mpl(ax1, months_all, bip_int_all, t)

    ax2 = ax1.twinx()
    ax2.set_ylim(-8000, 8000)
    ax2.set_yticks(range(-8000, 10000, 2000))
    ax2.tick_params(axis="y", colors="#475569", labelsize=8.5, length=0)
    ax2.text(1.0, 1.01, t["p5_yr_top"], transform=ax2.transAxes, ha="right", va="bottom", fontsize=8.0, color="#475569")
    for s in ("top", "right", "left", "bottom"):
        ax2.spines[s].set_visible(False)

    l5_bip, l5_einf, l5_erw = t["p5_l"]
    q_to_m = {"Q1": "02", "Q2": "05", "Q3": "08", "Q4": "11"}
    bx, by, bip_map = [], [], {}
    for k, v in bip_q.items():
        m_part = q_to_m.get(k[-2:], "")
        ym_key = f"{k[:4]}-{m_part}"
        if ym_key in months_all:
            bx.append(months_all.index(ym_key))
            by.append(float(v))
            bip_map[ym_key] = float(v)

    p_bip = ax1.plot(bx, by, color="#059669", lw=2.1, marker="o", ms=2.6, label=l5_bip, zorder=4)
    p_einf = ax2.plot(x_all, y_einf, color="#1B3A6B", lw=1.9, label=l5_einf, zorder=3)
    p_erw = ax2.plot(x_all, y_erw, color="#D97706", lw=1.9, label=l5_erw, zorder=3)
    draw_year_ticks(ax1, months_all, step=5)
    ax1.set_xlim(-0.5, len(months_all) - 0.5)
    ax2.set_xlim(-0.5, len(months_all) - 0.5)
    ax1.margins(x=0)
    ax2.margins(x=0)
    ax2.patch.set_visible(False)
    handles5 = p_bip + p_einf + p_erw + sh5
    save_fig(fig, t["src_all"], "05_spannungszahl_bip", t["p5_t"], handles5, 7.0, left=0.085, right=0.905)

    y_bip_full = [bip_map.get(ym, None) for ym in months_all]
    fp5 = make_subplots(specs=[[{"secondary_y": True}]])
    fp5.add_trace(
        go.Scatter(
            x=months_all,
            y=y_bip_full,
            customdata=fmt_arr(y_bip_full),
            name=l5_bip,
            mode="lines+markers",
            marker=dict(size=5),
            line=dict(color="#059669", width=2.2),
            connectgaps=True,
            hovertemplate=f"{l5_bip}: <b>%{{customdata}} %</b><extra></extra>",
        ),
        secondary_y=False,
    )
    fp5.add_trace(
        go.Scatter(
            x=months_all,
            y=y_einf,
            customdata=fmt_arr(y_einf),
            name=l5_einf,
            mode="lines",
            line=dict(color="#1B3A6B", width=2.0),
            hovertemplate=f"{l5_einf}: <b>%{{customdata}}</b><extra></extra>",
        ),
        secondary_y=True,
    )
    y_erw_clean = [None if np.isnan(v) else float(v) for v in y_erw]
    fp5.add_trace(
        go.Scatter(
            x=months_all,
            y=y_erw_clean,
            customdata=fmt_arr(y_erw_clean),
            name=l5_erw,
            mode="lines",
            line=dict(color="#D97706", width=2.0),
            hovertemplate=f"{l5_erw}: <b>%{{customdata}}</b><extra></extra>",
        ),
        secondary_y=True,
    )
    add_recession_shading_plotly(fp5, months_all, bip_int_all, t)
    fp5.update_yaxes(
        range=[-12, 12],
        dtick=4,
        fixedrange=True,
        gridcolor="#E2E8F0",
        zeroline=True,
        zerolinecolor="#64748B",
        zerolinewidth=1.2,
        secondary_y=False,
    )
    fp5.update_yaxes(
        range=[-8000, 8000],
        dtick=2000,
        fixedrange=True,
        showgrid=False,
        secondary_y=True,
    )
    fp5.update_xaxes(range=[-0.5, len(months_all) - 0.5])
    save_sz_plotly(fp5, t["p5_t"], t["src_all"], now_str, "05_spannungszahl_bip", t["sfx"], height_p=540, top_m=155, tick_step=60, year_ticks=True, mobile_tick_step=60, axis_top_labels=(t["p5_yl_top"], t["p5_yr_top"]), legend_y=1.12)
    fp5.update_layout(margin=dict(l=52, r=52, t=155, b=95))


def sz_excel_number(value):
    if value is None:
        return None
    number = float(value)
    return number if np.isfinite(number) else None


def sz_excel_text(value, lang):
    if lang == "en" and isinstance(value, str):
        return re.sub(r"(?<=\d),(?=\d)", ".", value)
    return value


def sz_excel_number_format(lang, decimals=1):
    separator = "," if lang == "de" else "."
    return "0\"" + separator + "\"" + "0" * decimals


def sz_excel_title(ws, title, subtitle, columns, lang):
    subtitle = re.sub(
        r"\s*(?:Konjunkturschattierungen|Business-cycle shading):.*$",
        "",
        str(subtitle or ""),
    ).strip()
    ws.sheet_view.showGridLines = False
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=columns)
    cell = ws.cell(1, 1, sz_excel_text(title, lang))
    cell.font = Font(bold=True, size=15, color="0F172A")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 30
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=columns)
    cell = ws.cell(2, 1, sz_excel_text(subtitle, lang))
    cell.font = Font(italic=True, size=9, color="64748B")
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 34


def sz_excel_header(ws, row, labels, lang):
    for column, label in enumerate(labels, 1):
        cell = ws.cell(row, column, sz_excel_text(label, lang))
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.fill = PatternFill("solid", fgColor="1E3A8A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=Side(style="thin", color="94A3B8"))
    ws.row_dimensions[row].height = 30


def sz_excel_row(ws, row, values, lang, decimals=1):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, sz_excel_text(value, lang))
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if column > 1 and isinstance(value, (int, float)) and not isinstance(value, bool):
            cell.number_format = sz_excel_number_format(lang, decimals)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def sz_excel_section(ws, row, title, headers, rows, lang, decimals=1, note=None):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, sz_excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, sz_excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    sz_excel_header(ws, row, headers, lang)
    row += 1
    for values in rows:
        row = sz_excel_row(ws, row, values, lang, decimals)
    return row + 2


def sz_excel_formula_row(ws, row, values, lang, decimals=1):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, value)
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if column > 1 and (
            (isinstance(value, str) and value.startswith("="))
            or (isinstance(value, (int, float)) and not isinstance(value, bool))
        ):
            cell.number_format = sz_excel_number_format(lang, decimals)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def sz_excel_formula_section(ws, row, title, headers, rows, lang, decimals=1, note=None):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, sz_excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, sz_excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    sz_excel_header(ws, row, headers, lang)
    row += 1
    for values in rows:
        row = sz_excel_formula_row(ws, row, values, lang, decimals)
    return row + 2


def write_spannungszahl_documentation(d_einf, d_erw, sz_einf, sz_erw, s_stellen, s_alo, s_kug, bip_q):
    stand = datetime.now().strftime("%d.%m.%Y")
    months_einf = sorted(sz_einf.index)
    months_erw = sorted(sz_erw.index)
    months_zoom_einf, months_zoom_erw = months_einf[-13:], months_erw[-13:]

    def at(series, period):
        if period in series.index and np.isfinite(series.loc[period]):
            return sz_excel_number(series.loc[period])
        return None

    def year_ago(series, period):
        return at(series, _shift_month(period, -12))

    def simple_raw_rows(months):
        return [
            [period, at(s_stellen, period), at(s_alo, period),
             at(d_einf, period), year_ago(d_einf, period)]
            for period in months
        ]

    def extended_raw_rows(months):
        return [
            [period, at(s_stellen, period), at(s_alo, period), at(s_kug, period),
             at(d_erw, period), year_ago(d_erw, period)]
            for period in months
        ]

    for lang in ("de", "en"):
        is_de = lang == "de"
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Der Frühindikator Spannungszahl"
            if is_de else "Methodology and data – The Leading Indicator Economic Tension Number"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        sz_excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Der Frühindikator Spannungszahl" if is_de
            else "Methodology and data documentation: The Leading Indicator Economic Tension Number",
            ("Automatisch erzeugt aus scripts/update_spannungszahl.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Dezimaltrennzeichen: Komma (DE), z. B. 2,3; alle Werte sind numerisch und direkt nachrechenbar. "
             + "Konjunkturschattierungen: blau = Destatis-Jahre mit realem BIP-Rückgang ggü. Vorjahr; grau = SVR/Deutsche Bundesbank (BBK), 1992/93, 2001–03, 2008/09, 2012/13, 2020 und 2022–24.")
            if is_de else
            ("Generated automatically from scripts/update_spannungszahl.py | Created: " + stand
             + " | Data as of: " + stand + " | Decimal separator: point (EN), e.g. 2.3; all values are numeric and can be recalculated directly. "
             + "Business-cycle shading: blue = Destatis years with real GDP contraction year-on-year; grey = SVR/Deutsche Bundesbank (BBK), 1992/93, 2001–03, 2008/09, 2012/13, 2020 and 2022–24."),
            7, lang,
        )
        if is_de:
            overview_headers = ["Nr.", "Grafik", "Indikatoren", "Definition & Berechnungsformel", "Bereinigungsstand", "Einheit", "Aktualisierungsrhythmus"]
            overview = [
                [1, "Einfache Spannungszahl (Gesamtzeitraum)", "Gemeldete Stellen; registrierte Arbeitslose",
                 "d_t = Stellen_t - Arbeitslose_t; SZ_t = d_t - d_(t-12)", "Ursprungswerte (unbereinigt)", "Tsd. Personen", "Monatlich"],
                [2, "Einfache Spannungszahl (13-Monats-Verlauf)", "Wie Grafik 1, zusätzlich Referenzlinien unveränderter Aktivität",
                 "SZ_t = d_t - d_(t-12); Referenz = d(Anker) - d(Vorjahresmonat)", "Ursprungswerte (unbereinigt)", "Tsd. Personen", "Monatlich"],
                [3, "Erweiterte Spannungszahl (Gesamtzeitraum)", "Gemeldete Stellen; registrierte Arbeitslose; Kurzarbeiter",
                 "d*_t = Stellen_t - (Arbeitslose_t + Kurzarbeiter_t); SZ*_t = d*_t - d*_(t-12)", "Ursprungswerte (unbereinigt)", "Tsd. Personen", "Monatlich"],
                [4, "Erweiterte Spannungszahl (13-Monats-Verlauf)", "Wie Grafik 3, zusätzlich Vorjahresmonat-Referenzlinie",
                 "SZ*_t = d*_t - d*_(t-12); Referenz = d*(Anker) - d*(Vorjahresmonat)", "Ursprungswerte (unbereinigt)", "Tsd. Personen", "Monatlich"],
                [5, "Spannungszahl und reales BIP", "Einfache und erweiterte Spannungszahl; reales BIP",
                 "BIP-Veränderung ggü. Vorjahr: (Wert_Q_t / Wert_Q_(t-4) - 1) x 100", "Ursprungswerte; BIP preisbereinigt", "Tsd. Personen / %", "Monatlich / quartalsweise"],
            ]
        else:
            overview_headers = ["No.", "Chart", "Indicators", "Definition & calculation formula", "Adjustment status", "Unit", "Update frequency"]
            overview = [
                [1, "Simple Economic Tension Number (full history)", "Reported job vacancies; registered unemployed persons",
                 "d_t = vacancies_t - unemployed_t; Tension_t = d_t - d_(t-12)", "Unadjusted data (raw)", "Thousands of persons", "Monthly"],
                [2, "Simple Economic Tension Number (13-month view)", "As chart 1, plus unchanged-activity reference lines",
                 "Tension_t = d_t - d_(t-12); reference = d(anchor) - d(prior-year month)", "Unadjusted data (raw)", "Thousands of persons", "Monthly"],
                [3, "Extended Economic Tension Number (full history)", "Reported job vacancies; registered unemployed persons; short-time workers",
                 "d*_t = vacancies_t - (unemployed_t + short-time workers_t); Tension*_t = d*_t - d*_(t-12)", "Unadjusted data (raw)", "Thousands of persons", "Monthly"],
                [4, "Extended Economic Tension Number (13-month view)", "As chart 3, plus prior-year-month reference line",
                 "Tension*_t = d*_t - d*_(t-12); reference = d*(anchor) - d*(prior-year month)", "Unadjusted data (raw)", "Thousands of persons", "Monthly"],
                [5, "Economic Tension Number and real GDP", "Simple and extended Economic Tension Number; real GDP",
                 "GDP year-on-year: (value_Q_t / value_Q_(t-4) - 1) x 100", "Unadjusted data; GDP price-adjusted", "Thousands of persons / %", "Monthly / quarterly"],
            ]
        sz_excel_section(ws, 4, "Übersicht der Grafiken" if is_de else "Overview of the charts", overview_headers, overview, lang)
        for column, width in enumerate((7, 40, 46, 76, 28, 20, 22), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        sz_excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Tabellennummern und Codes entsprechen scripts/update_spannungszahl.py. Abrufstand: " + stand) if is_de
            else ("All table numbers and codes correspond to scripts/update_spannungszahl.py. Retrieved: " + stand),
            6, lang,
        )
        if is_de:
            source_headers = ["Grafik", "Quelle", "Tabellennummer", "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
            source_rows = [
                ["1 + 2", "Statistisches Bundesamt (BA-Statistik / GENESIS)", "13211-0002",
                 "ERW007 (gemeldete Arbeitsstellen), ERW006 (registrierte Arbeitslose), Merkmal 'Insgesamt'",
                 "Monatliche Statistik der Bundesagentur für Arbeit, Ursprungswerte; Revisionen üblich", stand],
                ["3 + 4", "Statistisches Bundesamt (BA-Statistik / GENESIS)", "13211-0002",
                 "ERW064 (Kurzarbeiter) zusätzlich zu ERW007 und ERW006, Merkmal 'Insgesamt'",
                 "Monatliche Statistik der Bundesagentur für Arbeit, Ursprungswerte; Kurzarbeiterzahlen revisionsanfällig", stand],
                ["5", "Statistisches Bundesamt (VGR / GENESIS)", "81000-0002",
                 "WERTORG (Originalwerte), VGR014 (Bruttoinlandsprodukt), VGRPKM (preisbereinigt, Kettenindex)",
                 "Quartalswerte der Volkswirtschaftlichen Gesamtrechnung, Ursprungswerte, preisbereinigt", stand],
            ]
            source_note = "Stand: " + stand + " – Abruf über GENESIS-REST (genesisWS/rest/2020/data); die Codes werden bei Revisionen angepasst."
        else:
            source_headers = ["Chart", "Source", "Table number", "Row codes / series code", "Data collection note", "Retrieved"]
            source_rows = [
                ["1 + 2", "Federal Statistical Office (FEA statistics / GENESIS)", "13211-0002",
                 "ERW007 (reported job vacancies), ERW006 (registered unemployed persons), attribute 'total'",
                 "Monthly Federal Employment Agency statistics, unadjusted data; subject to revision", stand],
                ["3 + 4", "Federal Statistical Office (FEA statistics / GENESIS)", "13211-0002",
                 "ERW064 (short-time workers) in addition to ERW007 and ERW006, attribute 'total'",
                 "Monthly Federal Employment Agency statistics, unadjusted data; short-time worker figures subject to revision", stand],
                ["5", "Federal Statistical Office (National Accounts / GENESIS)", "81000-0002",
                 "WERTORG (original values), VGR014 (Gross Domestic Product), VGRPKM (price-adjusted, chained index)",
                 "Quarterly national accounts, unadjusted data, price-adjusted", stand],
            ]
            source_note = "As of: " + stand + " – retrieved via GENESIS REST (genesisWS/rest/2020/data); codes may be adjusted after revisions."
        source_rows += pp_recession_sources("1–5" if is_de else "1-5", is_de, stand)
        row = sz_excel_section(ws, 4, "Amtliche Tabellen und Codes" if is_de else "Official tables and codes", source_headers, source_rows, lang, note=source_note)
        for column, width in enumerate((12, 42, 20, 78, 66, 18), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        sz_excel_title(
            ws,
            "Zeitreihen (Daten) – alle Grafiken der Spannungszahl" if is_de else "Time series (data) – all Economic Tension Number charts",
            ("Amtliche Ausgangswerte und daraus berechnete Ergebnisse. Stand: " + stand + ". Format: 0,0 (Dezimalkomma); leere Zellen = kein amtlicher Wert.")
            if is_de else
            ("Official source values and calculated results. As of: " + stand + ". Format: 0.0 (decimal point); empty cells = no official value."),
            6, lang,
        )
        if is_de:
            simple_headers = ["Zeitraum", "Gemeldete Stellen (Tsd.)", "Registrierte Arbeitslose (Tsd.)", "d_t = Stellen - Arbeitslose (Tsd.)", "d_(t-12) (Tsd.)"]
            extended_headers = ["Zeitraum", "Gemeldete Stellen (Tsd.)", "Registrierte Arbeitslose (Tsd.)", "Kurzarbeiter (Tsd.)", "d*_t (Tsd.)", "d*_(t-12) (Tsd.)"]
            result_simple_headers = ["Zeitraum", "Einfache Spannungszahl (Tsd.)"]
            result_extended_headers = ["Zeitraum", "Erweiterte Spannungszahl (Tsd.)"]
            bip_raw_headers = ["Zeitraum (Quartal)", "Reales BIP ggü. Vorjahr (%) (amtlich berechnet aus Ursprungswerten)"]
            result_bip_headers = ["Zeitraum", "Reales BIP ggü. Vorjahr (%)", "Einfache Spannungszahl (Tsd.)", "Erweiterte Spannungszahl (Tsd.)"]
            detail_rows = [
                ["Schritt 1", "Monatliche Ursprungswerte aus 13211-0002 (ERW007, ERW006, ERW064, 'Insgesamt') durch 1000 teilen; Ergebnis in Tausend Personen."],
                ["Schritt 2", "d_t = gemeldete Stellen_t - registrierte Arbeitslose_t (siehe Spalte d_t)."],
                ["Schritt 3", "Vorjahresdifferenz d_(t-12) aus demselben Monat des Vorjahres (siehe Spalte d_(t-12))."],
                ["Schritt 4", "Einfache Spannungszahl: SZ_t = d_t - d_(t-12)."],
                ["Schritt 5", "Erweitert: d*_t = Stellen_t - (Arbeitslose_t + Kurzarbeiter_t); SZ*_t = d*_t - d*_(t-12)."],
                ["Schritt 6", "Reales BIP: (Wert_Q_t / Wert_Q_(t-4) - 1) x 100 aus 81000-0002 (WERTORG, VGR014, VGRPKM)."],
                ["Bereinigungsstand", "Ursprungswerte = unbereinigt; BIP zusätzlich preisbereinigt (Kettenindex). Keine Saison- oder Kalenderbereinigung."],
            ]
        else:
            simple_headers = ["Period", "Reported job vacancies (thousands)", "Registered unemployed (thousands)", "d_t = vacancies - unemployed (thousands)", "d_(t-12) (thousands)"]
            extended_headers = ["Period", "Reported job vacancies (thousands)", "Registered unemployed (thousands)", "Short-time workers (thousands)", "d*_t (thousands)", "d*_(t-12) (thousands)"]
            result_simple_headers = ["Period", "Simple Economic Tension Number (thousands)"]
            result_extended_headers = ["Period", "Extended Economic Tension Number (thousands)"]
            bip_raw_headers = ["Period (quarter)", "Real GDP year-on-year (%) (officially calculated from unadjusted values)"]
            result_bip_headers = ["Period", "Real GDP year-on-year (%)", "Simple Economic Tension Number (thousands)", "Extended Economic Tension Number (thousands)"]
            detail_rows = [
                ["Step 1", "Divide monthly unadjusted values from 13211-0002 (ERW007, ERW006, ERW064, 'total') by 1000; result in thousands of persons."],
                ["Step 2", "d_t = reported vacancies_t - registered unemployed_t (see column d_t)."],
                ["Step 3", "Prior-year difference d_(t-12) from the same month of the previous year (see column d_(t-12))."],
                ["Step 4", "Simple Economic Tension Number: Tension_t = d_t - d_(t-12)."],
                ["Step 5", "Extended: d*_t = vacancies_t - (unemployed_t + short-time workers_t); Tension*_t = d*_t - d*_(t-12)."],
                ["Step 6", "Real GDP: (value_Q_t / value_Q_(t-4) - 1) x 100 from 81000-0002 (WERTORG, VGR014, VGRPKM)."],
                ["Adjustment status", "Unadjusted = raw data; GDP is additionally price-adjusted (chained index). No seasonal or calendar adjustment."],
            ]
        detail_headers = ["Begriff", "Definition / Formel"] if is_de else ["Term", "Definition / formula"]
        chart_title = "Grafik {n}: {name}" if is_de else "Chart {n}: {name}"
        simple_name = "Einfache Spannungszahl – amtliche Ausgangswerte" if is_de else "Simple Economic Tension Number – official source values"
        simple_zoom_name = "Einfache Spannungszahl (13 Monate) – amtliche Ausgangswerte" if is_de else "Simple Economic Tension Number (13 months) – official source values"
        extended_name = "Erweiterte Spannungszahl – amtliche Ausgangswerte" if is_de else "Extended Economic Tension Number – official source values"
        extended_zoom_name = "Erweiterte Spannungszahl (13 Monate) – amtliche Ausgangswerte" if is_de else "Extended Economic Tension Number (13 months) – official source values"
        bip_name = "Spannungszahl und reales BIP – amtliche Ausgangswerte" if is_de else "Economic Tension Number and real GDP – official source values"
        result_name = "Berechnete Ergebnisse" if is_de else "Calculated results"
        detail_name = "Berechnungsweise im Detail (Formel & Schritt-für-Schritt-Herleitung)" if is_de else "Calculation in detail (formula and step-by-step derivation)"

        row = 4
        full_simple_rows = {}
        full_extended_rows = {}
        full_simple_data = {}
        full_extended_data = {}
        for number, name, months, raw_headers, kind, result_headers in (
            (1, simple_name, months_einf, simple_headers, "einfach", result_simple_headers),
            (2, simple_zoom_name, months_zoom_einf, simple_headers, "einfach", result_simple_headers),
            (3, extended_name, months_erw, extended_headers, "erweitert", result_extended_headers),
            (4, extended_zoom_name, months_zoom_erw, extended_headers, "erweitert", result_extended_headers),
        ):
            is_simple = kind == "einfach"
            source_rows = full_simple_rows if is_simple else full_extended_rows
            raw_start = row + 2
            month_index = {period: index for index, period in enumerate(months)}
            raw_rows = []
            for index, period in enumerate(months):
                r = raw_start + index
                prior_period = _shift_month(period, -12)
                prior_r = (
                    raw_start + month_index[prior_period]
                    if number in (1, 3) and prior_period in month_index
                    else source_rows.get(prior_period)
                )
                values = [period, at(s_stellen, period), at(s_alo, period)]
                if is_simple:
                    difference = (f"=B{r}-C{r}"
                                  if values[1] is not None and values[2] is not None else None)
                    prior_difference = (
                        f"=B{prior_r}-C{prior_r}"
                        if prior_r is not None and at(s_stellen, prior_period) is not None
                        and at(s_alo, prior_period) is not None else None
                    )
                    values += [difference, prior_difference]
                else:
                    values.append(at(s_kug, period))
                    difference = (
                        f"=B{r}-C{r}-D{r}"
                        if values[1] is not None and values[2] is not None
                        and values[3] is not None else None
                    )
                    prior_difference = (
                        f"=B{prior_r}-C{prior_r}-D{prior_r}"
                        if prior_r is not None and at(s_stellen, prior_period) is not None
                        and at(s_alo, prior_period) is not None
                        and at(s_kug, prior_period) is not None else None
                    )
                    values += [difference, prior_difference]
                raw_rows.append(values)
            row = sz_excel_formula_section(
                ws, row, chart_title.format(n=number, name=name), raw_headers, raw_rows, lang, decimals=2,
            )
            if number in (1, 3):
                source_rows.update({period: raw_start + index for index, period in enumerate(months)})
                data_rows = full_simple_data if is_simple else full_extended_data
                data_rows.update({period: raw_rows[index] for index, period in enumerate(months)})
            result_rows = []
            for index, period in enumerate(months):
                raw_r = raw_start + index
                difference_col, prior_col = (3, 4) if is_simple else (4, 5)
                result = (
                    f"={chr(64 + difference_col + 1)}{raw_r}-{chr(64 + prior_col + 1)}{raw_r}"
                    if raw_rows[index][difference_col] and raw_rows[index][prior_col] else None
                )
                result_rows.append([period, result])
            row = sz_excel_formula_section(
                ws, row, f"{number}. {result_name}", result_headers, result_rows, lang, decimals=2,
            )
            row = sz_excel_section(ws, row, f"{number}. {detail_name}", detail_headers, detail_rows, lang)

        quarter_month = {"Q1": "02", "Q2": "05", "Q3": "08", "Q4": "11"}
        bip_rows = []
        for period in sorted(bip_q.index):
            quarter, month = period[-2:], quarter_month[period[-2:]]
            bip_rows.append([
                f"{period[:4]}-{quarter}", sz_excel_number(bip_q[period]),
                at(sz_einf, f"{period[:4]}-{month}"), at(sz_erw, f"{period[:4]}-{month}"),
            ])
        bip_raw_start = row + 2
        row = sz_excel_section(ws, row, chart_title.format(n=5, name=bip_name), bip_raw_headers,
                               [[values[0], values[1]] for values in bip_rows], lang, decimals=2)
        bip_result_rows = []
        for index, values in enumerate(bip_rows):
            raw_r = bip_raw_start + index
            year_month = f"{values[0][:4]}-{quarter_month[values[0][-2:]]}"
            simple_r = full_simple_rows.get(year_month)
            extended_r = full_extended_rows.get(year_month)
            simple_data = full_simple_data.get(year_month, [])
            extended_data = full_extended_data.get(year_month, [])
            simple = (
                f"=D{simple_r}-E{simple_r}"
                if values[2] is not None and simple_r is not None
                and len(simple_data) > 4 and simple_data[3] and simple_data[4] else None
            )
            extended = (
                f"=E{extended_r}-F{extended_r}"
                if values[3] is not None and extended_r is not None
                and len(extended_data) > 5 and extended_data[4] and extended_data[5] else None
            )
            bip_result_rows.append([values[0], f"=B{raw_r}", simple, extended])
        row = sz_excel_formula_section(ws, row, f"5. {result_name}", result_bip_headers, bip_result_rows, lang, decimals=2)
        row = sz_excel_section(ws, row, f"5. {detail_name}", detail_headers, detail_rows, lang)
        ws.column_dimensions["A"].width = 20
        for column in range(2, 9):
            ws.column_dimensions[chr(64 + column)].width = 34
        ws.freeze_panes = "B5"

        out_path = ("static/downloads/dokumentation_spannungszahl_de.xlsx" if is_de
                    else "static/downloads/documentation_tension_index_en.xlsx")
        pp_excel_add_recession_methodology(wb, "de" if is_de else "en")
        pp_excel_standardize_series_formats(wb, "de" if is_de else "en")
        wb.save(out_path)
        print(f"Excel-Dokumentation erstellt: {out_path}")


def main(cache=False):
    if cache:
        s_stellen, s_alo, s_kug, bip_q = load_cached_labor_market()
    else:
        s_stellen, s_alo, s_kug = load_labor_market()
        bip_q = get_destatis_bip_q()
    common = s_stellen.index.intersection(s_alo.index)
    print(f"[DESTATIS/BA MERGE] Gemeinsame Monate: {len(common)}")

    d_einf = s_stellen.loc[common] - s_alo.loc[common]
    sz_einf = (d_einf - d_einf.shift(12)).dropna()

    common_erw = common.intersection(s_kug.index)
    d_erw = s_stellen.loc[common_erw] - (s_alo.loc[common_erw] + s_kug.loc[common_erw])
    sz_erw = (d_erw - d_erw.shift(12)).dropna()
    print(
        f"[RESULT] Einfache SZ bis {sz_einf.index[-1]} ({sz_einf.values[-1]:.1f}) | "
        f"Erweiterte SZ bis {sz_erw.index[-1]} ({sz_erw.values[-1]:.1f})"
    )

    write_spannungszahl_documentation(d_einf, d_erw, sz_einf, sz_erw, s_stellen, s_alo, s_kug, bip_q)
    build_charts_for_lang("de", d_einf, d_erw, sz_einf, sz_erw, bip_q)
    build_charts_for_lang("en", d_einf, d_erw, sz_einf, sz_erw, bip_q)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="store_true", help="Use local BA/Destatis caches and existing Plotly data")
    args = parser.parse_args()
    main(cache=args.cache)
