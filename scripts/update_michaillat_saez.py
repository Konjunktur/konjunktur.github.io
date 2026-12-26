import os, io, re, csv, json, time, sys, zipfile, requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
import plotly.graph_objects as go
from chart_layout import (
    PNG_BOTTOM, RESPONSIVE_XAXIS_JS,
    compact_period_labels, fmt_num_1, fmt_r2,
    add_png_footer, add_png_xlabel, legend_kwargs,
)
from chart_template import save_standard_html, save_standard_png, save_standard_table_png
from excel_doc_utils import (
    pp_excel_add_recession_methodology,
    pp_excel_standardize_series_formats,
)


def compact_year_labels(periods):
    return compact_period_labels([str(period)[:4] for period in periods], "de")

os.makedirs("static/konjunktur-arbeitsmarkt", exist_ok=True)
D_USER = os.environ.get("DESTATIS_USER", "")
D_PASS = os.environ.get("DESTATIS_PASS", "")
G_BASE = "https://www-genesis." + "destatis.de/genesisWS/rest/2020/data"

# Graue Phasen: Rezessions- und Schwächephasen (Sachverständigenrat / Bundesbank)
DE_RECESSIONS = [
    ("1992-01", "1993-12"),
    ("2001-01", "2003-12"),
    ("2008-04", "2009-06"),
    ("2012-10", "2013-03"),
    ("2020-01", "2020-12"),
    ("2022-10", "2024-12"),
]

# Fallback falls Destatis 81000-0002 vorübergehend nicht erreichbar ist
# Ausschließlich Vorjahresvergleich (WERTORG + VGRPKM + VGR014 < 0 %)
FALLBACK_GDP_YOY_NEG = [
    ("2008-10", "2009-12"),  # 2008-Q4 bis 2009-Q4
    ("2012-10", "2013-03"),  # 2012-Q4 bis 2013-Q1
    ("2020-01", "2021-03"),  # 2020-Q1 bis 2021-Q1
    ("2023-04", "2025-06"),  # 2023-Q2 bis 2025-Q2
]

TEXTS = {
    "de": {
        "src": "Quelle: Statistisches Bundesamt (Daten der BA) | Stand: ",
        "date_fmt": "%d.%m.%Y",
        "comma": True,
        "sfx": "",
        "rec_grey_lbl": "Rezession/Schwäche (SVR/BBK)",
        "rec_blue_lbl": "Reales BIP < 0 % gg. Vj.",
        "u_title": "Arbeitslosenquote (u)",
        "u_sub": "Registrierte Arbeitslose in % aller zivilen Erwerbspersonen",
        "u_lbl": "Arbeitslosenquote (u)",
        "v_title": "Vakanzrate (v)",
        "v_sub": "Gemeldete Arbeitsstellen in % aller zivilen Erwerbspersonen",
        "v_lbl": "Vakanzrate (v)",
        "theta_title": "Arbeitsmarktanspannung (v / u)",
        "theta_sub": "Verhältnis von Vakanzrate zu Arbeitslosenquote (Effizienz-Referenz = 1)",
        "theta_lbl": "Anspannung (v / u)",
        "bev_title": "Beveridge-Kurve (Deutschland)",
        "bev_sub": "Vakanzrate (v) gegen Arbeitslosenquote (u) mit 45°-Linie (v = u)",
        "bev_hist": "Ab Jan. 2005",
        "bev_rec": "Ab Jan. 2022",
        "bev_45": "45°-Linie (v = u)",
        "bev_prev": "Vorjahresmonate ab 2022",
        "bev_last": "Aktuellster Monat",
        "x_m": "Monatswerte",
        "feru_title": "Arbeitslosenquote und Vollbeschäftigungsquote (FERU u*)",
        "feru_sub": "Geometrisches Mittel u* = √(u × v) im Vergleich zur Arbeitslosenquote (u)",
        "feru_u": "Arbeitslosenquote (u)",
        "feru_star": "Vollbeschäftigungsquote (FERU u*)",
        "gap_title": "Arbeitslosigkeitslücke (u − u*)",
        "gap_sub": "Abstand zwischen Arbeitslosenquote und FERU in Prozentpunkten (+ Unterauslastung / − Überhitzung)",
        "gap_lbl": "Arbeitslosigkeitslücke (u − u*)",
        "rec_ind_title": "Rezessionsindikator (Michaillat-Regel für Deutschland)",
        "rec_ind_sub": "Minimum aus 3M-Anstieg der Arbeitslosenquote und 3M-Rückgang der Vakanzrate (in %-Punkten)",
        "rec_ind_lbl": "Rezessionsindikator",
        "rec_t1": "Untere Schwelle (möglich)",
        "rec_t2": "Obere Schwelle (sicher)",
        "rec_prob_title": "Rezessionswahrscheinlichkeit (duale Michaillat-Regel)",
        "rec_prob_sub": "Anteil der überschrittenen Rezessionsschwellen zwischen unterer und oberer Schwelle (in %)",
        "rec_prob_lbl": "Rezessionswahrscheinlichkeit",
    },
    "en": {
        "src": "Source: Federal Statistical Office (BA data) | As of: ",
        "date_fmt": "%Y-%m-%d",
        "comma": False,
        "sfx": "_en",
        "rec_grey_lbl": "Recession/slowdown (GCEE/BBK)",
        "rec_blue_lbl": "Real GDP < 0% YoY",
        "u_title": "Unemployment Rate (u)",
        "u_sub": "Number of registered unemployed divided by civilian labor force (in %)",
        "u_lbl": "Unemployment rate (u)",
        "v_title": "Vacancy Rate (v)",
        "v_sub": "Number of registered job openings divided by civilian labor force (in %)",
        "v_lbl": "Vacancy rate (v)",
        "theta_title": "Labor Market Tightness (v / u)",
        "theta_sub": "Ratio of vacancy rate to unemployment rate (efficiency benchmark = 1)",
        "theta_lbl": "Tightness (v / u)",
        "bev_title": "Beveridge Curve (Germany)",
        "bev_sub": "Vacancy rate (v) against unemployment rate (u) with 45° ray (v = u)",
        "bev_hist": "From Jan 2005",
        "bev_rec": "From Jan 2022",
        "bev_45": "45° ray (v = u)",
        "bev_prev": "Same-month prior years from 2022",
        "bev_last": "Latest month",
        "x_m": "Monthly values",
        "feru_title": "Unemployment Rate and Full-Employment Rate (FERU u*)",
        "feru_sub": "Geometric average u* = √(u × v) compared to the unemployment rate (u)",
        "feru_u": "Unemployment rate (u)",
        "feru_star": "Full-employment rate (FERU u*)",
        "gap_title": "Unemployment Gap (u − u*)",
        "gap_sub": "Distance between the unemployment rate and FERU in percentage points (+ slack / − tight)",
        "gap_lbl": "Unemployment gap (u − u*)",
        "rec_ind_title": "Recession Indicator (Michaillat Rule for Germany)",
        "rec_ind_sub": "Minimum of 3M unemployment rate rise and 3M vacancy rate drop (in percentage points)",
        "rec_ind_lbl": "Recession indicator",
        "rec_t1": "Lower threshold (possible)",
        "rec_t2": "Upper threshold (certain)",
        "rec_prob_title": "Recession Probability (Dual Michaillat Rule)",
        "rec_prob_sub": "Share of thresholds crossed between lower and upper recession bounds (in %)",
        "rec_prob_lbl": "Recession probability",
    }
}

def fmt_num(val, use_comma, dec=1):
    return fmt_num_1(val, use_comma)

def fmt_clean(val, use_comma, dec=2):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    v = round(float(val), dec)
    if v == 0:
        v = 0.0
    s = f"{v:.{dec}f}".rstrip("0").rstrip(".")
    return s.replace(".", ",") if use_comma else s

def _unpack(resp):
    if resp.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            return zf.read(next(n for n in zf.namelist() if n.endswith(".csv"))).decode("utf-8", errors="replace")
    return resp.text

def _destatis_ffcsv(table, startyear="2005"):
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER oder DESTATIS_PASS fehlt.")
    headers = {"username": D_USER, "password": D_PASS, "Content-Type": "application/x-www-form-urlencoded"}
    data = {"name": table, "area": "all", "compress": "false", "format": "ffcsv", "language": "de", "startyear": startyear}
    r = requests.post(f"{G_BASE}/tablefile", headers=headers, data=data, timeout=90)
    r.raise_for_status()
    raw = _unpack(r)
    if raw.lstrip().startswith("{"):
        rj = requests.post(f"{G_BASE}/tablefile", headers=headers, data={**data, "job": "true"}, timeout=90)
        rj.raise_for_status()
        m = re.search(r"([0-9A-Z\-]+_[0-9]+)", str(json.loads(rj.text).get("Status", {}).get("Content", "")))
        if not m:
            return pd.DataFrame()
        raw = ""
        for _ in range(45):
            time.sleep(2.5)
            txt = _unpack(requests.post(f"{G_BASE}/resultfile", headers=headers, data={"name": m.group(1), "area": "all", "compress": "false", "language": "de"}, timeout=90))
            if not txt.lstrip().startswith("{"):
                raw = txt
                break
    rows = [row for row in csv.reader(io.StringIO(raw), delimiter=";", quotechar='"') if len(row) >= 5]
    if len(rows) < 3:
        return pd.DataFrame()
    hdr = [h.strip() for h in rows.pop(0)]
    df = pd.DataFrame([row[:len(hdr)] for row in rows if len(row) >= len(hdr)], columns=hdr)
    col_map = {c.lower(): c for c in df.columns}
    t_col = col_map.get("time") or col_map.get("zeit")
    v_col = col_map.get("value") or col_map.get("wert")
    zeit_s = df[t_col].astype(str).str.strip()
    for c in df.columns:
        if c in (t_col, v_col) or "label" in c.lower():
            continue
        s_code = df[c].astype(str).str.strip()
        if s_code.str.match(r"^MONAT0?(?:[1-9]|1[0-2])$", case=False).any():
            m_ext = s_code.str.extract(r"([0-9]+)", expand=False).str.zfill(2)
            zeit_s = pd.Series(np.where(m_ext.notna(), zeit_s + "-" + m_ext.fillna(""), zeit_s), index=df.index)
            break
    df["ZEIT"] = zeit_s
    df["WERT"] = df[v_col]
    code_cols = [c for c in df.columns if c.endswith("_code")]
    df["_CODES"] = [set(str(r[c]).strip() for c in code_cols) for _, r in df.iterrows()]
    return df

def load_gdp_recession_bands():
    """
    Lädt aus Destatis 81000-0002 strikt die preisbereinigten Originalwerte
    (WERTORG + VGRPKM + VGR014 = Veränderung gegenüber dem Vorjahresquartal in %)
    und gibt zusammenhängende Monatsintervalle zurück, in denen reales BIP < 0 % gg. Vj. liegt.
    """
    try:
        df_gdp = _destatis_ffcsv("81000-0002", "2005")
        if not df_gdp.empty:
            # Strikter Filter auf Vorjahresvergleich (WERTORG), preisbereinigt (VGRPKM), Veränderungsrate (VGR014)
            sub = df_gdp[df_gdp["_CODES"].apply(lambda s: {"WERTORG", "VGRPKM", "VGR014"}.issubset(s))].copy()
            q_col = None
            for c in df_gdp.columns:
                if c.endswith("_code") and df_gdp[c].astype(str).str.match(r"^QUART[1-4]$", case=False).any():
                    q_col = c
                    break
            if not sub.empty and q_col:
                sub["Q_NUM"] = pd.to_numeric(sub[q_col].astype(str).str.extract(r"([1-4])", expand=False), errors="coerce")
                sub["YR"] = pd.to_numeric(sub["ZEIT"].astype(str).str.slice(0, 4), errors="coerce")
                sub["V"] = pd.to_numeric(sub["WERT"].astype(str).str.replace(",", "."), errors="coerce")
                sub = sub.dropna(subset=["Q_NUM", "YR", "V"]).sort_values(["YR", "Q_NUM"])
                sub = sub.drop_duplicates(subset=["YR", "Q_NUM"], keep="first")

                q_months = {
                    1: ("01", "03"),
                    2: ("04", "06"),
                    3: ("07", "09"),
                    4: ("10", "12"),
                }
                neg_intervals = []
                for _, row in sub[sub["V"] < 0.0].iterrows():
                    yr = int(row["YR"])
                    qn = int(row["Q_NUM"])
                    m_start, m_end = q_months[qn]
                    neg_intervals.append((f"{yr:04d}-{m_start}", f"{yr:04d}-{m_end}"))

                # Angrenzende Quartale zu durchgehenden Bändern zusammenfassen
                merged = []
                for s_ym, e_ym in sorted(neg_intervals):
                    if not merged:
                        merged.append([s_ym, e_ym])
                        continue
                    prev_y, prev_m = int(merged[-1][1][:4]), int(merged[-1][1][5:7])
                    cur_y, cur_m = int(s_ym[:4]), int(s_ym[5:7])
                    if (cur_y * 12 + cur_m) == (prev_y * 12 + prev_m + 1):
                        merged[-1][1] = e_ym
                    else:
                        merged.append([s_ym, e_ym])
                if merged:
                    return [(a, b) for a, b in merged]
    except Exception:
        pass
    return FALLBACK_GDP_YOY_NEG

def load_all_labor_data():
    df_ba = _destatis_ffcsv("13211-0002", "2005")
    if df_ba.empty:
        raise RuntimeError("Destatis Tabelle 13211-0002 lieferte keine Daten.")
    for col in [c for c in df_ba.columns if c.endswith("_attribute_label")]:
        vc = df_ba[col].astype(str).str.strip()
        if (vc == "Insgesamt").any(): df_ba = df_ba[vc == "Insgesamt"].copy()
        elif (vc == "Deutschland").any(): df_ba = df_ba[vc == "Deutschland"].copy()

    series_map = {}
    for code_v, target_s in (("ERW007", "ste"), ("ERW006", "alo"), ("ERW112", "alq")):
        sub = df_ba[df_ba["_CODES"].apply(lambda s: code_v in s)].copy()
        sub["V"] = pd.to_numeric(sub["WERT"].astype(str).str.replace(",", "."), errors="coerce")
        sub = sub.dropna(subset=["V"]).drop_duplicates(subset=["ZEIT"], keep="first").sort_values("ZEIT")
        vals = sub["V"].values.astype(float)
        med = float(np.nanmedian(vals)) if len(vals) else 0.0
        if target_s == "alq": scale = 10.0 if 0 < med < 2.0 else (100.0 if 0 < med <= 0.2 else 1.0)
        elif target_s == "alo": scale = 0.001 if med > 100000 else (10.0 if 0 < med < 1000 else 1.0)
        else: scale = 0.001 if med > 100000 else (10.0 if 0 < med < 100 else 1.0)
        series_map[target_s] = pd.Series(vals * scale, index=sub["ZEIT"].astype(str).str.strip().values)

    comb = pd.DataFrame(series_map).dropna()
    comb = comb[(comb["alo"] > 0) & (comb["ste"] > 0) & (comb["alq"] > 0)]
    comb = comb[comb.index >= "2005-01"].copy()
    comb["ep"] = comb["alo"] / (comb["alq"] / 100.0)
    comb["u"] = comb["alo"] / comb["ep"] * 100.0
    comb["v"] = comb["ste"] / comb["ep"] * 100.0
    comb["theta"] = comb["v"] / comb["u"]
    comb["feru"] = np.sqrt(comb["u"] * comb["v"])
    comb["gap"] = comb["u"] - comb["feru"]

    u3 = comb["u"].rolling(3).mean()
    v3 = comb["v"].rolling(3).mean()
    du = u3 - u3.rolling(12).min()
    dv = v3.rolling(12).max() - v3
    comb["michaillat"] = np.minimum(du, dv)

    rec_peaks = []
    for r_s, r_e in DE_RECESSIONS:
        sub_r = comb.loc[r_s:r_e, "michaillat"].dropna()
        if not sub_r.empty and float(sub_r.max()) > 0:
            rec_peaks.append(float(sub_r.max()))
    if len(rec_peaks) >= 2:
        thr_low = round(min(rec_peaks) * 0.75, 2)
        thr_high = round(float(np.percentile(rec_peaks, 75)), 2)
    else:
        thr_low, thr_high = 0.08, 0.25
    if thr_high <= thr_low:
        thr_high = round(thr_low + 0.10, 2)
    comb["prob"] = ((comb["michaillat"] - thr_low) / (thr_high - thr_low) * 100.0).clip(0.0, 100.0)
    return comb, thr_low, thr_high


def _cached_plotly_payload(path):
    with open(path, encoding="utf-8") as fh:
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
    return arguments[1], arguments[2]


def _cached_plotly_trace(path):
    return _cached_plotly_payload(path)[0]


def load_cached_gdp_bands():
    try:
        _, layout = _cached_plotly_payload("static/konjunktur-arbeitsmarkt/u.html")
        bands = [
            (str(shape["x0"]), str(shape["x1"]))
            for shape in layout.get("shapes", [])
            if str(shape.get("fillcolor", "")).lower() == "#93c5fd" and shape.get("x0") and shape.get("x1")
        ]
        if bands:
            return sorted(bands)
    except Exception:
        pass
    return FALLBACK_GDP_YOY_NEG


def load_cached_labor_data():
    import openpyxl

    month_num = {
        "januar": 1, "februar": 2, "märz": 3, "april": 4, "mai": 5, "juni": 6,
        "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11,
        "dezember": 12,
    }

    def ba_number(value):
        text = str(value).strip().replace("\xa0", "")
        if not text or text in {"…", "...", ".", ". ", "-", "*", "x"}:
            return None
        try:
            return float(text.replace(".", "").replace(",", "."))
        except ValueError:
            return None

    alo_map, alq_map = {}, {}
    wb = openpyxl.load_workbook("data/ba/zr-alo-bl-dwolr-0-xlsx.xlsx", read_only=True, data_only=True)
    try:
        ws = wb["1.1"]
        for row in ws.iter_rows(min_row=9, values_only=True):
            match = re.match(r"([A-Za-zÄÖÜäöüß]+)\s+(\d{4})", str(row[0]).strip())
            if not match:
                continue
            month = month_num.get(match.group(1).lower())
            if not month:
                continue
            period = f"{match.group(2)}-{month:02d}"
            unemployed = ba_number(row[1])
            rate = ba_number(row[2])
            if unemployed is not None and unemployed > 0:
                alo_map[period] = unemployed / 1000.0
            if rate is not None and rate > 0:
                alq_map[period] = rate
    finally:
        wb.close()

    u_trace = _cached_plotly_trace("static/konjunktur-arbeitsmarkt/u.html")[0]
    v_trace = _cached_plotly_trace("static/konjunktur-arbeitsmarkt/v.html")[0]
    u_series = pd.Series(
        {str(period): float(value) for period, value in zip(u_trace["x"], u_trace["y"]) if value is not None},
        dtype=float,
    )
    v_series = pd.Series(
        {str(period): float(value) for period, value in zip(v_trace["x"], v_trace["y"]) if value is not None},
        dtype=float,
    )
    months = sorted(period for period in set(u_series.index) & set(v_series.index) if period >= "2005-01")
    if not months:
        raise RuntimeError("Keine gecachten Arbeitsmarktmonate gefunden.")

    ep_map, last_ep = {}, None
    for period in months:
        if period in alo_map and period in alq_map and alq_map[period] > 0:
            last_ep = alo_map[period] / (alq_map[period] / 100.0)
        elif last_ep is not None:
            ep_map[period] = last_ep
            alo_map[period] = u_series[period] / 100.0 * last_ep
        if period not in ep_map:
            ep_map[period] = alo_map[period] / (u_series[period] / 100.0)

    frame = pd.DataFrame({
        "ste": pd.Series({period: v_series[period] / 100.0 * ep_map[period] for period in months}, dtype=float),
        "alo": pd.Series({period: alo_map[period] for period in months}, dtype=float),
        "alq": pd.Series({period: u_series[period] for period in months}, dtype=float),
    }).dropna()
    frame = frame[(frame["alo"] > 0) & (frame["ste"] > 0) & (frame["alq"] > 0)]
    frame["ep"] = frame["alo"] / (frame["alq"] / 100.0)
    frame["u"] = frame["alo"] / frame["ep"] * 100.0
    frame["v"] = frame["ste"] / frame["ep"] * 100.0
    frame["theta"] = frame["v"] / frame["u"]
    frame["feru"] = np.sqrt(frame["u"] * frame["v"])
    frame["gap"] = frame["u"] - frame["feru"]

    u3 = frame["u"].rolling(3).mean()
    v3 = frame["v"].rolling(3).mean()
    du = u3 - u3.rolling(12).min()
    dv = v3.rolling(12).max() - v3
    frame["michaillat"] = np.minimum(du, dv)
    rec_peaks = []
    for r_s, r_e in DE_RECESSIONS:
        sub_r = frame.loc[r_s:r_e, "michaillat"].dropna()
        if not sub_r.empty and float(sub_r.max()) > 0:
            rec_peaks.append(float(sub_r.max()))
    if len(rec_peaks) >= 2:
        thr_low = round(min(rec_peaks) * 0.75, 2)
        thr_high = round(float(np.percentile(rec_peaks, 75)), 2)
    else:
        thr_low, thr_high = 0.08, 0.25
    if thr_high <= thr_low:
        thr_high = round(thr_low + 0.10, 2)
    frame["prob"] = ((frame["michaillat"] - thr_low) / (thr_high - thr_low) * 100.0).clip(0.0, 100.0)
    return frame, thr_low, thr_high


def _add_rec_bands_ax(ax, months, gdp_bands):
    m_map = {ym: i for i, ym in enumerate(months)}
    for r_s, r_e in DE_RECESSIONS:
        vis = [i for ym, i in m_map.items() if r_s <= ym <= r_e]
        if vis:
            ax.axvspan(min(vis) - 0.5, max(vis) + 0.5, color="#CBD5E1", alpha=0.45, zorder=0)
    for b_s, b_e in gdp_bands:
        vis = [i for ym, i in m_map.items() if b_s <= ym <= b_e]
        if vis:
            ax.axvspan(min(vis) - 0.5, max(vis) + 0.5, color="#93C5FD", alpha=0.35, zorder=0.5)

def _add_rec_shapes_plotly(months, gdp_bands):
    m_set = set(months)
    shapes = []
    for r_s, r_e in DE_RECESSIONS:
        vis = sorted([ym for ym in m_set if r_s <= ym <= r_e])
        if vis:
            shapes.append(dict(type="rect", xref="x", yref="paper", x0=vis[0], x1=vis[-1], y0=0, y1=1, fillcolor="#CBD5E1", opacity=0.35, line_width=0, layer="below"))
    for b_s, b_e in gdp_bands:
        vis = sorted([ym for ym in m_set if b_s <= ym <= b_e])
        if vis:
            shapes.append(dict(type="rect", xref="x", yref="paper", x0=vis[0], x1=vis[-1], y0=0, y1=1, fillcolor="#93C5FD", opacity=0.30, line_width=0, layer="below"))
    return shapes

def _year_tick_positions(months, step=5):
    years = sorted({str(ym)[:4] for ym in months})
    shown = set(years[::step])
    return [
        index
        for index, ym in enumerate(months)
        if str(ym)[5:7] == "01" and str(ym)[:4] in shown
    ]


def _mobile_post_script(src_index=0, th_index=1, year_ticks=False, mobile_vals=None, tickangle=-45):
    mobile_axis = ""
    if year_ticks and mobile_vals:
        mobile_axis = (
            ', "xaxis.tickvals": '
            + json.dumps(list(mobile_vals), ensure_ascii=False)
            + ', "xaxis.ticktext": '
            + json.dumps(compact_year_labels(mobile_vals), ensure_ascii=False)
        )
    mobile_tick_angle = 0 if year_ticks else tickangle
    return """(function(gd) {
        const srcKey = "annotations[{src_index}].";
        const thKey = "annotations[{th_index}].";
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
            "xaxis.tickangle": {tickangle},
            "xaxis.tickfont.size": gd.layout.xaxis.tickfont.size,
            "xaxis.tickvals": gd.layout.xaxis.tickvals,
            "xaxis.ticktext": gd.layout.xaxis.ticktext,
            [srcKey + "y"]: gd._fullLayout.annotations[{src_index}].y,
            [srcKey + "yanchor"]: gd._fullLayout.annotations[{src_index}].yanchor,
            [srcKey + "align"]: gd.layout.annotations[{src_index}].align,
            [srcKey + "font.size"]: gd.layout.annotations[{src_index}].font.size,
            [thKey + "y"]: gd._fullLayout.annotations[{th_index}].y,
            [thKey + "yanchor"]: gd._fullLayout.annotations[{th_index}].yanchor,
            [thKey + "align"]: gd.layout.annotations[{th_index}].align,
            [thKey + "font.size"]: gd.layout.annotations[{th_index}].font.size
        };
        const mobileBase = {
            "legend.y": 1.01,
            "legend.yanchor": "top",
            "legend.font.size": 8.5,
            "margin.t": 120,
            "margin.b": 60,
            "margin.l": 36,
            "margin.r": 14,
            "margin.autoexpand": false,
            "height": 420,
            "title.y": 0.95,
            "xaxis.tickangle": {mobile_tick_angle},
            "xaxis.tickfont.size": 9{mobile_axis},
            [srcKey + "y"]: -0.1,
            [srcKey + "yanchor"]: "top",
            [srcKey + "align"]: "left",
            [srcKey + "font.size"]: 8.5,
            [thKey + "y"]: -0.1,
            [thKey + "yanchor"]: "top",
            [thKey + "align"]: "right",
            [thKey + "font.size"]: 9
        };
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
                const lines = wrapLines(desktopTitle.replace(/<[^>]*>/g, ""), subChars);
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
                const axisTitle = gd._fullLayout.xaxis && gd._fullLayout.xaxis.title ? gd._fullLayout.xaxis.title : null;
                const axisTitleGap = axisTitle && axisTitle.text ? 18 + (axisTitle.standoff || 0) : 0;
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
                const sourceOffset = ticksGap + axisTitleGap + 10;
                const marginB = Math.ceil(sourceOffset + 16 + 8);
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
            Plotly.relayout(gd, { ...mobileBase, "title.text": mobileTitle.html })
                .then(fitMobileLayout)
                .then(fitMobileLayout);
        };
        window.addEventListener("resize", applyLayout);
        applyLayout();
    })(document.getElementById("{plot_id}"));""".replace("{src_index}", str(src_index)).replace("{th_index}", str(th_index)).replace("{mobile_axis}", mobile_axis).replace("{mobile_tick_angle}", str(mobile_tick_angle)).replace("{tickangle}", str(tickangle))


def _save_plotly(fig_p, months, title_p, sub_p, src_text, now_str, out_path, tick_step=24, shapes=None, zero_line=False, y_range=None, use_c=False, xlabel=None, src_index=0, th_index=1, hovermode="x unified", xaxis_type="category", year_tick_indices=None, mobile_tick_indices=None, tickangle=-45):
    existing_annotations = list(fig_p.layout.annotations or [])
    fig_p.layout.annotations = existing_annotations[:src_index] + [
        dict(text=f"{src_text}{now_str}", x=0.0, y=-0.30, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left", align="left"),
        dict(text="T.H.", x=1.0, y=-0.30, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right"),
    ]
    fig_p.update_layout(
        title=dict(text=f"<b>{title_p}</b><br><span style='font-size:11.5px;color:#475569;'>{sub_p}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=14.5, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode=hovermode, dragmode=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(orientation="h", x=0.0, y=1.01, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=9.8, color="#1E293B")),
        margin=dict(l=50, r=24, t=108, b=95), height=455,
        shapes=shapes or [],
    )
    if use_c:
        fig_p.update_layout(separators=",.")
    xaxis_kw = dict(type=xaxis_type, fixedrange=True, tickangle=tickangle, showgrid=False, linecolor="#94A3B8", tickfont=dict(size=10, color="#475569"))
    if xlabel:
        xaxis_kw["title"] = dict(text=xlabel, font=dict(size=10.5, color="#475569"), standoff=2)
    if year_tick_indices is not None and months:
        t_vals = [months[i] for i in year_tick_indices if 0 <= i < len(months)]
        xaxis_kw.update(tickmode="array", tickvals=t_vals, ticktext=compact_year_labels(t_vals), tickangle=0)
    elif tick_step > 1 and months:
        t_vals = [x for i, x in enumerate(months) if i % tick_step == 0]
        xaxis_kw.update(tickmode="array", tickvals=t_vals, ticktext=t_vals)
    fig_p.update_xaxes(**xaxis_kw)
    yaxis_kw = dict(fixedrange=True, gridcolor="#E2E8F0", zeroline=zero_line, zerolinecolor="#64748B", tickfont=dict(size=10, color="#475569"))
    if y_range is not None:
        yaxis_kw["range"] = y_range
    fig_p.update_yaxes(**yaxis_kw)
    mobile_vals = (
        [months[i] for i in mobile_tick_indices if 0 <= i < len(months)]
        if mobile_tick_indices is not None and months else []
    )
    source_text = re.sub(r"^(Quelle|Source):\s*", "", str(src_text).split(" | Stand: ")[0])
    save_standard_html(fig_p, out_path, title_p, sub_p, source_text, now_str)

def render_ts_chart(key, lang, months, gdp_bands, series_list, ref_lines=None, dec=2, zero_line=False, y_range=None):
    t = TEXTS[lang]
    use_c = t["comma"]
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt (BA)" if lang == "de" else "Federal Statistical Office (BA)"
    title_t = t[f"{key}_title"]
    sub_t = t[f"{key}_sub"]
    x = np.arange(len(months))
    step = 24 if len(months) > 120 else 12
    tick_pos = _year_tick_positions(months, step=2)
    mobile_tick_pos = _year_tick_positions(months, step=4)

    fig, ax = plt.subplots(figsize=(8.6, 5.4), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.92, top=0.77, bottom=PNG_BOTTOM)
    ax.set_facecolor("#F8FAFC")
    _add_rec_bands_ax(ax, months, gdp_bands)
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    if zero_line:
        ax.axhline(0, color="#64748B", lw=1.0, zorder=1)
    if y_range is not None:
        ax.set_ylim(y_range[0], y_range[1])
    else:
        all_y = [float(v) for vals, _, _, _ in series_list for v in vals if not np.isnan(v)] + [float(r[0]) for r in (ref_lines or [])]
        if all_y:
            ymin_a, ymax_a = min(all_y), max(all_y)
            pad = max((ymax_a - ymin_a) * 0.10, 0.05)
            ax.set_ylim(ymin_a - pad, ymax_a + pad)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    ax.tick_params(axis="y", colors="#475569", labelsize=8.5, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=8.0, rotation=0, length=3, color="#CBD5E1")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_clean(v, use_c, 1)))

    handles = []
    for vals, lbl, col, ls in series_list:
        line_h, = ax.plot(x, vals, color=col, lw=1.9, linestyle=ls, label=str(lbl), zorder=4)
        handles.append(line_h)
        ax.scatter([x[-1]], [vals[-1]], color=col, s=16, zorder=5)
        ax.text(x[-1] + 2.0, vals[-1], fmt_num(vals[-1], use_c, 1), fontsize=7.3, fontweight="bold", color=col, va="center", ha="left")
    for r_val, r_lbl, r_col in (ref_lines or []):
        ref_h = ax.axhline(r_val, color=r_col, lw=1.4, linestyle="--", label=f"{r_lbl} ({fmt_num(r_val, use_c, 1)})", zorder=3)
        handles.append(ref_h)

    handles.append(Patch(facecolor="#CBD5E1", alpha=0.55, label=t["rec_grey_lbl"]))
    handles.append(Patch(facecolor="#93C5FD", alpha=0.45, label=t["rec_blue_lbl"]))

    ax.set_xlim(-2, len(months) + 18)
    ax.set_xticks(tick_pos)
    ax.set_xticklabels(compact_year_labels([months[i] for i in tick_pos]), ha="center")
    save_standard_png(
        fig, f"static/konjunktur-arbeitsmarkt/{key}{t['sfx']}.png",
        title_t, sub_t, source_text, now_str,
        handles=handles,
        legend={"ncol": 3 if len(handles) <= 3 else 2, "fontsize": 7.3, "columnspacing": 0.9},
        right=0.92,
    )

    table_data = {
        str(lbl): [fmt_num(v, use_c, 1) for v in vals[-13:]]
        for vals, lbl, _, _ in series_list
    }
    table_df = pd.DataFrame(table_data)
    table_df.insert(0, ("Monat" if lang == "de" else "Month"), list(months[-13:]))
    save_standard_table_png(
        table_df, f"static/konjunktur-arbeitsmarkt/{key}_tabelle{t['sfx']}.png",
        title_t, sub_t, source_text, now_str,
    )

    fp = go.Figure()
    for vals, lbl, col, ls in series_list:
        dash = "dash" if ls == "--" else "solid"
        fp.add_trace(go.Scatter(x=months, y=[float(v) for v in vals], customdata=[fmt_num(v, use_c, 1) for v in vals], name=str(lbl), mode="lines", line=dict(color=col, width=2.1, dash=dash), hovertemplate=f"{lbl}: <b>%{{customdata}}</b><extra></extra>"))
    for r_val, r_lbl, r_col in (ref_lines or []):
        fp.add_trace(go.Scatter(x=months, y=[float(r_val)] * len(months), customdata=[fmt_num(r_val, use_c, 1)] * len(months), name=f"{r_lbl} ({fmt_clean(r_val, use_c, 2)})", mode="lines", line=dict(color=r_col, width=1.6, dash="dash"), hovertemplate=f"{r_lbl}: <b>%{{customdata}}</b><extra></extra>"))
    fp.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=10, color="#CBD5E1", symbol="square"), name=t["rec_grey_lbl"], hoverinfo="skip"))
    fp.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=10, color="#93C5FD", symbol="square"), name=t["rec_blue_lbl"], hoverinfo="skip"))
    _save_plotly(fp, months, title_t, sub_t, t["src"], now_str, f"static/konjunktur-arbeitsmarkt/{key}{t['sfx']}.html", tick_step=step, shapes=_add_rec_shapes_plotly(months, gdp_bands), zero_line=zero_line, y_range=y_range, use_c=use_c, year_tick_indices=tick_pos, mobile_tick_indices=mobile_tick_pos)

def _fit_hyperbola_r2(u_vals, v_vals):
    inv_u = 1.0 / np.asarray(u_vals, dtype=float)
    y = np.asarray(v_vals, dtype=float)
    if len(y) < 3 or np.allclose(inv_u, inv_u.mean()):
        return 0.0, np.array([]), np.array([])
    b, a = np.polyfit(inv_u, y, 1)
    y_hat = a + b * inv_u
    ss_res = float(np.sum((y - y_hat) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = max(0.0, 1.0 - ss_res / ss_tot) if ss_tot > 0 else 0.0
    u_grid = np.linspace(float(u_vals.min()), float(u_vals.max()), 60)
    v_grid = a + b / u_grid
    return r2, u_grid, v_grid

def _bev_label_layout(last_label, last_u, last_v, prev_points, u_max, v_max):
    """Geordnete Label-Ziele rechts außerhalb der Punktwolke (für PNG und HTML)."""
    entries = [(last_label, last_u, last_v, "#DC2626", 7.5)] + [
        (ym, u_p, v_p, color, 6.6)
        for year, ym, u_p, v_p, color, size, rank in prev_points
    ]
    x_label = min(u_max - 0.4, max(e[1] for e in entries) + 1.8)
    v_min = max(e[2] for e in entries)
    v_bottom = min(v_max - 0.2, v_min + 0.15)
    v_top = min(v_max - 0.12, v_min + 1.20)
    step = (v_top - v_bottom) / max(1, len(entries) - 1)
    ordered = sorted(range(len(entries)), key=lambda i: -entries[i][2])
    targets = [None] * len(entries)
    for order_idx, entry_idx in enumerate(ordered):
        targets[entry_idx] = (x_label, v_bottom + step * (len(entries) - 1 - order_idx))
    return [
        (text, u_p, v_p, color, size, targets[i])
        for i, (text, u_p, v_p, color, size) in enumerate(entries)
    ]


def render_beveridge(lang, df):
    t = TEXTS[lang]
    use_c = t["comma"]
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt (BA)" if lang == "de" else "Federal Statistical Office (BA)"
    title_t = t["bev_title"]
    sub_t = t["bev_sub"]
    lbl_h = t["bev_hist"]
    lbl_r = t["bev_rec"]
    lbl_45 = t["bev_45"]
    lbl_prev = t["bev_prev"]
    lbl_last = t["bev_last"]
    hist = df[df.index < "2022-01"]
    rec = df[df.index >= "2022-01"]
    u_max = min(13.5, float(df["u"].max()) * 1.06)
    v_max = min(4.5, max(float(df["v"].max()) * 1.25, 3.5))
    lim = max(u_max, v_max)

    r2_all, ug_all, vg_all = _fit_hyperbola_r2(df["u"].values, df["v"].values)
    r2_rec, ug_rec, vg_rec = _fit_hyperbola_r2(rec["u"].values, rec["v"].values)
    r2_txt_all = f"R² ({min(df.index)[:4]}–{max(df.index)[:4]}) = {fmt_r2(r2_all, use_c)}"
    r2_txt_rec = f"R² (ab 2022) = {fmt_r2(r2_rec, use_c)}" if lang == "de" else f"R² (from 2022) = {fmt_r2(r2_rec, use_c)}"

    last_ym = df.index[-1]
    month = last_ym[5:7]
    u_last, v_last = float(df["u"].iloc[-1]), float(df["v"].iloc[-1])
    prev_raw = []
    for year in range(int(last_ym[:4]) - 1, 2021, -1):
        ym = f"{year:04d}-{month}"
        if ym in df.index:
            prev_raw.append((year, ym, float(df.loc[ym, "u"]), float(df.loc[ym, "v"])))
    prev_points = []
    for rank, (year, ym, u_p, v_p) in enumerate(prev_raw):
        frac = rank / max(1, len(prev_raw) - 1)
        color = "#{:02X}{:02X}{:02X}".format(
            int(round(248 + 6 * frac)),
            int(round(113 + 89 * frac)),
            int(round(113 + 89 * frac)),
        )
        prev_points.append((year, ym, u_p, v_p, color, 20 + 2 * (len(prev_raw) - rank), rank))

    fig, ax = plt.subplots(figsize=(8.6, 5.4), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.10, right=0.93, top=0.77, bottom=PNG_BOTTOM)
    ax.set_facecolor("#F8FAFC")
    ax.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color("#94A3B8")
    ax.spines["bottom"].set_color("#94A3B8")

    h_45, = ax.plot([0, lim], [0, lim], color="#D97706", lw=1.4, linestyle="--", zorder=2)
    if len(ug_all) > 0:
        ax.plot(ug_all, vg_all, color="#64748B", lw=1.2, linestyle=":", zorder=2)
    if len(ug_rec) > 0:
        ax.plot(ug_rec, vg_rec, color="#1B3A6B", lw=1.2, linestyle=":", zorder=2)
    h_hist = ax.scatter(hist["u"], hist["v"], color="#94A3B8", s=16, alpha=0.55, zorder=3)
    ax.plot(rec["u"], rec["v"], color="#1B3A6B", lw=1.3, alpha=0.75, zorder=4)
    h_rec = ax.scatter(rec["u"], rec["v"], color="#1B3A6B", s=22, zorder=5)

    for year, ym, u_p, v_p, color, size, rank in prev_points:
        ax.scatter([u_p], [v_p], color=color, s=size, zorder=6)
    ax.scatter([u_last], [v_last], color="#DC2626", s=55, zorder=7)

    label_layout = _bev_label_layout(last_ym, u_last, v_last, prev_points, u_max, v_max)
    for label, u_p, v_p, color, size, (x_t, v_t) in label_layout:
        is_last = label == last_ym
        ax.annotate(
            label, xy=(u_p, v_p), xytext=(x_t, v_t), textcoords="data",
            fontsize=size, fontweight="bold" if is_last else "normal",
            color=color, ha="left", va="center", zorder=9,
            bbox=None if is_last else dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.85),
            arrowprops=dict(arrowstyle="-", color=color, lw=0.6, shrinkA=0, shrinkB=3),
        )

    ax.text(0.97, 0.14, f"{r2_txt_all}\n{r2_txt_rec}", transform=ax.transAxes, ha="right", va="bottom", fontsize=7.5, color="#334155", bbox=dict(boxstyle="round,pad=0.42", facecolor="white", edgecolor="#CBD5E1", alpha=0.9))
    ax.set_xlim(0, u_max)
    ax.set_ylim(0, v_max)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_clean(v, use_c, 1)))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_clean(v, use_c, 1)))
    ax.set_xlabel("u (%)", fontsize=8.5, color="#475569")
    ax.set_ylabel("v (%)", fontsize=8.5, color="#475569")
    h_prev = ax.scatter([], [], color="#F87171", s=26, label=lbl_prev, zorder=6)
    h_last = ax.scatter([], [], color="#DC2626", s=55, label=lbl_last, zorder=7)
    handles = [
        h_45,
        h_hist,
        h_rec,
        h_prev,
        h_last,
    ]
    for handle, label in zip(handles, (lbl_45, lbl_h, lbl_r, lbl_prev, lbl_last)):
        handle.set_label(label)
    save_standard_png(
        fig, f"static/konjunktur-arbeitsmarkt/bev{t['sfx']}.png",
        title_t, sub_t, source_text, now_str,
        handles=handles,
        legend={"ncol": 2, "fontsize": 7.4, "columnspacing": 0.9},
        right=0.93,
    )
    sfx = t["sfx"]
    bev_tbl = pd.DataFrame({("Monat" if lang == "de" else "Month"): list(df.index[-13:]), t["u_lbl"]: [fmt_num(v, use_c, 1) for v in df["u"].values[-13:]], t["v_lbl"]: [fmt_num(v, use_c, 1) for v in df["v"].values[-13:]]})
    save_standard_table_png(bev_tbl, f"static/konjunktur-arbeitsmarkt/bev_tabelle{sfx}.png", title_t, sub_t, source_text, now_str)

    fp = go.Figure()
    fp.add_trace(go.Scatter(x=[0, lim], y=[0, lim], name=lbl_45, mode="lines", line=dict(color="#D97706", width=1.6, dash="dash"), hoverinfo="skip"))
    if len(ug_all) > 0:
        fp.add_trace(go.Scatter(x=[float(z) for z in ug_all], y=[float(z) for z in vg_all], mode="lines", line=dict(color="#64748B", width=1.2, dash="dot"), showlegend=False, hoverinfo="skip"))
    if len(ug_rec) > 0:
        fp.add_trace(go.Scatter(x=[float(z) for z in ug_rec], y=[float(z) for z in vg_rec], mode="lines", line=dict(color="#1B3A6B", width=1.2, dash="dot"), showlegend=False, hoverinfo="skip"))
    bev_data = lambda us, vs: [
        [fmt_num(u, use_c, 1), fmt_num(v, use_c, 1)] for u, v in zip(us, vs)
    ]
    bev_hover = "%{text}<br>u: <b>%{customdata[0]} %</b> | v: <b>%{customdata[1]} %</b><extra></extra>"
    bev_mark_hover = "%{customdata[0]}<br>u: <b>%{customdata[1]} %</b> | v: <b>%{customdata[2]} %</b><extra></extra>"
    fp.add_trace(go.Scatter(x=[float(x) for x in hist["u"]], y=[float(y) for y in hist["v"]], text=list(hist.index), customdata=bev_data(hist["u"], hist["v"]), name=lbl_h, mode="markers", marker=dict(color="#94A3B8", size=6, opacity=0.6), hovertemplate=bev_hover))
    fp.add_trace(go.Scatter(x=[float(x) for x in rec["u"]], y=[float(y) for y in rec["v"]], text=list(rec.index), customdata=bev_data(rec["u"], rec["v"]), name=lbl_r, mode="lines+markers", line=dict(color="#1B3A6B", width=1.6), marker=dict(color="#1B3A6B", size=7), hovertemplate=bev_hover))
    for label, u_p, v_p, color, size, (x_t, v_t) in label_layout:
        fp.add_trace(go.Scatter(
            x=[u_p, x_t], y=[v_p, v_t],
            mode="lines", line=dict(color=color, width=1.0),
            showlegend=False, hoverinfo="skip",
        ))
        fp.add_trace(go.Scatter(
            x=[x_t], y=[v_t], text=[label],
            mode="text", textposition="middle left",
            textfont=dict(size=10.5 if label == last_ym else 10, color=color),
            showlegend=False, hoverinfo="skip",
        ))
    for i, (year, ym, u_p, v_p, color, size, rank) in enumerate(prev_points):
        fp.add_trace(go.Scatter(
            x=[u_p], y=[v_p],
            customdata=[[ym, fmt_num(u_p, use_c, 1), fmt_num(v_p, use_c, 1)]],
            name=lbl_prev if i == 0 else None, showlegend=i == 0,
            mode="markers",
            marker=dict(color=color, size=size / 2.2, line=dict(color="white", width=0.5)),
            hovertemplate=bev_mark_hover,
        ))
    fp.add_trace(go.Scatter(x=[u_last], y=[v_last], customdata=[[last_ym, fmt_num(u_last, use_c, 1), fmt_num(v_last, use_c, 1)]], name=lbl_last, mode="markers", marker=dict(color="#DC2626", size=12), hovertemplate=bev_mark_hover))
    fp.update_layout(
        title=dict(text=f"<b>{title_t}</b><br><span style='font-size:11.5px;color:#475569;'>{sub_t}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=14.5, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="closest", dragmode=False,
        legend=dict(orientation="h", x=0.0, y=1.01, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=10.2, color="#1E293B")),
        margin=dict(l=54, r=24, t=108, b=95), height=455,
        annotations=[
            dict(text=f"{r2_txt_all}<br>{r2_txt_rec}", x=0.98, y=0.05, xref="paper", yref="paper", showarrow=False, align="right", bgcolor="rgba(255,255,255,0.85)", bordercolor="#CBD5E1", borderwidth=1, font=dict(size=10, color="#334155"), xanchor="right", yanchor="bottom"),
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.30, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left", align="left"),
            dict(text="T.H.", x=1.0, y=-0.30, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right")
        ]
    )
    fp.update_xaxes(title=dict(text="u (%)", standoff=10), range=[0, u_max], fixedrange=True, tickangle=0, gridcolor="#E2E8F0", linecolor="#94A3B8", tickfont=dict(size=10))
    fp.update_yaxes(title="v (%)", range=[0, v_max], fixedrange=True, gridcolor="#E2E8F0", linecolor="#94A3B8", tickfont=dict(size=10))
    _save_plotly(fp, months=list(df.index), title_p=title_t, sub_p=sub_t, src_text=t["src"], now_str=now_str, out_path=f"static/konjunktur-arbeitsmarkt/bev{t['sfx']}.html", tick_step=0, use_c=use_c, src_index=1, th_index=2, hovermode="closest", xaxis_type="linear", tickangle=0)

def ms_excel_text(value, lang):
    if lang == "en" and isinstance(value, str):
        return re.sub(r"(?<=\d),(?=\d)", ".", value)
    return value


def ms_excel_number(value):
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def ms_number_format(lang, decimals=2, integer=False):
    if integer:
        return "#,##0" if lang == "en" else "#.##0"
    return "0\"" + ("," if lang == "de" else ".") + "\"" + "0" * decimals


def ms_excel_period(period, lang):
    return str(period)


def ms_excel_title(ws, title, subtitle, columns, lang):
    ws.sheet_view.showGridLines = False
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=columns)
    cell = ws.cell(1, 1, ms_excel_text(title, lang))
    cell.font = Font(bold=True, size=15, color="0F172A")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 30
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=columns)
    cell = ws.cell(2, 1, ms_excel_text(subtitle, lang))
    cell.font = Font(italic=True, size=9, color="64748B")
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 34


def ms_excel_row(ws, row, values, lang, decimals=2, integer_columns=()):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, ms_excel_text(value, lang))
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if column > 1 and isinstance(value, (int, float)) and not isinstance(value, bool):
            cell.number_format = ms_number_format(lang, decimals, column in integer_columns)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def ms_excel_percent_columns(headers):
    markers = ("%", "ppkt", "(pp)", "percentage point", "quote", "rate", "anteil", "veränderung", "change")
    return {
        column
        for column, header in enumerate(headers, 1)
        if any(marker in str(header).casefold() for marker in markers)
    }


def ms_excel_section(ws, row, title, headers, rows, lang, decimals=2, integer_columns=(), note=None):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, ms_excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, ms_excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    for column, label in enumerate(headers, 1):
        cell = ws.cell(row, column, ms_excel_text(label, lang))
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.fill = PatternFill("solid", fgColor="1E3A8A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=Side(style="thin", color="94A3B8"))
    ws.row_dimensions[row].height = 30
    row += 1
    percent_columns = ms_excel_percent_columns(headers)
    for values in rows:
        data_row = row
        row = ms_excel_row(ws, row, values, lang, decimals, integer_columns)
        for column in percent_columns:
            cell = ws.cell(data_row, column)
            if isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                cell.number_format = ms_number_format(lang, decimals=1)
    return row + 2


def ms_excel_formula_row(ws, row, values, lang, decimals=2, integer_columns=()):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, value)
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if column > 1 and (
            (isinstance(value, str) and value.startswith("="))
            or (isinstance(value, (int, float)) and not isinstance(value, bool))
        ):
            cell.number_format = ms_number_format(lang, decimals, column in integer_columns)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def ms_excel_formula_section(ws, row, title, headers, rows, lang, decimals=2, integer_columns=(), note=None):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, ms_excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, ms_excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    for column, label in enumerate(headers, 1):
        cell = ws.cell(row, column, ms_excel_text(label, lang))
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.fill = PatternFill("solid", fgColor="1E3A8A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=Side(style="thin", color="94A3B8"))
    ws.row_dimensions[row].height = 30
    row += 1
    percent_columns = ms_excel_percent_columns(headers)
    for values in rows:
        data_row = row
        row = ms_excel_formula_row(ws, row, values, lang, decimals, integer_columns)
        for column in percent_columns:
            cell = ws.cell(data_row, column)
            if (
                isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool)
            ) or (isinstance(cell.value, str) and cell.value.startswith("=")):
                cell.number_format = ms_number_format(lang, decimals=1)
    return row + 2


MS_CHART_KEYS = ["u", "v", "theta", "bev", "feru", "gap", "rec_ind", "rec_prob"]


def ms_overview_rows(lang):
    if lang == "de":
        headers = ["Nr.", "Grafik", "Kurzbeschreibung", "Einheit", "Bereinigungsstand", "Aktualisierungsrhythmus"]
        units = ["%", "%", "Index", "% / %", "%", "Ppkt.", "Ppkt.", "%"]
        adjustment = "Ursprungswerte der BA-Statistik, ohne Saison-/Kalenderbereinigung"
        frequency = "Monatlich"
    else:
        headers = ["No.", "Chart", "Short description", "Unit", "Adjustment status", "Update frequency"]
        units = ["%", "%", "index", "% / %", "%", "pp", "pp", "%"]
        adjustment = "Unadjusted FEA statistics, no seasonal or calendar adjustment"
        frequency = "Monthly"
    t = TEXTS[lang]
    rows = [
        [f"{index:02d}", t[f"{key}_title"], t[f"{key}_sub"], units[index - 1], adjustment, frequency]
        for index, key in enumerate(MS_CHART_KEYS, 1)
    ]
    return headers, rows


def ms_source_rows(lang, stand):
    if lang == "de":
        headers = ["Grafik", "Quelle", "Tabellennummer / Kennzahl",
                   "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
        rows = [
            ["1–8", "Bundesagentur für Arbeit (via Destatis / GENESIS)", "13211-0002", "ERW006",
             "Registrierte Arbeitslose, Monatswerte ab 2005, Merkmal 'Insgesamt'; Personen, im Skript × 0,001 in Tausend Personen", stand],
            ["1–8", "Bundesagentur für Arbeit (via Destatis / GENESIS)", "13211-0002", "ERW007",
             "Gemeldete Arbeitsstellen, Monatswerte ab 2005, Merkmal 'Insgesamt'; Personen, im Skript × 0,001 in Tausend Stellen", stand],
            ["1–8", "Bundesagentur für Arbeit (via Destatis / GENESIS)", "13211-0002", "ERW112",
             "Arbeitslosenquote bezogen auf alle zivilen Erwerbspersonen, Monatswerte ab 2005, 'Insgesamt'; Ursprungswerte", stand],
            ["1–8", "Statistisches Bundesamt (Destatis)", "81000-0002", "WERTORG, VGRPKM, VGR014",
             "Reales BIP, Veränderung gegenüber dem Vorjahresquartal in %, Ursprungswerte; Grundlage der hellblauen Rezessionsbänder; Fallback: FALLBACK_GDP_YOY_NEG", stand],
            ["1–8", "Lokale BA-Statistik-Dateien (Cache)", "zr-alo-bl-dwolr-0-xlsx.xlsx; gemeldete-arbeitsstellen-d-0-xlsx.xlsx",
             "Blatt 1.1 (Bestand Arbeitslose / ALQ); Blatt 1_1 (Bestand gemeldete Arbeitsstellen)",
             "Monatliche Ursprungswerte der BA für den Cache-Betrieb (--cache); Deckblatt nennt Datenstand", stand],
            ["1–8", "Michaillat, P. & Saez, E. (2022/2024)", "Automated Business Cycle Dashboard",
             "pascalmichaillat.org/dashboard",
             "Literatur-/Methodikquelle: u, v, θ = v/u, Beveridge-Anpassung v = a + b/u mit R², FERU u* = √(u × v), Lücke u − u*, Sahm-/Vakanz-Indikator und duale Rezessionsregel", stand],
            ["1–8", "Sachverständigenrat zur Begutachtung der gesamtwirtschaftlichen Entwicklung (SVR)",
             "Konjunkturzyklus-Datierung; SVR-Arbeitspapier 13/2018 (Datierung der deutschen Konjunkturzyklen – die Methode des Sachverständigenrates)",
             "sachverstaendigenrat-wirtschaft.de/themen/konjunktur-und-wachstum/konjunkturzyklus-datierung.html",
             "Graue Rezessions-/Schwächephasen 2008/09, 2012/13, 2020 und 2022–2024; mehrdimensionaler Wendepunktansatz in Anlehnung an NBER/CEPR", stand],
            ["1–8", "Deutsche Bundesbank", "Monatsbericht August 2025 – Konjunktur in Deutschland",
             "publikationen.bundesbank.de/content/962162",
             "Rezessions-/Schwächephase 2023/2024 (hellblau schattiert): Einordnung der Jahre 2023 und 2024 nach den BIP-Revisionen als Rezession bei unterausgelasteten gesamtwirtschaftlichen Kapazitäten", stand],
        ]
        note = ("Stand: " + stand + " – Alle Codes und Tabellennummern entsprechen scripts/update_michaillat_saez.py; "
                "Abruf über GENESIS-REST (genesisWS/rest/2020/data/tablefile).")
    else:
        headers = ["Chart", "Source", "Table number / indicator",
                   "Row codes / series code", "Data collection note", "Retrieved"]
        rows = [
            ["1–8", "Federal Employment Agency (via Destatis / GENESIS)", "13211-0002", "ERW006",
             "Registered unemployed, monthly from 2005, category 'total'; persons, scaled by 0.001 to thousands in the script", stand],
            ["1–8", "Federal Employment Agency (via Destatis / GENESIS)", "13211-0002", "ERW007",
             "Registered job openings, monthly from 2005, category 'total'; persons, scaled by 0.001 to thousands in the script", stand],
            ["1–8", "Federal Employment Agency (via Destatis / GENESIS)", "13211-0002", "ERW112",
             "Unemployment rate relative to all civilian labor force, monthly from 2005, 'total'; unadjusted", stand],
            ["1–8", "Federal Statistical Office (Destatis)", "81000-0002", "WERTORG, VGRPKM, VGR014",
             "Real GDP, year-on-year change of previous quarter in %, unadjusted; basis of the light-blue recession bands; fallback: FALLBACK_GDP_YOY_NEG", stand],
            ["1–8", "Local FEA statistics files (cache)", "zr-alo-bl-dwolr-0-xlsx.xlsx; gemeldete-arbeitsstellen-d-0-xlsx.xlsx",
             "Sheet 1.1 (unemployed stock / unemployment rate); sheet 1_1 (registered job openings)",
             "Monthly unadjusted FEA values for cache mode (--cache); cover sheet states the data status", stand],
            ["1–8", "Michaillat, P. & Saez, E. (2022/2024)", "Automated Business Cycle Dashboard",
             "pascalmichaillat.org/dashboard",
             "Literature/methodology source: u, v, θ = v/u, Beveridge fit v = a + b/u with R², FERU u* = √(u × v), gap u − u*, Sahm/vacancy indicator and dual recession rule", stand],
            ["1–8", "German Council of Economic Experts (SVR)",
             "Business cycle dating; SVR Working Paper 13/2018 (Dating German business cycles – the method of the German Council of Economic Experts)",
             "sachverstaendigenrat-wirtschaft.de/themen/konjunktur-und-wachstum/konjunkturzyklus-datierung.html",
             "Grey recession/slowdown phases 2008/09, 2012/13, 2020 and 2022–2024; multidimensional turning point approach following NBER/CEPR", stand],
            ["1–8", "Deutsche Bundesbank", "Monthly Report August 2025 – Economic activity in Germany",
             "publikationen.bundesbank.de/content/962162",
             "Recession/slowdown phase 2023/2024 (light blue shading): classification of 2023 and 2024 after the GDP revisions as a recession with underutilised economy-wide capacities", stand],
        ]
        note = ("As of: " + stand + " – All codes and table numbers correspond to scripts/update_michaillat_saez.py; "
                "retrieved via GENESIS REST (genesisWS/rest/2020/data/tablefile).")
    return headers, rows, note


MS_FORMULAS = {
    "de": {
        "raw": ["Amtliche Ausgangswerte (Ursprungswerte)",
                "BA via Destatis 13211-0002, Merkmal 'Insgesamt': ERW006 = registrierte Arbeitslose (Personen), im Skript × 0,001 → Tausend Personen; ERW007 = gemeldete Arbeitsstellen (Personen), × 0,001 → Tausend Stellen; ERW112 = amtliche Arbeitslosenquote in % aller zivilen Erwerbspersonen. Monatswerte, ursprünglich, ohne Saison- und Kalenderbereinigung."],
        "ep": ["Zivile Erwerbspersonen und Beschäftigte",
               "Schritt 1: EP_t = Arbeitslose_t / (ALQ_t / 100), mit ALQ_t = ERW112. Schritt 2: Beschäftigte_t = EP_t − Arbeitslose_t. Beide in Tausend Personen; EP_t ist der gemeinsame Nenner von u und v."],
        "u": ["Arbeitslosenquote u",
              "u_t = Arbeitslose_t / EP_t × 100 (in %). Mit EP_t aus Schritt 1 folgt u_t = ALQ_t; die amtliche und die berechnete Quote stimmen exakt überein."],
        "v": ["Vakanzrate v",
              "Schritt 1: EP_t wie oben. Schritt 2: v_t = gemeldete Arbeitsstellen_t / EP_t × 100 (in %). Identischer Nenner wie bei u, daher direkt vergleichbar."],
        "theta": ["Arbeitsmarktanspannung v/u",
                  "θ_t = v_t / u_t = gemeldete Arbeitsstellen_t / registrierte Arbeitslose_t. Referenzwert 1: Effizienzpunkt (v = u); θ < 1 = Unterauslastung, θ > 1 = Anspannung."],
        "feru": ["Effiziente Arbeitslosenquote FERU u*",
                 "Schritt 1: u_t und v_t wie oben. Schritt 2: Produkt u_t × v_t. Schritt 3: u*_t = √(u_t × v_t) (geometrisches Mittel, in %)."],
        "gap": ["Arbeitslosigkeitslücke u − u*",
                "Schritt 1: u*_t = √(u_t × v_t). Schritt 2: gap_t = u_t − u*_t (Prozentpunkte). Positiv = Unterauslastung, negativ = Überhitzung."],
        "sahm": ["Sahm-Komponente (3M-ALQ über 12M-Tief)",
                 "Schritt 1: u3_t = (u_t + u_(t−1) + u_(t−2)) / 3. Schritt 2: du_t = u3_t − min(u3_(t−11) … u3_t) (Prozentpunkte, Fenster inklusive aktuellem Monat)."],
        "vac": ["Vakanzkomponente (12M-Hoch minus 3M-v)",
                "Schritt 1: v3_t = (v_t + v_(t−1) + v_(t−2)) / 3. Schritt 2: dv_t = max(v3_(t−11) … v3_t) − v3_t (Prozentpunkte, Fenster inklusive aktuellem Monat)."],
        "ind": ["Rezessionsindikator (Michaillat-Regel)",
                "ind_t = min(du_t, dv_t) (Prozentpunkte). Positive Werte signalisieren gleichzeitig steigende Arbeitslosigkeit und fallende Vakanzrate."],
        "thresholds": ["Kalibrierte Schwellen",
                       "Maxima des Indikators in DE_RECESSIONS (2008-04 bis 2009-06, 2012-10 bis 2013-03, 2020-01 bis 2020-12, 2022-10 bis 2024-12); untere Schwelle = 0,75 × kleinstes Maximum, obere Schwelle = 75. Perzentil der Maxima; Fallback 0,08 / 0,25 Ppkt."],
        "prob": ["Rezessionswahrscheinlichkeit",
                 "prob_t = clip((ind_t − untere Schwelle) / (obere Schwelle − untere Schwelle) × 100, 0, 100) (in %). Untere Schwelle → 0 %, obere Schwelle → 100 %."],
        "bev_fit": ["Hyperbolische Beveridge-Anpassung",
                    "Schritt 1: x_t = 1 / u_t. Schritt 2: OLS v_t = a + b × x_t (a = Achsenabschnitt, b = Steigung), Stichprobe alle Monate bzw. ab 2022-01. Schritt 3: v_hat_t = a + b × x_t. Schritt 4: R² = 1 − Σ(v_t − v_hat_t)² / Σ(v_t − v̄)²."],
        "unadjusted": ["Bereinigungsstand und Markierungen",
                       "Alle Ausgangswerte sind monatliche Ursprungswerte ohne Saison- und Kalenderbereinigung. Grau: Rezessions-/Schwächephasen (SVR/Bundesbank); hellblau: reales BIP < 0 % gegenüber Vorjahresquartal (Destatis 81000-0002)."],
    },
    "en": {
        "raw": ["Official source values (unadjusted)",
                "FEA via Destatis 13211-0002, category 'total': ERW006 = registered unemployed (persons), scaled by 0.001 to thousands in the script; ERW007 = registered job openings (persons), scaled by 0.001 to thousands; ERW112 = official unemployment rate as % of all civilian labor force. Monthly unadjusted data, no seasonal or calendar adjustment."],
        "ep": ["Civilian labor force and persons in employment",
               "Step 1: LF_t = unemployed_t / (UR_t / 100), with UR_t = ERW112. Step 2: employed_t = LF_t − unemployed_t. Both in thousands; LF_t is the common denominator of u and v."],
        "u": ["Unemployment rate u",
              "u_t = unemployed_t / LF_t × 100 (in %). Substituting LF_t from step 1 gives u_t = UR_t; the official and calculated rates are identical."],
        "v": ["Vacancy rate v",
              "Step 1: LF_t as above. Step 2: v_t = registered job openings_t / LF_t × 100 (in %). Same denominator as u, hence directly comparable."],
        "theta": ["Labor market tightness v/u",
                  "θ_t = v_t / u_t = registered job openings_t / registered unemployed_t. Benchmark 1: efficiency point (v = u); θ < 1 = slack, θ > 1 = tightness."],
        "feru": ["Full-employment rate of unemployment u*",
                 "Step 1: u_t and v_t as above. Step 2: product u_t × v_t. Step 3: u*_t = √(u_t × v_t) (geometric average, in %)."],
        "gap": ["Unemployment gap u − u*",
                "Step 1: u*_t = √(u_t × v_t). Step 2: gap_t = u_t − u*_t (percentage points). Positive = slack, negative = overheating."],
        "sahm": ["Sahm component (3M unemployment above 12M low)",
                 "Step 1: u3_t = (u_t + u_(t−1) + u_(t−2)) / 3. Step 2: du_t = u3_t − min(u3_(t−11) … u3_t) (percentage points, window including the current month)."],
        "vac": ["Vacancy component (12M high minus 3M vacancies)",
                "Step 1: v3_t = (v_t + v_(t−1) + v_(t−2)) / 3. Step 2: dv_t = max(v3_(t−11) … v3_t) − v3_t (percentage points, window including the current month)."],
        "ind": ["Recession indicator (Michaillat rule)",
                "ind_t = min(du_t, dv_t) (percentage points). Positive values signal rising unemployment and falling vacancies at the same time."],
        "thresholds": ["Calibrated thresholds",
                       "Maxima of the indicator in DE_RECESSIONS (2008-04 to 2009-06, 2012-10 to 2013-03, 2020-01 to 2020-12, 2022-10 to 2024-12); lower threshold = 0.75 × smallest maximum, upper threshold = 75th percentile of the maxima; fallback 0.08 / 0.25 pp."],
        "prob": ["Recession probability",
                 "prob_t = clip((ind_t − lower threshold) / (upper threshold − lower threshold) × 100, 0, 100) (in %). Lower threshold → 0%, upper threshold → 100%."],
        "bev_fit": ["Hyperbolic Beveridge fit",
                    "Step 1: x_t = 1 / u_t. Step 2: OLS v_t = a + b × x_t (a = intercept, b = slope), sample all months or from 2022-01. Step 3: v_hat_t = a + b × x_t. Step 4: R² = 1 − Σ(v_t − v_hat_t)² / Σ(v_t − v̄)²."],
        "unadjusted": ["Adjustment status and markers",
                       "All source values are monthly unadjusted data, without seasonal or calendar adjustment. Grey: recession and slowdown phases (GCEE/Bundesbank); light blue: real GDP below the previous year's quarter (Destatis 81000-0002)."],
    },
}


MS_DETAIL_KEYS = {
    1: ["raw", "ep", "u", "unadjusted"],
    2: ["raw", "ep", "v", "unadjusted"],
    3: ["u", "v", "theta", "unadjusted"],
    4: ["raw", "bev_fit", "unadjusted"],
    5: ["u", "v", "feru", "unadjusted"],
    6: ["feru", "gap", "unadjusted"],
    7: ["sahm", "vac", "ind", "thresholds", "unadjusted"],
    8: ["ind", "thresholds", "prob", "unadjusted"],
}


def ms_hyperbola_fit(u_values, v_values):
    inv_u = 1.0 / np.asarray(u_values, dtype=float)
    y = np.asarray(v_values, dtype=float)
    if len(y) < 3 or np.allclose(inv_u, inv_u.mean()):
        return 0.0, 0.0, 0.0, np.zeros(len(y))
    b, a = np.polyfit(inv_u, y, 1)
    y_hat = a + b * inv_u
    ss_res = float(np.sum((y - y_hat) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = max(0.0, 1.0 - ss_res / ss_tot) if ss_tot > 0 else 0.0
    return a, b, r2, y_hat


def write_michaillat_documentation(df, thr_low, thr_high, gdp_bands):
    os.makedirs("static/downloads", exist_ok=True)
    stand = datetime.now().strftime("%d.%m.%Y")
    for lang in ("de", "en"):
        is_de = lang == "de"
        t = TEXTS[lang]
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Konjunktur und Arbeitsmarkt (Michaillat-Saez)"
            if is_de else "Methodology and data – Business cycle and labor market (Michaillat-Saez)"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        ms_excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Konjunktur und Arbeitsmarkt (Michaillat-Saez)"
            if is_de else
            "Methodology and data documentation: Business cycle and labor market (Michaillat-Saez)",
            ("Automatisch erzeugt aus scripts/update_michaillat_saez.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Methode: Michaillat & Saez (2022/2024) | Dezimaltrennzeichen: Komma (DE), z. B. 2,3 %; alle Werte sind numerisch und direkt nachrechenbar.")
            if is_de else
            ("Generated automatically from scripts/update_michaillat_saez.py | Created: " + stand
             + " | Data as of: " + stand + " | Method: Michaillat & Saez (2022/2024) | Decimal separator: point (EN), e.g. 2.3%; all values are numeric and can be recalculated directly."),
            6, lang,
        )
        overview_headers, overview_rows = ms_overview_rows(lang)
        ms_excel_section(ws, 4, "Übersicht der 8 Grafiken" if is_de else "Overview of the 8 charts",
                         overview_headers, overview_rows, lang)
        for column, width in enumerate((7, 48, 80, 14, 52, 22), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        ms_excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Codes und Tabellennummern entsprechen scripts/update_michaillat_saez.py. Abrufstand: " + stand)
            if is_de else
            ("All codes and table numbers correspond to scripts/update_michaillat_saez.py. Retrieved: " + stand),
            6, lang,
        )
        source_headers, source_rows, source_note = ms_source_rows(lang, stand)
        ms_excel_section(ws, 4, "Amtliche Tabellen, Codes und Methodikquellen" if is_de else "Official tables, codes and methodology sources",
                         source_headers, source_rows, lang, note=source_note)
        for column, width in enumerate((12, 44, 50, 60, 80, 16), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        ms_excel_title(
            ws,
            "Zeitreihen (Daten) – alle 8 Grafiken" if is_de else "Time series (data) – all 8 charts",
            ("Amtliche Ausgangswerte und daraus berechnete Ergebnisse nach Michaillat & Saez. Stand: " + stand
             + ". Format: 0,00 (Dezimalkomma); leere Zellen = kein Wert.")
            if is_de else
            ("Official source values and calculated results following Michaillat & Saez. As of: " + stand
             + ". Format: 0.00 (decimal point); empty cells = no value."),
            8, lang,
        )

        calc = {
            "u": df["u"], "v": df["v"], "theta": df["theta"], "feru": df["feru"], "gap": df["gap"],
            "ind": df["michaillat"], "prob": df["prob"], "alq": df["alq"],
            "thr_low": pd.Series(thr_low, index=df.index), "thr_high": pd.Series(thr_high, index=df.index),
        }
        u3 = df["u"].rolling(3).mean()
        v3 = df["v"].rolling(3).mean()
        calc["u3"] = u3
        calc["v3"] = v3
        calc["sahm"] = u3 - u3.rolling(12).min()
        calc["vac"] = v3.rolling(12).max() - v3
        calc["inv_u"] = 1.0 / df["u"]
        a_all, b_all, r2_all, fit_all = ms_hyperbola_fit(df["u"].values, df["v"].values)
        rec = df[df.index >= "2022-01"]
        a_rec, b_rec, r2_rec, fit_rec = ms_hyperbola_fit(rec["u"].values, rec["v"].values)
        calc["fit_all"] = pd.Series(fit_all, index=df.index)
        calc["fit_rec"] = pd.Series(np.nan, index=df.index)
        calc["fit_rec"].loc[rec.index] = fit_rec

        raw_headers = (
            ["Zeitraum", "Registrierte Arbeitslose (Tsd. Personen)", "Gemeldete Arbeitsstellen (Tsd.)",
             "Zivile Erwerbspersonen (Tsd.)", "Beschäftigte (Tsd.)", "Amtliche Arbeitslosenquote (%)"]
            if is_de else
            ["Period", "Registered unemployed (thousands)", "Registered job openings (thousands)",
             "Civilian labor force (thousands)", "Persons in employment (thousands)", "Official unemployment rate (%)"]
        )
        raw_rows = [
            [ms_excel_period(period, lang), ms_excel_number(row["alo"]), ms_excel_number(row["ste"]),
             ms_excel_number(row["ep"]), ms_excel_number(row["ep"] - row["alo"]), ms_excel_number(row["alq"])]
            for period, row in df.iterrows()
        ]

        if is_de:
            result_specs = {
                1: (["Zeitraum", "Arbeitslosenquote u (%)"], ["u"]),
                2: (["Zeitraum", "Vakanzrate v (%)"], ["v"]),
                3: (["Zeitraum", "Arbeitslosenquote u (%)", "Vakanzrate v (%)", "Anspannung v / u"], ["u", "v", "theta"]),
                4: (["Zeitraum", "Arbeitslosenquote u (%)", "Vakanzrate v (%)", "1 / u", "Anpassung alle Monate (v_hat)", "Anpassung ab 2022 (v_hat)"], ["u", "v", "inv_u", "fit_all", "fit_rec"]),
                5: (["Zeitraum", "Arbeitslosenquote u (%)", "Vakanzrate v (%)", "FERU u* (%)"], ["u", "v", "feru"]),
                6: (["Zeitraum", "Arbeitslosenquote u (%)", "FERU u* (%)", "Arbeitslosigkeitslücke u − u* (Ppkt.)"], ["u", "feru", "gap"]),
                7: (["Zeitraum", "3M-Arbeitslosenquote u3 (%)", "Sahm-Komponente (Ppkt.)", "3M-Vakanzrate v3 (%)", "Vakanz-Komponente (Ppkt.)", "Rezessionsindikator (Ppkt.)"], ["u3", "sahm", "v3", "vac", "ind"]),
                8: (["Zeitraum", "Rezessionsindikator (Ppkt.)", "Untere Schwelle (Ppkt.)", "Obere Schwelle (Ppkt.)", "Rezessionswahrscheinlichkeit (%)"], ["ind", "thr_low", "thr_high", "prob"]),
            }
        else:
            result_specs = {
                1: (["Period", "Unemployment rate u (%)"], ["u"]),
                2: (["Period", "Vacancy rate v (%)"], ["v"]),
                3: (["Period", "Unemployment rate u (%)", "Vacancy rate v (%)", "Tightness v / u"], ["u", "v", "theta"]),
                4: (["Period", "Unemployment rate u (%)", "Vacancy rate v (%)", "1 / u", "Fit all months (v_hat)", "Fit from 2022 (v_hat)"], ["u", "v", "inv_u", "fit_all", "fit_rec"]),
                5: (["Period", "Unemployment rate u (%)", "Vacancy rate v (%)", "FERU u* (%)"], ["u", "v", "feru"]),
                6: (["Period", "Unemployment rate u (%)", "FERU u* (%)", "Unemployment gap u − u* (pp)"], ["u", "feru", "gap"]),
                7: (["Period", "3M unemployment rate u3 (%)", "Sahm component (pp)", "3M vacancy rate v3 (%)", "Vacancy component (pp)", "Recession indicator (pp)"], ["u3", "sahm", "v3", "vac", "ind"]),
                8: (["Period", "Recession indicator (pp)", "Lower threshold (pp)", "Upper threshold (pp)", "Recession probability (%)"], ["ind", "thr_low", "thr_high", "prob"]),
            }

        detail_headers = ["Begriff", "Definition / Formel"] if is_de else ["Term", "Definition / formula"]
        formulas = MS_FORMULAS[lang]
        chart_name = "Grafik {n}: {name}" if is_de else "Chart {n}: {name}"
        raw_name = "amtliche Ausgangswerte (Ursprungswerte)" if is_de else "official source values (unadjusted)"
        result_name = "berechnete Ergebnisse" if is_de else "calculated results"
        detail_name = "Berechnungsweise im Detail (exakte Formeln und Schritt-für-Schritt-Herleitung)" if is_de else "Calculation in detail (exact formulas and step-by-step derivation)"

        row = 4
        result_starts = {}
        for number, key in enumerate(MS_CHART_KEYS, 1):
            raw_start = row + 2
            for index, period in enumerate(df.index):
                if (ms_excel_number(df.loc[period, "ep"]) is not None
                        and ms_excel_number(df.loc[period, "alo"]) is not None):
                    r = raw_start + index
                    raw_rows[index][4] = f"=D{r}-B{r}"
            row = ms_excel_formula_section(
                ws, row, chart_name.format(n=number, name=t[f"{key}_title"]) + " – " + raw_name,
                raw_headers, raw_rows, lang,
            )
            result_headers, result_keys = result_specs[number]
            result_start = row + 2
            result_rows = [
                [ms_excel_period(period, lang)] + [ms_excel_number(calc[k].loc[period]) for k in result_keys]
                for period in df.index
            ]
            bev_data_start = result_start + len(df) + 4 if number == 4 else None
            for index, period in enumerate(df.index):
                r = result_start + index
                raw_r = raw_start + index
                alo = ms_excel_number(df.loc[period, "alo"])
                ste = ms_excel_number(df.loc[period, "ste"])
                ep = ms_excel_number(df.loc[period, "ep"])
                available = alo is not None and ste is not None and ep is not None
                u_formula = f"=B{raw_r}/D{raw_r}*100" if available else None
                v_formula = f"=C{raw_r}/D{raw_r}*100" if available else None

                def set_formula(name, formula):
                    if formula is not None and name in result_keys:
                        result_rows[index][result_keys.index(name) + 1] = formula

                if number == 1:
                    set_formula("u", u_formula)
                elif number == 2:
                    set_formula("v", v_formula)
                elif number == 3:
                    set_formula("u", u_formula)
                    set_formula("v", v_formula)
                    set_formula("theta", f"=C{r}/B{r}" if u_formula and v_formula else None)
                elif number == 4:
                    set_formula("u", u_formula)
                    set_formula("v", v_formula)
                    set_formula("inv_u", f"=1/B{r}" if u_formula else None)
                    set_formula("fit_all", f"=$C{bev_data_start}+$D{bev_data_start}/B{r}" if u_formula else None)
                    set_formula(
                        "fit_rec",
                        f"=$C{bev_data_start + 1}+$D{bev_data_start + 1}/B{r}"
                        if u_formula and str(period) >= "2022-01" else None,
                    )
                elif number == 5:
                    set_formula("u", u_formula)
                    set_formula("v", v_formula)
                    set_formula("feru", f"=SQRT(B{r}*C{r})" if u_formula and v_formula else None)
                elif number == 6:
                    set_formula("u", u_formula)
                    set_formula(
                        "feru",
                        f"=SQRT(B{r}*C{raw_r}/D{raw_r}*100)" if u_formula and ste is not None and ep else None,
                    )
                    set_formula(
                        "gap",
                        f"=B{r}-C{r}"
                        if u_formula and result_rows[index][result_keys.index("feru") + 1] else None,
                    )
                elif number == 7:
                    u_start = result_starts[1]
                    v_start = result_starts[2]
                    u3 = f"=AVERAGE(B{u_start + index - 2}:B{u_start + index})" if index >= 2 and u_formula else None
                    v3 = f"=AVERAGE(B{v_start + index - 2}:B{v_start + index})" if index >= 2 and v_formula else None
                    sahm = f"=B{r}-MIN(B{r - 11}:B{r})" if u3 and index >= 11 else None
                    vac = f"=MAX(D{r - 11}:D{r})-D{r}" if v3 and index >= 11 else None
                    set_formula("u3", u3)
                    set_formula("sahm", sahm)
                    set_formula("v3", v3)
                    set_formula("vac", vac)
                    set_formula("ind", f"=MIN(C{r},E{r})" if sahm and vac else None)
                elif number == 8:
                    ind_start = result_starts[7]
                    if result_rows[index][1] is not None:
                        set_formula("ind", f"=F{ind_start + index}")
                    low = ms_excel_number(thr_low)
                    high = ms_excel_number(thr_high)
                    set_formula(
                        "prob",
                        f"=MAX(0,MIN(100,(B{r}-C{r})/(D{r}-C{r})*100))"
                        if result_rows[index][1] is not None and low is not None
                        and high is not None and low != high else None,
                    )
            row = ms_excel_formula_section(ws, row, f"{number}. {result_name}", result_headers, result_rows, lang)
            result_starts[number] = result_start
            if number == 4:
                if is_de:
                    bev_headers = ["Stichprobe", "Beobachtungen (Monate)", "Achsenabschnitt a", "Steigung b", "R²"]
                    bev_rows = [
                        ["Alle Monate", len(df), a_all, b_all, r2_all],
                        ["Ab 2022-01", len(rec), a_rec, b_rec, r2_rec],
                    ]
                else:
                    bev_headers = ["Sample", "Observations (months)", "Intercept a", "Slope b", "R²"]
                    bev_rows = [
                        ["All months", len(df), a_all, b_all, r2_all],
                        ["From 2022-01", len(rec), a_rec, b_rec, r2_rec],
                    ]
                row = ms_excel_section(ws, row, "4. Regression der Beveridge-Kurve (v = a + b / u)" if is_de else "4. Beveridge curve regression (v = a + b / u)",
                                       bev_headers, bev_rows, lang, decimals=4, integer_columns=(2,))
            detail_rows = [formulas[k] for k in MS_DETAIL_KEYS[number]]
            row = ms_excel_section(ws, row, f"{number}. {detail_name}", detail_headers, detail_rows, lang)

        ws.column_dimensions["A"].width = 16
        for column in range(2, 11):
            ws.column_dimensions[chr(64 + column)].width = 34
        ws.freeze_panes = "B5"

        out_path = ("static/downloads/dokumentation_konjunktur_arbeitsmarkt_de.xlsx" if is_de
                    else "static/downloads/documentation_business_cycle_labor_market_en.xlsx")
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
            val = str(ts_ws.cell(r_idx, 1).value or "")
            if re.match(r"^[1-8]\.\s+(?:Berechnungsweise im Detail|Calculation in detail)", val):
                for rng in list(ts_ws.merged_cells.ranges):
                    if rng.min_row == r_idx and rng.min_col == 1:
                        ts_ws.unmerge_cells(str(rng))
                ts_ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=8)
                for r_det in range(r_idx + 1, ts_ws.max_row + 1):
                    if ts_ws.cell(r_det, 1).value is None and ts_ws.cell(r_det, 2).value is None:
                        break
                    if ts_ws.cell(r_det, 2).value is not None:
                        for rng in list(ts_ws.merged_cells.ranges):
                            if rng.min_row == r_det and rng.min_col == 2:
                                ts_ws.unmerge_cells(str(rng))
                        ts_ws.merge_cells(start_row=r_det, start_column=2, end_row=r_det, end_column=8)
                        if r_det > r_idx + 1:
                            text = str(ts_ws.cell(r_det, 2).value or "")
                            lines = max(1, (len(text) + 144) // 145)
                            ts_ws.row_dimensions[r_det].height = max(24, lines * 17 + 8)
        wb.save(out_path)
        print(f"Excel-Dokumentation erstellt: {out_path}")


def main(cache=False):
    if cache:
        df, thr_low, thr_high = load_cached_labor_data()
        gdp_bands = load_cached_gdp_bands()
    else:
        df, thr_low, thr_high = load_all_labor_data()
        gdp_bands = load_gdp_recession_bands()
    months = list(df.index)
    for lang in ("de", "en"):
        t = TEXTS[lang]
        render_ts_chart("u", lang, months, gdp_bands, [(df["u"].values, t["u_lbl"], "#1B3A6B", "-")], dec=2)
        render_ts_chart("v", lang, months, gdp_bands, [(df["v"].values, t["v_lbl"], "#0D9488", "-")], dec=2)
        render_ts_chart("theta", lang, months, gdp_bands, [(df["theta"].values, t["theta_lbl"], "#1B3A6B", "-")], ref_lines=[(1.0, "v = u", "#D97706")], dec=2)
        render_beveridge(lang, df)
        render_ts_chart("feru", lang, months, gdp_bands, [(df["u"].values, t["feru_u"], "#1B3A6B", "-"), (df["feru"].values, t["feru_star"], "#D97706", "--")], dec=2)
        render_ts_chart("gap", lang, months, gdp_bands, [(df["gap"].values, t["gap_lbl"], "#DC2626", "-")], dec=2, zero_line=True)
        render_ts_chart("rec_ind", lang, months, gdp_bands, [(df["michaillat"].values, t["rec_ind_lbl"], "#1B3A6B", "-")], ref_lines=[(thr_low, t["rec_t1"], "#D97706"), (thr_high, t["rec_t2"], "#DC2626")], dec=2, zero_line=True)
        render_ts_chart("rec_prob", lang, months, gdp_bands, [(df["prob"].values, t["rec_prob_lbl"], "#DC2626", "-")], dec=0, zero_line=True, y_range=[-4, 106])
    write_michaillat_documentation(df, thr_low, thr_high, gdp_bands)
    print(f"[OK] Michaillat-Saez Deutschland (DE & EN) von {min(months)} bis {max(months)} erstellt (BIP-Rezessionsbänder: {gdp_bands}).")

if __name__ == "__main__":
    main(cache="--cache" in sys.argv)

