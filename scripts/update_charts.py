import os, io, re, csv, json, time, zipfile, requests, argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import plotly.graph_objects as go
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from chart_layout import (
    MONTHS_SHORT, PNG_BOTTOM, RESPONSIVE_XAXIS_JS,
    compact_period_labels, fmt_num_1, add_png_footer, legend_kwargs,
)
from chart_template import save_standard_html, save_standard_png, save_standard_table_png
from excel_doc_utils import pp_excel_standardize_series_formats

os.makedirs("static/dashboard", exist_ok=True)
D_USER, D_PASS = os.environ.get("DESTATIS_USER", ""), os.environ.get("DESTATIS_PASS", "")
G_BASE = "https://www-genesis." + "destatis.de/genesisWS/rest/2020/data"
BBK_BASE = "https://api.statistiken." + "bundesbank.de/rest/data"

TEXTS = {
    "de": {
        "p1_t": "Bruttoinlandsprodukt: Entstehung", "p1_s": "Veränderung zum Vorjahr in % (preisbereinigt, Ursprungswerte)",
        "p1_l": ("Reales BIP", "Produzierendes Gewerbe (o. Bau)", "Baugewerbe", "Handel, Verkehr, Gastgewerbe"),
        "p1_h": ("Reales BIP", "Prod. Gew. o. Bau", "Baugewerbe", "Handel/Verkehr/Gastg."),
        "p2_t": "Bruttoinlandsprodukt: Verwendung", "p2_s": "Veränderung zum Vorjahr in % (Komponenten preisbereinigt, nominales BIP in jeweiligen Preisen, Ursprungswerte)", "p2_overview_s": "Veränderung zum Vorjahr in % (Komponenten preisbereinigt; nominales BIP in jeweiligen Preisen)",
        "p2_l": ("Nominales BIP", "Konsumausgaben der privaten Haushalte", "Konsumausgaben des Staates", "Ausrüstungsinvestitionen", "Bauinvestitionen", "Exporte", "Importe"),
        "p2_h": ("Nom. BIP", "Konsum priv. HH", "Konsum Staat", "Ausrüstungen", "Bauten", "Exporte", "Importe"),
        "p3_t": "Auftragseingänge", "p3_s": "Volumenindex, Veränderung zum Vorjahr in % (kalenderbereinigte Werte)",
        "p3_l": ("Verarbeitendes Gewerbe: Insgesamt", "Verarbeitendes Gewerbe: Inland", "Verarbeitendes Gewerbe: Ausland", "Bauhauptgewerbe: Hoch- und Tiefbau"),
        "p3_h": ("Verarb. Gew.: Insg.", "Verarb. Gew.: Inland", "Verarb. Gew.: Ausland", "Bauhauptgewerbe"),
        "p3_table_l": ("Verarbeitendes Gewerbe: Insgesamt", "Verarbeitendes Gewerbe: Inland", "Verarbeitendes Gewerbe: Ausland", "Bauhauptgewerbe: Hoch- und Tiefbau"),
        "p4_t": "Produktion und Einzelhandelsumsätze", "p4_s": "Real, Veränderung zum Vorjahr in % (kalenderbereinigte Werte)",
        "p4_l": ("Industrieproduktion (Produzierendes Gewerbe ohne Energie u. Baugewerbe)", "Bauproduktion (Baugewerbe)", "Einzelhandelsumsätze (ohne Kfz)"),
        "p4_h": ("Industrieproduktion", "Bauproduktion", "Einzelhandel o. Kfz"),
        "p4_table_l": ("Industrieproduktion", "Bauproduktion", "Einzelhandel ohne Kfz"),
        "p5_t": "Leistungsbilanzsaldo", "p5_s": "Monatlicher Saldo in Mrd. Euro (Ursprungswerte)", "p5_l": "Leistungsbilanzsaldo",
        "p6_t": "Arbeitslosigkeit und Inflation", "p6_s": "Quote bzw. Veränderung zum Vorjahr in % (Ursprungswerte)",
        "p6_l": ("Arbeitslosenquote", "Vollbeschäftigung (3%)", "Inflation (HVPI)", "EZB-Inflationsziel (2%)"),
        "unit_lb": "Mrd. €",
        "src_all": "Quellen: Statistisches Bundesamt (u. a. BA-Daten), Deutsche Bundesbank | Stand: ",
        "src_destatis": "Quelle: Statistisches Bundesamt | Stand: ",
        "src_ba_destatis": "Quelle: Statistisches Bundesamt (BA-Daten) | Stand: ",
        "src_bbk": "Quelle: Deutsche Bundesbank | Stand: ",
        "date_fmt": "%d.%m.%Y", "comma": True, "sfx": ""
    },
    "en": {
        "p1_t": "Gross Domestic Product: Production", "p1_s": "Change on previous year in % (price-adjusted, unadjusted data)",
        "p1_l": ("Real GDP", "Manufacturing", "Construction", "Trade, transport, accommodation and food services"),
        "p1_h": ("Real GDP", "Manufacturing", "Construction", "Trade/transp./hosp."),
        "p2_t": "Gross Domestic Product: Expenditure", "p2_s": "Change on previous year in % (components price-adjusted, nominal GDP at current prices, unadjusted data)", "p2_overview_s": "Year-on-year change in % (components price-adjusted; nominal GDP at current prices)",
        "p2_l": ("Nominal GDP", "Household final consumption expenditure", "Government final consumption expenditure", "Gross fixed capital formation in machinery and equipment", "Gross fixed capital formation in construction", "Exports", "Imports"),
        "p2_h": ("Nom. GDP", "Household consumption", "Government consumption", "Machinery/equip.", "Construction", "Exports", "Imports"),
        "p3_t": "New Orders", "p3_s": "Volume index, year-on-year change in % (calendar-adjusted values)",
        "p3_l": ("Manufacturing: Total", "Manufacturing: Domestic", "Manufacturing: Foreign", "Main construction industry: Total"),
        "p3_h": ("Mfg.: Total", "Mfg.: Domestic", "Mfg.: Foreign", "Main construction"),
        "p3_table_l": ("Manufacturing: Total", "Manufacturing: Domestic", "Manufacturing: Foreign", "Main construction industry: Total"),
        "p4_t": "Production and Retail Sales", "p4_s": "Real, year-on-year change in % (calendar-adjusted values)",
        "p4_l": ("Industrial production (manufacturing excl. energy and construction)", "Construction output (construction industry)", "Retail sales (excl. motor vehicles)"),
        "p4_h": ("Industrial production", "Construction output", "Retail excl. motor vehicles"),
        "p4_table_l": ("Industrial production", "Construction output", "Retail sales excl. motor vehicles"),
        "p5_t": "Current Account Balance", "p5_s": "Monthly balance in billion euros (unadjusted data)", "p5_l": "Current account balance",
        "p6_t": "Unemployment and Inflation", "p6_s": "Rate / change on previous year in % (unadjusted data)",
        "p6_l": ("Unemployment rate", "Full employment (3%)", "Inflation (HICP)", "ECB inflation target (2%)"),
        "unit_lb": "bn €",
        "src_all": "Sources: Federal Statistical Office (incl. FEA data), Deutsche Bundesbank | As of: ",
        "src_destatis": "Source: Federal Statistical Office | As of: ",
        "src_ba_destatis": "Source: Federal Statistical Office (FEA data) | As of: ",
        "src_bbk": "Source: Deutsche Bundesbank | As of: ",
        "date_fmt": "%Y-%m-%d", "comma": False, "sfx": "_en"
    }
}

MONTH_LABELS = {
    lang: {f"{index:02d}": name for index, name in enumerate(names, 1)}
    for lang, names in MONTHS_SHORT.items()
}


def compact_month_labels(periods, lang):
    return tuple(compact_period_labels(periods, lang))


def _dimension_code_cols(df):
    """Code columns that identify a data combination (excludes the time dimension)."""
    cols = []
    for c in df.columns:
        if not c.endswith("_code") or c in {"statistics_code", "time_code"}:
            continue
        vals = df[c].dropna().astype(str)
        if len(vals) and vals.str.match(r"^(MONAT|QUART)\d+$").all():
            continue
        cols.append(c)
    return cols


def resolve_prod_codes(df, label_fragment, fallback_codes, exclude_fragment=None):
    """Find the code combination of a 42153-0001 series via its label text.

    The WZ08 sector code (e.g. WZ08-B-03) is not stable across Destatis
    releases, so the sector is resolved from the label instead of hard-coding
    it.  The calendar-adjusted combination is preferred.
    """
    pattern = r"^\d{4}-\d{2}$"
    if df.empty or "ZEIT" not in df.columns:
        return fallback_codes
    label_cols = [c for c in df.columns if "label" in c.lower()]
    code_cols = _dimension_code_cols(df)
    if not label_cols or not code_cols:
        return fallback_codes
    row_text = df[label_cols].fillna("").astype(str).agg(" | ".join, axis=1).str.lower()
    mask = row_text.str.contains(label_fragment.lower(), regex=False)
    if exclude_fragment:
        mask &= ~row_text.str.contains(exclude_fragment.lower(), regex=False)
    sub = df[mask]
    if sub.empty:
        return fallback_codes
    sub = sub.copy()
    sub["_combo"] = sub[code_cols].fillna("").astype(str).agg("|".join, axis=1)
    best_codes, best_score = None, -1
    for combo, grp in sub.groupby("_combo"):
        codes = {x.strip() for x in combo.split("|") if x.strip()}
        first = grp.iloc[0]
        txt = " | ".join(str(first[c]) for c in label_cols).lower()
        is_adj = ("kalenderbereinigt" in txt) and ("saisonbereinigt" not in txt)
        score = len(valid_times(df, codes, pattern)) + (1000 if is_adj else 0)
        if score > best_score:
            best_score, best_codes = score, codes
    if best_codes and valid_times(df, best_codes, pattern):
        return best_codes
    return fallback_codes

def get_bbk(keys, n=13, scale=1.0):
    for key in ([keys] if isinstance(keys, str) else keys):
        flow, k = key.split(".", 1)
        r = requests.get(f"{BBK_BASE}/{flow}/{k}?format=csv&lang=de&lastNObservations={n+2}", timeout=25)
        if r.status_code != 200: continue
        rows = []
        for ln in r.text.splitlines():
            parts = [p.strip().strip('"') for p in ln.split(";")]
            if len(parts) >= 2:
                pt, pv = parts.pop(0), parts.pop(0)
                if re.match(r"^\d{4}-\d{2}$", pt):
                    try: rows.append((pt, float(pv.replace(",", ".")) * scale))
                    except ValueError: pass
        if rows:
            df_s = pd.DataFrame(rows, columns=["t", "v"]).drop_duplicates(subset=["t"], keep="last")
            return pd.Series(df_s["v"].values, index=df_s["t"].values).tail(n)
    raise RuntimeError(f"Bundesbank-Abruf lieferte keine Daten für: {keys}")

def _extract_payload(resp):
    if resp.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            return zf.read(next(n for n in zf.namelist() if n.endswith(".csv"))).decode("utf-8", errors="replace")
    return resp.text

def get_destatis(table, startyear="2020"):
    if not D_USER or not D_PASS: raise RuntimeError("DESTATIS_USER oder DESTATIS_PASS fehlt.")
    headers = {"username": D_USER, "password": D_PASS, "Content-Type": "application/x-www-form-urlencoded"}
    data = {"name": table, "area": "all", "compress": "false", "format": "ffcsv", "language": "de", "startyear": startyear}
    r = requests.post(f"{G_BASE}/tablefile", headers=headers, data=data, timeout=60); r.raise_for_status()
    raw_text = _extract_payload(r)
    if raw_text.lstrip().startswith("{"):
        r_job = requests.post(f"{G_BASE}/tablefile", headers=headers, data={**data, "job": "true"}, timeout=60); r_job.raise_for_status()
        m = re.search(r"([0-9A-Z\-]+_[0-9]+)", str(json.loads(r_job.text).get("Status", {}).get("Content", "")))
        if not m: raise RuntimeError(f"Destatis Job-ID nicht gefunden für {table}")
        raw_text = ""
        for _ in range(24):
            time.sleep(2.5)
            txt = _extract_payload(requests.post(f"{G_BASE}/resultfile", headers=headers, data={"name": m.group(1), "area": "all", "compress": "false", "language": "de"}, timeout=60))
            if not txt.lstrip().startswith("{"): raw_text = txt; break
        if not raw_text: raise RuntimeError(f"Destatis Job für {table} nicht rechtzeitig fertig.")
    rows = [row for row in csv.reader(io.StringIO(raw_text), delimiter=";", quotechar='"') if len(row) >= 5]
    if len(rows) < 3: raise RuntimeError(f"Destatis Tabelle {table} zu wenig Zeilen")
    header = [str(h).strip() for h in rows.pop(0)]
    df = pd.DataFrame([row[:len(header)] for row in rows if len(row) >= len(header)], columns=header)
    col_map = {c.lower(): c for c in df.columns}
    t_col, v_col = col_map.get("time") or col_map.get("zeit"), col_map.get("value") or col_map.get("wert")
    df["ZEIT"] = _normalize_destatis_periods(df, t_col)
    df["WERT"] = df[v_col]
    code_cols = [c for c in df.columns if c.endswith("_code") and c not in {"statistics_code", "time_code"}]
    df["_CODES"] = df.loc[:, code_cols].fillna("").astype(str).apply(lambda r: set(x.strip() for x in r if x.strip()), axis=1)
    return df


def _normalize_destatis_periods(df, time_col):
    periods = df[time_col].astype(str).str.strip()
    for column in df.columns:
        if column in (time_col, "WERT", "value") or "label" in column.lower():
            continue
        codes = df[column].astype(str).str.strip()
        if codes.str.match(r"^QUART0?[1-4]$", case=False).any():
            quarter = codes.str.extract(r"([1-4])", expand=False)
            return pd.Series(
                np.where(quarter.notna(), periods + "-Q" + quarter.fillna(""), periods),
                index=df.index,
            )
        if codes.str.match(r"^MONAT0?(?:[1-9]|1[0-2])$", case=False).any():
            month = codes.str.extract(r"([0-9]+)", expand=False).str.zfill(2)
            return pd.Series(
                np.where(month.notna(), periods + "-" + month.fillna(""), periods),
                index=df.index,
            )
    return periods


def load_destatis_cache(table):
    cache_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "cache", f"{table}.csv")
    if not os.path.isfile(cache_path):
        raise FileNotFoundError(f"Destatis-Cache fehlt: {cache_path}")
    df = pd.read_csv(cache_path, sep=";", dtype=str, keep_default_na=False)
    if "time" in df.columns or "ZEIT" in df.columns:
        time_col = "time" if "time" in df.columns else "ZEIT"
        df["ZEIT"] = _normalize_destatis_periods(df, time_col)
    code_cols = [c for c in df.columns if c.endswith("_code") and c not in {"statistics_code", "time_code"}]
    df["_CODES"] = df[code_cols].fillna("").astype(str).apply(lambda row: set(v.strip() for v in row if v.strip()), axis=1)
    return df


def load_plotly_traces(path):
    with open(path, "r", encoding="utf-8") as file:
        html = file.read()
    match = re.search(r"Plotly\.newPlot\(", html)
    if not match:
        raise RuntimeError(f"Plotly-Daten in {path} nicht gefunden")
    decoder, position, arguments = json.JSONDecoder(), match.end(), []
    for _ in range(2):
        while html[position].isspace() or html[position] == ",":
            position += 1
        value, position = decoder.raw_decode(html, position)
        arguments.append(value)
    return arguments[1]


def extract_by_codes(df, req_codes, target_times, is_rate=False):
    if df.empty or "ZEIT" not in df.columns: return [np.nan] * len(target_times)
    req_set = set(req_codes)
    sub = df[df["_CODES"].apply(lambda s: req_set.issubset(s))].copy()
    sub["V"] = pd.to_numeric(sub["WERT"].astype(str).str.replace(",", "."), errors="coerce")
    sub = sub.dropna(subset=("V",)).drop_duplicates(subset=["ZEIT"], keep="first")
    val_map = dict(zip(sub["ZEIT"].astype(str).str.strip(), sub["V"]))
    if is_rate:
        return [val_map.get(t, np.nan) for t in target_times]
    out = []
    for t in target_times:
        vc, yr_s, rest_s = val_map.get(t, np.nan), t[:4], t[4:]
        prev_t = (str(int(yr_s) - 1) + rest_s) if yr_s.isdigit() else ""
        vp = val_map.get(prev_t, np.nan)
        out.append(((vc / vp - 1.0) * 100.0) if (not np.isnan(vc) and not np.isnan(vp) and vp != 0) else np.nan)
    return out

MONTH_PATTERN = r"^\d{4}-\d{2}$"


def month_add(period, months):
    """Shift a 'YYYY-MM' period by `months` calendar months."""
    year, month = int(period[:4]), int(period[5:7])
    total = year * 12 + (month - 1) + months
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def monthly_window(anchor_end, n=13):
    """Contiguous `n`-month window ending at `anchor_end` ('YYYY-MM')."""
    return [month_add(anchor_end, offset) for offset in range(-n + 1, 1)]


def extract_series_reliable(df, code_variants, target_times, is_rate=False):
    """Extract a series, trying alternative code sets until one yields data.

    Returns a float array aligned to `target_times`.  Variants are tried in
    order (most specific / preferred first); the first variant producing any
    finite value wins.  Nothing is silently dropped: missing months stay NaN
    so shorter series end at their last available month instead of being
    hidden.
    """
    target_times = list(target_times)
    best = np.full(len(target_times), np.nan)
    seen = set()
    for codes in code_variants:
        key = frozenset(codes or [])
        if not key or key in seen:
            continue
        seen.add(key)
        values = np.array(extract_by_codes(df, sorted(key), target_times, is_rate=is_rate), dtype=float)
        if np.isfinite(values).any():
            return values
        best = values
    return best


def fmt_num(val, use_comma):
    return fmt_num_1(val, use_comma)


def fmt_clean(val, use_comma, dec=1):
    if val is None or (isinstance(val, float) and np.isnan(val)): return ""
    v = round(float(val), dec)
    if v == 0: v = 0.0
    s = f"{v:.{dec}f}".rstrip("0").rstrip(".")
    return s.replace(".", ",") if use_comma else s

def sync_ylim_like_plotly(vals, include_zero=True):
    clean = [float(v) for v in vals if v is not None and not np.isnan(v)]
    if include_zero:
        clean.append(0.0)
    if not clean:
        return -5.0, 5.0, np.arange(-5.0, 5.5, 2.5), 2.5
    d_min, d_max = min(clean), max(clean)
    span = max(d_max - d_min, 1.0)
    pad = span * 0.02
    lo_raw = 0.0 if d_min >= 0 else d_min - pad
    hi_raw = 0.0 if d_max <= 0 else d_max + pad
    for step in (0.5, 1.0, 2.0, 2.5, 5.0, 10.0, 20.0):
        ylo = np.floor(lo_raw / step) * step
        yhi = np.ceil(hi_raw / step) * step
        if (yhi - ylo) / step <= 9:
            return ylo, yhi, np.arange(ylo, yhi + step * 0.1, step), step
    step = 20.0
    ylo = np.floor(lo_raw / step) * step
    yhi = np.ceil(hi_raw / step) * step
    return ylo, yhi, np.arange(ylo, yhi + step * 0.1, step), step

    step = 20.0
    ylo = np.floor(lo_raw / step) * step
    yhi = np.ceil(hi_raw / step) * step
    return ylo, yhi, np.arange(ylo, yhi + step * 0.1, step), step

def style_panel(ax, title, sub, ymin, ymax, yticks, use_comma, z=True, title_y=1.30, sub_y=1.22):
    ax.set_facecolor("#F8FAFC")
    ax.text(0.0, title_y, title, transform=ax.transAxes, fontsize=11.5, fontweight="bold", color="#0F172A", va="top")
    ax.text(0.0, sub_y, sub, transform=ax.transAxes, fontsize=8.2, color="#64748B", va="top")
    ax.set_ylim(ymin, ymax); ax.set_yticks(yticks)
    decimals = 1 if abs(ymax - ymin) < 5 else 0
    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda x, pos: fmt_clean(x, use_comma, decimals))
    )
    ax.tick_params(axis="y", colors="#475569", labelsize=8.5, length=0)
    ax.tick_params(axis="x", labelsize=6.8, labelrotation=45)
    for lbl in ax.get_xticklabels(): lbl.set_ha("right")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    if z: ax.axhline(0, color="#64748B", linewidth=1.1, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    ax.text(1.0, -0.24, "T.H.", transform=ax.transAxes, ha="right", fontsize=7.5, color="#94A3B8")

def set_legend(ax, ncol=2, extra_handles=None):
    handles, labels = ax.get_legend_handles_labels()
    if extra_handles:
        handles.extend(extra_handles)
        labels.extend(handle.get_label() for handle in extra_handles)
    elif len(handles) > 1 and not hasattr(handles[-1], "get_xydata"):
        handles, labels = handles[-1:] + handles[:-1], labels[-1:] + labels[:-1]
    ax.legend(handles, labels, **legend_kwargs(ncol=ncol, fontsize=6.9, columnspacing=0.9))

def mark_ends(ax, series_items, use_comma, y_span):
    pts = []
    for x_vals, y_vals, col in series_items:
        valid = [(x, float(y)) for x, y in zip(x_vals, y_vals) if not np.isnan(y)]
        if valid:
            lx, ly = valid[-1]
            pts.append([lx, ly, ly, col])
    if not pts:
        return
    pts.sort(key=lambda point: point[1])
    min_gap = max(y_span * 0.06, 0.35)
    for _ in range(6):
        for index in range(1, len(pts)):
            diff = pts[index][2] - pts[index - 1][2]
            if diff < min_gap:
                shift = (min_gap - diff) / 2.0
                pts[index - 1][2] -= shift
                pts[index][2] += shift
    middle = float(np.mean([point[2] for point in pts]))
    for lx, orig_y, text_y, col in pts:
        upper = text_y >= middle
        ax.annotate(
            fmt_num(orig_y, use_comma),
            xy=(lx, text_y),
            xytext=(5, 3 if upper else -3),
            textcoords="offset points",
            fontsize=8.2,
            fontweight="bold",
            color=col,
            ha="left",
            va="bottom" if upper else "top",
            bbox={"facecolor": "white", "alpha": 0.92, "edgecolor": "none", "pad": 1.2},
            zorder=8,
        )
    ax.set_xlim(ax.get_xlim()[0], max(lx for lx, _, _, _ in pts) + 1.3)


def label_bar_values(ax, xi, vals, line_series, use_comma, offset, fontsize=7.6):
    strip = offset * 1.5
    for index, value in enumerate(vals):
        value = float(value)
        if not np.isfinite(value):
            continue
        line_values = [
            float(series[index]) for series in line_series
            if np.isfinite(series[index])
        ]
        top, bottom = max(value, 0.0), min(value, 0.0)
        clearance_above = min((v - top for v in line_values if v > top), default=np.inf)
        clearance_below = min((bottom - v for v in line_values if v < bottom), default=np.inf)
        above_blocked = any(top <= v <= top + strip for v in line_values)
        below_blocked = any(bottom - strip <= v <= bottom for v in line_values)
        place_above = clearance_above > clearance_below if above_blocked or below_blocked else True
        y = top + offset if place_above else bottom - offset
        ax.text(
            float(xi[index]), y, fmt_num(value, use_comma),
            ha="center", va="bottom" if place_above else "top",
            fontsize=fontsize, color="#1E3A8A", fontweight="bold", zorder=6,
            bbox={"facecolor": "white", "alpha": 0.92, "edgecolor": "none", "pad": 1.0},
        )


def draw_bars_with_labels(ax, xi, vals, label, use_comma, y_span=18.0):
    ax.bar(xi, vals, width=0.52, facecolor="#DBEAFE", edgecolor="#1E3A8A", lw=1.1, label=label, zorder=2)
    if ax.figure.get_figheight() > 10:
        label_bar_values(ax, xi, vals, [], use_comma, y_span * 0.02)


def format_table_value(value, use_comma):
    if value is None or not np.isfinite(value):
        return "–"
    number = f"{float(value):.1f}"
    if use_comma:
        return f"{number.replace('.', ',')} %"
    return f"{number}%"


def build_chart_embed(lang, chart_key, height):
    is_english = lang == "en"
    suffix = TEXTS[lang]["sfx"]
    stem = f"{chart_key}{suffix}"
    chart_url = f"/dashboard/{stem}.html"
    fullscreen_label = "View fullscreen" if is_english else "In Vollbild anzeigen"
    png_url = f"/dashboard/{stem}.png"
    table_label = "Table as PNG" if is_english else "Tabelle als PNG"
    table_stem = f"{chart_key}_tabelle{suffix}"
    table_url = f"/dashboard/{table_stem}.png"
    return "\n".join((
        f'<iframe src="{chart_url}" style="width:100%; height:{height}px; border:none; overflow:hidden;" scrolling="no" loading="lazy"></iframe>',
        '',
        f"- [{fullscreen_label}]({png_url})",
        f"- [{table_label}]({table_url})",
    ))


def update_dashboard_content(lang, data):
    is_english = lang == "en"
    md_path = os.path.join("content", "dashboard", "_index.en.md" if is_english else "_index.md")
    with open(md_path, "r", encoding="utf-8") as file:
        content = file.read()
    chart_specs = (
        ("BIP_ENTSTEHUNG", "01_bip_entstehung", 510),
        ("BIP_VERWENDUNG", "02_bip_verwendung", 530),
        ("AUFTRAGSEINGAENGE", "03_auftragseingaenge", 525),
        ("PRODUKTION_EINZELHANDEL", "04_produktion_einzelhandel", 525),
        ("LEISTUNGSBILANZ", "05_leistungsbilanz", 475),
        ("ARBEITSLOSIGKEIT_INFLATION", "06_arbeitslosigkeit_inflation", 517),
    )
    for name, chart_key, height in chart_specs:
        start_marker, end_marker = f"<!-- {name}_CHART_START -->", f"<!-- {name}_CHART_END -->"
        pattern = re.compile(re.escape(start_marker) + r".*?" + re.escape(end_marker), re.DOTALL)
        if len(pattern.findall(content)) != 1:
            raise RuntimeError(f"Erwartete genau einen Grafik-Block {name} in {md_path}")
        replacement = f"{start_marker}\n{build_chart_embed(lang, chart_key, height)}\n{end_marker}"
        content = pattern.sub(lambda _: replacement, content, count=1)

    content = re.sub(r"(?im)^- \*(?:Erläuterung|Quellen?|Explanation|Sources?)\*\s*[–-]\s*.*(?:\n|$)", "", content)

    for name in ("BIP_ENTSTEHUNG", "BIP_VERWENDUNG"):
        start_marker, end_marker = f"<!-- TABLE_{name}_START -->", f"<!-- TABLE_{name}_END -->"
        pattern = re.compile(re.escape(start_marker) + r".*?" + re.escape(end_marker), re.DOTALL)
        matches = pattern.findall(content)
        if len(matches) > 1:
            raise RuntimeError(f"Unerwartet mehrere Tabellenmarker-Blöcke {name} in {md_path}")
        if matches:
            content = pattern.sub("", content, count=1)

    content = content.replace('<link rel="stylesheet" href="/dashboard/table-modal.css">\n', "")
    content = content.replace('<script src="/dashboard/table-modal.js" defer></script>\n', "")
    with open(md_path, "w", encoding="utf-8") as file:
        file.write(content)


def draw_bars_with_auto_labels(ax, xi, vals, line_series, label, use_comma, collision_threshold):
    ax.bar(xi, vals, width=0.52, facecolor="#DBEAFE", edgecolor="#1E3A8A", lw=1.1, label=label, zorder=2)
    if ax.figure.get_figheight() > 10:
        label_bar_values(ax, xi, vals, line_series, use_comma, collision_threshold * 0.25)


def draw_p1(ax, t, d):
    xi, xl_bip = d["xi"], d["xl_bip"]
    ylo, yhi, yt, _ = sync_ylim_like_plotly(np.concatenate([d["bip_r"], d["pg"], d["bau"], d["hvg"]]))
    style_panel(ax, t["p1_t"], t["p1_s"], ylo, yhi, yt, t["comma"])
    legend_labels = t["p1_h"] if ax.figure.get_figheight() > 10 else t["p1_l"]
    l1_0, l1_1, l1_2, l1_3 = legend_labels
    draw_bars_with_auto_labels(ax, xi, d["bip_r"], [d["pg"], d["bau"], d["hvg"]], l1_0, t["comma"], 1.8)
    for key, col, mk, ms, lbl in (("pg", "#D97706", "o", 2.5, l1_1), ("bau", "#64748B", "s", 2.5, l1_2), ("hvg", "#059669", "^", 2.8, l1_3)):
        ax.plot(xi, d[key], color=col, lw=1.9, marker=mk, ms=ms, label=lbl, zorder=3)
    ax.set_xticks(xi); ax.set_xticklabels(xl_bip, rotation=0, ha="center"); ax.yaxis.grid(False)
    if "" in xl_bip:
        ax.axvline(xl_bip.index("") + 0.5, color="#94A3B8", linewidth=1.0, linestyle="--", zorder=1)
    set_legend(ax, 2)

def draw_p2(ax, t, d):
    xi, xl_bip = d["xi"], d["xl_bip"]
    ylo, yhi, yt, _ = sync_ylim_like_plotly(np.concatenate([d["bip_n"], d["kp"], d["kph"], d["aus"], d["binv"], d["exp"], d["imp"]]))
    is_overview = ax.figure.get_figheight() > 10
    style_panel(ax, t["p2_t"], t["p2_overview_s"] if is_overview else t["p2_s"], ylo, yhi, yt, t["comma"], title_y=1.30 if is_overview else 1.47, sub_y=1.22 if is_overview else 1.36)
    legend_labels = t["p2_h"] if is_overview else t["p2_l"]
    l2_0, l2_1, l2_2, l2_3, l2_4, l2_5, l2_6 = legend_labels
    draw_bars_with_auto_labels(ax, xi, d["bip_n"], [d[k] for k in ("kp", "kph", "aus", "binv", "exp", "imp")], l2_0, t["comma"], 3.2)
    for vals, col, lbl, lstyle in ((d["kp"], "#059669", l2_1, "-"), (d["kph"], "#D97706", l2_2, "--"), (d["aus"], "#7C3AED", l2_3, "-"), (d["binv"], "#0284C7", l2_4, "-"), (d["exp"], "#DC2626", l2_5, "-"), (d["imp"], "#64748B", l2_6, "-")):
        ax.plot(xi, vals, color=col, lw=1.7, ls=lstyle, label=lbl, zorder=3)
    ax.set_xticks(xi); ax.set_xticklabels(xl_bip, rotation=0, ha="center"); ax.yaxis.grid(False)
    if "" in xl_bip:
        ax.axvline(xl_bip.index("") + 0.5, color="#94A3B8", linewidth=1.0, linestyle="--", zorder=1)
    set_legend(ax, 3 if not is_overview else 4)

def draw_p3(ax, t, d):
    series_specs = (
        ("s_ai", "#1B3A6B", "o"), ("s_ai_inland", "#D97706", "s"), ("s_ai_foreign", "#059669", "^"),
        ("s_ab", "#0284C7", "D"),
    )
    xm = np.arange(len(d["s_ai"]))
    all_values = np.concatenate([d[key].to_numpy(dtype=float) for key, _, _ in series_specs])
    ylo, yhi, yt, _ = sync_ylim_like_plotly(all_values)
    style_panel(ax, t["p3_t"], t["p3_s"], ylo, yhi, yt, t["comma"])
    legend_labels = t["p3_table_l"] if ax.figure.get_figheight() > 10 else t["p3_l"]
    for (key, color, marker), label in zip(series_specs, legend_labels):
        values = d[key].to_numpy(dtype=float)
        ax.plot(xm, values, color=color, lw=1.8, marker=marker, ms=3, label=label, zorder=3)
    ax.set_xticks(xm); ax.set_xticklabels(d["month_labels_ae"]); set_legend(ax, 2)
    if ax.figure.get_figheight() > 10:
        mark_ends(ax, [(xm, d[key].to_numpy(dtype=float), color) for key, color, _ in series_specs], t["comma"], yhi - ylo)

def draw_p4(ax, t, d):
    series_specs = (("s_pi", "#1B3A6B", "o"), ("s_pb", "#D97706", "s"), ("s_eh", "#059669", "^"))
    xm = np.arange(len(d["s_pi"]))
    ylo, yhi, yt, _ = sync_ylim_like_plotly(np.concatenate([d[key].to_numpy(dtype=float) for key, _, _ in series_specs]))
    style_panel(ax, t["p4_t"], t["p4_s"], ylo, yhi, yt, t["comma"])
    legend_labels = t["p4_h"] if ax.figure.get_figheight() > 10 else t["p4_table_l"]
    for (key, color, marker), label in zip(series_specs, legend_labels):
        ax.plot(xm, d[key].values, color=color, lw=2.0, marker=marker, ms=3.2, label=label, zorder=3)
    ax.set_xticks(xm); ax.set_xticklabels(d["month_labels"]); set_legend(ax, 3)
    if ax.figure.get_figheight() > 10:
        mark_ends(ax, [(xm, d[key].values, color) for key, color, _ in series_specs], t["comma"], yhi - ylo)

def draw_p5(ax, t, d):
    s_lb = d["s_lb"]; xm = np.arange(len(s_lb))
    ylo, yhi, yt, _ = sync_ylim_like_plotly(list(s_lb.values))
    style_panel(ax, t["p5_t"], t["p5_s"], ylo, yhi, yt, t["comma"], z=(ylo < 0))
    draw_bars_with_labels(ax, xm, s_lb.values, t["p5_l"], t["comma"], yhi - ylo); ax.set_xticks(xm); ax.set_xticklabels(d["month_labels_lb"]); set_legend(ax, 1)

def draw_p6(ax, t, d):
    s_al, s_hv = d["s_al"], d["s_hv"]; xm = np.arange(len(s_al))
    ylo, yhi, yt, _ = sync_ylim_like_plotly(list(s_al.values) + list(s_hv.values) + [2.0, 3.0])
    style_panel(ax, t["p6_t"], t["p6_s"], ylo, yhi, yt, t["comma"], z=False)
    l6_0, l6_1, l6_2, l6_3 = t["p6_l"]
    ax.plot(xm, s_al.values, color="#1B3A6B", lw=2.2, marker="o", ms=3.2, label=l6_0, zorder=3); ax.axhline(3.0, color="#1B3A6B", ls=":", lw=1.3, label=l6_1, zorder=2)
    ax.plot(xm, s_hv.values, color="#D97706", lw=2.2, marker="s", ms=3.2, label=l6_2, zorder=3); ax.axhline(2.0, color="#D97706", ls=":", lw=1.3, label=l6_3, zorder=2)
    ax.set_xticks(xm); ax.set_xticklabels(d["month_labels_al"]); set_legend(ax, 2)
    if ax.figure.get_figheight() > 10:
        mark_ends(ax, [(xm, s_al.values, "#1B3A6B"), (xm, s_hv.values, "#D97706")], t["comma"], yhi - ylo)

def add_png_data_table(fig, period_labels, rows, indicator_header, use_comma, plain=False, separator_after=None):
    row_count = len(rows) + 1
    table_height = 230 / 300 if row_count == 5 else 310 / 300
    table_bottom_space = 70 / 300
    table_section_height = table_height + 10 / 300
    chart_gap_reduction = 215
    table_gap = 50 / 300
    original_height = fig.get_figheight()
    new_height = original_height + table_section_height + table_gap
    axes = list(fig.axes)
    fig.set_size_inches(fig.get_figwidth(), new_height)
    for ax in axes:
        x, y, width, height = ax.get_position().bounds
        y = (y * original_height + table_section_height + table_gap) / new_height
        height = height * original_height / new_height
        gap = chart_gap_reduction / (300 * new_height)
        ax.set_position((x, y - gap, width, height + gap))

    plot_x, _, plot_width, _ = axes[0].get_position().bounds
    table_ax = fig.add_axes((
        plot_x,
        table_bottom_space / new_height,
        plot_width,
        (table_section_height - table_bottom_space) / new_height,
    ))
    table_ax.axis("off")
    cell_text = [
        [label, *(format_table_value(value, use_comma) for value in values)]
        for label, values in rows
    ]
    header_period_labels = list(period_labels)
    indicator_width = 0.30 + 30 / (plot_width * fig.get_figwidth() * fig.dpi)
    period_column_width = (1 - indicator_width) / len(period_labels)
    table = table_ax.table(
        cellText=cell_text,
        colLabels=[indicator_header, *header_period_labels],
        colWidths=[indicator_width] + [period_column_width] * len(period_labels),
        cellLoc="center",
        colLoc="center",
        bbox=(0, 0, 1, 1),
    )
    table.auto_set_font_size(False)
    table.set_fontsize(5.8 if plain else 6.5)
    base_row_height = table[0, 0].get_height()
    header_row_height = base_row_height * 1.4
    body_row_height = (base_row_height * row_count - header_row_height) / (row_count - 1)
    for (row, column), cell in table.get_celld().items():
        cell.set_height(header_row_height if row == 0 else body_row_height)
        cell.set_edgecolor("#E2E8F0")
        cell.set_linewidth(0.35)
        if plain:
            cell.set_facecolor("white")
            cell.set_text_props(weight="bold" if row == 0 or column == 0 else "normal", color="#1E293B" if row == 0 or column == 0 else "#334155", ha="left" if column == 0 else "center")
            cell.get_text().set_fontsize(6.0 if row == 0 or column == 0 else 5.8)
        else:
            if column == 0:
                cell.get_text().set_fontsize(6.8)
            if row == 0:
                cell.set_facecolor("#E2E8F0")
                cell.set_text_props(weight="bold", color="#0F172A", ha="left" if column == 0 else "center")
                cell.get_text().set_fontsize(6.0)
            elif row == 1:
                cell.set_facecolor("#F8FAFC" if column == 0 else "white")
                cell.set_text_props(weight="bold", color="#1E293B" if column == 0 else "#334155", ha="left" if column == 0 else "center")
            elif column == 0:
                cell.set_facecolor("#F8FAFC")
                cell.set_text_props(weight="bold", color="#1E293B", ha="left")
            else:
                cell.set_facecolor("white")
                cell.set_text_props(color="#334155")
    if separator_after is not None and separator_after < len(period_labels):
        separator_x = indicator_width + period_column_width * separator_after
        table_ax.plot(
            (separator_x, separator_x), (0, 1),
            color="#94A3B8", linewidth=0.7,
            transform=table_ax.transAxes, zorder=5,
        )


def save_single(draw_fn, t, data, fname, src_key, top_adj=0.68):
    fig, ax = plt.subplots(figsize=(7.4, 4.9), dpi=300, facecolor="white"); plt.subplots_adjust(left=0.09, right=0.93, top=top_adj, bottom=PNG_BOTTOM); draw_fn(ax, t, data)
    for txt in list(ax.texts):
        if txt.get_text() == "T.H." or (
            txt.get_transform() == ax.transAxes and txt.get_position()[1] > 1
        ):
            txt.remove()
    source_text = re.sub(r"^(Quelle|Source):\s*", "", t[src_key])
    save_standard_png(
        ax,
        f"static/dashboard/{fname}{t['sfx']}.png",
        t[f"p{int(fname[:2])}_t"],
        t[f"p{int(fname[:2])}_s"],
        source_text,
        datetime.now().strftime(t["date_fmt"]),
        legend={"ncol": 2, "fontsize": 7.4},
        right=0.93,
    )

def build_for_lang(lang, data, bip_only=False, cache=False):
    t, use_c = TEXTS[lang], TEXTS[lang]["comma"]; plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    month_labels = list(compact_month_labels(data.get("month_periods", []), lang))
    data = {
        **data,
        "month_labels": month_labels,
        "month_table_labels": month_labels,
        "month_labels_ae": list(compact_month_labels(data.get("ae_periods", data.get("month_periods", [])), lang)),
        "ae_table_labels": list(compact_month_labels(data.get("ae_periods", data.get("month_periods", [])), lang)),
        "month_labels_lb": list(compact_month_labels(data.get("lb_periods", []), lang)),
        "month_labels_al": list(compact_month_labels(data.get("al_periods", []), lang)),
    }
    if lang == "en":
        def english_axis_period_label(label):
            match = re.fullmatch(r"([1-4])\. Q (\d{2})", label)
            return f"Q{match.group(1)} {match.group(2)}" if match else label

        def english_table_period_label(label):
            match = re.fullmatch(r"([1-4])\. Q (\d{2})", label)
            return f"Q{match.group(1)} {match.group(2)}" if match else label

        data = {
            **data,
            "xl_bip": tuple(english_axis_period_label(label) for label in data["xl_bip"]),
            "bip_table_labels": tuple(english_table_period_label(label) for label in data["bip_table_labels"]),
        }
    if not bip_only:
        fig, axes = plt.subplots(3, 2, figsize=(12.6, 18.4), dpi=300, facecolor="white"); plt.subplots_adjust(left=0.06, right=0.95, top=0.88, bottom=0.06, hspace=0.68, wspace=0.20)
        ax1, ax2, ax3, ax4, ax5, ax6 = axes.flatten()
        draw_p1(ax1, t, data); draw_p2(ax2, t, data); draw_p3(ax3, t, data); draw_p4(ax4, t, data); draw_p5(ax5, t, data); draw_p6(ax6, t, data)
        add_png_footer(fig, t["src_all"], datetime.now().strftime(t["date_fmt"]), left=0.06, right=0.95)
        plt.savefig(f"static/dashboard/dashboard{t['sfx']}.png", dpi=300); plt.close()
    singles = ((draw_p1, "01_bip_entstehung", "src_destatis", 0.68), (draw_p2, "02_bip_verwendung", "src_destatis", 0.60))
    if not bip_only:
        singles += ((draw_p3, "03_auftragseingaenge", "src_destatis", 0.68), (draw_p4, "04_produktion_einzelhandel", "src_destatis", 0.68), (draw_p5, "05_leistungsbilanz", "src_bbk", 0.68), (draw_p6, "06_arbeitslosigkeit_inflation", "src_ba_destatis", 0.68))
    png_table_rows = {
        "01_bip_entstehung": list(zip(
            ("Reales BIP", "Produzierendes Gewerbe (o. Bau)", "Baugewerbe", "Handel, Verkehr, Gastgewerbe")
            if lang == "de" else
            ("Real GDP", "Industry excl. construction", "Construction", "Trade, transport, hospitality"),
            [data[key] for key in ("bip_r_table", "pg_table", "bau_table", "hvg_table")],
        )),
        "02_bip_verwendung": list(zip(
            ("Nominales BIP", "Konsum privater Haushalte", "Konsum des Staates", "Ausrüstungsinvestitionen", "Bauinvestitionen", "Exporte", "Importe")
            if lang == "de" else
            ("Nominal GDP", "Household consumption", "Government consumption", "Machinery, equip. investment", "Construction investment", "Exports", "Imports"),
            [data[key] for key in ("bip_n_table", "kp_table", "kph_table", "aus_table", "binv_table", "exp_table", "imp_table")],
        )),
    }
    if not bip_only:
        png_table_rows.update({
            "03_auftragseingaenge": list(zip(
                t["p3_table_l"],
                [data[key].values for key in ("s_ai", "s_ai_inland", "s_ai_foreign", "s_ab")],
            )),
            "04_produktion_einzelhandel": list(zip(
                t["p4_table_l"],
                [data[key].values for key in ("s_pi", "s_pb", "s_eh")],
            )),
            "05_leistungsbilanz": [(t["p5_l"], data["s_lb"].values)],
            "06_arbeitslosigkeit_inflation": list(zip(
                (t["p6_l"][0], t["p6_l"][2]),
                [data[key].values for key in ("s_al", "s_hv")],
            )),
        })
    for fn, nm, sk, tp in singles:
        if nm == "03_auftragseingaenge":
            table_labels = data["ae_table_labels"]
        elif nm == "04_produktion_einzelhandel":
            table_labels = data["month_table_labels"]
        elif nm == "05_leistungsbilanz":
            table_labels = list(compact_month_labels(data["lb_periods"], lang))
        elif nm == "06_arbeitslosigkeit_inflation":
            table_labels = list(compact_month_labels(data["al_periods"], lang))
        else:
            table_labels = data["bip_table_labels"]
        table_rows = png_table_rows.get(nm)
        save_single(fn, t, data, nm, sk, tp)
        if table_rows:
            row_labels = [label for label, _values in table_rows]
            table_df = pd.DataFrame(
                [
                    [fmt_num(value, use_c) for value in values]
                    for _label, values in table_rows
                ],
                index=row_labels,
                columns=table_labels,
            )
            table_df.insert(0, "Indikator" if lang == "de" else "Indicator", row_labels)
            chart_number = int(nm[:2])
            source_text = re.sub(r"^(Quelle|Source):\s*", "", t[sk].split(" | ")[0])
            save_standard_table_png(
                table_df,
                f"static/dashboard/{nm}_tabelle{t['sfx']}.png",
                t[f"p{chart_number}_t"],
                t.get(f"p{chart_number}_overview_s", t[f"p{chart_number}_s"]),
                source_text,
                datetime.now().strftime(t["date_fmt"]),
            )
    update_dashboard_content(lang, data)
    now_str_p, fmt_arr = datetime.now().strftime(t["date_fmt"]), lambda seq: [fmt_num(v, use_c) for v in seq]

    def save_dash_plotly(fig_p, title_p, sub_p, src_key, fname_p, top_m=132, height_p=470, x_tick_labels=None, show_y_grid=True, title_y=0.955, legend_orientation="h", legend_y=1.02, legend_font_size=10.5, mobile_tick_mode=None, hide_x_zeroline=False):
        existing_annotations = list(fig_p.layout.annotations or [])
        src_index, th_index = len(existing_annotations), len(existing_annotations) + 1
        annotations = existing_annotations + [
            dict(text=f"{t[src_key]}{now_str_p}", x=0.0, y=-0.30, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left", align="left"),
            dict(text="T.H.", x=1.0, y=-0.30, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right"),
        ]
        fig_p.update_layout(
            title=dict(text=f"<b>{title_p}</b><br><span style='font-size:11.5px;color:#475569;'>{sub_p}</span>", x=0.03, y=title_y, yanchor="top", font=dict(size=16, color="#0F172A", family="DejaVu Sans, sans-serif")),
            plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
            hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
            legend=dict(orientation=legend_orientation, x=0.0, y=legend_y, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=legend_font_size, color="#1E293B")),
            margin=dict(l=46, r=16, t=top_m, b=95), height=height_p,
            annotations=annotations
        )
        if use_c:
            fig_p.update_layout(separators=",.")
        if x_tick_labels is None:
            fig_p.update_xaxes(type="category", fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", zeroline=False, tickfont=dict(size=10.5, color="#475569"))
        else:
            fig_p.update_xaxes(type="linear", tickmode="array", tickvals=list(range(len(x_tick_labels))), ticktext=x_tick_labels, fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", zeroline=False, tickfont=dict(size=10.5, color="#475569"))
        fig_p.update_yaxes(fixedrange=True, showgrid=show_y_grid, gridcolor="#E2E8F0", zeroline=True, zerolinecolor="#64748B", zerolinewidth=1.2, tickfont=dict(size=10.5, color="#475569"))
        mobile_tick_indices, mobile_tick_labels = [], []
        if x_tick_labels:
            if mobile_tick_mode == "months":
                mobile_tick_indices = sorted(set(range(0, len(x_tick_labels), 3)) | {len(x_tick_labels) - 1})
            elif mobile_tick_mode == "four":
                mobile_tick_indices = [i for i in (0, 4, 8, 12) if i < len(x_tick_labels)]
            elif mobile_tick_mode == "bip":
                quarter_index = 0
                for index, label in enumerate(x_tick_labels):
                    text = str(label).strip()
                    if re.fullmatch(r"\d{4}", text):
                        mobile_tick_indices.append(index)
                    elif re.search(r"(?:\bQ[1-4]\b|[1-4]\.\s*Q)", text, re.IGNORECASE):
                        if quarter_index % 2 == 0:
                            mobile_tick_indices.append(index)
                        quarter_index += 1
            mobile_tick_labels = [x_tick_labels[i] for i in mobile_tick_indices]
        mobile_axis_layout = (
            {"xaxis.tickmode": "array", "xaxis.tickvals": mobile_tick_indices, "xaxis.ticktext": mobile_tick_labels}
            if mobile_tick_indices else {}
        )
        desktop_axis_restore = (
            ', "xaxis.tickmode": gd.layout.xaxis.tickmode,'
            ' "xaxis.tickvals": gd.layout.xaxis.tickvals,'
            ' "xaxis.ticktext": gd.layout.xaxis.ticktext'
            if mobile_tick_indices else ""
        )
        out_path = f"static/dashboard/{fname_p}{t['sfx']}.html"
        post_script = """(function(gd) {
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
                "xaxis.tickangle": gd.layout.xaxis.tickangle,
                "xaxis.tickfont.size": gd.layout.xaxis.tickfont.size""" + desktop_axis_restore + """,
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
                "xaxis.tickangle": {mobile_tick_angle},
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
            Object.assign(mobileBase, """ + json.dumps(mobile_axis_layout, ensure_ascii=False) + """);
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
                const subLines = !parts[2] ? [] : wrapLines(parts[2].replace(/<br\\s*\\/?>/gi, " "), subChars);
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
        })(document.getElementById("{plot_id}"));"""
        post_script = post_script.replace("{src_index}", str(src_index)).replace("{th_index}", str(th_index)).replace("{mobile_tick_angle}", "0")
        source_text = re.sub(r"^(Quelle|Source):\s*", "", t[src_key])
        save_standard_html(
            fig_p, out_path, title_p, sub_p, source_text, now_str_p,
        )

    xq_p = [" " if x == "" else str(x) for x in data["xl_bip"]]
    fp1 = go.Figure(); l1_0, l1_1, l1_2, l1_3 = t["p1_l"]; h1_0, h1_1, h1_2, h1_3 = t["p1_h"]; y1_0 = [None if np.isnan(v) else float(v) for v in data["bip_r"]]
    fp1.add_trace(go.Bar(x=list(data["xi"]), y=y1_0, customdata=fmt_arr(y1_0), name=l1_0, marker=dict(color="#DBEAFE", line=dict(color="#1E3A8A", width=1.1)), hovertemplate=f"{h1_0}: <b>%{{customdata}} %</b><extra></extra>"))
    for lbl_s, hov_s, key_s, col_s in ((l1_1, h1_1, "pg", "#D97706"), (l1_2, h1_2, "bau", "#64748B"), (l1_3, h1_3, "hvg", "#059669")):
        ys = [None if np.isnan(v) else float(v) for v in data[key_s]]
        fp1.add_trace(go.Scatter(x=list(data["xi"]), y=ys, customdata=fmt_arr(ys), name=lbl_s, mode="lines+markers", marker=dict(size=5), line=dict(color=col_s, width=2.1), hovertemplate=f"{hov_s}: <b>%{{customdata}} %</b><extra></extra>"))
    y1_values = np.concatenate([data[key] for key in ("bip_r", "pg", "bau", "hvg")])
    y1_lo, y1_hi, _, _ = sync_ylim_like_plotly(y1_values)
    if "" in data["xl_bip"]:
        fp1.add_vline(x=data["xl_bip"].index("") + 0.5, line_dash="dash", line_color="#94A3B8", line_width=1)
    save_dash_plotly(fp1, t["p1_t"], t["p1_s"], "src_destatis", "01_bip_entstehung", 125, 510, xq_p, False, title_y=0.95, legend_orientation="h", legend_y=1.02, mobile_tick_mode="bip")

    fp2 = go.Figure(); l2_0, l2_1, l2_2, l2_3, l2_4, l2_5, l2_6 = t["p2_l"]; h2_0, h2_1, h2_2, h2_3, h2_4, h2_5, h2_6 = t["p2_h"]; y2_0 = [None if np.isnan(v) else float(v) for v in data["bip_n"]]
    fp2.add_trace(go.Bar(x=list(data["xi"]), y=y2_0, customdata=fmt_arr(y2_0), name=l2_0, marker=dict(color="#DBEAFE", line=dict(color="#1E3A8A", width=1.1)), hovertemplate=f"{h2_0}: <b>%{{customdata}} %</b><extra></extra>"))
    for lbl_s, hov_s, key_s, col_s, d_style in ((l2_1, h2_1, "kp", "#059669", "solid"), (l2_2, h2_2, "kph", "#D97706", "dash"), (l2_3, h2_3, "aus", "#7C3AED", "solid"), (l2_4, h2_4, "binv", "#0284C7", "solid"), (l2_5, h2_5, "exp", "#DC2626", "solid"), (l2_6, h2_6, "imp", "#64748B", "solid")):
        ys = [None if np.isnan(v) else float(v) for v in data[key_s]]
        fp2.add_trace(go.Scatter(x=list(data["xi"]), y=ys, customdata=fmt_arr(ys), name=lbl_s, mode="lines+markers", marker=dict(size=5), line=dict(color=col_s, width=2.0, dash=d_style), hovertemplate=f"{hov_s}: <b>%{{customdata}} %</b><extra></extra>"))
    y2_values = np.concatenate([data[key] for key in ("bip_n", "kp", "kph", "aus", "binv", "exp", "imp")])
    y2_lo, y2_hi, _, _ = sync_ylim_like_plotly(y2_values)
    if "" in data["xl_bip"]:
        fp2.add_vline(x=data["xl_bip"].index("") + 0.5, line_dash="dash", line_color="#94A3B8", line_width=1)
    save_dash_plotly(fp2, t["p2_t"], t["p2_s"], "src_destatis", "02_bip_verwendung", 145, 530, xq_p, False, title_y=0.95, legend_orientation="h", legend_y=1.02, legend_font_size=9.0, mobile_tick_mode="bip")

    if bip_only:
        return

    fp3 = go.Figure()
    p3_specs = (
        ("s_ai", "#1B3A6B", "circle"), ("s_ai_inland", "#D97706", "square"), ("s_ai_foreign", "#059669", "triangle-up"),
        ("s_ab", "#0284C7", "diamond"),
    )
    for (key_s, color_s, symbol_s), label_s, hov_s in zip(p3_specs, t["p3_l"], t["p3_h"]):
        series_p = data[key_s]
        ys = [None if pd.isna(value) else float(value) for value in series_p.values]
        fp3.add_trace(go.Scatter(x=list(range(len(ys))), y=ys, customdata=fmt_arr(ys), name=label_s, mode="lines+markers", marker=dict(size=5, symbol=symbol_s), line=dict(color=color_s, width=2.0), hovertemplate=f"{hov_s}: <b>%{{customdata}} %</b><extra></extra>"))
    save_dash_plotly(fp3, t["p3_t"], t["p3_s"], "src_destatis", "03_auftragseingaenge", 140, 525, data["month_labels_ae"], False, title_y=0.96, legend_orientation="h", legend_y=1.02, mobile_tick_mode="months", hide_x_zeroline=True)

    fp4 = go.Figure()
    for (key_s, color_s, symbol_s), label_s, hov_s in zip((("s_pi", "#1B3A6B", "circle"), ("s_pb", "#D97706", "square"), ("s_eh", "#059669", "triangle-up")), t["p4_l"], t["p4_h"]):
        series_p = data[key_s]
        ys = [None if pd.isna(value) else float(value) for value in series_p.values]
        fp4.add_trace(go.Scatter(x=list(range(len(ys))), y=ys, customdata=fmt_arr(ys), name=label_s, mode="lines+markers", marker=dict(size=5, symbol=symbol_s), line=dict(color=color_s, width=2.2), hovertemplate=f"{hov_s}: <b>%{{customdata}} %</b><extra></extra>"))
    save_dash_plotly(fp4, t["p4_t"], t["p4_s"], "src_destatis", "04_produktion_einzelhandel", 140, 525, data["month_labels"], False, title_y=0.96, legend_orientation="h", legend_y=1.02, mobile_tick_mode="months", hide_x_zeroline=True)

    fp5 = go.Figure(); s_lb = data["s_lb"]; y5 = [None if np.isnan(v) else float(v) for v in s_lb.values]; x5 = list(range(len(s_lb)))
    fp5.add_trace(go.Bar(x=x5, y=y5, customdata=fmt_arr(y5), name=t["p5_l"], marker_color="#1B3A6B", hovertemplate=f"<b>%{{customdata}} {t['unit_lb']}</b><extra></extra>"))
    save_dash_plotly(fp5, t["p5_t"], t["p5_s"], "src_bbk", "05_leistungsbilanz", 90, 475, data["month_labels_lb"], mobile_tick_mode="four")

    fp6 = go.Figure(); l6_0, l6_1, l6_2, l6_3 = t["p6_l"]; s_al, s_hv = data["s_al"], data["s_hv"]; x6 = list(range(len(s_al))); y6_0, y6_2 = [None if np.isnan(v) else float(v) for v in s_al.values], [None if np.isnan(v) else float(v) for v in s_hv.values]
    fp6.add_trace(go.Scatter(x=x6, y=y6_0, customdata=fmt_arr(y6_0), name=l6_0, mode="lines+markers", marker=dict(size=5), line=dict(color="#1B3A6B", width=2.3), hovertemplate=f"{l6_0}: <b>%{{customdata}} %</b><extra></extra>"))
    fp6.add_trace(go.Scatter(x=x6, y=[3.0]*len(x6), name=l6_1, mode="lines", line=dict(color="#1B3A6B", width=1.4, dash="dot"), hoverinfo="skip"))
    fp6.add_trace(go.Scatter(x=x6, y=y6_2, customdata=fmt_arr(y6_2), name=l6_2, mode="lines+markers", marker=dict(size=5), line=dict(color="#D97706", width=2.3), hovertemplate=f"{l6_2}: <b>%{{customdata}} %</b><extra></extra>"))
    fp6.add_trace(go.Scatter(x=x6, y=[2.0]*len(x6), name=l6_3, mode="lines", line=dict(color="#D97706", width=1.4, dash="dot"), hoverinfo="skip"))
    save_dash_plotly(fp6, t["p6_t"], t["p6_s"], "src_ba_destatis", "06_arbeitslosigkeit_inflation", 132, 517, data["month_labels_al"], mobile_tick_mode="months", hide_x_zeroline=True)

def align_series(series_list):
    all_idx = sorted(set().union(*(s.index for s in series_list if not s.empty)))[-13:]
    return [s.reindex(all_idx) for s in series_list]

def all_months(df):
    """Sorted unique 'YYYY-MM' periods present in a table's ZEIT column."""
    if df is None or df.empty or "ZEIT" not in df.columns:
        return []
    zeit = df["ZEIT"].astype(str).str.strip()
    return sorted(set(zeit[zeit.str.fullmatch(MONTH_PATTERN)]))


def valid_times(df, req_codes, pattern):
    if df.empty or "ZEIT" not in df.columns:
        return []
    req_set = set(req_codes)
    sub = df[df["_CODES"].apply(lambda s: req_set.issubset(s))].copy()
    sub["V"] = pd.to_numeric(sub["WERT"].astype(str).str.replace(",", "."), errors="coerce")
    sub = sub.dropna(subset=["V"])
    return sorted([z for z in sub["ZEIT"].astype(str).str.strip().unique() if re.match(pattern, z)])

def excel_period(label, lang):
    text = str(label).strip()
    if lang == "en":
        match = re.fullmatch(r"([1-4])\. Q (\d{2})", text)
        if match:
            return f"Q{match.group(1)} {match.group(2)}"
    return text


def excel_number(value):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def excel_number_format(lang, decimals=1):
    separator = "," if lang == "de" else "."
    return "#,##0." + "0" * max(1, decimals)


def excel_text(value, lang):
    if lang == "en" and isinstance(value, str):
        return re.sub(r"(?<=\d),(?=\d)", ".", value)
    return value


def excel_title(ws, title, subtitle, columns, lang="de"):
    ws.sheet_view.showGridLines = False
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=columns)
    cell = ws.cell(1, 1, excel_text(title, lang))
    cell.font = Font(bold=True, size=15, color="0F172A")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 30
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=columns)
    cell = ws.cell(2, 1, excel_text(subtitle, lang))
    cell.font = Font(italic=True, size=9, color="64748B")
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 34


def excel_header(ws, row, labels, lang="de"):
    for column, label in enumerate(labels, 1):
        cell = ws.cell(row, column, excel_text(label, lang))
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.fill = PatternFill("solid", fgColor="1E3A8A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=Side(style="thin", color="94A3B8"))
    ws.row_dimensions[row].height = 30


def excel_data_row(ws, row, values, number_format="0.0", lang="de"):
    decimals = 2 if number_format.endswith("00") else 1
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, excel_text(value, lang))
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if column > 1 and isinstance(value, (int, float)) and not isinstance(value, bool):
            cell.number_format = excel_number_format(lang, decimals)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def excel_section(ws, row, title, headers, rows, note=None, number_format="0.0", lang="de"):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    excel_header(ws, row, headers, lang)
    row += 1
    for values in rows:
        row = excel_data_row(ws, row, values, number_format, lang)
    return row + 2


def excel_raw_section(ws, row, number, chart_name, periods, series, lang, note, number_format="0.00"):
    headers = ["Zeitraum" if lang == "de" else "Period"]
    for label, _, reference in series:
        headers.append(label)
        if reference is not None:
            headers.append(label + (" (Vorjahr)" if lang == "de" else " (previous-period value)"))
    rows = []
    for index, period in enumerate(periods):
        values = [excel_period(period, lang)]
        for _, current, reference in series:
            values.append(excel_number(current[index]))
            if reference is not None:
                values.append(excel_number(reference[index]))
        rows.append(values)
    title = (
        f"Grafik {number}: {chart_name} – amtliche Ausgangswerte (Rohwerte/Indexstände)"
        if lang == "de" else
        f"Chart {number}: {chart_name} – official source values (raw data/index levels)"
    )
    return excel_section(ws, row, title, headers, rows, note=note, number_format=number_format, lang=lang)


def excel_formula_data_row(ws, row, values, lang, decimals=1):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, value)
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if column > 1 and (
            (isinstance(value, str) and value.startswith("="))
            or (isinstance(value, (int, float)) and not isinstance(value, bool))
        ):
            cell.number_format = excel_number_format(lang, decimals)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def excel_formula_section(ws, row, title, headers, rows, note=None, number_format="0.0", lang="de"):
    decimals = 2 if number_format.endswith("00") else 1
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    excel_header(ws, row, headers, lang)
    row += 1
    for values in rows:
        row = excel_formula_data_row(ws, row, values, lang, decimals)
    return row + 2


def excel_detail_section(ws, row, number, formula_row, shared_rows, lang):
    headers = ["Begriff", "Definition / Formel"] if lang == "de" else ["Term", "Definition / formula"]
    title = (
        f"Grafik {number}: Berechnungsweise im Detail"
        if lang == "de" else f"Chart {number}: Calculation in detail"
    )
    return excel_section(ws, row, title, headers, [formula_row] + shared_rows, lang=lang)


def write_excel_documentation(data):
    os.makedirs("static/downloads", exist_ok=True)
    stand = datetime.now().strftime("%d.%m.%Y")

    for lang in ("de", "en"):
        is_de = lang == "de"
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Die deutsche Konjunktur in 6 Grafiken"
            if is_de else "Methodology and data – The German business cycle in 6 charts"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Die deutsche Konjunktur in 6 Grafiken" if is_de
            else "Methodology and data documentation: The German business cycle in 6 charts",
            ("Automatisch erzeugt aus scripts/update_charts.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Dezimaltrennzeichen: Komma (DE), z. B. 2,3 %; alle Werte sind numerisch und direkt nachrechenbar.")
            if is_de else
             ("Generated automatically from scripts/update_charts.py | Created: " + stand
              + " | Data as of: " + stand + " | Decimal separator: point (EN), e.g. 2.3%; all values are numeric and can be recalculated directly."),
             7, lang,
         )
        if is_de:
            overview_headers = ["Nr.", "Grafik", "Indikatoren", "Definition & Berechnungsformel", "Bereinigungsstand", "Einheit", "Aktualisierungsrhythmus"]
            overview = [
                [1, "BIP: Entstehung", "Reales BIP; Prod. Gewerbe o. Bau; Baugewerbe; Handel, Verkehr, Gastgewerbe",
                 "Vorjahresveränderung aus den Ursprungswerten: Jahreswerte (Wert_t / Wert_(t-1) - 1) x 100; Quartalswerte (Wert_Q_t / Wert_Q_(t-4) - 1) x 100. Vorquartalsrate wäre (Wert_Q_t / Wert_Q_(t-1) - 1) x 100, wird aber nicht gezeigt.",
                 "Preisbereinigt (real, verkettet), Ursprungswerte; keine Saison- oder Kalenderbereinigung", "%", "Jährlich / quartalsweise"],
                [2, "BIP: Verwendung", "Nominales BIP; private Konsumausgaben; Staatskonsum; Ausrüstungs- und Bauinvestitionen; Exporte; Importe",
                 "Vorjahresveränderung: (Wert_t / Wert_(t-1) - 1) x 100 bzw. (Wert_Q_t / Wert_Q_(t-4) - 1) x 100. Nominales BIP in jeweiligen Preisen, Komponenten preisbereinigt.",
                 "Komponenten preisbereinigt (real), nominales BIP in jeweiligen Preisen; Ursprungswerte", "%", "Jährlich / quartalsweise"],
                [3, "Auftragseingänge", "Verarbeitendes Gewerbe insgesamt / Inland / Ausland; Bauhauptgewerbe",
                 "Vorjahresmonatsrate des Volumenindex: (Index_t / Index_(t-12) - 1) x 100.",
                 "Kalenderbereinigt (X13JDKB), nicht saisonbereinigt; Volumenindex (preisbereinigt)", "%", "Monatlich"],
                [4, "Produktion & Einzelhandel", "Industrieproduktion; Bauproduktion; Einzelhandelsumsätze ohne Kfz",
                 "Vorjahresmonatsrate des realen Index: (Index_t / Index_(t-12) - 1) x 100.",
                 "Kalenderbereinigt (X13JDKB), real (preisbereinigt)", "%", "Monatlich"],
                [5, "Leistungsbilanzsaldo", "Monatlicher Saldo der Leistungsbilanz",
                 "Saldo der Leistungstransaktionen mit dem Ausland (Waren, Dienstleistungen, Primär- und Sekundäreinkommen); Positive Werte = Überschuss. Bundesbankreihe mit Skalierung 0,001 auf Mrd. Euro.",
                 "Ursprungswerte (nicht saison- oder kalenderbereinigt)", "Mrd. €", "Monatlich"],
                [6, "Arbeitslosigkeit & Inflation", "Arbeitslosenquote; HVPI-Inflation; Vollbeschäftigung (3 %); EZB-Ziel (2 %)",
                 "Arbeitslosenquote = Arbeitslose / zivile Erwerbspersonen x 100. Inflation (HVPI) = (Index_t / Index_(t-12) - 1) x 100. Referenzlinien: 3 % Vollbeschäftigung, 2 % EZB-Inflationsziel.",
                 "Ursprungswerte (monatliche BA-Statistik bzw. VPI/HVPI)", "%", "Monatlich"],
            ]
            detail_headers = ["Begriff", "Definition / Formel"]
            detail = [
                ["Vorquartalsrate", "(Wert_Q_t / Wert_Q_(t-1) - 1) x 100 – Veränderung gegenüber dem vorherigen Quartal (in den Grafiken nicht dargestellt)."],
                ["Vorjahresquartalsrate", "(Wert_Q_t / Wert_Q_(t-4) - 1) x 100 – Veränderung gegenüber demselben Quartal des Vorjahres (dargestellt). Jahreswerte analog mit t-1."],
                ["Leistungsbilanzsaldo", "Leistungsbilanz = Waren- + Dienstleistungsbilanz + Primäreinkommen + Sekundäreinkommen; monatlicher Saldo in Mrd. Euro (Ursprungswerte)."],
                ["Arbeitslosenquote", "Anteil der Arbeitslosen an allen zivilen Erwerbspersonen, in % (Bundesagentur für Arbeit, monatlich, Ursprungswerte)."],
                ["Verbraucherpreisindex / HVPI", "Veränderungsrate des (harmonisierten) Verbraucherpreisindex gegenüber dem Vorjahresmonat: (Index_t / Index_(t-12) - 1) x 100."],
                ["Bereinigungsstand", "Ursprungswerte = unbereinigt; kalenderbereinigt = ohne Kalendereffekte (z. B. Arbeitstage); saisonbereinigt = ohne wiederkehrende Saisoneffekte; preisbereinigt = real, ohne Preiseffekte."],
            ]
            adj_headers = ["Bereinigungsstand", "Verwendung in den 6 Grafiken"]
            adj = [
                ["Ursprungswerte", "BIP (Entstehung und Verwendung), Leistungsbilanz, Arbeitslosenquote, Verbraucherpreisindex/HVPI."],
                ["Kalenderbereinigt", "Auftragseingänge, Industrieproduktion, Bauproduktion und Einzelhandelsumsätze (X13JDKB)."],
                ["Saisonbereinigt", "In den 6 Grafiken nicht verwendet; Destatis stellt viele Monatsreihen zusätzlich saisonbereinigt bereit."],
                ["Preisbereinigt (real)", "Reales BIP, BIP-Komponenten, Volumenindizes der Auftragseingänge und der Produktion sowie des Einzelhandels."],
            ]
            footer = "Hinweis: Die kompletten verwendeten Reihen stehen im Reiter 'Zeitreihen (Daten)'. Datenrevisionen der amtlichen Quellen können die Werte ändern."
        else:
            overview_headers = ["No.", "Chart", "Indicators", "Definition & calculation formula", "Adjustment status", "Unit", "Update frequency"]
            overview = [
                [1, "GDP: Production", "Real GDP; manufacturing excl. construction; construction; trade, transport, accommodation and food services",
                 "Year-on-year change calculated from unadjusted values: annual data (value_t / value_(t-1) - 1) x 100; quarterly data (value_Q_t / value_Q_(t-4) - 1) x 100. Quarter-on-quarter rate would be (value_Q_t / value_Q_(t-1) - 1) x 100 but is not shown.",
                 "Price-adjusted (real, chained), unadjusted data; neither seasonally nor calendar-adjusted", "%", "Annual / quarterly"],
                [2, "GDP: Expenditure", "Nominal GDP; household and government consumption; machinery and construction investment; exports; imports",
                 "Year-on-year change: (value_t / value_(t-1) - 1) x 100 or (value_Q_t / value_Q_(t-4) - 1) x 100. Nominal GDP at current prices, components price-adjusted.",
                 "Components price-adjusted (real), nominal GDP at current prices; unadjusted data", "%", "Annual / quarterly"],
                [3, "New orders", "Manufacturing: total / domestic / foreign; main construction industry",
                 "Year-on-year change of the volume index: (index_t / index_(t-12) - 1) x 100.",
                 "Calendar-adjusted (X13JDKB), not seasonally adjusted; volume index (price-adjusted)", "%", "Monthly"],
                [4, "Production & retail sales", "Industrial production; construction output; retail sales excl. motor vehicles",
                 "Year-on-year change of the real index: (index_t / index_(t-12) - 1) x 100.",
                 "Calendar-adjusted (X13JDKB), real (price-adjusted)", "%", "Monthly"],
                [5, "Current account balance", "Monthly current account balance",
                 "Balance of transactions with the rest of the world (goods, services, primary and secondary income); positive values = surplus. Bundesbank series scaled by 0.001 to billion euros.",
                 "Unadjusted data (neither seasonally nor calendar-adjusted)", "bn €", "Monthly"],
                [6, "Unemployment & inflation", "Unemployment rate; HICP inflation; full employment (3%); ECB target (2%)",
                 "Unemployment rate = unemployed / civilian labour force x 100. Inflation (HICP) = (index_t / index_(t-12) - 1) x 100. Reference lines: 3% full employment, 2% ECB inflation target.",
                 "Unadjusted data (monthly FEA statistics and CPI/HICP)", "%", "Monthly"],
            ]
            detail_headers = ["Term", "Definition / formula"]
            detail = [
                ["Quarter-on-quarter rate", "(value_Q_t / value_Q_(t-1) - 1) x 100 – change on the previous quarter (not shown in the charts)."],
                ["Year-on-year quarterly rate", "(value_Q_t / value_Q_(t-4) - 1) x 100 – change on the same quarter of the previous year (shown). Annual data analogously with t-1."],
                ["Current account balance", "Current account = goods + services + primary income + secondary income; monthly balance in billion euros (unadjusted data)."],
                ["Unemployment rate", "Unemployed as a share of the civilian labour force, in % (Federal Employment Agency, monthly, unadjusted data)."],
                ["Consumer price index / HICP", "Change in the (harmonised) consumer price index on the same month of the previous year: (index_t / index_(t-12) - 1) x 100."],
                ["Adjustment status", "Unadjusted = raw data; calendar-adjusted = calendar effects removed (e.g. working days); seasonally adjusted = recurring seasonal effects removed; price-adjusted = real, price effects removed."],
            ]
            adj_headers = ["Adjustment status", "Use in the 6 charts"]
            adj = [
                ["Unadjusted data", "GDP (production and expenditure), current account balance, unemployment rate, consumer price index/HICP."],
                ["Calendar-adjusted", "New orders, industrial production, construction output and retail sales (X13JDKB)."],
                ["Seasonally adjusted", "Not used in the 6 charts; Destatis additionally provides many monthly series in seasonally adjusted form."],
                ["Price-adjusted (real)", "Real GDP, GDP components, volume indices of new orders, production and retail sales."],
            ]
            footer = "Note: The complete series used are available in the 'Time Series (Data)' sheet. Official data are subject to revision."

        row = 4
        row = excel_section(ws, row, "Übersicht der 6 Grafiken" if is_de else "Overview of the 6 charts", overview_headers, overview, lang=lang)
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=7)
        cell = ws.cell(row, 1, excel_text(footer, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        for column, width in enumerate((7, 25, 45, 85, 45, 14, 22), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Codes und Tabellennummern entsprechen scripts/update_charts.py. Abrufstand: " + stand) if is_de
            else ("All codes and table numbers correspond to scripts/update_charts.py. Retrieved: " + stand),
            6, lang,
        )
        if is_de:
            source_headers = ["Grafik", "Quelle", "Tabellennummer / Kennzahl", "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
            source_rows = [
                ["1 + 2", "Statistisches Bundesamt (GENESIS)", "81000-0001, 81000-0002 (Entstehung); 81000-0013, 81000-0014 (Branchen); 81000-0019, 81000-0020 (Verwendung)",
                 "DG, WERTORG, VGR014, VGRPKM, VGRJPM, VGR026, VGR015, VGR008, VGR009, EXP001, IMP001, BWS001, WZ08-B-18, WZ08-F, WZ08-G-01", "Volkswirtschaftliche Gesamtrechnung, Jahres- und Quartalswerte; Revisionen üblich", stand],
                ["3", "Statistisches Bundesamt (GENESIS)", "42151-0004 (Auftragseingänge Verarbeitendes Gewerbe); 44111-0009 (Bauhauptgewerbe)",
                 "DG, X13JDKB, INSGESAMT, INLAND, AUSLAND, WZ08-C, AUF102, BTR-20UMTP, BAUART", "Monatliche Erhebung, kalenderbereinigte Volumenindizes", stand],
                ["4", "Statistisches Bundesamt (GENESIS)", "42153-0001 (Produzierendes Gewerbe); 45212-0005 (Einzelhandel)",
                 "DG, X13JDKB, WZ08-B-03, WZ08-F, PRO103, REAL, WZ08-47, UMS103", "Monatliche Erhebung, real bzw. preisbereinigt, kalenderbereinigt; Branchencodes können revisionsbedingt wechseln", stand],
                ["5", "Deutsche Bundesbank (Schnittstelle / REST)", "BBFBOPV.M.N.DE.W1.S1.S1.T.B.CA._Z._Z._Z.EUR._T._X.N.ALL",
                 "Zeitreihenschlüssel der Zahlungsbilanzstatistik; Umrechnung mit Faktor 0,001 in Mrd. Euro", "Monatliche Leistungsbilanz, Ursprungswerte; andere Periodenabgrenzung als Destatis möglich", stand],
                ["6", "Statistisches Bundesamt (BA-Daten / GENESIS)", "13211-0002 (Arbeitslosenquote); 61121-0002 (Verbraucherpreisindex)",
                 "ERW112; DG, VRM002", "Monatliche Statistik der Bundesagentur für Arbeit bzw. Preisstatistik, Ursprungswerte", stand],
            ]
        else:
            source_headers = ["Chart", "Source", "Table number / indicator", "Row codes / series code", "Data collection note", "Retrieved"]
            source_rows = [
                ["1 + 2", "Federal Statistical Office (GENESIS)", "81000-0001, 81000-0002 (production); 81000-0013, 81000-0014 (industries); 81000-0019, 81000-0020 (expenditure)",
                 "DG, WERTORG, VGR014, VGRPKM, VGRJPM, VGR026, VGR015, VGR008, VGR009, EXP001, IMP001, BWS001, WZ08-B-18, WZ08-F, WZ08-G-01", "National accounts, annual and quarterly data; subject to revision", stand],
                ["3", "Federal Statistical Office (GENESIS)", "42151-0004 (new orders in manufacturing); 44111-0009 (main construction industry)",
                 "DG, X13JDKB, INSGESAMT, INLAND, AUSLAND, WZ08-C, AUF102, BTR-20UMTP, BAUART", "Monthly survey, calendar-adjusted volume indices", stand],
                ["4", "Federal Statistical Office (GENESIS)", "42153-0001 (production); 45212-0005 (retail sales)",
                 "DG, X13JDKB, WZ08-B-03, WZ08-F, PRO103, REAL, WZ08-47, UMS103", "Monthly survey, real/price-adjusted and calendar-adjusted; sector codes may change with revisions", stand],
                ["5", "Deutsche Bundesbank (REST API)", "BBFBOPV.M.N.DE.W1.S1.S1.T.B.CA._Z._Z._Z.EUR._T._X.N.ALL",
                 "Balance of payments series key; converted with factor 0.001 to billion euros", "Monthly current account, unadjusted data; period conventions may differ from Destatis", stand],
                ["6", "Federal Statistical Office (FEA data / GENESIS)", "13211-0002 (unemployment rate); 61121-0002 (consumer price index)",
                 "ERW112; DG, VRM002", "Monthly statistics of the Federal Employment Agency and price statistics, unadjusted data", stand],
            ]
        row = excel_section(ws, 4, "Amtliche Tabellen und Codes" if is_de else "Official tables and codes", source_headers, source_rows, lang=lang)
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        cell = ws.cell(row, 1, excel_text(("Stand: " + stand + " – Die Codes werden beim Skriptlauf aus den amtlichen Tabellen gelesen und können bei Revisionen angepasst werden.") if is_de
                       else ("As of: " + stand + " – Codes are read from the official tables during the script run and may be adjusted after revisions."), lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True)
        ws.row_dimensions[row].height = 28
        for column, width in enumerate((12, 34, 60, 85, 60, 18), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        ws.sheet_view.showGridLines = False
        excel_title(
            ws,
            "Zeitreihen (Daten) – alle 6 Grafiken" if is_de else "Time series (data) – all 6 charts",
            ("Vollständige Daten der im Dashboard dargestellten Reihen. Berechnete Ergebnisreihen enthalten Excel-Formeln; amtliche Ausgangswerte bleiben Eingabewerte. Stand: " + stand + ".") if is_de
            else ("Complete data of all series shown in the dashboard. Calculated result series use Excel formulas; official source data remain inputs. As of: " + stand + "."),
            8, lang,
        )
        row = 4
        raw_data = data.get("excel_raw", {})
        bip_rows = [[excel_period(period, lang)] + [excel_number(value) for value in values] for period, *values in zip(
            data["bip_table_labels"], data["bip_r_table"], data["pg_table"], data["bau_table"], data["hvg_table"])]
        bip_exp_rows = [[excel_period(period, lang)] + [excel_number(value) for value in values] for period, *values in zip(
            data["bip_table_labels"], data["bip_n_table"], data["kp_table"], data["kph_table"], data["aus_table"], data["binv_table"], data["exp_table"], data["imp_table"])]
        ae_rows = [[period] + [excel_number(value) for value in values] for period, *values in zip(
            compact_month_labels(data["ae_periods"], lang), data["s_ai"].values, data["s_ai_inland"].values, data["s_ai_foreign"].values, data["s_ab"].values)]
        pe_rows = [[period] + [excel_number(value) for value in values] for period, *values in zip(
            compact_month_labels(data["month_periods"], lang), data["s_pi"].values, data["s_pb"].values, data["s_eh"].values)]
        lb_rows = [[period, excel_number(value)] for period, value in zip(
            compact_month_labels(data["lb_periods"], lang), data["s_lb"].values)]
        al_rows = [[period, excel_number(al), 3.0, excel_number(hv), 2.0] for period, al, hv in zip(
            compact_month_labels(data["al_periods"], lang), data["s_al"].values, data["s_hv"].values)]
        formula_label = "Berechnungsformel der Grafik" if is_de else "Chart calculation formula"
        if is_de:
            chart_settings = [
                (1, "BIP: Entstehung", "bip_entstehung",
                 (("Reales BIP", "bip_r"), ("Prod. Gewerbe o. Bau", "pg"), ("Baugewerbe", "bau"), ("Handel, Verkehr, Gastgewerbe", "hvg")),
                 "Amtliche Ursprungswerte der VGR für den Zeitpunkt t und das Vergleichsjahr (Jahreswerte t-1, Quartalswerte t-4).",
                 "Grafik 1: BIP: Entstehung – Veränderung zum Vorjahr in %",
                 ["Zeitraum", "Reales BIP", "Prod. Gewerbe o. Bau", "Baugewerbe", "Handel, Verkehr, Gastgewerbe"], bip_rows,
                 "Jahreswerte und Vorjahresquartale; Berechnung der Veränderungsraten aus den Ursprungswerten oben.", [0, 1, 5]),
                (2, "BIP: Verwendung", "bip_verwendung",
                 (("Nominales BIP", "bip_n"), ("Konsum private HH", "kp"), ("Konsum Staat", "kph"), ("Ausrüstungsinvestitionen", "aus"), ("Bauinvestitionen", "binv"), ("Exporte", "exp"), ("Importe", "imp")),
                 "Amtliche Ursprungswerte der VGR: nominales BIP in jeweiligen Preisen, Komponenten preisbereinigt.",
                 "Grafik 2: BIP: Verwendung – Veränderung zum Vorjahr in %",
                 ["Zeitraum", "Nominales BIP", "Konsum private HH", "Konsum Staat", "Ausrüstungsinvestitionen", "Bauinvestitionen", "Exporte", "Importe"], bip_exp_rows,
                 "Nominales BIP in jeweiligen Preisen, Komponenten preisbereinigt; Raten aus den Ursprungswerten oben.", [1, 5]),
                (3, "Auftragseingänge", "auftragseingaenge",
                 (("Verarbeitendes Gewerbe: Insgesamt", "s_ai"), ("Verarbeitendes Gewerbe: Inland", "s_ai_inland"), ("Verarbeitendes Gewerbe: Ausland", "s_ai_foreign"), ("Bauhauptgewerbe: Hoch- und Tiefbau", "s_ab")),
                 "Amtliche kalenderbereinigte Volumenindizes für Monat t und den Vorjahresmonat.",
                 "Grafik 3: Auftragseingänge – Vorjahresmonat in %",
                 ["Zeitraum", "Verarbeitendes Gewerbe: Insgesamt", "Verarbeitendes Gewerbe: Inland", "Verarbeitendes Gewerbe: Ausland", "Bauhauptgewerbe: Hoch- und Tiefbau"], ae_rows,
                 "Kalenderbereinigte Volumenindizes, 13 Monate.", [5]),
                (4, "Produktion & Einzelhandel", "produktion_einzelhandel",
                 (("Industrieproduktion", "s_pi"), ("Bauproduktion", "s_pb"), ("Einzelhandel ohne Kfz", "s_eh")),
                 "Amtliche reale, kalenderbereinigte Indizes für Monat t und den Vorjahresmonat.",
                 "Grafik 4: Produktion & Einzelhandel – Vorjahresmonat in %",
                 ["Zeitraum", "Industrieproduktion", "Bauproduktion", "Einzelhandel ohne Kfz"], pe_rows,
                 "Real, kalenderbereinigt, 13 Monate.", [5]),
                (5, "Leistungsbilanzsaldo", "leistungsbilanz",
                 (("Saldo laut Bundesbank (Mio. €)", "s_lb_mio"), ("Saldo in der Grafik (Mrd. €)", "s_lb")),
                 "Amtlicher Ursprungswert der Deutschen Bundesbank (Mio. €) und Umrechnung mit dem Faktor 0,001 in Mrd. €.",
                 "Grafik 5: Leistungsbilanzsaldo – Mrd. €",
                 ["Zeitraum", "Leistungsbilanzsaldo (Mrd. €)"], lb_rows,
                 "Monatliche Ursprungswerte der Deutschen Bundesbank, 13 Monate.", [2, 5]),
                (6, "Arbeitslosigkeit und Inflation", "arbeitslosigkeit_inflation",
                 (("Arbeitslosenquote (amtlich, %)", "s_al"), ("Inflation HVPI (amtlich, %)", "s_hv")),
                 "Amtlich veröffentlichte Monatswerte: Arbeitslosenquote und HVPI-Veränderung zum Vorjahresmonat.",
                 "Grafik 6: Arbeitslosigkeit und Inflation – %",
                 ["Zeitraum", "Arbeitslosenquote", "Vollbeschäftigung (3 %)", "Inflation (HVPI)", "EZB-Inflationsziel (2 %)"], al_rows,
                 "Ursprungswerte, 13 Monate; Referenzlinien 3 % und 2 %.", [3, 4, 5]),
            ]
        else:
            chart_settings = [
                (1, "GDP: Production", "bip_entstehung",
                 (("Real GDP", "bip_r"), ("Manufacturing excl. construction", "pg"), ("Construction", "bau"), ("Trade, transport, hospitality", "hvg")),
                 "Official unadjusted national accounts values for period t and the comparison year (annual t-1, quarterly t-4).",
                 "Chart 1: GDP: Production – year-on-year change in %",
                 ["Period", "Real GDP", "Manufacturing excl. construction", "Construction", "Trade, transport, hospitality"], bip_rows,
                 "Annual data and year-on-year quarters; rates calculated from the official values above.", [0, 1, 5]),
                (2, "GDP: Expenditure", "bip_verwendung",
                 (("Nominal GDP", "bip_n"), ("Household consumption", "kp"), ("Government consumption", "kph"), ("Machinery and equipment", "aus"), ("Construction investment", "binv"), ("Exports", "exp"), ("Imports", "imp")),
                 "Official unadjusted national accounts values: nominal GDP at current prices, components price-adjusted.",
                 "Chart 2: GDP: Expenditure – year-on-year change in %",
                 ["Period", "Nominal GDP", "Household consumption", "Government consumption", "Machinery and equipment", "Construction investment", "Exports", "Imports"], bip_exp_rows,
                 "Nominal GDP at current prices, components price-adjusted; rates calculated from the official values above.", [1, 5]),
                (3, "New orders", "auftragseingaenge",
                 (("Manufacturing: Total", "s_ai"), ("Manufacturing: Domestic", "s_ai_inland"), ("Manufacturing: Foreign", "s_ai_foreign"), ("Main construction industry: Total", "s_ab")),
                 "Official calendar-adjusted volume indices for month t and the same month a year earlier.",
                 "Chart 3: New orders – year-on-year change in %",
                 ["Period", "Manufacturing: Total", "Manufacturing: Domestic", "Manufacturing: Foreign", "Main construction industry: Total"], ae_rows,
                 "Calendar-adjusted volume indices, 13 months.", [5]),
                (4, "Production & retail sales", "produktion_einzelhandel",
                 (("Industrial production", "s_pi"), ("Construction output", "s_pb"), ("Retail sales excl. motor vehicles", "s_eh")),
                 "Official real, calendar-adjusted indices for month t and the same month a year earlier.",
                 "Chart 4: Production & retail sales – year-on-year change in %",
                 ["Period", "Industrial production", "Construction output", "Retail sales excl. motor vehicles"], pe_rows,
                 "Real, calendar-adjusted, 13 months.", [5]),
                (5, "Current account balance", "leistungsbilanz",
                 (("Balance as reported (EUR mn)", "s_lb_mio"), ("Balance in chart (EUR bn)", "s_lb")),
                 "Official unadjusted Bundesbank value (EUR million) and conversion by a factor of 0.001 into EUR billion.",
                 "Chart 5: Current account balance – bn €",
                 ["Period", "Current account balance (bn €)"], lb_rows,
                 "Monthly unadjusted data from the Deutsche Bundesbank, 13 months.", [2, 5]),
                (6, "Unemployment and inflation", "arbeitslosigkeit_inflation",
                 (("Unemployment rate (official, %)", "s_al"), ("HICP inflation (official, %)", "s_hv")),
                 "Official monthly values published by Destatis: unemployment rate and HICP change on the same month a year earlier.",
                 "Chart 6: Unemployment and inflation – %",
                 ["Period", "Unemployment rate", "Full employment (3%)", "Inflation (HICP)", "ECB inflation target (2%)"], al_rows,
                 "Unadjusted data, 13 months; reference lines 3% and 2%.", [3, 4, 5]),
            ]
        for number, name, raw_key, raw_series_specs, raw_note, result_title, result_headers, result_rows, result_note, detail_indices in chart_settings:
            raw_entry = raw_data[raw_key]
            raw_series = [
                (label, raw_entry["values"][key][0], raw_entry["values"][key][1])
                for label, key in raw_series_specs
            ]
            raw_headers = ["Zeitraum" if lang == "de" else "Period"]
            for label, _, reference in raw_series:
                raw_headers.append(label)
                if reference is not None:
                    raw_headers.append(label + (" (Vorjahr)" if lang == "de" else " (previous-period value)"))
            raw_start = row + 3
            raw_rows = []
            for index, period in enumerate(raw_entry["periods"]):
                values = [excel_period(period, lang)]
                for _, current, reference in raw_series:
                    values.append(excel_number(current[index]))
                    if reference is not None:
                        values.append(excel_number(reference[index]))
                if number == 5 and values[1] is not None:
                    values[2] = f"=B{raw_start + index}*0.001"
                raw_rows.append(values)
            raw_title = (
                f"Grafik {number}: {name} – amtliche Ausgangswerte (Rohwerte/Indexstände)"
                if lang == "de" else
                f"Chart {number}: {name} – official source values (raw data/index levels)"
            )
            row = excel_formula_section(
                ws, row, raw_title, raw_headers, raw_rows,
                note=raw_note, number_format="0.00", lang=lang,
            )
            formula_result_rows = []
            raw_current_columns = []
            raw_previous_columns = []
            raw_column = 2
            for _, _, reference in raw_series:
                raw_current_columns.append(raw_column)
                raw_previous_columns.append(raw_column + 1 if reference is not None else None)
                raw_column += 2 if reference is not None else 1
            for index, values in enumerate(result_rows):
                values = list(values)
                raw_row = raw_start + index
                if number in (1, 2, 3, 4):
                    for j, (_, current, reference) in enumerate(raw_series):
                        current_value = excel_number(current[index]) if index < len(current) else None
                        reference_value = (
                            excel_number(reference[index])
                            if reference is not None and index < len(reference) else None
                        )
                        values[j + 1] = (
                            f"=({get_column_letter(raw_current_columns[j])}{raw_row}/"
                            f"{get_column_letter(raw_previous_columns[j])}{raw_row}-1)*100"
                            if current_value is not None
                            and reference_value is not None
                            and reference_value != 0
                            else None
                        )
                elif number == 5:
                    values[1] = f"=C{raw_row}"
                elif number == 6:
                    values[1] = f"={get_column_letter(raw_current_columns[0])}{raw_row}"
                    values[3] = f"={get_column_letter(raw_current_columns[1])}{raw_row}"
                formula_result_rows.append(values)
            row = excel_formula_section(
                ws, row, result_title, result_headers, formula_result_rows,
                note=result_note, lang=lang,
            )
            row = excel_detail_section(
                ws, row, number,
                [formula_label, overview[number - 1][3]],
                [detail[index] for index in detail_indices], lang,
            )
        row = excel_section(ws, row, "Bereinigungsstand" if is_de else "Adjustment status", adj_headers, adj, lang=lang)
        ws.column_dimensions["A"].width = 18
        for column in range(2, 9):
            ws.column_dimensions[chr(64 + column)].width = 32
        for column in range(9, 17):
            ws.column_dimensions[chr(64 + column)].width = 26
        ws.freeze_panes = "B5"

        from openpyxl.cell.cell import MergedCell
        for sheet in wb.worksheets:
            for r_idx in range(4, sheet.max_row + 1):
                if sheet.row_dimensions[r_idx].height is not None:
                    continue
                est_lines = 1
                for c_idx in range(1, sheet.max_column + 1):
                    c = sheet.cell(r_idx, c_idx)
                    if isinstance(c, MergedCell) or not isinstance(c.value, str) or c.value.startswith("="):
                        continue
                    col_w = sheet.column_dimensions[get_column_letter(c_idx)].width or 16
                    lines = sum(
                        max(1, (len(line) + int(col_w) - 1) // max(int(col_w), 1))
                        for line in c.value.splitlines()
                    )
                    est_lines = max(est_lines, lines)
                if est_lines > 1:
                    sheet.row_dimensions[r_idx].height = est_lines * 16 + 8

        out_path = ("static/downloads/dokumentation_6_grafiken_de.xlsx" if is_de
                    else "static/downloads/documentation_6_charts_en.xlsx")
        pp_excel_standardize_series_formats(wb, "de" if is_de else "en")
        ts_ws = wb["Zeitreihen (Daten)" if is_de else "Time Series (Data)"]
        ts_ws.column_dimensions["A"].width = 28
        prefixes = ("Grafik ", "Chart 1:", "Chart 2:", "Chart 3:", "Chart 4:", "Chart 5:", "Chart 6:")
        for r_idx in range(4, ts_ws.max_row + 1):
            val = str(ts_ws.cell(r_idx, 1).value or "")
            is_section = (
                val.startswith(prefixes)
                or (val in {"Bereinigungsstand", "Adjustment status"} and ts_ws.cell(r_idx, 2).value is None)
            )
            if is_section:
                cur_max = 1
                for rng in list(ts_ws.merged_cells.ranges):
                    if rng.min_row == r_idx and rng.min_col == 1:
                        cur_max = rng.max_col
                        if cur_max < 8:
                            ts_ws.unmerge_cells(str(rng))
                if cur_max < 8:
                    ts_ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=8)
                if val.endswith(("Berechnungsweise im Detail", "Calculation in detail")) or val in {"Bereinigungsstand", "Adjustment status"}:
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


def main(bip_only=False, cache=False):
    def fetch_destatis_table(table, startyear):
        if cache or bip_only:
            return load_destatis_cache(table)
        return get_destatis(table, startyear)

    def fetch_bip_table(table):
        return fetch_destatis_table(table, "2018")

    df_y1, df_q1 = fetch_bip_table("81000-0001"), fetch_bip_table("81000-0002")
    df_y1_br, df_q1_br = fetch_bip_table("81000-0013"), fetch_bip_table("81000-0014")
    df_y2, df_q2 = fetch_bip_table("81000-0019"), fetch_bip_table("81000-0020")

    yrs = tuple(str(year) for year in range(2019, 2026))
    qtrs = tuple(sorted(set(
        valid_times(df_q1, ["DG", "WERTORG", "VGR014", "VGRPKM"], r"^\d{4}-Q[1-4]$") +
        valid_times(df_q2, ["DG", "WERTORG", "VGR014", "VGRJPM"], r"^\d{4}-Q[1-4]$")
    ))[-5:])
    xl_bip, xi = yrs + ("",) + tuple(f"{q[-1]}. Q {q[2:4]}" for q in qtrs), np.arange(len(yrs) + 1 + len(qtrs))

    def get_bip_series(df_y, df_q, codes_y, codes_q, is_rate=False):
        vy = extract_by_codes(df_y, codes_y, yrs, is_rate=is_rate)
        vq = extract_by_codes(df_q, codes_q, qtrs, is_rate=is_rate)
        return np.array(vy + [np.nan] + vq, dtype=float)

    bip_r = get_bip_series(df_y1, df_q1, ["DG", "VGR014", "VGRPKM"], ["DG", "WERTORG", "VGR014", "VGRPKM"], is_rate=False)
    pg = get_bip_series(df_y1_br, df_q1_br, ["DG", "BWS001", "VGRPKM", "WZ08-B-18"], ["DG", "WERTORG", "BWS001", "VGRPKM", "WZ08-B-18"])
    bau = get_bip_series(df_y1_br, df_q1_br, ["DG", "BWS001", "VGRPKM", "WZ08-F"], ["DG", "WERTORG", "BWS001", "VGRPKM", "WZ08-F"])
    hvg = get_bip_series(df_y1_br, df_q1_br, ["DG", "BWS001", "VGRPKM", "WZ08-G-01"], ["DG", "WERTORG", "BWS001", "VGRPKM", "WZ08-G-01"])

    bip_n = get_bip_series(df_y2, df_q2, ["DG", "VGR014", "VGRJPM"], ["DG", "WERTORG", "VGR014", "VGRJPM"])
    kp = get_bip_series(df_y2, df_q2, ["DG", "VGR026", "VGRPKM"], ["DG", "WERTORG", "VGR026", "VGRPKM"])
    kph = get_bip_series(df_y2, df_q2, ["DG", "VGR015", "VGRPKM"], ["DG", "WERTORG", "VGR015", "VGRPKM"])
    aus = get_bip_series(df_y2, df_q2, ["DG", "VGR008", "VGRPKM"], ["DG", "WERTORG", "VGR008", "VGRPKM"])
    binv = get_bip_series(df_y2, df_q2, ["DG", "VGR009", "VGRPKM"], ["DG", "WERTORG", "VGR009", "VGRPKM"])
    exp = get_bip_series(df_y2, df_q2, ["DG", "EXP001", "VGRPKM"], ["DG", "WERTORG", "EXP001", "VGRPKM"])
    imp = get_bip_series(df_y2, df_q2, ["DG", "IMP001", "VGRPKM"], ["DG", "WERTORG", "IMP001", "VGRPKM"])

    table_indices = list(range(len(yrs))) + list(range(len(yrs) + 1, len(xl_bip)))
    table_periods = yrs + qtrs
    table_labels = yrs + tuple(f"{quarter[-1]}. Q {quarter[2:4]}" for quarter in qtrs)
    table_data = {
        f"{key}_table": np.array([series[index] for index in table_indices], dtype=float)
        for key, series in (
            ("bip_r", bip_r), ("pg", pg), ("bau", bau), ("hvg", hvg),
            ("bip_n", bip_n), ("kp", kp), ("kph", kph), ("aus", aus),
            ("binv", binv), ("exp", exp), ("imp", imp),
        )
    }

    def get_bip_raw(df_y, df_q, codes_y, codes_q):
        previous_years = [str(int(year) - 1) for year in yrs]
        previous_quarters = [f"{int(quarter[:4]) - 1}{quarter[4:]}" for quarter in qtrs]
        current = (
            extract_by_codes(df_y, codes_y, yrs, is_rate=True)
            + [np.nan]
            + extract_by_codes(df_q, codes_q, qtrs, is_rate=True)
        )
        previous = (
            extract_by_codes(df_y, codes_y, previous_years, is_rate=True)
            + [np.nan]
            + extract_by_codes(df_q, codes_q, previous_quarters, is_rate=True)
        )
        return (
            [current[index] for index in table_indices],
            [previous[index] for index in table_indices],
        )

    bip_raw = {
        "bip_entstehung": {
            "periods": table_periods,
            "values": {
                "bip_r": get_bip_raw(df_y1, df_q1, ["DG", "VGR014", "VGRPKM"], ["DG", "WERTORG", "VGR014", "VGRPKM"]),
                "pg": get_bip_raw(df_y1_br, df_q1_br, ["DG", "BWS001", "VGRPKM", "WZ08-B-18"], ["DG", "WERTORG", "BWS001", "VGRPKM", "WZ08-B-18"]),
                "bau": get_bip_raw(df_y1_br, df_q1_br, ["DG", "BWS001", "VGRPKM", "WZ08-F"], ["DG", "WERTORG", "BWS001", "VGRPKM", "WZ08-F"]),
                "hvg": get_bip_raw(df_y1_br, df_q1_br, ["DG", "BWS001", "VGRPKM", "WZ08-G-01"], ["DG", "WERTORG", "BWS001", "VGRPKM", "WZ08-G-01"]),
            },
        },
        "bip_verwendung": {
            "periods": table_periods,
            "values": {
                "bip_n": get_bip_raw(df_y2, df_q2, ["DG", "VGR014", "VGRJPM"], ["DG", "WERTORG", "VGR014", "VGRJPM"]),
                "kp": get_bip_raw(df_y2, df_q2, ["DG", "VGR026", "VGRPKM"], ["DG", "WERTORG", "VGR026", "VGRPKM"]),
                "kph": get_bip_raw(df_y2, df_q2, ["DG", "VGR015", "VGRPKM"], ["DG", "WERTORG", "VGR015", "VGRPKM"]),
                "aus": get_bip_raw(df_y2, df_q2, ["DG", "VGR008", "VGRPKM"], ["DG", "WERTORG", "VGR008", "VGRPKM"]),
                "binv": get_bip_raw(df_y2, df_q2, ["DG", "VGR009", "VGRPKM"], ["DG", "WERTORG", "VGR009", "VGRPKM"]),
                "exp": get_bip_raw(df_y2, df_q2, ["DG", "EXP001", "VGRPKM"], ["DG", "WERTORG", "EXP001", "VGRPKM"]),
                "imp": get_bip_raw(df_y2, df_q2, ["DG", "IMP001", "VGRPKM"], ["DG", "WERTORG", "IMP001", "VGRPKM"]),
            },
        },
    }
    data = {
        "xi": xi, "xl_bip": xl_bip,
        "bip_r": bip_r, "pg": pg, "bau": bau, "hvg": hvg,
        "bip_n": bip_n, "kp": kp, "kph": kph, "aus": aus,
        "binv": binv, "exp": exp, "imp": imp,
        "bip_table_labels": table_labels,
        "excel_raw": bip_raw,
        **table_data,
    }
    if bip_only:
        build_for_lang("de", data, bip_only=True)
        build_for_lang("en", data, bip_only=True)
        return

    df_ind_ae = fetch_destatis_table("42151-0004", "2024")
    df_bau_ae = fetch_destatis_table("44111-0009", "2024")
    ae_codes = {
        "s_ai": ["DG", "X13JDKB", "INSGESAMT", "WZ08-C", "AUF102"],
        "s_ai_inland": ["DG", "X13JDKB", "INLAND", "WZ08-C", "AUF102"],
        "s_ai_foreign": ["DG", "X13JDKB", "AUSLAND", "WZ08-C", "AUF102"],
        "s_ab": ["DG", "BTR-20UMTP", "BAUART", "X13JDKB", "AUF102"],
        "s_ab_building": ["DG", "BTR-20UMTP", "BAUART1", "X13JDKB", "AUF102"],
        "s_ab_civil": ["DG", "BTR-20UMTP", "BAUART2", "X13JDKB", "AUF102"],
    }
    ae_sources = {key: df_ind_ae if key.startswith("s_ai") else df_bau_ae for key in ae_codes}
    ae_per_series = {
        key: valid_times(ae_sources[key], codes, r"^\d{4}-\d{2}$")
        for key, codes in ae_codes.items()
    }
    ae_periods = {period for times in ae_per_series.values() for period in times}
    if len(ae_periods) < 13:
        raise RuntimeError(f"Auftragseingänge: 13 Monatswerte erwartet, gefunden: {len(ae_periods)}")

    df_prod = fetch_destatis_table("42153-0001", "2024")
    df_eh = fetch_destatis_table("45212-0005", "2024")
    retail_codes = ["DG", "REAL", "X13JDKB", "WZ08-47", "UMS103"]
    ind_prod_codes = resolve_prod_codes(
        df_prod, "ohne energie", ["DG", "X13JDKB", "WZ08-B-03", "PRO103"]
    )
    bau_prod_codes = resolve_prod_codes(
        df_prod, "baugewerbe", ["DG", "X13JDKB", "WZ08-F", "PRO103"], exclude_fragment="ohne"
    )
    ind_prod_variants = [ind_prod_codes, ["DG", "X13JDKB", "WZ08-B-03", "PRO103"], ["X13JDKB", "WZ08-B-03", "PRO103"]]
    bau_prod_variants = [bau_prod_codes, ["DG", "X13JDKB", "WZ08-F", "PRO103"], ["X13JDKB", "WZ08-F", "PRO103"]]
    retail_variants = [retail_codes, ["DG", "REAL", "X13JDKB", "WZ08-47", "UMS103"], ["DG", "REAL", "X13JDKB", "WZ08-47"], ["REAL", "X13JDKB", "WZ08-47", "UMS103"]]
    pe_periods = set(valid_times(df_prod, ind_prod_codes, r"^\d{4}-\d{2}$"))
    pe_periods.update(valid_times(df_prod, bau_prod_codes, r"^\d{4}-\d{2}$"))
    pe_periods.update(valid_times(df_eh, retail_codes, r"^\d{4}-\d{2}$"))
    for variant in ind_prod_variants + bau_prod_variants:
        pe_periods.update(valid_times(df_prod, variant, r"^\d{4}-\d{2}$"))
    for variant in retail_variants:
        pe_periods.update(valid_times(df_eh, variant, r"^\d{4}-\d{2}$"))
    if len(pe_periods) < 13:
        raise RuntimeError(f"Produktion/Einzelhandel: 13 Monatswerte erwartet, gefunden: {len(pe_periods)}")

    # Grafik 3 (Auftragseingänge): die aktuellste Reihe bestimmt den 13-Monats-Zeitraum.
    ae_anchor_keys = ("s_ai", "s_ai_inland", "s_ai_foreign", "s_ab")
    ae_ends = [ae_per_series[key][-1] for key in ae_anchor_keys if ae_per_series.get(key)]
    if not ae_ends:
        raise RuntimeError("Auftragseingänge: keine Monatswerte gefunden.")
    m_ae = monthly_window(max(ae_ends), 13)
    monthly_series = {
        key: pd.Series(extract_by_codes(ae_sources[key], codes, m_ae), index=m_ae, dtype=float)
        for key, codes in ae_codes.items()
    }

    # Grafik 4 (Produktion & Einzelhandel): die aktuellste Reihe bestimmt den
    # 13-Monats-Zeitraum; kürzere Reihen enden sauber bei ihrem letzten Monat.
    m_all = sorted(ae_periods | pe_periods)[-13:]
    prod_months = all_months(df_prod)
    eh_months = all_months(df_eh)
    s_pi_raw = pd.Series(extract_series_reliable(df_prod, ind_prod_variants, prod_months), index=prod_months, dtype=float)
    s_pb_raw = pd.Series(extract_series_reliable(df_prod, bau_prod_variants, prod_months), index=prod_months, dtype=float)
    s_eh_raw = pd.Series(extract_series_reliable(df_eh, retail_variants, eh_months), index=eh_months, dtype=float)
    pe_ends = [
        series.dropna().index[-1] for series in (s_pi_raw, s_pb_raw, s_eh_raw) if len(series.dropna())
    ]
    if not pe_ends:
        raise RuntimeError("Produktion/Einzelhandel: keine Monatswerte gefunden.")
    m_pe = monthly_window(max(pe_ends), 13)
    s_pi = s_pi_raw.reindex(m_pe)
    s_pb = s_pb_raw.reindex(m_pe)
    s_eh = s_eh_raw.reindex(m_pe)

    if cache:
        balance_traces = load_plotly_traces("static/dashboard/05_leistungsbilanz.html")
        labor_traces = load_plotly_traces("static/dashboard/06_arbeitslosigkeit_inflation.html")
        balance, unemployment, inflation = balance_traces[0], labor_traces[0], labor_traces[2]
        s_lb = pd.Series(balance["y"], index=balance["x"], dtype=float)
        s_al = pd.Series(unemployment["y"], index=unemployment["x"], dtype=float)
        s_hv = pd.Series(inflation["y"], index=inflation["x"], dtype=float)
        lb_periods = m_all[-len(s_lb):]
        al_periods = m_all[-len(s_al):]
    else:
        s_lb = get_bbk(["BBFBOPV.M.N.DE.W1.S1.S1.T.B.CA._Z._Z._Z.EUR._T._X.N.ALL"], 13, 0.001)

        df_al = fetch_destatis_table("13211-0002", "2018")
        if "2_variable_attribute_label" in df_al.columns:
            df_al = df_al[df_al["2_variable_attribute_label"].astype(str).str.strip() == "Insgesamt"].copy()
        df_hv = fetch_destatis_table("61121-0002", "2018")
        al_times = valid_times(df_al, ["ERW112"], r"^\d{4}-\d{2}$")
        hv_times = valid_times(df_hv, ["DG", "VRM002"], r"^\d{4}-\d{2}$")
        al_ends = [times[-1] for times in (al_times, hv_times) if times]
        if not al_ends:
            raise RuntimeError("Arbeitslosigkeit/Inflation: keine Monatswerte gefunden.")
        m_al_hv = monthly_window(max(al_ends), 13)
        s_al = pd.Series(extract_by_codes(df_al, ["ERW112"], m_al_hv, is_rate=True), index=m_al_hv)
        s_hv = pd.Series(extract_by_codes(df_hv, ["DG", "VRM002"], m_al_hv, is_rate=True), index=m_al_hv)
        lb_periods = list(s_lb.index)
        al_periods = list(s_al.index)

    ae_previous = [month_add(period, -12) for period in m_ae]
    pe_previous = [month_add(period, -12) for period in m_pe]
    ae_raw = {
        key: (
            extract_by_codes(ae_sources[key], ae_codes[key], m_ae, is_rate=True),
            extract_by_codes(ae_sources[key], ae_codes[key], ae_previous, is_rate=True),
        )
        for key in ("s_ai", "s_ai_inland", "s_ai_foreign", "s_ab")
    }
    pe_raw = {
        key: (
            extract_series_reliable(df, variants, m_pe, is_rate=True),
            extract_series_reliable(df, variants, pe_previous, is_rate=True),
        )
        for key, df, variants in (
            ("s_pi", df_prod, ind_prod_variants),
            ("s_pb", df_prod, bau_prod_variants),
            ("s_eh", df_eh, retail_variants),
        )
    }
    data["excel_raw"].update({
        "auftragseingaenge": {"periods": m_ae, "values": ae_raw},
        "produktion_einzelhandel": {"periods": m_pe, "values": pe_raw},
        "leistungsbilanz": {
            "periods": lb_periods,
            "values": {
                "s_lb_mio": ([float(value) * 1000.0 for value in s_lb.values], None),
                "s_lb": ([float(value) for value in s_lb.values], None),
            },
        },
        "arbeitslosigkeit_inflation": {
            "periods": al_periods,
            "values": {
                "s_al": ([float(value) for value in s_al.values], None),
                "s_hv": ([float(value) for value in s_hv.values], None),
            },
        },
    })
    data.update({
        **monthly_series, "s_pi": s_pi, "s_pb": s_pb, "s_eh": s_eh,
        "s_lb": s_lb, "s_al": s_al, "s_hv": s_hv,
        "month_periods": m_pe, "ae_periods": m_ae,
        "lb_periods": lb_periods, "al_periods": al_periods,
    })
    write_excel_documentation(data)
    build_for_lang("de", data, cache=cache); build_for_lang("en", data, cache=cache)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bip-only", action="store_true", help="Render GDP charts from local Destatis caches only")
    parser.add_argument("--cache", action="store_true", help="Use local CSV caches and existing Plotly data for charts 5 and 6")
    args = parser.parse_args()
    main(bip_only=args.bip_only, cache=args.cache)
