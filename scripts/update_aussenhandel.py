import os, io, re, csv, json, sys, time, zipfile, requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import plotly.graph_objects as go
from chart_layout import (
    PNG_BOTTOM, RESPONSIVE_XAXIS_JS,
    compact_period_labels, standard_time_tick_positions, fmt_num_1, add_png_footer, legend_kwargs,
)
from chart_template import save_standard_html, save_standard_png, save_standard_table_png
from recession_shading import (
    add_mpl_recession_bands,
    add_plotly_recession_bands,
    recession_source_suffix,
)
from excel_doc_utils import (
    Workbook, pp_excel_number, pp_excel_title, pp_excel_section,
    pp_excel_formula_section, pp_excel_month_label, pp_excel_standardize_series_formats,
    pp_excel_add_recession_methodology, pp_recession_sources, pp_excel_stand,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "static", "aussenhandel-industrie")
CACHE_PATH = os.path.join(ROOT, "data", "cache", "aussenhandel_serien.csv")
os.makedirs(OUT_DIR, exist_ok=True)

D_USER = os.environ.get("DESTATIS_USER", "")
D_PASS = os.environ.get("DESTATIS_PASS", "")
G_BASE = "https://www-genesis." + "destatis.de/genesisWS/rest/2020/data"

MOBILE_AXIS = {}

WA_CHEM_NARROW = {"WA28", "WA29", "WA31", "WA32", "WA33", "WA34", "WA35", "WA36", "WA37", "WA38"}
WA_CHEM_BROAD = WA_CHEM_NARROW | {"WA30"}

TEXTS = {
    "de": {
        "unit": "Mrd. €",
        "exp": "Exporte",
        "imp": "Importe",
        "bal": "Saldo (Exp. − Imp.)",
        "src": "Quelle: Statistisches Bundesamt | Stand: ",
        "date_fmt": "%d.%m.%Y",
        "comma": True,
        "sfx": "",
        "m_short": ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),
        "charts": {
            "aussenhandel_gesamt": {
                "title": "Außenhandel Deutschlands insgesamt",
                "sub": "Exporte, Importe und Außenhandelssaldo in Mrd. € (Ursprungswerte)"
            },
            "aussenhandel_autos": {
                "title": "Außenhandel: Kraftwagen und Kraftwagenteile (Autos)",
                "sub": "Warenverzeichnis WAM2 (Kap. 87), Exporte, Importe und Saldo in Mrd. €"
            },
            "aussenhandel_stahl": {
                "title": "Außenhandel: Eisen und Stahl sowie Waren daraus",
                "sub": "WAM2 Kap. 72 (Eisen/Stahl) vs. Kap. 72+73 (inkl. Waren) in Mrd. €",
                "lbl_a": "Kap. 72 (Eisen/Stahl)",
                "lbl_b": "Kap. 72+73 (inkl. Waren)"
            },
            "aussenhandel_chemie": {
                "title": "Außenhandel: Chemische und pharmazeutische Erzeugnisse",
                "sub": "WAM2 Kap. 28–38 ohne Kap. 30 vs. inkl. Kap. 30 in Mrd. €",
                "lbl_a": "Chemie o. Pharma",
                "lbl_b": "Chemie inkl. Pharma"
            },
            "china_gesamt": {
                "title": "Außenhandel Deutschlands mit China insgesamt",
                "sub": "Exporte nach China, Importe aus China und Außenhandelssaldo in Mrd. €"
            },
            "china_autos": {
                "title": "Außenhandel mit China: Kraftwagen und Kraftwagenteile (Autos)",
                "sub": "Warenverzeichnis WAM2 (Kap. 87), Exporte, Importe und Saldo in Mrd. €"
            },
            "china_stahl": {
                "title": "Außenhandel mit China: Eisen und Stahl sowie Waren daraus",
                "sub": "WAM2 Kap. 72 (Eisen/Stahl) vs. Kap. 72+73 (inkl. Waren) in Mrd. €",
                "lbl_a": "Kap. 72 (Eisen/Stahl)",
                "lbl_b": "Kap. 72+73 (inkl. Waren)"
            },
            "china_chemie": {
                "title": "Außenhandel mit China: Chemische und pharmazeutische Erzeugnisse",
                "sub": "WAM2 Kap. 28–38 ohne Kap. 30 vs. inkl. Kap. 30 in Mrd. €",
                "lbl_a": "Chemie o. Pharma",
                "lbl_b": "Chemie inkl. Pharma"
            }
        }
    },
    "en": {
        "unit": "bn €",
        "exp": "Exports",
        "imp": "Imports",
        "bal": "Balance (Exp. − Imp.)",
        "src": "Source: Federal Statistical Office | As of: ",
        "date_fmt": "%Y-%m-%d",
        "comma": False,
        "sfx": "_en",
        "m_short": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
        "charts": {
            "aussenhandel_gesamt": {
                "title": "Germany's Total Foreign Trade",
                "sub": "Exports, imports and trade balance in bn € (unadjusted data)"
            },
            "aussenhandel_autos": {
                "title": "Foreign Trade: Motor Vehicles and Parts (Automotive)",
                "sub": "Commodity classification WAM2 (Ch. 87), exports, imports and balance in bn €"
            },
            "aussenhandel_stahl": {
                "title": "Foreign Trade: Iron, Steel and Articles Thereof",
                "sub": "WAM2 Ch. 72 (Iron & steel) vs. Ch. 72+73 (incl. articles) in bn €",
                "lbl_a": "Ch. 72 (Iron & steel)",
                "lbl_b": "Ch. 72+73 (incl. articles)"
            },
            "aussenhandel_chemie": {
                "title": "Foreign Trade: Chemical and Pharmaceutical Products",
                "sub": "WAM2 Ch. 28–38 excl. Ch. 30 vs. incl. Ch. 30 in bn €",
                "lbl_a": "Chemicals excl. pharma",
                "lbl_b": "Chemicals incl. pharma"
            },
            "china_gesamt": {
                "title": "Germany's Total Foreign Trade with China",
                "sub": "Exports to China, imports from China and trade balance in bn €"
            },
            "china_autos": {
                "title": "Foreign Trade with China: Motor Vehicles and Parts (Automotive)",
                "sub": "Commodity classification WAM2 (Ch. 87), exports, imports and balance in bn €"
            },
            "china_stahl": {
                "title": "Foreign Trade with China: Iron, Steel and Articles Thereof",
                "sub": "WAM2 Ch. 72 (Iron & steel) vs. Ch. 72+73 (incl. articles) in bn €",
                "lbl_a": "Ch. 72 (Iron & steel)",
                "lbl_b": "Ch. 72+73 (incl. articles)"
            },
            "china_chemie": {
                "title": "Foreign Trade with China: Chemical and Pharmaceutical Products",
                "sub": "WAM2 Ch. 28–38 excl. Ch. 30 vs. incl. Ch. 30 in bn €",
                "lbl_a": "Chemicals excl. pharma",
                "lbl_b": "Chemicals incl. pharma"
            }
        }
    }
}


def fmt_num(val, use_comma, dec=1):
    return fmt_num_1(val, use_comma)


def fmt_axis_tick(val, use_comma):
    value = float(val)
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    s = f"{value:.1f}"
    return s.replace(".", ",") if use_comma else s


def compact_month_labels(months, lang):
    return compact_period_labels(months, lang)


class GenesisCode7000(RuntimeError):
    """Destatis meldet dauerhaft Code 7000: Ergebnis noch nicht bereit."""

    def __init__(self, table):
        super().__init__(
            f"Destatis-Code 7000 für {table}: Ergebnis nicht rechtzeitig verfügbar."
        )
        self.table = table
        self.code = "7000"


def _unpack(resp):
    if resp.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            return zf.read(next(n for n in zf.namelist() if n.endswith(".csv"))).decode("utf-8", errors="replace")
    return resp.text


def fetch_genesis_trade(table, startyear="2019", cvar1=None, ckey1=None, cvar2=None, ckey2=None):
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER oder DESTATIS_PASS fehlt.")
    headers = {"username": D_USER, "password": D_PASS, "Content-Type": "application/x-www-form-urlencoded"}
    data = {"name": table, "area": "all", "compress": "false", "format": "ffcsv", "language": "de", "startyear": startyear}
    if cvar1 and ckey1:
        data["classifyingvariable1"] = cvar1
        data["classifyingkey1"] = ckey1
    if cvar2 and ckey2:
        data["classifyingvariable2"] = cvar2
        data["classifyingkey2"] = ckey2
    r = requests.post(f"{G_BASE}/tablefile", headers=headers, data=data, timeout=90)
    r.raise_for_status()
    raw = _unpack(r)
    if raw.lstrip().startswith("{"):
        rj = requests.post(f"{G_BASE}/tablefile", headers=headers, data={**data, "job": "true"}, timeout=90)
        rj.raise_for_status()
        status = json.loads(rj.text).get("Status", {})
        m = re.search(r"([0-9A-Z\-]+_[0-9]+)", str(status.get("Content", "")))
        if not m:
            if str(status.get("Code", "")) == "7000":
                raise GenesisCode7000(table)
            raise RuntimeError(f"Job-ID nicht gefunden für {table}: {rj.text[:250]}")
        job_id = m.group(1)
        raw = ""
        last_code = ""
        for _ in range(120):
            time.sleep(3)
            resp_res = requests.post(
                f"{G_BASE}/resultfile",
                headers=headers,
                data={"name": job_id, "area": "all", "compress": "false", "language": "de"},
                timeout=90,
            )
            resp_res.raise_for_status()
            txt = _unpack(resp_res)
            if not txt.lstrip().startswith("{"):
                raw = txt
                break
            try:
                res_status = json.loads(txt).get("Status", {})
            except ValueError:
                res_status = {}
            code = str(res_status.get("Code", ""))
            last_code = code
            if code == "7000":
                continue
            if res_status.get("Type") in ("Error", "Fehler"):
                raise RuntimeError(f"Destatis Batch {code} für {table}: {res_status.get('Content', txt[:200])}")
        if not raw:
            if last_code == "7000":
                raise GenesisCode7000(table)
            raise RuntimeError(f"Job für {table} nicht rechtzeitig beendet.")

    rows = [row for row in csv.reader(io.StringIO(raw), delimiter=";", quotechar='"') if len(row) >= 5]
    if len(rows) < 3:
        raise RuntimeError(f"Tabelle {table} lieferte zu wenig Zeilen.")
    hdr = [h.strip() for h in rows.pop(0)]
    df = pd.DataFrame([row[:len(hdr)] for row in rows if len(row) >= len(hdr)], columns=hdr)

    col_map = {c.lower(): c for c in df.columns}
    t_col = col_map.get("time") or col_map.get("zeit")
    v_col = col_map.get("value") or col_map.get("wert")
    var_col = col_map.get("value_variable_code")
    unit_col = col_map.get("value_variable_unit")

    zeit_s = df[t_col].astype(str).str.strip()
    for c in df.columns:
        if c in (t_col, v_col) or "label" in c.lower():
            continue
        s_code = df[c].astype(str).str.strip()
        if s_code.str.match(r"^MONAT0?(?:[1-9]|1[0-2])$", case=False).any():
            m_ext = s_code.str.extract(r"([0-9]+)", expand=False).str.zfill(2)
            zeit_s = pd.Series(np.where(m_ext.notna(), zeit_s + "-" + m_ext.fillna(""), zeit_s), index=df.index)
            break
    df["YM"] = zeit_s

    code_cols = [c for c in df.columns if c.endswith("_code") and c not in {"statistics_code", "time_code", "value_variable_code"}]
    df["WAM"] = ""
    for c in code_cols:
        s_c = df[c].astype(str).str.strip()
        if s_c.str.match(r"^WA\d{2}$").any():
            df["WAM"] = s_c
            break

    df = df[df["YM"].str.match(r"^\d{4}-\d{2}$")].copy()
    if var_col:
        df = df[df[var_col].isin(["WERTA", "WERTE"])].copy()

    val_num = pd.to_numeric(df[v_col].astype(str).str.replace(",", ".").str.strip(), errors="coerce")
    df = df[val_num.notna()].copy()
    val_num = val_num.loc[df.index]

    if unit_col and df[unit_col].notna().any():
        u_sample = str(next(iter(df[unit_col].dropna()))).lower()
        divisor = 1e6 if "tsd" in u_sample else (1e3 if "mio" in u_sample else 1e9)
    else:
        divisor = 1e6
    df["MRD"] = val_num / divisor
    return df


def extract_series(df, wam_filter=None):
    sub = df if wam_filter is None else df[df["WAM"].isin(wam_filter)]
    piv = sub.pivot_table(index="YM", columns="value_variable_code", values="MRD", aggfunc="sum", dropna=True).sort_index()
    piv = piv[piv.index >= "2019-01"].dropna(subset=["WERTA", "WERTE"])
    piv = piv[(piv["WERTA"] > 0) & (piv["WERTE"] > 0)]
    exp = piv["WERTA"]
    imp = piv["WERTE"]
    bal = exp - imp
    return exp, imp, bal


def load_cached_series():
    if not os.path.isfile(CACHE_PATH):
        raise FileNotFoundError(f"Außenhandel-Cache fehlt: {CACHE_PATH}")
    df = pd.read_csv(CACHE_PATH, sep=";")
    out = {}
    for (key, series), group in df.groupby(["key", "series"], sort=False):
        out[(key, series)] = pd.Series(
            group["value"].astype(float).values,
            index=group["YM"].astype(str).values,
            dtype=float,
        ).sort_index()
    return out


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


def _set_mobile_axis(months, tick_pos, lang):
    global MOBILE_AXIS
    mobile_pos = tick_pos[::2] or tick_pos[:1]
    MOBILE_AXIS = {
        "xaxis.tickvals": [months[i] for i in mobile_pos],
        "xaxis.ticktext": [compact_month_labels([months[i]], lang)[0] for i in mobile_pos],
        "xaxis.tickangle": 0,
        "xaxis.ticks": "outside",
        "xaxis.ticklen": 9,
        "xaxis.tickwidth": 0,
    }


def save_period_table(key, lang, title, subtitle, source_text, stand_date, months, rows):
    t = TEXTS[lang]
    periods = list(months[-13:])
    labels = list(periods)
    table = pd.DataFrame(
        [
            [fmt_num(value, t["comma"]) for value in list(values)[-len(periods):]]
            for _, values in rows
        ],
        index=[label for label, _ in rows],
        columns=labels,
    )
    table.insert(0, "Kennzahl" if lang == "de" else "Measure", table.index)
    save_standard_table_png(
        table,
        os.path.join(OUT_DIR, f"{key}_tabelle{t['sfx']}.png"),
        title, subtitle, source_text, stand_date,
    )


def render_single(key, lang, exp, imp, bal):
    t = TEXTS[lang]
    ct = t["charts"][key]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Federal Statistical Office | Business-cycle shading: GCEE/BBK/Destatis"
    months = list(exp.index)
    x = np.arange(len(months))
    ve, vi, vb = exp.values, imp.values, bal.values

    all_vals = np.concatenate([ve, vi, vb, [0.0]])
    lo_raw, hi_raw = float(np.min(all_vals)), float(np.max(all_vals))
    span = max(hi_raw - lo_raw, 0.2)
    ymin = lo_raw - span * 0.12
    ymax = hi_raw + span * 0.14
    tick_pos = standard_time_tick_positions(months)
    tick_labels = compact_month_labels([months[i] for i in tick_pos], lang)

    fig, ax = plt.subplots(figsize=(8.6, 5.2), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.92, top=0.79, bottom=PNG_BOTTOM)

    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(-0.8, len(months) + 3.2)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_axis_tick(v, use_c)))
    ax.tick_params(axis="y", colors="#475569", labelsize=8.2, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=7.8, rotation=0, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.axhline(0, color="#94A3B8", lw=0.9, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    shade_patches = add_mpl_recession_bands(ax, months, lang)

    bar_colors = ["#16A34A" if v >= 0 else "#F87171" for v in vb]
    ax.bar(x, vb, width=0.68, color=bar_colors, alpha=0.35, label=t["bal"], zorder=2)
    ax.plot(x, ve, color="#1B3A6B", lw=2.1, label=t["exp"], zorder=5)
    ax.plot(x, vi, color="#DC2626", lw=2.1, label=t["imp"], zorder=5)

    end_items = sorted([(ve[-1], "#1B3A6B"), (vi[-1], "#DC2626"), (vb[-1], "#15803D" if vb[-1] >= 0 else "#B91C1C")], key=lambda z: z)
    min_gap = (ymax - ymin) * 0.048
    placed_y = []
    for val_y, col in end_items:
        y_pos = val_y
        if placed_y and y_pos - placed_y[-1] < min_gap:
            y_pos = placed_y[-1] + min_gap
        placed_y.append(y_pos)
        ax.text(x[-1] + 0.6, y_pos, fmt_num(val_y, use_c), fontsize=7.3, fontweight="bold", color=col, va="center", ha="left", zorder=6)

    ax.set_xticks(tick_pos)
    ax.set_xticklabels(tick_labels, rotation=0, ha="center")
    save_standard_png(
        fig, os.path.join(OUT_DIR, f"{key}{t['sfx']}.png"),
        ct["title"], ct["sub"], source_text, now_str,
        handles=ax.get_legend_handles_labels()[0] + shade_patches,
        legend={"ncol": 3, "fontsize": 7.8, "columnspacing": 1.4},
        right=0.92,
    )
    save_period_table(key, lang, ct["title"], ct["sub"], source_text, now_str, months, [
        (t["exp"], ve), (t["imp"], vi), (t["bal"], vb),
    ])
    y_ticks = np.asarray(ax.get_yticks(), dtype=float)

    _set_mobile_axis(months, tick_pos, lang)
    fp = go.Figure()
    fp.add_trace(go.Bar(x=months, y=list(vb), customdata=[fmt_num(v, use_c) for v in vb], name=t["bal"], marker_color=bar_colors, opacity=0.45, hovertemplate=f"{t['bal']}: <b>%{{customdata}} {t['unit']}</b><extra></extra>"))
    fp.add_trace(go.Scatter(x=months, y=list(ve), customdata=[fmt_num(v, use_c) for v in ve], name=t["exp"], mode="lines", line=dict(color="#1B3A6B", width=2.3), hovertemplate=f"{t['exp']}: <b>%{{customdata}} {t['unit']}</b><extra></extra>"))
    fp.add_trace(go.Scatter(x=months, y=list(vi), customdata=[fmt_num(v, use_c) for v in vi], name=t["imp"], mode="lines", line=dict(color="#DC2626", width=2.3), hovertemplate=f"{t['imp']}: <b>%{{customdata}} {t['unit']}</b><extra></extra>"))
    add_plotly_recession_bands(fp, months, lang)
    fp.update_layout(
        title=dict(text=f"<b>{ct['title']}</b><br><span style='font-size:11.5px;color:#475569;'>{ct['sub']}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=15, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(orientation="h", x=0.0, y=1.01, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=10.5, color="#1E293B")),
        margin=dict(l=52, r=24, t=92, b=105), height=430,
        annotations=[
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left", align="left"),
            dict(text="T.H.", x=1.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right", align="right")
        ]
    )
    fp.update_xaxes(type="category", fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", tickmode="array", tickvals=[months[i] for i in tick_pos], ticktext=tick_labels, tickfont=dict(size=10.5, color="#475569"))
    fp.update_yaxes(range=[ymin, ymax], fixedrange=True, gridcolor="#E2E8F0", zeroline=True, zerolinecolor="#94A3B8", tickvals=y_ticks, ticktext=[fmt_axis_tick(v, use_c) for v in y_ticks], tickfont=dict(size=10.5, color="#475569"))
    if use_c:
        fp.update_layout(separators=",.")
    _write_clean_html(
        fp, os.path.join(OUT_DIR, f"{key}{t['sfx']}.html"),
        ct["title"], ct["sub"], source_text, now_str,
    )


def render_dual(key, lang, exp_a, imp_a, bal_a, exp_b, imp_b, bal_b):
    t = TEXTS[lang]
    ct = t["charts"][key]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])
    source_text = "Statistisches Bundesamt | Konjunkturschattierungen: SVR/BBK/Destatis" if lang == "de" else "Federal Statistical Office | Business-cycle shading: GCEE/BBK/Destatis"
    months = list(exp_a.index)
    x = np.arange(len(months))
    vea, via, vba = exp_a.values, imp_a.values, bal_a.values
    veb, vib, vbb = exp_b.values, imp_b.values, bal_b.values

    all_vals = np.concatenate([vea, via, vba, veb, vib, vbb, [0.0]])
    lo_raw, hi_raw = float(np.min(all_vals)), float(np.max(all_vals))
    span = max(hi_raw - lo_raw, 0.2)
    ymin = lo_raw - span * 0.12
    ymax = hi_raw + span * 0.14
    tick_pos = standard_time_tick_positions(months)
    tick_labels = compact_month_labels([months[i] for i in tick_pos], lang)
    name_a, name_b = ct["lbl_a"], ct["lbl_b"]

    fig, ax = plt.subplots(figsize=(8.6, 5.7), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.92, top=0.72, bottom=PNG_BOTTOM)

    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(-0.8, len(months) + 3.2)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_axis_tick(v, use_c)))
    ax.tick_params(axis="y", colors="#475569", labelsize=8.2, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=7.8, rotation=0, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.axhline(0, color="#94A3B8", lw=0.9, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    shade_patches = add_mpl_recession_bands(ax, months, lang)

    col_ba = ["#16A34A" if v >= 0 else "#EF4444" for v in vba]
    col_bb = ["#0D9488" if v >= 0 else "#F97316" for v in vbb]
    ax.bar(x - 0.19, vba, width=0.36, color=col_ba, alpha=0.42, label=f"Saldo – {name_a}", zorder=2)
    ax.bar(x + 0.19, vbb, width=0.36, color=col_bb, alpha=0.42, label=f"Saldo – {name_b}", zorder=2)

    ax.plot(x, vea, color="#1B3A6B", lw=2.0, label=f"{t['exp']} – {name_a}", zorder=5)
    ax.plot(x, veb, color="#3B82F6", lw=1.8, linestyle="--", label=f"{t['exp']} – {name_b}", zorder=5)
    ax.plot(x, via, color="#B91C1C", lw=2.0, label=f"{t['imp']} – {name_a}", zorder=5)
    ax.plot(x, vib, color="#F97316", lw=1.8, linestyle="--", label=f"{t['imp']} – {name_b}", zorder=5)

    end_items = sorted([(vea[-1], "#1B3A6B"), (veb[-1], "#3B82F6"), (via[-1], "#B91C1C"), (vib[-1], "#F97316")], key=lambda z: z)
    min_gap = (ymax - ymin) * 0.045
    placed_y = []
    for val_y, col in end_items:
        y_pos = val_y
        if placed_y and y_pos - placed_y[-1] < min_gap:
            y_pos = placed_y[-1] + min_gap
        placed_y.append(y_pos)
        ax.text(x[-1] + 0.6, y_pos, fmt_num(val_y, use_c), fontsize=7.0, fontweight="bold", color=col, va="center", ha="left", zorder=6)

    ax.set_xticks(tick_pos)
    ax.set_xticklabels(tick_labels, rotation=0, ha="center")
    save_standard_png(
        fig, os.path.join(OUT_DIR, f"{key}{t['sfx']}.png"),
        ct["title"], ct["sub"], source_text, now_str,
        handles=ax.get_legend_handles_labels()[0] + shade_patches,
        legend={"ncol": 2, "fontsize": 7.1, "columnspacing": 1.2},
        right=0.92,
    )
    save_period_table(key, lang, ct["title"], ct["sub"], source_text, now_str, months, [
        (f"{t['exp']} – {name_a}", vea), (f"{t['exp']} – {name_b}", veb),
        (f"{t['imp']} – {name_a}", via), (f"{t['imp']} – {name_b}", vib),
        (f"Saldo – {name_a}", vba), (f"Saldo – {name_b}", vbb),
    ])
    y_ticks = np.asarray(ax.get_yticks(), dtype=float)

    _set_mobile_axis(months, tick_pos, lang)
    fp = go.Figure()
    traces = [
        (vba, col_ba, f"Saldo – {name_a}", True, 2.2, ""),
        (vbb, col_bb, f"Saldo – {name_b}", True, 2.2, ""),
        (vea, "#1B3A6B", f"{t['exp']} – {name_a}", False, 2.2, None),
        (veb, "#3B82F6", f"{t['exp']} – {name_b}", False, 1.9, "dash"),
        (via, "#B91C1C", f"{t['imp']} – {name_a}", False, 2.2, None),
        (vib, "#F97316", f"{t['imp']} – {name_b}", False, 1.9, "dash"),
    ]
    for vals, colors, name, is_bar, width, dash in traces:
        common = dict(x=months, y=list(vals), customdata=[fmt_num(v, use_c) for v in vals], name=name, hovertemplate=f"{name}: <b>%{{customdata}} {t['unit']}</b><extra></extra>")
        if is_bar:
            fp.add_trace(go.Bar(**common, marker_color=colors, opacity=0.45))
        else:
            line_kw = dict(color=colors, width=width)
            if dash:
                line_kw["dash"] = dash
            fp.add_trace(go.Scatter(**common, mode="lines", line=line_kw))
    add_plotly_recession_bands(fp, months, lang)
    fp.update_layout(
        title=dict(text=f"<b>{ct['title']}</b><br><span style='font-size:11.5px;color:#475569;'>{ct['sub']}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=15, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False, barmode="group",
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(orientation="h", x=0.0, y=1.01, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=9.5, color="#1E293B")),
        margin=dict(l=52, r=24, t=124, b=105), height=465,
        annotations=[
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left", align="left"),
            dict(text="T.H.", x=1.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right", align="right")
        ]
    )
    fp.update_xaxes(type="category", fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", tickmode="array", tickvals=[months[i] for i in tick_pos], ticktext=tick_labels, tickfont=dict(size=10.5, color="#475569"))
    fp.update_yaxes(range=[ymin, ymax], fixedrange=True, gridcolor="#E2E8F0", zeroline=True, zerolinecolor="#94A3B8", tickvals=y_ticks, ticktext=[fmt_axis_tick(v, use_c) for v in y_ticks], tickfont=dict(size=10.5, color="#475569"))
    if use_c:
        fp.update_layout(separators=",.")
    _write_clean_html(
        fp, os.path.join(OUT_DIR, f"{key}{t['sfx']}.html"),
        ct["title"], ct["sub"], source_text, now_str,
    )


def write_aussenhandel_documentation(singles, duals):
    os.makedirs(os.path.join(ROOT, "static", "downloads"), exist_ok=True)
    stand = pp_excel_stand()
    order = [
        ("aussenhandel_gesamt", "single"),
        ("aussenhandel_autos", "single"),
        ("aussenhandel_stahl", "dual"),
        ("aussenhandel_chemie", "dual"),
        ("china_gesamt", "single"),
        ("china_autos", "single"),
        ("china_stahl", "dual"),
        ("china_chemie", "dual"),
    ]

    for lang in ("de", "en"):
        is_de = lang == "de"
        t = TEXTS[lang]
        wb = Workbook()
        wb.properties.language = "de-DE" if is_de else "en-US"
        wb.properties.title = (
            "Methodik und Daten – Außenhandel insgesamt und nach ausgewählten Warengruppen des Verarbeitenden Gewerbes"
            if is_de else
            "Methodology and data – Total foreign trade and selected commodity groups of manufacturing"
        )

        ws = wb.active
        ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
        ws.sheet_properties.tabColor = "1E3A8A"
        pp_excel_title(
            ws,
            "Methodik & Daten-Dokumentation: Außenhandel insgesamt und nach ausgewählten Warengruppen des Verarbeitenden Gewerbes"
            if is_de else
            "Methodology and data documentation: Total foreign trade and selected commodity groups of manufacturing",
            ("Automatisch erzeugt aus scripts/update_aussenhandel.py | Erstellt am: " + stand
             + " | Stand der Daten: " + stand + " | Dezimaltrennzeichen: Komma (DE), z. B. 2,3 Mrd. €; alle Werte sind numerisch und direkt nachrechenbar.")
            if is_de else
            ("Generated automatically from scripts/update_aussenhandel.py | Created: " + stand
             + " | Data as of: " + stand + " | Decimal separator: point (EN), e.g. 2.3 bn EUR; all values are numeric and can be recalculated directly."),
            6, lang,
        )
        if is_de:
            overview_headers = ["Nr.", "Grafik", "Indikator", "Einheit", "Bereinigungsstand", "Aktualisierungsrhythmus"]
        else:
            overview_headers = ["No.", "Chart", "Indicator", "Unit", "Adjustment status", "Update frequency"]
        overview = []
        for number, (key, kind) in enumerate(order, 1):
            ct = t["charts"][key]
            if kind == "single":
                indicator = ("Ausfuhren, Einfuhren und Handelsbilanzsaldo" if is_de
                             else "Exports, imports and trade balance")
            else:
                indicator = (f"Ausfuhren, Einfuhren und Saldo: {ct['lbl_a']} vs. {ct['lbl_b']}; Differenz der Varianten"
                             if is_de else
                             f"Exports, imports and balance: {ct['lbl_a']} vs. {ct['lbl_b']}; difference between variants")
            overview.append([
                number, ct["title"], indicator, t["unit"],
                "Ursprungswerte, unbereinigt" if is_de else "Unadjusted, raw values",
                "Monatlich" if is_de else "Monthly",
            ])
        pp_excel_section(
            ws, 4, "Übersicht der 8 Grafiken/Indikatoren" if is_de else "Overview of the 8 charts/indicators",
            overview_headers, overview, lang, decimals=None,
        )
        for column, width in enumerate((7, 62, 74, 14, 34, 24), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
        ws.sheet_properties.tabColor = "059669"
        pp_excel_title(
            ws,
            "Amtliche Quellen und Zeitreihen-Codes" if is_de else "Official sources and time series codes",
            ("Alle Tabellennummern und Codes entsprechen scripts/update_aussenhandel.py. Abrufstand: " + stand)
            if is_de else
            ("All table numbers and codes correspond to scripts/update_aussenhandel.py. Retrieved: " + stand),
            6, lang,
        )
        source = "Statistisches Bundesamt (Destatis)" if is_de else "Federal Statistical Office (Destatis)"
        if is_de:
            source_headers = ["Grafik", "Quelle", "Tabellennummer", "Zeilen-Codes / Zeitreihen-Code", "Hinweis zur Erhebung", "Abrufstand"]
            source_rows = [
                ["1", source, "51000-0002",
                 "WERTA (Ausfuhren), WERTE (Einfuhren); 1_variable_attribute_code = Monat (MONAT); Gesamtaußenhandel ohne Warengruppierung",
                 "Monatliche Ursprungswerte des Gesamtaußenhandels; Saldo = Ausfuhren − Einfuhren (berechnet).",
                 stand],
                ["2–4", source, "51000-0006",
                 "WAM2: WA87 (Kraftwagen/Kraftwagenteile), WA72 (Eisen/Stahl), WA73 (Waren daraus), WA28–WA38 (chemische/pharmazeutische Erzeugnisse); 1_variable_attribute_code = Monat",
                 "Warenverzeichnis für den Außenhandel WAM2; Variante ohne Pharma = Kap. 28–38 ohne Kap. 30, inkl. Pharma = Kap. 28–38 mit Kap. 30.",
                 stand],
                ["5", source, "51000-0004",
                 "STLAH = STLAH720 (China); WERTA (Ausfuhren), WERTE (Einfuhren); 1_variable_attribute_code = Monat",
                 "Monatliche Ursprungswerte des Handels mit China (STLAH720) insgesamt.",
                 stand],
                ["6–8", source, "51000-0008",
                 "STLAH = STLAH720 (China); WAM2: WA87, WA72, WA73, WA28–WA38; 1_variable_attribute_code = Monat",
                 "WAM2-Warengruppen des Handels mit China; Kap. 30 = pharmazeutische Erzeugnisse.",
                 stand],
            ]
            source_note = (
                "Stand: " + stand + " – Alle Tabellennummern und Codes entsprechen scripts/update_aussenhandel.py; Abruf über GENESIS-REST (genesisWS/rest/2020/data/tablefile). "
                "Hinweis zu Grafik 8 (China, Chemie/Pharma): Der extreme Import- und Defizitausschlag im Frühjahr/Sommer 2022 geht maßgeblich auf einmalig hohe Einfuhren von COVID-19-Diagnostika/Schnelltests und pharmazeutisch-chemischen Vorprodukten aus China zurück. "
                "Graue Schattierungen zeigen Rezessions-/Schwächephasen nach SVR und Bundesbank; blaue Schattierungen zeigen Jahre mit negativem realem BIP-Wachstum nach Destatis."
            )
        else:
            source_headers = ["Chart", "Source", "Table number", "Row codes / series code", "Data collection note", "Retrieved"]
            source_rows = [
                ["1", source, "51000-0002",
                 "WERTA (exports), WERTE (imports); 1_variable_attribute_code = month (MONAT); total foreign trade without commodity breakdown",
                 "Monthly unadjusted values of total foreign trade; balance = exports − imports (calculated).",
                 stand],
                ["2-4", source, "51000-0006",
                 "WAM2: WA87 (motor vehicles/parts), WA72 (iron & steel), WA73 (articles thereof), WA28-WA38 (chemical/pharmaceutical products); 1_variable_attribute_code = month",
                 "Commodity classification for foreign trade WAM2; variant excl. pharma = Ch. 28-38 excl. Ch. 30, incl. pharma = Ch. 28-38 incl. Ch. 30.",
                 stand],
                ["5", source, "51000-0004",
                 "STLAH = STLAH720 (China); WERTA (exports), WERTE (imports); 1_variable_attribute_code = month",
                 "Monthly unadjusted values of total trade with China (STLAH720).",
                 stand],
                ["6-8", source, "51000-0008",
                 "STLAH = STLAH720 (China); WAM2: WA87, WA72, WA73, WA28-WA38; 1_variable_attribute_code = month",
                 "WAM2 commodity groups of trade with China; Ch. 30 = pharmaceutical products.",
                 stand],
            ]
            source_note = (
                "As of: " + stand + " – All table numbers and codes correspond to scripts/update_aussenhandel.py; retrieved via GENESIS REST (genesisWS/rest/2020/data/tablefile). "
                "Note on chart 8 (China, chemicals/pharma): The extreme surge in imports and deficit in spring/summer 2022 is largely due to exceptionally high imports of COVID-19 diagnostics/rapid tests and pharmaceutical-chemical precursor products from China. "
                "Grey shading shows recession/weakness phases dated by the GCEE and Bundesbank; blue shading marks years with negative real GDP growth according to Destatis."
            )
        source_rows += pp_recession_sources("1–8" if is_de else "1-8", is_de, stand)
        pp_excel_section(
            ws, 4, "Amtliche Tabellen und Codes" if is_de else "Official tables and codes",
            source_headers, source_rows, lang, note=source_note,
        )
        for column, width in enumerate((12, 46, 20, 92, 86, 18), 1):
            ws.column_dimensions[chr(64 + column)].width = width
        ws.freeze_panes = "B5"

        ws = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
        ws.sheet_properties.tabColor = "0284C7"
        ws.sheet_view.showGridLines = False
        pp_excel_title(
            ws,
            "Zeitreihen (Daten) – alle 8 Grafiken" if is_de else "Time series (data) – all 8 charts",
            ("Amtliche Ausgangswerte (Ausfuhren und Einfuhren in Mrd. €) und daraus berechnete Ergebnisse mit dynamischen Excel-Formeln. Stand: " + stand
             + ". Format: 0,0 (Dezimalkomma); leere Zellen = kein amtlicher Wert.")
            if is_de else
            ("Official source values (exports and imports in bn EUR) and calculated results with dynamic Excel formulas. As of: " + stand
             + ". Format: 0.0 (decimal point); empty cells = no official value."),
            10, lang,
        )
        if is_de:
            raw_single = ["Zeitraum", "Ausfuhren (Mrd. €)", "Einfuhren (Mrd. €)"]
            res_single = ["Handelsbilanzsaldo (Mrd. €) = Ausfuhr − Einfuhr"]
            raw_dual = ["Zeitraum", "Ausfuhren A (Mrd. €)", "Einfuhren A (Mrd. €)", "Ausfuhren B (Mrd. €)", "Einfuhren B (Mrd. €)"]
            res_dual = ["Saldo A (Mrd. €) = Ausf. A − Einf. A", "Saldo B (Mrd. €) = Ausf. B − Einf. B",
                        "Differenz Saldo B−A (Mrd. €)", "Differenz Ausfuhren B−A (Mrd. €)", "Differenz Einfuhren B−A (Mrd. €)"]
            detail_headers = ["Begriff", "Definition / Formel"]
            detail_rows = [
                ["Amtliche Ausgangswerte",
                 "Monatliche Ursprungswerte aus GENESIS 51000-0002/0004/0006/0008: WERTA = Ausfuhren, WERTE = Einfuhren, jeweils in Mrd. € (auf 1.000 € genau umgerechnet); Ländercode STLAH720 = China, Warencodes WAM2 WA28–WA38, WA72, WA73, WA87."],
                ["Handelsbilanzsaldo",
                 "D{r} = B{r} − C{r} (Ausfuhren minus Einfuhren desselben Monats, echte Excel-Formel in Zelle D der betreffenden Zeile r)."],
                ["Differenz der Warengruppen-Varianten",
                 "Bei Dual-Grafiken: H{r} = (D{r} − E{r}) − (B{r} − C{r}); I{r} = D{r} − B{r}; J{r} = E{r} − C{r}. Die Differenz B−A entspricht z. B. dem Aufkommen an pharmazeutischen Erzeugnissen (Kap. 30) bzw. an Waren daraus (Kap. 73)."],
                ["Bereinigungsstand und Markierungen",
                 "Alle Ausgangswerte sind Ursprungswerte ohne Saison- und Kalenderbereinigung. Grau: Rezessions-/Schwächephasen (SVR/Bundesbank); blau: reales BIP-Wachstum unter 0 % (Destatis). Hinweis zu China/Chemie 2022: COVID-19-Diagnostika und pharmazeutisch-chemische Vorprodukte."],
            ]
        else:
            raw_single = ["Period", "Exports (bn EUR)", "Imports (bn EUR)"]
            res_single = ["Trade balance (bn EUR) = exports − imports"]
            raw_dual = ["Period", "Exports A (bn EUR)", "Imports A (bn EUR)", "Exports B (bn EUR)", "Imports B (bn EUR)"]
            res_dual = ["Balance A (bn EUR) = exp. A − imp. A", "Balance B (bn EUR) = exp. B − imp. B",
                        "Difference balance B−A (bn EUR)", "Difference exports B−A (bn EUR)", "Difference imports B−A (bn EUR)"]
            detail_headers = ["Term", "Definition / formula"]
            detail_rows = [
                ["Official source values",
                 "Monthly unadjusted values from GENESIS 51000-0002/0004/0008/0006: WERTA = exports, WERTE = imports, each in bn EUR (converted from EUR thousands); country code STLAH720 = China, WAM2 commodity codes WA28-WA38, WA72, WA73, WA87."],
                ["Trade balance",
                 "D{r} = B{r} - C{r} (exports minus imports of the same month; real Excel formula in cell D of the respective row r)."],
                ["Difference between commodity variants",
                 "For dual charts: H{r} = (D{r} - E{r}) - (B{r} - C{r}); I{r} = D{r} - B{r}; J{r} = E{r} - C{r}. Difference B-A corresponds e.g. to pharmaceutical products (Ch. 30) or to articles thereof (Ch. 73)."],
                ["Adjustment status and markers",
                 "All source values are unadjusted, without seasonal or calendar adjustment. Grey: recession/weakness phases (GCEE/Bundesbank); blue: real GDP growth below 0% (Destatis). Note on China/chemicals 2022: COVID-19 diagnostics and pharmaceutical-chemical precursor products."],
            ]

        row = 4
        for number, (key, kind) in enumerate(order, 1):
            name = t["charts"][key]["title"]
            if kind == "single":
                exp, imp, _ = singles[key]
                months = list(exp.index)
                rows = []
                for ym in months:
                    r = row + 2 + len(rows)
                    rows.append([
                        pp_excel_month_label(ym, lang),
                        pp_excel_number(exp.loc[ym]), pp_excel_number(imp.loc[ym]),
                        f"=B{r}-C{r}",
                    ])
                row = pp_excel_formula_section(
                    ws, row,
                    (f"Grafik {number}: {name} – amtliche Ausgangswerte und berechnete Ergebnisse" if is_de
                     else f"Chart {number}: {name} – official source values and calculated results"),
                    raw_single + res_single, rows, lang, decimals=2,
                )
            else:
                exp_a, imp_a, _, exp_b, imp_b, _ = duals[key]
                months = list(exp_a.index)
                rows = []
                for ym in months:
                    r = row + 2 + len(rows)
                    rows.append([
                        pp_excel_month_label(ym, lang),
                        pp_excel_number(exp_a.loc[ym]), pp_excel_number(imp_a.loc[ym]),
                        pp_excel_number(exp_b.loc[ym]), pp_excel_number(imp_b.loc[ym]),
                        f"=B{r}-C{r}", f"=D{r}-E{r}", f"=(D{r}-E{r})-(B{r}-C{r})",
                        f"=D{r}-B{r}", f"=E{r}-C{r}",
                    ])
                row = pp_excel_formula_section(
                    ws, row,
                    (f"Grafik {number}: {name} – amtliche Ausgangswerte und berechnete Ergebnisse" if is_de
                     else f"Chart {number}: {name} – official source values and calculated results"),
                    raw_dual + res_dual, rows, lang, decimals=2,
                )
        row = pp_excel_section(
            ws, row,
            "Berechnungsweise im Detail (Formeln und Herleitung)" if is_de
            else "Calculation in detail (formulas and derivation)",
            detail_headers, detail_rows, lang, decimals=None,
        )

        ws.column_dimensions["A"].width = 22
        for column in range(2, 11):
            ws.column_dimensions[chr(64 + column)].width = 42
        ws.freeze_panes = "B5"

        out_path = (os.path.join(ROOT, "static", "downloads", "dokumentation_aussenhandel_industrie_de.xlsx") if is_de
                    else os.path.join(ROOT, "static", "downloads", "documentation_manufacturing_foreign_trade_en.xlsx"))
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
                ts_ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=10)
                for r_det in range(r_idx + 1, ts_ws.max_row + 1):
                    if ts_ws.cell(r_det, 1).value is None and ts_ws.cell(r_det, 2).value is None:
                        break
                    if ts_ws.cell(r_det, 2).value is not None:
                        for rng in list(ts_ws.merged_cells.ranges):
                            if rng.min_row == r_det and rng.min_col == 2:
                                ts_ws.unmerge_cells(str(rng))
                        ts_ws.merge_cells(start_row=r_det, start_column=2, end_row=r_det, end_column=10)
                        if r_det > r_idx + 1:
                            text = str(ts_ws.cell(r_det, 2).value or "")
                            lines = max(1, (len(text) + 144) // 145)
                            ts_ws.row_dimensions[r_det].height = max(28, lines * 18 + 10)
        wb.save(out_path)
        print(f"Excel-Dokumentation erstellt: {out_path}")


def main(cache=False):
    cached = load_cached_series() if cache else None

    if cached is None:
        wam_keys = "WA28,WA29,WA30,WA31,WA32,WA33,WA34,WA35,WA36,WA37,WA38,WA72,WA73,WA87"
        try:
            df_tot = fetch_genesis_trade("51000-0002", "2019")
            df_cn_tot = fetch_genesis_trade("51000-0004", "2019", "STLAH", "STLAH720")
            df_wam = fetch_genesis_trade("51000-0006", "2019", "WAM2", wam_keys)
            df_cn_wam = fetch_genesis_trade("51000-0008", "2019", "STLAH", "STLAH720", "WAM2", wam_keys)
        except GenesisCode7000 as exc:
            print(f"[WARN] {exc} Fallback auf gespeicherte Zeitreihen.")
            try:
                cached = load_cached_series()
            except (FileNotFoundError, KeyError, ValueError) as cache_exc:
                raise RuntimeError(f"Cache-Fallback für {exc.table} fehlgeschlagen: {cache_exc}") from exc

    def single(key, fetch):
        if cached is not None:
            return tuple(cached[(key, name)] for name in ("exp", "imp", "bal"))
        return fetch()

    def dual(key, fetch):
        if cached is not None:
            return tuple(cached[(key, name)] for name in ("exp_a", "imp_a", "bal_a", "exp_b", "imp_b", "bal_b"))
        return fetch()

    singles = {
        "aussenhandel_gesamt": single("aussenhandel_gesamt", lambda: extract_series(df_tot)),
        "aussenhandel_autos": single("aussenhandel_autos", lambda: extract_series(df_wam, {"WA87"})),
        "china_gesamt": single("china_gesamt", lambda: extract_series(df_cn_tot)),
        "china_autos": single("china_autos", lambda: extract_series(df_cn_wam, {"WA87"})),
    }
    duals = {
        "aussenhandel_stahl": dual("aussenhandel_stahl", lambda: (*extract_series(df_wam, {"WA72"}), *extract_series(df_wam, {"WA72", "WA73"}))),
        "aussenhandel_chemie": dual("aussenhandel_chemie", lambda: (*extract_series(df_wam, WA_CHEM_NARROW), *extract_series(df_wam, WA_CHEM_BROAD))),
        "china_stahl": dual("china_stahl", lambda: (*extract_series(df_cn_wam, {"WA72"}), *extract_series(df_cn_wam, {"WA72", "WA73"}))),
        "china_chemie": dual("china_chemie", lambda: (*extract_series(df_cn_wam, WA_CHEM_NARROW), *extract_series(df_cn_wam, WA_CHEM_BROAD))),
    }

    for lang in ("de", "en"):
        for k, vals in singles.items():
            render_single(k, lang, *vals)
        for k, vals in duals.items():
            render_dual(k, lang, *vals)
    print("Außenhandels-Grafiken erfolgreich erstellt.")
    write_aussenhandel_documentation(singles, duals)


if __name__ == "__main__":
    main(cache="--cache" in sys.argv)
