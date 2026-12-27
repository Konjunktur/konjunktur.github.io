#!/usr/bin/env python3
"""
Aktualisiert alle Grafiken (DE & EN, .png und .html) fuer die Unterrubrik:
"Umsatz insgesamt, Umsatz Inland, Umsatz Ausland und nach ausgewählten Warengruppen
des Verarbeitenden Gewerbes"
Datenbasis: Statistisches Bundesamt (Destatis GENESIS-Online), Tabelle 42111-0004
Merkmale: UMS002 (Umsatz), UMSN2 (Inlandsumsatz), UMSN3 (Auslandsumsatz)
Zeitraum: Januar 2019 bis aktuellster verfuegbarer Berichtsmonat, Werte in Mrd. Euro
sowie jeweils direkt darunter die Veraenderung gegenueber dem Vorjahresmonat in %.
"""

import os
import re
import io
import csv
import json
import sys
import time
import zipfile
from datetime import datetime

import numpy as np
import pandas as pd
import requests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import plotly.graph_objects as go
from chart_layout import (
    PNG_BOTTOM, RESPONSIVE_XAXIS_JS,
    compact_period_label, compact_period_labels, standard_time_tick_positions, mobile_tick_positions,
    fmt_num_1, add_png_footer, legend_kwargs,
)
from chart_template import save_standard_html, save_standard_png, save_standard_table_png
from excel_doc_utils import (
    Workbook, pp_excel_number, pp_excel_title, pp_excel_section,
    pp_excel_formula_section, pp_excel_month_label, pp_excel_standardize_series_formats,
    pp_excel_add_recession_methodology, pp_recession_sources, pp_excel_stand,
)


G_BASE = "https://www-genesis.destatis.de/genesisWS/rest/2020/data"
D_USER = os.environ.get("DESTATIS_USER", "").strip()
D_PASS = os.environ.get("DESTATIS_PASS", "").strip()

OUT_DIR = "static/umsatz-industrie"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_PATH = os.path.join(ROOT, "data", "cache", "industrie_umsatz_serien.csv")

# Offizielle WZ-2008-Abteilungen des Abschnitts C (Verarbeitendes Gewerbe: 10 bis 33)
WZ_C_DIVISIONS = [f"WZ08-{i:02d}" for i in range(10, 34)]

# SVR / Deutsche Bundesbank Rezessions- und Schwaechephasen ab 2019
SVR_PHASES = [
    ("2020-01", "2020-12"),
    ("2022-10", "2024-12"),
]

TEXTS = {
    "de": {
        "sfx": "",
        "comma": True,
        "date_fmt": "%d.%m.%Y",
        "m": ["Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"],
        "m_short": ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),
        "src": "Quelle: Statistisches Bundesamt (Destatis), eigene Berechnungen | Stand: ",
        "leg_svr": "Rezession/Schwäche (SVR/BBK)",
        "leg_bip": "Reales BIP < 0 % gg. Vj.",
        "g1_t": "Verarbeitendes Gewerbe insgesamt: Umsatz, Inlandsumsatz und Auslandsumsatz",
        "g1_sub": "Monatswerte (Januar 2019 bis {end_lbl}), in Mrd. € | Aktuell ({end_lbl}): Ausland {f_sh} %, Inland {d_sh} %",
        "g1_yoy_t": "Verarbeitendes Gewerbe insgesamt: Veränderung gegenüber Vorjahresmonat",
        "g1_yoy_sub": "Monatswerte (Januar 2019 bis {end_lbl}), Veränderung gegenüber dem Vorjahresmonat in %",
        "g1_l": ["Umsatz insgesamt", "Inlandsumsatz", "Auslandsumsatz"],
        "g2_t": "Kraftwagen und Kraftwagenteile (WZ 29): Umsatz, Inlandsumsatz und Auslandsumsatz",
        "g2_sub": "Monatswerte (Januar 2019 bis {end_lbl}), in Mrd. € | Aktuell ({end_lbl}): Ausland {f_sh} %, Inland {d_sh} %",
        "g2_yoy_t": "Kraftwagen und Kraftwagenteile (WZ 29): Veränderung gegenüber Vorjahresmonat",
        "g2_yoy_sub": "Monatswerte (Januar 2019 bis {end_lbl}), Veränderung gegenüber dem Vorjahresmonat in %",
        "g2_l": ["Umsatz insgesamt", "Inlandsumsatz", "Auslandsumsatz"],
        "g3_t": "Metallerzeugung/-bearbeitung (WZ 24) vs. inkl. Metallerzeugnisse (WZ 24+25)",
        "g3_sub": "Monatswerte in Mrd. € | Aktuell ({end_lbl}): WZ 24 Ausl. {f1_sh} % / Inl. {d1_sh} % | WZ 24+25 Ausl. {f2_sh} % / Inl. {d2_sh} %",
        "g3_yoy_t": "Metallerzeugung/-bearbeitung (WZ 24) vs. inkl. Metallerzeugnisse (WZ 24+25), gg. Vj.",
        "g3_yoy_sub": "Monatswerte (Januar 2019 bis {end_lbl}), Veränderung gegenüber dem Vorjahresmonat in %",
        "g3_l": [
            "Umsatz gesamt (WZ 24)",
            "Inlandsumsatz (WZ 24)",
            "Auslandsumsatz (WZ 24)",
            "Umsatz gesamt (WZ 24+25)",
            "Inlandsumsatz (WZ 24+25)",
            "Auslandsumsatz (WZ 24+25)",
        ],
        "g4_t": "Chemische Erzeugnisse (WZ 20) vs. Chemie inkl. Pharmazeutika (WZ 20+21)",
        "g4_sub": "Monatswerte in Mrd. € | Aktuell ({end_lbl}): WZ 20 Ausl. {f1_sh} % / Inl. {d1_sh} % | WZ 20+21 Ausl. {f2_sh} % / Inl. {d2_sh} %",
        "g4_yoy_t": "Chemische Erzeugnisse (WZ 20) vs. Chemie inkl. Pharmazeutika (WZ 20+21), gg. Vj.",
        "g4_yoy_sub": "Monatswerte (Januar 2019 bis {end_lbl}), Veränderung gegenüber dem Vorjahresmonat in %",
        "g4_l": [
            "Umsatz gesamt (WZ 20)",
            "Inlandsumsatz (WZ 20)",
            "Auslandsumsatz (WZ 20)",
            "Umsatz gesamt (WZ 20+21)",
            "Inlandsumsatz (WZ 20+21)",
            "Auslandsumsatz (WZ 20+21)",
        ],
    },
    "en": {
        "sfx": "_en",
        "comma": False,
        "date_fmt": "%Y-%m-%d",
        "m": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "m_short": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
        "src": "Source: Federal Statistical Office (Destatis), own calculations | As of: ",
        "leg_svr": "Recession/Weakness (GCEE/BBK)",
        "leg_bip": "Real GDP < 0% YoY",
        "g1_t": "Manufacturing Total: Total, Domestic and Foreign Turnover",
        "g1_sub": "Monthly values (January 2019 to {end_lbl}), in EUR bn | Latest ({end_lbl}): Foreign {f_sh}%, Domestic {d_sh}%",
        "g1_yoy_t": "Manufacturing Total: Year-on-Year Change",
        "g1_yoy_sub": "Monthly values (January 2019 to {end_lbl}), year-on-year change in %",
        "g1_l": ["Total turnover", "Domestic turnover", "Foreign turnover"],
        "g2_t": "Motor Vehicles, Trailers and Semi-Trailers (WZ 29): Total, Domestic and Foreign Turnover",
        "g2_sub": "Monthly values (January 2019 to {end_lbl}), in EUR bn | Latest ({end_lbl}): Foreign {f_sh}%, Domestic {d_sh}%",
        "g2_yoy_t": "Motor Vehicles, Trailers and Semi-Trailers (WZ 29): Year-on-Year Change",
        "g2_yoy_sub": "Monthly values (January 2019 to {end_lbl}), year-on-year change in %",
        "g2_l": ["Total turnover", "Domestic turnover", "Foreign turnover"],
        "g3_t": "Basic Metals (WZ 24) vs. Basic Metals incl. Fabricated Metal Products (WZ 24+25)",
        "g3_sub": "Monthly values in EUR bn | Latest ({end_lbl}): WZ 24 For. {f1_sh}% / Dom. {d1_sh}% | WZ 24+25 For. {f2_sh}% / Dom. {d2_sh}%",
        "g3_yoy_t": "Basic Metals (WZ 24) vs. incl. Fabricated Metal Products (WZ 24+25), YoY Change",
        "g3_yoy_sub": "Monthly values (January 2019 to {end_lbl}), year-on-year change in %",
        "g3_l": [
            "Total turnover (WZ 24)",
            "Domestic turnover (WZ 24)",
            "Foreign turnover (WZ 24)",
            "Total turnover (WZ 24+25)",
            "Domestic turnover (WZ 24+25)",
            "Foreign turnover (WZ 24+25)",
        ],
        "g4_t": "Chemicals and Chemical Products (WZ 20) vs. Chemicals incl. Pharmaceuticals (WZ 20+21)",
        "g4_sub": "Monthly values in EUR bn | Latest ({end_lbl}): WZ 20 For. {f1_sh}% / Dom. {d1_sh}% | WZ 20+21 For. {f2_sh}% / Dom. {d2_sh}%",
        "g4_yoy_t": "Chemicals (WZ 20) vs. Chemicals incl. Pharmaceuticals (WZ 20+21), YoY Change",
        "g4_yoy_sub": "Monthly values (January 2019 to {end_lbl}), year-on-year change in %",
        "g4_l": [
            "Total turnover (WZ 20)",
            "Domestic turnover (WZ 20)",
            "Foreign turnover (WZ 20)",
            "Total turnover (WZ 20+21)",
            "Domestic turnover (WZ 20+21)",
            "Foreign turnover (WZ 20+21)",
        ],
    },
}


def fmt_num(val, use_comma=True, dec=1):
    return fmt_num_1(val, use_comma)


def fmt_signed(val, use_comma=True, dec=1):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    v = float(val)
    s = f"{v:+.{dec}f}"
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
    return compact_period_labels(months, "de" if m_short[2] == "Mrz" else "en")


def draw_compact_month_ticks(ax, months, m_short):
    ticks = standard_time_tick_positions(months)
    ax.set_xticks(ticks)
    ax.set_xticklabels(compact_period_labels([months[i] for i in ticks], "de" if m_short[2] == "Mrz" else "en"), rotation=0, ha="center")


def ym_label(ym, lang="de"):
    return compact_period_label(ym, lang)


def normalize_wz(code_str):
    s = str(code_str).strip().upper()
    m = re.match(r"^WZ08-0*(\d+)$", s)
    if m:
        num = int(m.group(1))
        return f"WZ08-{num:02d}"
    return s


def _destatis_ffcsv(table, startyear="2018", extra_params=None):
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER / DESTATIS_PASS fehlen in den Environment-Variablen.")
    headers = {
        "username": D_USER,
        "password": D_PASS,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    data = {
        "name": table,
        "area": "all",
        "compress": "false",
        "format": "ffcsv",
        "language": "de",
        "startyear": startyear,
    }
    if extra_params:
        data.update(extra_params)

    def _unpack(resp):
        if resp.content[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                csv_name = next(n for n in zf.namelist() if n.endswith(".csv"))
                return zf.read(csv_name).decode("utf-8", errors="replace")
        return resp.text

    r = requests.post(f"{G_BASE}/tablefile", headers=headers, data=data, timeout=90)
    raw = _unpack(r)
    if raw.lstrip().startswith("{"):
        rj = requests.post(f"{G_BASE}/tablefile", headers=headers, data={**data, "job": "true"}, timeout=90)
        status_txt = str(json.loads(rj.text).get("Status", {}).get("Content", ""))
        m = re.search(r"([0-9A-Z\-]+_[0-9]+)", status_txt)
        if not m:
            raise RuntimeError(f"Destatis Job-ID nicht gefunden fuer {table}: {status_txt[:200]}")
        job_id = m.group(1)
        raw = ""
        for _ in range(36):
            time.sleep(2.5)
            resp_res = requests.post(
                f"{G_BASE}/resultfile",
                headers=headers,
                data={"name": job_id, "area": "all", "compress": "false", "language": "de"},
                timeout=90,
            )
            txt = _unpack(resp_res)
            if not txt.lstrip().startswith("{"):
                raw = txt
                break
        if not raw:
            raise RuntimeError(f"Destatis Job-Timeout fuer {table} ({job_id})")

    rows = [row for row in csv.reader(io.StringIO(raw), delimiter=";", quotechar='"') if len(row) >= 5]
    if len(rows) < 3:
        return pd.DataFrame()
    hdr = [str(h).strip() for h in rows.pop(0)]
    df = pd.DataFrame([row[:len(hdr)] for row in rows if len(row) >= len(hdr)], columns=hdr)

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

    df["ZEIT"] = zeit_s
    df["WERT"] = df[v_col]
    return df


def load_destatis_turnover():
    # Abruf ab 2018, damit auch ab Januar 2019 direkt die Veraenderung gg. Vorjahresmonat vorliegt
    df = _destatis_ffcsv("42111-0004", startyear="2018")
    if df.empty:
        raise RuntimeError("Destatis Tabelle 42111-0004 lieferte keine Daten.")

    wz_col = None
    for c in df.columns:
        if c.endswith("_code") and c not in {"statistics_code", "time_code", "value_variable_code"}:
            vals_sample = df[c].dropna().astype(str).str.strip().head(200)
            if vals_sample.str.startswith("WZ08-").any():
                wz_col = c
                break
    if wz_col is None:
        for c in df.columns:
            vals_sample = df[c].dropna().astype(str).str.strip().head(200)
            if vals_sample.str.startswith("WZ08-").any():
                wz_col = c
                break
    if wz_col is None:
        raise RuntimeError(f"WZ08-Spalte in 42111-0004 nicht gefunden. Spalten: {list(df.columns)}")

    df["WZ"] = df[wz_col].apply(normalize_wz)
    df = df[df["ZEIT"].astype(str).str.match(r"^20\d{2}-\d{2}$")].copy()
    df = df[df["ZEIT"] >= "2018-01"].copy()
    df["NUM"] = pd.to_numeric(df["WERT"].astype(str).str.replace(",", "."), errors="coerce")
    df = df.dropna(subset=["NUM"]).copy()

    v_code_col = "value_variable_code" if "value_variable_code" in df.columns else None
    v_lbl_col = "value_variable_label" if "value_variable_label" in df.columns else None

    if v_code_col and v_lbl_col:
        pairs = sorted({f"{c}={l}" for c, l in zip(df[v_code_col].astype(str), df[v_lbl_col].astype(str))})
        print(f"[DESTATIS 42111-0004] Merkmale: {pairs}")

    avail_wz = sorted(df["WZ"].unique().tolist())
    print(f"[DESTATIS 42111-0004] WZ-Codes ({len(avail_wz)}): {avail_wz[:10]} ... {avail_wz[-5:]}")

    # Offizielle Destatis-Codes in 42111-0004:
    # UMS002 = Umsatz, UMSN2 = Inlandsumsatz, UMSN3 = Auslandsumsatz
    targets = {
        "tot": ("UMS002", "umsatz"),
        "dom": ("UMSN2", "inlandsumsatz"),
        "for": ("UMSN3", "auslandsumsatz"),
    }

    ums_map = {}
    for key, (code_exact, lbl_exact) in targets.items():
        sub = pd.DataFrame()
        if v_code_col:
            sub = df[df[v_code_col].astype(str).str.strip().str.upper() == code_exact].copy()
        if sub.empty and v_lbl_col:
            sub = df[df[v_lbl_col].astype(str).str.strip().str.lower() == lbl_exact].copy()
        if sub.empty:
            raise RuntimeError(f"Merkmal {code_exact} ({lbl_exact}) nicht in 42111-0004 gefunden.")

        unit_scale = 1e-6
        if "value_unit" in sub.columns:
            u_str = " ".join(sub["value_unit"].dropna().astype(str).unique()).lower()
            if "mill" in u_str:
                unit_scale = 1e-3
            elif "mrd" in u_str:
                unit_scale = 1.0

        piv = sub.pivot_table(index="ZEIT", columns="WZ", values="NUM", aggfunc="first").sort_index()
        ums_map[key] = piv * unit_scale

    return ums_map


def get_destatis_bip_q():
    try:
        df = _destatis_ffcsv("81000-0002", startyear="2018")
        if df.empty:
            return pd.Series(dtype=float)
        code_cols = [c for c in df.columns if c.endswith("_code") and c not in {"statistics_code", "time_code"}]
        df["_CODES"] = df.loc[:, code_cols].fillna("").astype(str).apply(
            lambda r: {x.strip() for x in r if x.strip()}, axis=1
        )
        req = {"WERTORG", "VGR014", "VGRPKM"}
        sub = df[df["_CODES"].apply(lambda s: req.issubset(s))].copy()
        if sub.empty:
            lbl_cols = [c for c in df.columns if "label" in c.lower()]
            lbl_txt = df.loc[:, lbl_cols].fillna("").astype(str).agg(" | ".join, axis=1).str.lower()
            mask = (
                lbl_txt.str.contains("originalwerte")
                & lbl_txt.str.contains("preisbereinigt")
                & lbl_txt.str.contains("bruttoinlandsprodukt")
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
    except Exception as exc:
        print(f"[WARN] BIP-Abruf 81000-0002 fehlgeschlagen: {exc}")
        return pd.Series(dtype=float)


def compute_yoy_series(s_full):
    yoy = {}
    for ym, vc in s_full.items():
        if ym < "2019-01":
            continue
        prev_ym = f"{int(ym[:4]) - 1}{ym[4:]}"
        vp = s_full.get(prev_ym, np.nan)
        if not np.isnan(vp) and vp != 0:
            yoy[ym] = (vc / vp - 1.0) * 100.0
    return pd.Series(yoy).sort_index()


def extract_turnover_series(ums_map, wz_list):
    out = {}
    for key in ("tot", "dom", "for"):
        piv = ums_map[key]
        missing = [w for w in wz_list if w not in piv.columns]
        if missing:
            raise KeyError(f"Fehlende WZ-Codes {missing} in {key}. Verfuegbare: {sorted(piv.columns.tolist())}")
        s_full = piv[wz_list].sum(axis=1, min_count=len(wz_list)).dropna()
        out[f"{key}_full"] = s_full
        out[key] = s_full[s_full.index >= "2019-01"]
        out[f"{key}_yoy"] = compute_yoy_series(s_full)

    common_idx = out["tot"].index.intersection(out["dom"].index).intersection(out["for"].index).sort_values()
    for key in ("tot", "dom", "for"):
        out[key] = out[key].loc[common_idx]
        out[f"{key}_yoy"] = out[f"{key}_yoy"].reindex(common_idx)

    last_ym = common_idx[-1]
    t_last = float(out["tot"].loc[last_ym])
    d_last = float(out["dom"].loc[last_ym])
    f_last = float(out["for"].loc[last_ym])
    if t_last > 0:
        out["dom_share"] = d_last / t_last * 100.0
        out["for_share"] = f_last / t_last * 100.0
    else:
        out["dom_share"] = 0.0
        out["for_share"] = 0.0
    out["last_ym"] = last_ym
    return out


def load_cached_series():
    if not os.path.isfile(CACHE_PATH):
        raise FileNotFoundError(f"Umsatz-Cache fehlt: {CACHE_PATH}")
    df = pd.read_csv(CACHE_PATH, sep=";")
    out = {}
    for (key, series), group in df.groupby(["key", "series"], sort=False):
        out[(key, series)] = pd.Series(
            group["value"].astype(float).values,
            index=group["YM"].astype(str).values,
            dtype=float,
        ).sort_index()
    return out


def load_cached_bip_q():
    path = os.path.join(ROOT, "data", "cache", "81000-0002.csv")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"BIP-Cache fehlt: {path}")
    df = pd.read_csv(path, sep=";", dtype=str, keep_default_na=False)
    req = {"WERTORG", "VGR014", "VGRPKM"}
    code_cols = [c for c in df.columns if c.endswith("_code") and c not in {"statistics_code", "time_code"}]
    df["_CODES"] = df.loc[:, code_cols].fillna("").astype(str).apply(
        lambda r: {x.strip() for x in r if x.strip()}, axis=1
    )
    sub = df[df["_CODES"].apply(lambda s: req.issubset(s))].copy()
    sub["V"] = pd.to_numeric(sub["WERT"].astype(str).str.replace(",", "."), errors="coerce")
    sub = sub.dropna(subset=["V"]).drop_duplicates(subset=["ZEIT"], keep="first").sort_values("ZEIT")
    idx = dict(zip(sub["ZEIT"].astype(str).str.strip(), sub["V"]))
    out = {}
    for z, vc in idx.items():
        if "-Q" not in z:
            continue
        prev_z = f"{int(z[:4]) - 1}{z[4:]}"
        vp = idx.get(prev_z, np.nan)
        if not np.isnan(vp) and vp != 0:
            out[z] = (vc / vp - 1.0) * 100.0
    return pd.Series(out).sort_index()


def build_series_from_cache(cached, key):
    full = {name: cached[(key, name)] for name in ("tot", "dom", "for")}
    out = {}
    for name in ("tot", "dom", "for"):
        series = full[name]
        out[f"{name}_full"] = series
        out[name] = series[series.index >= "2019-01"]
        out[f"{name}_yoy"] = compute_yoy_series(series)
    common_idx = out["tot"].index.intersection(out["dom"].index).intersection(out["for"].index).sort_values()
    for name in ("tot", "dom", "for"):
        out[name] = out[name].loc[common_idx]
        out[f"{name}_yoy"] = out[f"{name}_yoy"].reindex(common_idx)
    last_ym = common_idx[-1]
    t_last = float(out["tot"].loc[last_ym])
    d_last = float(out["dom"].loc[last_ym])
    f_last = float(out["for"].loc[last_ym])
    out["dom_share"] = d_last / t_last * 100.0 if t_last > 0 else 0.0
    out["for_share"] = f_last / t_last * 100.0 if t_last > 0 else 0.0
    out["last_ym"] = last_ym
    return out


def get_bip_neg_intervals(months, bip_q):
    q_months = {"Q1": ("01", "02", "03"), "Q2": ("04", "05", "06"), "Q3": ("07", "08", "09"), "Q4": ("10", "11", "12")}
    neg_set = set()
    for qk, val in bip_q.items():
        if val < 0 and "-Q" in qk:
            yr = qk[:4]
            qp = qk[-2:]
            for mm in q_months.get(qp, ()):
                neg_set.add(f"{yr}-{mm}")

    intervals = []
    start_m = None
    prev_m = None
    for ym in months:
        if ym in neg_set:
            if start_m is None:
                start_m = ym
            prev_m = ym
        else:
            if start_m is not None:
                intervals.append((start_m, prev_m))
                start_m = None
                prev_m = None
    if start_m is not None:
        intervals.append((start_m, prev_m))
    return intervals


def add_recession_shading_mpl(ax, months, bip_intervals, t):
    has_svr = False
    for s_ym, e_ym in SVR_PHASES:
        idxs = [i for i, ym in enumerate(months) if s_ym <= ym <= e_ym]
        if idxs:
            ax.axvspan(min(idxs) - 0.5, max(idxs) + 0.5, color="#CBD5E1", alpha=0.38, zorder=0)
            has_svr = True

    has_bip = False
    for s_ym, e_ym in bip_intervals:
        idxs = [i for i, ym in enumerate(months) if s_ym <= ym <= e_ym]
        if idxs:
            ax.axvspan(min(idxs) - 0.5, max(idxs) + 0.5, color="#93C5FD", alpha=0.30, zorder=0)
            has_bip = True

    patches = []
    if has_svr:
        patches.append(mpatches.Patch(color="#CBD5E1", alpha=0.55, label=t["leg_svr"]))
    if has_bip:
        patches.append(mpatches.Patch(color="#93C5FD", alpha=0.45, label=t["leg_bip"]))
    return patches


def add_recession_shading_plotly(fig_p, months, bip_intervals, t):
    shapes = []
    has_svr = False
    for s_ym, e_ym in SVR_PHASES:
        idxs = [i for i, ym in enumerate(months) if s_ym <= ym <= e_ym]
        if idxs:
            shapes.append(
                dict(
                    type="rect",
                    xref="x",
                    yref="paper",
                    x0=months[min(idxs)],
                    x1=months[max(idxs)],
                    y0=0,
                    y1=1,
                    fillcolor="rgba(203, 213, 225, 0.38)",
                    line=dict(width=0),
                    layer="below",
                )
            )
            has_svr = True

    has_bip = False
    for s_ym, e_ym in bip_intervals:
        idxs = [i for i, ym in enumerate(months) if s_ym <= ym <= e_ym]
        if idxs:
            shapes.append(
                dict(
                    type="rect",
                    xref="x",
                    yref="paper",
                    x0=months[min(idxs)],
                    x1=months[max(idxs)],
                    y0=0,
                    y1=1,
                    fillcolor="rgba(147, 197, 253, 0.30)",
                    line=dict(width=0),
                    layer="below",
                )
            )
            has_bip = True

    if shapes:
        fig_p.update_layout(shapes=shapes)
    if has_svr:
        fig_p.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(size=10, symbol="square", color="rgba(203, 213, 225, 0.85)"),
                name=t["leg_svr"],
                showlegend=True,
                hoverinfo="skip",
            )
        )
    if has_bip:
        fig_p.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(size=10, symbol="square", color="rgba(147, 197, 253, 0.75)"),
                name=t["leg_bip"],
                showlegend=True,
                hoverinfo="skip",
            )
        )


def style_mpl_ax(fig, ax, title, subtitle, ymin, ymax, ystep, zero_line=False, use_comma=True):
    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_yticks(np.arange(ymin, ymax + ystep * 0.5, ystep))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_axis(v, use_comma)))
    ax.tick_params(axis="y", colors="#475569", labelsize=8.5, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=7.8, rotation=90, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    if zero_line:
        ax.axhline(0, color="#64748B", linewidth=1.0, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")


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


def save_plotly_chart(fig_p, title_p, sub_p, src_text, now_str, fname_p, sfx, height_p=500, top_m=135, tozero=True, use_comma=True, y_ticks=None):
    source_text = re.sub(r"^(Quelle|Source):\s*", "", str(src_text).split(" | Stand: ")[0])
    fig_p.update_layout(
        title=dict(
            text=f"<b>{title_p}</b><br><span style='font-size:11.5px;color:#334155;font-weight:normal'>{sub_p}</span>",
            x=0.02,
            y=0.97,
            yanchor="top",
            font=dict(size=14.5, color="#0F172A", family="DejaVu Sans, sans-serif"),
        ),
        plot_bgcolor="#F8FAFC",
        paper_bgcolor="white",
        hovermode="x unified",
        dragmode=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(
            orientation="h",
            x=0.0,
            y=1.01,
            xanchor="left",
            yanchor="bottom",
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=10.0, color="#1E293B"),
        ),
        margin=dict(l=48, r=20, t=top_m, b=105),
        height=height_p,
        separators=",." if use_comma else ".,",
        annotations=[
            dict(
                text=f"{src_text}{now_str}",
                x=0.0,
                y=-0.27,
                xref="paper",
                yref="paper",
                showarrow=False,
                font=dict(size=9.8, color="#64748B"),
                xanchor="left",
                align="left",
            ),
            dict(
                text="T.H.",
                x=1.0,
                y=-0.27,
                xref="paper",
                yref="paper",
                showarrow=False,
                font=dict(size=10.2, color="#94A3B8"),
                xanchor="right",
                align="right",
            ),
        ],
    )
    all_x = list(fig_p.data[0].x) if fig_p.data and fig_p.data[0].x is not None else []
    m_short = TEXTS["de" if use_comma else "en"]["m_short"]
    t_pos = standard_time_tick_positions(all_x)
    t_vals = [all_x[i] for i in t_pos]
    m_vals = [all_x[i] for i in mobile_tick_positions(t_pos)]
    mobile_axis = {
        "xaxis.tickvals": m_vals,
        "xaxis.ticktext": compact_month_labels(m_vals, m_short),
        "xaxis.tickangle": 0,
        "xaxis.ticks": "outside",
        "xaxis.ticklen": 9,
        "xaxis.tickwidth": 0,
    }
    fig_p.update_xaxes(
        type="category",
        fixedrange=True,
        tickangle=-45,
        showgrid=False,
        linecolor="#94A3B8",
        tickmode="array",
        tickvals=t_vals,
        ticktext=compact_month_labels(t_vals, m_short),
        tickfont=dict(size=10.0, color="#475569"),
    )
    yaxis_kwargs = dict(
        fixedrange=True,
        gridcolor="#E2E8F0",
        zeroline=True,
        zerolinecolor="#64748B",
        zerolinewidth=1.1,
        tickfont=dict(size=10.0, color="#475569"),
    )
    if y_ticks is not None:
        ticks = np.asarray(y_ticks, dtype=float)
        yaxis_kwargs["tickmode"] = "array"
        yaxis_kwargs["tickvals"] = ticks
        yaxis_kwargs["ticktext"] = [fmt_axis(v, use_comma) for v in ticks]
    if tozero:
        yaxis_kwargs["rangemode"] = "tozero"
    fig_p.update_yaxes(**yaxis_kwargs)
    out_path = f"{OUT_DIR}/{fname_p}{sfx}.html"
    save_standard_html(fig_p, out_path, title_p, sub_p, source_text, now_str)


def calc_yoy_bounds(series_list, step=10):
    vals = []
    for s in series_list:
        arr = np.asarray(s, dtype=float)
        arr = arr[~np.isnan(arr)]
        if arr.size > 0:
            vals.extend([float(arr.min()), float(arr.max())])
    if not vals:
        return -20, 20, step
    vmin = min(vals)
    vmax = max(vals)
    ymin = int(np.floor(min(vmin, -step) / step) * step)
    ymax = int(np.ceil(max(vmax, step) / step) * step)
    return ymin, ymax, step


def save_period_table(lang, fname, title, subtitle, source_text, months, rows):
    t = TEXTS[lang]
    periods = months[-13:]
    labels = list(periods)
    table = pd.DataFrame(
        [
            [fmt_num(values[-len(periods) + index], t["comma"], 1) for index in range(len(periods))]
            for _, values in rows
        ],
        columns=labels,
    )
    table.insert(0, "Kennzahl" if lang == "de" else "Measure", [label for label, _ in rows])
    save_standard_table_png(
        table,
        f"{OUT_DIR}/{fname}_tabelle{t['sfx']}.png",
        title,
        subtitle,
        re.sub(r"^(Quelle|Source):\s*", "", t["src"].split(" | Stand: ")[0]),
        datetime.now().strftime(t["date_fmt"]),
    )


def build_single_sector_chart(lang, fname, title_key, sub_key, labels_key, data_dict, bip_intervals, ymax, ystep):
    t = TEXTS[lang]
    use_c = t["comma"]
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Federal Statistical Office | Business-cycle shading: GCEE/BBK/Destatis"
    months = list(data_dict["tot"].index)
    x = np.arange(len(months))
    y_tot = [float(data_dict["tot"].loc[ym]) for ym in months]
    y_dom = [float(data_dict["dom"].loc[ym]) for ym in months]
    y_for = [float(data_dict["for"].loc[ym]) for ym in months]

    end_lbl = ym_label(data_dict["last_ym"], lang)
    f_sh = fmt_num(data_dict["for_share"], use_c, 1)
    d_sh = fmt_num(data_dict["dom_share"], use_c, 1)
    subtitle = t[sub_key].format(end_lbl=end_lbl, f_sh=f_sh, d_sh=d_sh)
    l_tot, l_dom, l_for = t[labels_key]

    fig, ax = plt.subplots(figsize=(8.2, 5.5), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.08, right=0.96, top=0.77, bottom=PNG_BOTTOM)
    style_mpl_ax(fig, ax, t[title_key], subtitle, 0, ymax, ystep, zero_line=False, use_comma=use_c)
    shade_patches = add_recession_shading_mpl(ax, months, bip_intervals, t)

    p1 = ax.plot(x, y_tot, color="#1B3A6B", lw=2.3, label=l_tot, zorder=4)
    p2 = ax.plot(x, y_dom, color="#059669", lw=2.0, label=l_dom, zorder=3)
    p3 = ax.plot(x, y_for, color="#D97706", lw=2.0, label=l_for, zorder=3)

    draw_compact_month_ticks(ax, months, t["m_short"])
    handles = p1 + p2 + p3 + shade_patches
    save_standard_png(
        fig, f"{OUT_DIR}/{fname}{t['sfx']}.png",
        t[title_key], subtitle, source_text, now_str,
        handles=handles, legend={"ncol": 3, "fontsize": 7.4},
        left=0.08, right=0.96,
    )
    save_period_table(
        lang, fname, t[title_key], subtitle, source_text, months,
        [(l_tot, y_tot), (l_dom, y_dom), (l_for, y_for)],
    )
    plt.close()

    fmt_arr = lambda seq: [fmt_num(v, use_c, 1) for v in seq]
    unit_h = "Mrd. €" if use_c else "EUR bn"
    fp = go.Figure()
    fp.add_trace(
        go.Scatter(
            x=months,
            y=list(y_tot),
            customdata=fmt_arr(y_tot),
            name=l_tot,
            mode="lines",
            line=dict(color="#1B3A6B", width=2.3),
            hovertemplate=f"{l_tot}: <b>%{{customdata}} {unit_h}</b><extra></extra>",
        )
    )
    fp.add_trace(
        go.Scatter(
            x=months,
            y=list(y_dom),
            customdata=fmt_arr(y_dom),
            name=l_dom,
            mode="lines",
            line=dict(color="#059669", width=2.0),
            hovertemplate=f"{l_dom}: <b>%{{customdata}} {unit_h}</b><extra></extra>",
        )
    )
    fp.add_trace(
        go.Scatter(
            x=months,
            y=list(y_for),
            customdata=fmt_arr(y_for),
            name=l_for,
            mode="lines",
            line=dict(color="#D97706", width=2.0),
            hovertemplate=f"{l_for}: <b>%{{customdata}} {unit_h}</b><extra></extra>",
        )
    )
    add_recession_shading_plotly(fp, months, bip_intervals, t)
    save_plotly_chart(fp, t[title_key], subtitle, t["src"], now_str, fname, t["sfx"], height_p=490, top_m=130, tozero=True, use_comma=use_c, y_ticks=np.arange(0, ymax + ystep * 0.5, ystep))


def build_single_sector_yoy_chart(lang, fname, title_key, sub_key, labels_key, data_dict, bip_intervals, step=10):
    t = TEXTS[lang]
    use_c = t["comma"]
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Federal Statistical Office | Business-cycle shading: GCEE/BBK/Destatis"
    months = list(data_dict["tot_yoy"].index)
    x = np.arange(len(months))
    y_tot = [float(data_dict["tot_yoy"].loc[ym]) for ym in months]
    y_dom = [float(data_dict["dom_yoy"].loc[ym]) for ym in months]
    y_for = [float(data_dict["for_yoy"].loc[ym]) for ym in months]

    ymin, ymax, ystep = calc_yoy_bounds([y_tot, y_dom, y_for], step=step)
    end_lbl = ym_label(data_dict["last_ym"], lang)
    subtitle = t[sub_key].format(end_lbl=end_lbl)
    l_tot, l_dom, l_for = t[labels_key]

    fig, ax = plt.subplots(figsize=(8.2, 5.5), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.08, right=0.96, top=0.77, bottom=PNG_BOTTOM)
    style_mpl_ax(fig, ax, t[title_key], subtitle, ymin, ymax, ystep, zero_line=True, use_comma=use_c)
    shade_patches = add_recession_shading_mpl(ax, months, bip_intervals, t)

    p1 = ax.plot(x, y_tot, color="#1B3A6B", lw=2.3, label=l_tot, zorder=4)
    p2 = ax.plot(x, y_dom, color="#059669", lw=2.0, label=l_dom, zorder=3)
    p3 = ax.plot(x, y_for, color="#D97706", lw=2.0, label=l_for, zorder=3)

    draw_compact_month_ticks(ax, months, t["m_short"])
    handles = p1 + p2 + p3 + shade_patches
    save_standard_png(
        fig, f"{OUT_DIR}/{fname}{t['sfx']}.png",
        t[title_key], subtitle, source_text, now_str,
        handles=handles, legend={"ncol": 3, "fontsize": 7.4},
        left=0.08, right=0.96,
    )
    save_period_table(
        lang, fname, t[title_key], subtitle, source_text, months,
        [(l_tot, y_tot), (l_dom, y_dom), (l_for, y_for)],
    )
    plt.close()

    fmt_arr = lambda seq: [fmt_signed(v, use_c, 1) for v in seq]
    fp = go.Figure()
    fp.add_trace(
        go.Scatter(
            x=months,
            y=[float(v) if not np.isnan(v) else None for v in y_tot],
            customdata=fmt_arr(y_tot),
            name=l_tot,
            mode="lines",
            line=dict(color="#1B3A6B", width=2.3),
            hovertemplate=f"{l_tot}: <b>%{{customdata}} %</b><extra></extra>",
        )
    )
    fp.add_trace(
        go.Scatter(
            x=months,
            y=[float(v) if not np.isnan(v) else None for v in y_dom],
            customdata=fmt_arr(y_dom),
            name=l_dom,
            mode="lines",
            line=dict(color="#059669", width=2.0),
            hovertemplate=f"{l_dom}: <b>%{{customdata}} %</b><extra></extra>",
        )
    )
    fp.add_trace(
        go.Scatter(
            x=months,
            y=[float(v) if not np.isnan(v) else None for v in y_for],
            customdata=fmt_arr(y_for),
            name=l_for,
            mode="lines",
            line=dict(color="#D97706", width=2.0),
            hovertemplate=f"{l_for}: <b>%{{customdata}} %</b><extra></extra>",
        )
    )
    add_recession_shading_plotly(fp, months, bip_intervals, t)
    save_plotly_chart(fp, t[title_key], subtitle, t["src"], now_str, fname, t["sfx"], height_p=490, top_m=130, tozero=False, use_comma=use_c, y_ticks=np.arange(ymin, ymax + ystep * 0.5, ystep))


def build_dual_sector_chart(lang, fname, title_key, sub_key, labels_key, d_narrow, d_broad, bip_intervals, ymax, ystep):
    t = TEXTS[lang]
    use_c = t["comma"]
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Federal Statistical Office | Business-cycle shading: GCEE/BBK/Destatis"
    months = list(d_narrow["tot"].index.intersection(d_broad["tot"].index).sort_values())
    x = np.arange(len(months))

    y1_tot = [float(d_narrow["tot"].loc[ym]) for ym in months]
    y1_dom = [float(d_narrow["dom"].loc[ym]) for ym in months]
    y1_for = [float(d_narrow["for"].loc[ym]) for ym in months]

    y2_tot = [float(d_broad["tot"].loc[ym]) for ym in months]
    y2_dom = [float(d_broad["dom"].loc[ym]) for ym in months]
    y2_for = [float(d_broad["for"].loc[ym]) for ym in months]

    end_lbl = ym_label(months[-1], lang)
    subtitle = t[sub_key].format(
        end_lbl=end_lbl,
        f1_sh=fmt_num(d_narrow["for_share"], use_c, 1),
        d1_sh=fmt_num(d_narrow["dom_share"], use_c, 1),
        f2_sh=fmt_num(d_broad["for_share"], use_c, 1),
        d2_sh=fmt_num(d_broad["dom_share"], use_c, 1),
    )
    l1_tot, l1_dom, l1_for, l2_tot, l2_dom, l2_for = t[labels_key]

    fig, ax = plt.subplots(figsize=(8.2, 5.7), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.08, right=0.96, top=0.73, bottom=PNG_BOTTOM)
    style_mpl_ax(fig, ax, t[title_key], subtitle, 0, ymax, ystep, zero_line=False, use_comma=use_c)
    shade_patches = add_recession_shading_mpl(ax, months, bip_intervals, t)

    p1 = ax.plot(x, y1_tot, color="#1B3A6B", lw=2.1, ls="--", label=l1_tot, zorder=4)
    p2 = ax.plot(x, y1_dom, color="#059669", lw=1.8, ls="--", label=l1_dom, zorder=3)
    p3 = ax.plot(x, y1_for, color="#D97706", lw=1.8, ls="--", label=l1_for, zorder=3)

    p4 = ax.plot(x, y2_tot, color="#1B3A6B", lw=2.3, ls="-", label=l2_tot, zorder=5)
    p5 = ax.plot(x, y2_dom, color="#059669", lw=2.0, ls="-", label=l2_dom, zorder=4)
    p6 = ax.plot(x, y2_for, color="#D97706", lw=2.0, ls="-", label=l2_for, zorder=4)

    draw_compact_month_ticks(ax, months, t["m_short"])
    handles = p1 + p2 + p3 + p4 + p5 + p6 + shade_patches
    save_standard_png(
        fig, f"{OUT_DIR}/{fname}{t['sfx']}.png",
        t[title_key], subtitle, source_text, now_str,
        handles=handles, legend={"ncol": 3, "fontsize": 6.9},
        left=0.08, right=0.96,
    )
    save_period_table(
        lang, fname, t[title_key], subtitle, source_text, months,
        [(l1_tot, y1_tot), (l1_dom, y1_dom), (l1_for, y1_for),
         (l2_tot, y2_tot), (l2_dom, y2_dom), (l2_for, y2_for)],
    )
    plt.close()

    fmt_arr = lambda seq: [fmt_num(v, use_c, 1) for v in seq]
    unit_h = "Mrd. €" if use_c else "EUR bn"
    fp = go.Figure()
    traces = [
        (y1_tot, l1_tot, "#1B3A6B", 2.0, "dash"),
        (y1_dom, l1_dom, "#059669", 1.8, "dash"),
        (y1_for, l1_for, "#D97706", 1.8, "dash"),
        (y2_tot, l2_tot, "#1B3A6B", 2.3, "solid"),
        (y2_dom, l2_dom, "#059669", 2.0, "solid"),
        (y2_for, l2_for, "#D97706", 2.0, "solid"),
    ]
    for y_seq, lbl, col, wid, dsh in traces:
        fp.add_trace(
            go.Scatter(
                x=months,
                y=list(y_seq),
                customdata=fmt_arr(y_seq),
                name=lbl,
                mode="lines",
                line=dict(color=col, width=wid, dash=dsh),
                hovertemplate=f"{lbl}: <b>%{{customdata}} {unit_h}</b><extra></extra>",
            )
        )
    add_recession_shading_plotly(fp, months, bip_intervals, t)
    save_plotly_chart(fp, t[title_key], subtitle, t["src"], now_str, fname, t["sfx"], height_p=525, top_m=155, tozero=True, use_comma=use_c, y_ticks=np.arange(0, ymax + ystep * 0.5, ystep))


def build_dual_sector_yoy_chart(lang, fname, title_key, sub_key, labels_key, d_narrow, d_broad, bip_intervals, step=10):
    t = TEXTS[lang]
    use_c = t["comma"]
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Federal Statistical Office | Business-cycle shading: GCEE/BBK/Destatis"
    months = list(d_narrow["tot_yoy"].index.intersection(d_broad["tot_yoy"].index).sort_values())
    x = np.arange(len(months))

    y1_tot = [float(d_narrow["tot_yoy"].loc[ym]) for ym in months]
    y1_dom = [float(d_narrow["dom_yoy"].loc[ym]) for ym in months]
    y1_for = [float(d_narrow["for_yoy"].loc[ym]) for ym in months]

    y2_tot = [float(d_broad["tot_yoy"].loc[ym]) for ym in months]
    y2_dom = [float(d_broad["dom_yoy"].loc[ym]) for ym in months]
    y2_for = [float(d_broad["for_yoy"].loc[ym]) for ym in months]

    ymin, ymax, ystep = calc_yoy_bounds([y1_tot, y1_dom, y1_for, y2_tot, y2_dom, y2_for], step=step)
    end_lbl = ym_label(months[-1], lang)
    subtitle = t[sub_key].format(end_lbl=end_lbl)
    l1_tot, l1_dom, l1_for, l2_tot, l2_dom, l2_for = t[labels_key]

    fig, ax = plt.subplots(figsize=(8.2, 5.7), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.08, right=0.96, top=0.73, bottom=PNG_BOTTOM)
    style_mpl_ax(fig, ax, t[title_key], subtitle, ymin, ymax, ystep, zero_line=True, use_comma=use_c)
    shade_patches = add_recession_shading_mpl(ax, months, bip_intervals, t)

    p1 = ax.plot(x, y1_tot, color="#1B3A6B", lw=2.1, ls="--", label=l1_tot, zorder=4)
    p2 = ax.plot(x, y1_dom, color="#059669", lw=1.8, ls="--", label=l1_dom, zorder=3)
    p3 = ax.plot(x, y1_for, color="#D97706", lw=1.8, ls="--", label=l1_for, zorder=3)

    p4 = ax.plot(x, y2_tot, color="#1B3A6B", lw=2.3, ls="-", label=l2_tot, zorder=5)
    p5 = ax.plot(x, y2_dom, color="#059669", lw=2.0, ls="-", label=l2_dom, zorder=4)
    p6 = ax.plot(x, y2_for, color="#D97706", lw=2.0, ls="-", label=l2_for, zorder=4)

    draw_compact_month_ticks(ax, months, t["m_short"])
    handles = p1 + p2 + p3 + p4 + p5 + p6 + shade_patches
    save_standard_png(
        fig, f"{OUT_DIR}/{fname}{t['sfx']}.png",
        t[title_key], subtitle, source_text, now_str,
        handles=handles, legend={"ncol": 3, "fontsize": 6.9},
        left=0.08, right=0.96,
    )
    save_period_table(
        lang, fname, t[title_key], subtitle, source_text, months,
        [(l1_tot, y1_tot), (l1_dom, y1_dom), (l1_for, y1_for),
         (l2_tot, y2_tot), (l2_dom, y2_dom), (l2_for, y2_for)],
    )
    plt.close()

    fmt_arr = lambda seq: [fmt_signed(v, use_c, 1) for v in seq]
    fp = go.Figure()
    traces = [
        (y1_tot, l1_tot, "#1B3A6B", 2.0, "dash"),
        (y1_dom, l1_dom, "#059669", 1.8, "dash"),
        (y1_for, l1_for, "#D97706", 1.8, "dash"),
        (y2_tot, l2_tot, "#1B3A6B", 2.3, "solid"),
        (y2_dom, l2_dom, "#059669", 2.0, "solid"),
        (y2_for, l2_for, "#D97706", 2.0, "solid"),
    ]
    for y_seq, lbl, col, wid, dsh in traces:
        fp.add_trace(
            go.Scatter(
                x=months,
                y=[float(v) if not np.isnan(v) else None for v in y_seq],
                customdata=fmt_arr(y_seq),
                name=lbl,
                mode="lines",
                line=dict(color=col, width=wid, dash=dsh),
                hovertemplate=f"{lbl}: <b>%{{customdata}} %</b><extra></extra>",
            )
        )
    add_recession_shading_plotly(fp, months, bip_intervals, t)
    save_plotly_chart(fp, t[title_key], subtitle, t["src"], now_str, fname, t["sfx"], height_p=525, top_m=155, tozero=False, use_comma=use_c, y_ticks=np.arange(ymin, ymax + ystep * 0.5, ystep))


def write_umsatz_documentation(series_by_key):
    os.makedirs(os.path.join(ROOT, "static", "downloads"), exist_ok=True)
    stand = pp_excel_stand()
    groups = [
        ("gesamt", None, "Verarbeitendes Gewerbe insgesamt (WZ08-C)", "Manufacturing total (WZ08-C)", False),
        ("autos", None, "Kraftwagen und Kraftwagenteile (WZ08-29)", "Motor vehicles, trailers and semi-trailers (WZ08-29)", False),
        ("stahl_24", "stahl_2425", "Metallerzeugung/-bearbeitung (WZ08-24) vs. inkl. Metallerzeugnisse (WZ08-24+25)",
         "Basic metals (WZ08-24) vs. incl. fabricated metal products (WZ08-24+25)", True),
        ("chemie_20", "chemie_2021", "Chemische Erzeugnisse (WZ08-20) vs. inkl. Pharmazeutika (WZ08-20+21)",
         "Chemicals (WZ08-20) vs. incl. pharmaceuticals (WZ08-20+21)", True),
    ]

    for lang in ("de", "en"):
        is_de = lang == "de"
        t = TEXTS[lang]
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Umsatz insgesamt, Inland, Ausland im Verarbeitenden Gewerbe"
            if is_de else
            "Methodology and data – Total, domestic and foreign turnover in manufacturing"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        pp_excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Umsatz insgesamt, Umsatz Inland, Umsatz Ausland im Verarbeitenden Gewerbe"
            if is_de else
            "Methodology and data documentation: Total, domestic and foreign turnover in manufacturing",
            ("Automatisch erzeugt aus scripts/update_industrie_umsatz.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Dezimaltrennzeichen: Komma (DE), z. B. 2,3 %; alle Werte sind numerisch und direkt nachrechenbar.")
            if is_de else
            ("Generated automatically from scripts/update_industrie_umsatz.py | Created: " + stand
             + " | Data as of: " + stand + " | Decimal separator: point (EN), e.g. 2.3%; all values are numeric and can be recalculated directly."),
            6, lang,
        )
        if is_de:
            overview_headers = ["Nr.", "Wirtschaftszweig", "Umsatzreihe", "Einheit", "Bereinigungsstand", "Aktualisierungsrhythmus"]
            level = "Umsatz insgesamt, Inlandsumsatz, Auslandsumsatz"
            yoy = "Veränderung gegenüber Vorjahresmonat: insgesamt, Inland, Ausland"
            level_name = "Niveau (Mrd. €)"
            yoy_name = "Veränderung ggü. Vj. (%)"
        else:
            overview_headers = ["No.", "Economic sector", "Turnover series", "Unit", "Adjustment status", "Update frequency"]
            level = "Total turnover, domestic turnover, foreign turnover"
            yoy = "Year-on-year change: total, domestic, foreign"
            level_name = "Level (bn EUR)"
            yoy_name = "Year-on-year change (%)"
        overview = []
        number = 1
        for key, _, de_name, en_name, _ in groups:
            sector = de_name if is_de else en_name
            overview.append([number, sector, level, level_name,
                             "Ursprungswerte, unbereinigt" if is_de else "Unadjusted, raw values",
                             "Monatlich" if is_de else "Monthly"])
            number += 1
            overview.append([number, sector, yoy, yoy_name,
                             "Ursprungswerte, unbereinigt" if is_de else "Unadjusted, raw values",
                             "Monatlich" if is_de else "Monthly"])
            number += 1
        pp_excel_section(
            ws, 4, "Übersicht der Wirtschaftszweige und Umsatzreihen" if is_de
            else "Overview of the economic sectors and turnover series",
            overview_headers, overview, lang, decimals=None,
        )
        for column, width in enumerate((7, 76, 64, 22, 34, 24), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        pp_excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Tabellennummern und Codes entsprechen scripts/update_industrie_umsatz.py. Abrufstand: " + stand)
            if is_de else
            ("All table numbers and codes correspond to scripts/update_industrie_umsatz.py. Retrieved: " + stand),
            6, lang,
        )
        source = "Statistisches Bundesamt (Destatis)" if is_de else "Federal Statistical Office (Destatis)"
        if is_de:
            source_headers = ["Grafik", "Quelle", "Tabellennummer", "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
            source_rows = [
                ["1–8", source, "42111-0004",
                 "UMS002 (Umsatz insgesamt), UMSN2 (Inlandsumsatz), UMSN3 (Auslandsumsatz); 4_variable_attribute_code = WZ08-Code (WZ08-10 bis WZ08-33); 1_variable_attribute_code = Monat",
                 "Monatliche Ursprungswerte in Betrieben mit 50 und mehr Beschäftigten im Verarbeitenden Gewerbe (Betriebsabgrenzung korrespondierend zu WAM2); WZ08-C = Summe der WZ08-10 bis WZ08-33.",
                 stand],
                ["3–8", source, "42111-0004",
                 "WZ08-29 (Kraftwagen und Kraftwagenteile); WZ08-24 und WZ08-25 (Metallerzeugung/-bearbeitung bzw. Metallerzeugnisse); WZ08-20 und WZ08-21 (chemische bzw. pharmazeutische Erzeugnisse)",
                 "WZ-2008-Codes der ausgewählten Wirtschaftszweige; die Aggregate WZ 24+25 und WZ 20+21 werden aus den amtlichen Einzelcodes summiert.",
                 stand],
                ["1–8", "Statistisches Bundesamt (Destatis)", "81000-0002",
                 "VGR014 / VGRPKM / WERTORG (realisiertes BIP, Eigenpreise, Originalwerte), vierteljährlich",
                 "Quelle für die blau schattierten Quartale mit negativem realem BIP-Wachstum ggü. Vorjahr.",
                 stand],
            ]
            source_note = (
                "Stand: " + stand + " – Alle Tabellennummern und Codes entsprechen scripts/update_industrie_umsatz.py; Abruf über GENESIS-REST (genesisWS/rest/2020/data/tablefile). "
                "Die schattierten Flächen markieren Rezessions- und Schwächephasen nach SVR bzw. Deutsche Bundesbank sowie Quartale mit negativem realem BIP (Destatis 81000-0002)."
            )
        else:
            source_headers = ["Chart", "Source", "Table number", "Row codes / series code", "Data collection note", "Retrieved"]
            source_rows = [
                ["1-8", source, "42111-0004",
                 "UMS002 (total turnover), UMSN2 (domestic turnover), UMSN3 (foreign turnover); 4_variable_attribute_code = WZ08 code (WZ08-10 to WZ08-33); 1_variable_attribute_code = month",
                 "Monthly unadjusted data for local units in manufacturing with 50 or more persons employed (coverage corresponding to WAM2); WZ08-C = sum of WZ08-10 to WZ08-33.",
                 stand],
                ["3-8", source, "42111-0004",
                 "WZ08-29 (motor vehicles, trailers and semi-trailers); WZ08-24 and WZ08-25 (basic metals / fabricated metal products); WZ08-20 and WZ08-21 (chemicals / pharmaceuticals)",
                 "WZ 2008 codes of the selected sectors; aggregates WZ 24+25 and WZ 20+21 are summed from the official individual codes.",
                 stand],
                ["1-8", "Federal Statistical Office (Destatis)", "81000-0002",
                 "VGR014 / VGRPKM / WERTORG (realised GDP, own prices, unadjusted), quarterly",
                 "Source for the light blue shaded quarters with negative real GDP growth year-on-year.",
                 stand],
            ]
            source_note = (
                "As of: " + stand + " – All table numbers and codes correspond to scripts/update_industrie_umsatz.py; retrieved via GENESIS REST (genesisWS/rest/2020/data/tablefile). "
                "Shaded areas mark recession and weakness phases according to the SVR / Deutsche Bundesbank and quarters with negative real GDP (Destatis 81000-0002)."
            )
        source_rows += pp_recession_sources("1–8" if is_de else "1-8", is_de, stand)
        pp_excel_section(
            ws, 4, "Amtliche Tabellen und Codes" if is_de else "Official tables and codes",
            source_headers, source_rows, lang, note=source_note,
        )
        for column, width in enumerate((12, 46, 20, 96, 86, 18), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        ws.sheet_view.showGridLines = False
        pp_excel_title(
            ws,
            "Zeitreihen (Daten) – alle Wirtschaftszweige und Umsatzreihen" if is_de
            else "Time series (data) – all economic sectors and turnover series",
            ("Amtliche Ausgangswerte (Umsatz insgesamt, Inland, Ausland in Mrd. €) und daraus berechnete Ergebnisse mit dynamischen Excel-Formeln. Stand: " + stand
             + ". Format: 0,0 (Dezimalkomma); leere Zellen = kein amtlicher Wert.")
            if is_de else
            ("Official source values (total, domestic and foreign turnover in bn EUR) and calculated results with dynamic Excel formulas. As of: " + stand
             + ". Format: 0.0 (decimal point); empty cells = no official value."),
            17, lang,
        )
        if is_de:
            single_headers = [
                "Zeitraum", "Umsatz insgesamt (Mrd. €)", "Umsatz Inland (Mrd. €)", "Umsatz Ausland (Mrd. €)",
                "Veränderung insgesamt ggü. Vj. (%)", "Veränderung Inland ggü. Vj. (%)", "Veränderung Ausland ggü. Vj. (%)",
                "Exportquote (%) = Ausland/Insgesamt*100", "Inlandsquote (%) = Inland/Insgesamt*100",
                "Probe Inland+Ausland−Insgesamt (Mrd. €)",
            ]
            dual_headers = [
                "Zeitraum", "Umsatz gesamt A (Mrd. €)", "Umsatz Inland A (Mrd. €)", "Umsatz Ausland A (Mrd. €)",
                "Umsatz gesamt B (Mrd. €)", "Umsatz Inland B (Mrd. €)", "Umsatz Ausland B (Mrd. €)",
                "Veränderung gesamt A ggü. Vj. (%)", "Veränderung Ausland A ggü. Vj. (%)", "Exportquote A (%)",
                "Veränderung gesamt B ggü. Vj. (%)", "Veränderung Ausland B ggü. Vj. (%)", "Exportquote B (%)",
                "Differenz Ausland B−A (Mrd. €)", "Differenz Exportquote B−A (%-Punkte)",
                "Probe A Inland+Ausland−Gesamt (Mrd. €)", "Probe B Inland+Ausland−Gesamt (Mrd. €)",
            ]
            detail_headers = ["Begriff", "Definition / Formel"]
            detail_rows = [
                ["Amtliche Ausgangswerte",
                 "Monatliche Ursprungswerte aus GENESIS 42111-0004: UMS002 = Umsatz insgesamt, UMSN2 = Inlandsumsatz, UMSN3 = Auslandsumsatz, jeweils in Mrd. € (aus 1.000 € umgerechnet); Betriebe mit 50 und mehr Beschäftigten, WZ08-C = Summe der WZ08-10 bis WZ08-33."],
                ["Veränderung gegenüber Vorjahresmonat",
                 "Spalte E: =(B{r}-B{r-12})/B{r-12}*100; Spalten F und G entsprechend mit C und D. Zeile r-12 ist derselbe Monat des Vorjahres; ohne amtlichen Vorjahreswert bleibt die Zelle leer."],
                ["Exportquote und Inlandsquote",
                 "H{r} = D{r}/B{r}*100 (Ausland/Insgesamt); I{r} = C{r}/B{r}*100 (Inland/Insgesamt). Bei Dual-Grafiken zusätzlich J{r} = D{r}/B{r}*100 und M{r} = G{r}/E{r}*100."],
                ["Summen- und Differenzproben",
                 "J{r} = C{r}+D{r}-B{r} (bzw. P{r} = C{r}+D{r}-B{r}, Q{r} = F{r}+G{r}-E{r}) muss annähernd 0 ergeben. N{r} = G{r}-D{r} und O{r} = G{r}/E{r}*100-D{r}/B{r}*100 zeigen den Unterschied zwischen den beiden Warengruppen-Varianten."],
                ["Bereinigungsstand und Markierungen",
                 "Alle Ausgangswerte sind Ursprungswerte ohne Saison- und Kalenderbereinigung. Schattierte Flächen markieren Rezessions-/Schwächephasen (SVR/Bundesbank) und Quartale mit negativem realem BIP (Destatis)."],
            ]
        else:
            single_headers = [
                "Period", "Total turnover (bn EUR)", "Domestic turnover (bn EUR)", "Foreign turnover (bn EUR)",
                "Total YoY change (%)", "Domestic YoY change (%)", "Foreign YoY change (%)",
                "Export share (%) = foreign/total*100", "Domestic share (%) = domestic/total*100",
                "Check domestic+foreign-total (bn EUR)",
            ]
            dual_headers = [
                "Period", "Total turnover A (bn EUR)", "Domestic turnover A (bn EUR)", "Foreign turnover A (bn EUR)",
                "Total turnover B (bn EUR)", "Domestic turnover B (bn EUR)", "Foreign turnover B (bn EUR)",
                "Total YoY change A (%)", "Foreign YoY change A (%)", "Export share A (%)",
                "Total YoY change B (%)", "Foreign YoY change B (%)", "Export share B (%)",
                "Difference foreign B-A (bn EUR)", "Difference export share B-A (pp)",
                "Check A domestic+foreign-total (bn EUR)", "Check B domestic+foreign-total (bn EUR)",
            ]
            detail_headers = ["Term", "Definition / formula"]
            detail_rows = [
                ["Official source values",
                 "Monthly unadjusted values from GENESIS 42111-0004: UMS002 = total turnover, UMSN2 = domestic turnover, UMSN3 = foreign turnover, each in bn EUR (converted from EUR thousands); local units with 50 or more persons employed; WZ08-C = sum of WZ08-10 to WZ08-33."],
                ["Year-on-year change",
                 "Column E: =(B{r}-B{r-12})/B{r-12}*100; columns F and G accordingly with C and D. Row r-12 is the same month of the previous year; without an official prior-year value the cell is left empty."],
                ["Export and domestic share",
                 "H{r} = D{r}/B{r}*100 (foreign/total); I{r} = C{r}/B{r}*100 (domestic/total). For dual charts also J{r} = D{r}/B{r}*100 and M{r} = G{r}/E{r}*100."],
                ["Sum and difference checks",
                 "J{r} = C{r}+D{r}-B{r} (or P{r} = C{r}+D{r}-B{r}, Q{r} = F{r}+G{r}-E{r}) should be approximately 0. N{r} = G{r}-D{r} and O{r} = G{r}/E{r}*100-D{r}/B{r}*100 show the difference between the two commodity/sector variants."],
                ["Adjustment status and markers",
                 "All source values are unadjusted, without seasonal or calendar adjustment. Shaded areas mark recession/slowdown phases (SVR/Bundesbank) and quarters with negative real GDP (Destatis)."],
            ]

        row = 4
        for key, broad_key, de_name, en_name, is_dual in groups:
            s = series_by_key[key]
            if not is_dual:
                full_tot, full_dom, full_for = s["tot_full"], s["dom_full"], s["for_full"]
                months = list(full_tot.index)
                data_start = row + 2
                rows = []
                for i, ym in enumerate(months):
                    r = data_start + i
                    prev = f"{int(ym[:4]) - 1:04d}-{ym[5:7]}"
                    has_prior = prev in full_tot.index
                    rows.append([
                        pp_excel_month_label(ym, lang),
                        pp_excel_number(full_tot.loc[ym]), pp_excel_number(full_dom.loc[ym]),
                        pp_excel_number(full_for.loc[ym]),
                        f"=(B{r}-B{r-12})/B{r-12}*100" if has_prior else None,
                        f"=(C{r}-C{r-12})/C{r-12}*100" if has_prior else None,
                        f"=(D{r}-D{r-12})/D{r-12}*100" if has_prior else None,
                        f"=D{r}/B{r}*100", f"=C{r}/B{r}*100", f"=C{r}+D{r}-B{r}",
                    ])
                headers = single_headers
            else:
                full_a = (s["tot_full"], s["dom_full"], s["for_full"])
                s_b = series_by_key[broad_key]
                full_b = (s_b["tot_full"], s_b["dom_full"], s_b["for_full"])
                months = list(full_a[0].index.intersection(full_b[0].index).sort_values())
                data_start = row + 2
                rows = []
                for i, ym in enumerate(months):
                    r = data_start + i
                    prev = f"{int(ym[:4]) - 1:04d}-{ym[5:7]}"
                    has_prior = prev in full_a[0].index and prev in full_b[0].index
                    rows.append([
                        pp_excel_month_label(ym, lang),
                        pp_excel_number(full_a[0].loc[ym]), pp_excel_number(full_a[1].loc[ym]),
                        pp_excel_number(full_a[2].loc[ym]),
                        pp_excel_number(full_b[0].loc[ym]), pp_excel_number(full_b[1].loc[ym]),
                        pp_excel_number(full_b[2].loc[ym]),
                        f"=(B{r}-B{r-12})/B{r-12}*100" if has_prior else None,
                        f"=(D{r}-D{r-12})/D{r-12}*100" if has_prior else None,
                        f"=D{r}/B{r}*100",
                        f"=(E{r}-E{r-12})/E{r-12}*100" if has_prior else None,
                        f"=(G{r}-G{r-12})/G{r-12}*100" if has_prior else None,
                        f"=G{r}/E{r}*100",
                        f"=G{r}-D{r}", f"=G{r}/E{r}*100-D{r}/B{r}*100",
                        f"=C{r}+D{r}-B{r}", f"=F{r}+G{r}-E{r}",
                    ])
                headers = dual_headers
            row = pp_excel_formula_section(
                ws, row,
                (f"{de_name} – amtliche Ausgangswerte und berechnete Ergebnisse" if is_de
                 else f"{en_name} – official source values and calculated results"),
                headers, rows, lang, decimals=2,
            )
        row = pp_excel_section(
            ws, row,
            "Berechnungsweise im Detail (Formeln und Herleitung)" if is_de
            else "Calculation in detail (formulas and derivation)",
            detail_headers, detail_rows, lang, decimals=None,
        )

        ws.column_dimensions["A"].width = 22
        for column in range(2, 18):
            ws.column_dimensions[chr(64 + column)].width = 42
        ws.freeze_panes = "B5"

        out_path = (os.path.join(ROOT, "static", "downloads", "dokumentation_industrie_umsatz_de.xlsx") if is_de
                    else os.path.join(ROOT, "static", "downloads", "documentation_manufacturing_turnover_en.xlsx"))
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
            if val.startswith(("Berechnungsweise im Detail", "Calculation in detail")):
                for rng in list(ts_ws.merged_cells.ranges):
                    if rng.min_row == r_idx and rng.min_col == 1:
                        ts_ws.unmerge_cells(str(rng))
                ts_ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=17)
                for r_det in range(r_idx + 1, ts_ws.max_row + 1):
                    if ts_ws.cell(r_det, 1).value is None and ts_ws.cell(r_det, 2).value is None:
                        break
                    if ts_ws.cell(r_det, 2).value is not None:
                        for rng in list(ts_ws.merged_cells.ranges):
                            if rng.min_row == r_det and rng.min_col == 2:
                                ts_ws.unmerge_cells(str(rng))
                        ts_ws.merge_cells(start_row=r_det, start_column=2, end_row=r_det, end_column=17)
                        if r_det > r_idx + 1:
                            text = str(ts_ws.cell(r_det, 2).value or "")
                            lines = max(1, (len(text) + 144) // 145)
                            ts_ws.row_dimensions[r_det].height = max(28, lines * 18 + 10)
        wb.save(out_path)
        print(f"Excel-Dokumentation erstellt: {out_path}")


def main(cache=False):
    os.makedirs(OUT_DIR, exist_ok=True)
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})

    if cache:
        cached = load_cached_series()
        series_by_key = {key: build_series_from_cache(cached, key) for key in
                         ("gesamt", "autos", "stahl_24", "stahl_2425", "chemie_20", "chemie_2021")}
        s_gesamt, s_autos = series_by_key["gesamt"], series_by_key["autos"]
        s_stahl_24, s_stahl_2425 = series_by_key["stahl_24"], series_by_key["stahl_2425"]
        s_chemie_20, s_chemie_2021 = series_by_key["chemie_20"], series_by_key["chemie_2021"]
    else:
        ums_map = load_destatis_turnover()
        s_gesamt = extract_turnover_series(ums_map, WZ_C_DIVISIONS)
        s_autos = extract_turnover_series(ums_map, ["WZ08-29"])
        s_stahl_24 = extract_turnover_series(ums_map, ["WZ08-24"])
        s_stahl_2425 = extract_turnover_series(ums_map, ["WZ08-24", "WZ08-25"])
        s_chemie_20 = extract_turnover_series(ums_map, ["WZ08-20"])
        s_chemie_2021 = extract_turnover_series(ums_map, ["WZ08-20", "WZ08-21"])
        series_by_key = {
            "gesamt": s_gesamt, "autos": s_autos, "stahl_24": s_stahl_24,
            "stahl_2425": s_stahl_2425, "chemie_20": s_chemie_20, "chemie_2021": s_chemie_2021,
        }

    print(
        f"[RESULT] Verarbeitendes Gewerbe bis {s_gesamt['last_ym']}: "
        f"Gesamt={s_gesamt['tot'].iloc[-1]:.2f} Mrd. EUR | "
        f"Inland={s_gesamt['dom_share']:.1f} % | Ausland={s_gesamt['for_share']:.1f} %"
    )

    bip_q = load_cached_bip_q() if cache else get_destatis_bip_q()
    months_ref = list(s_gesamt["tot"].index)
    bip_intervals = get_bip_neg_intervals(months_ref, bip_q)

    ymax_ges = int(np.ceil(max(s_gesamt["tot"].max(), 200.0) / 25.0) * 25)
    ymax_aut = int(np.ceil(max(s_autos["tot"].max(), 50.0) / 10.0) * 10)
    ymax_sta = int(np.ceil(max(s_stahl_2425["tot"].max(), 25.0) / 5.0) * 5)
    ymax_che = int(np.ceil(max(s_chemie_2021["tot"].max(), 25.0) / 5.0) * 5)

    for lang in ("de", "en"):
        build_single_sector_chart(
            lang, "umsatz_gesamt", "g1_t", "g1_sub", "g1_l", s_gesamt, bip_intervals, ymax_ges, 25
        )
        build_single_sector_yoy_chart(
            lang, "umsatz_gesamt_yoy", "g1_yoy_t", "g1_yoy_sub", "g1_l", s_gesamt, bip_intervals, step=10
        )
        build_single_sector_chart(
            lang, "umsatz_autos", "g2_t", "g2_sub", "g2_l", s_autos, bip_intervals, ymax_aut, 10
        )
        build_single_sector_yoy_chart(
            lang, "umsatz_autos_yoy", "g2_yoy_t", "g2_yoy_sub", "g2_l", s_autos, bip_intervals, step=20
        )
        build_dual_sector_chart(
            lang, "umsatz_stahl", "g3_t", "g3_sub", "g3_l", s_stahl_24, s_stahl_2425, bip_intervals, ymax_sta, 5
        )
        build_dual_sector_yoy_chart(
            lang, "umsatz_stahl_yoy", "g3_yoy_t", "g3_yoy_sub", "g3_l", s_stahl_24, s_stahl_2425, bip_intervals, step=10
        )
        build_dual_sector_chart(
            lang, "umsatz_chemie", "g4_t", "g4_sub", "g4_l", s_chemie_20, s_chemie_2021, bip_intervals, ymax_che, 5
        )
        build_dual_sector_yoy_chart(
            lang, "umsatz_chemie_yoy", "g4_yoy_t", "g4_yoy_sub", "g4_l", s_chemie_20, s_chemie_2021, bip_intervals, step=10
        )
    write_umsatz_documentation(series_by_key)


if __name__ == "__main__":
    main(cache="--cache" in sys.argv)
