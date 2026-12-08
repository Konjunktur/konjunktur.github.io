import os, io, re, csv, json, sys, time, zipfile, requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import plotly.graph_objects as go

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
        "xlabel": "Monatswerte",
        "exp": "Exporte",
        "imp": "Importe",
        "bal": "Saldo (Exp. − Imp.)",
        "src": "Quelle: Statistisches Bundesamt | Stand: ",
        "date_fmt": "%d.%m.%Y",
        "comma": True,
        "sfx": "",
        "m_short": ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),
        "table_header": "Kennzahl",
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
        "xlabel": "Monthly values",
        "exp": "Exports",
        "imp": "Imports",
        "bal": "Balance (Exp. − Imp.)",
        "src": "Source: Federal Statistical Office | As of: ",
        "date_fmt": "%Y-%m-%d",
        "comma": False,
        "sfx": "_en",
        "m_short": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
        "table_header": "Indicator",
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
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    s = f"{float(val):.{dec}f}"
    return s.replace(".", ",") if use_comma else s


def fmt_axis_tick(val, use_comma):
    value = float(val)
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    s = f"{value:.1f}"
    return s.replace(".", ",") if use_comma else s


def compact_month_labels(months, lang):
    names = TEXTS[lang]["m_short"]
    return [f"{names[int(ym[5:7]) - 1]} {ym[2:4]}" for ym in months]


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
                "" if value is None or not np.isfinite(value) else fmt_num(value, use_comma)
                for value in values
            ]])
        indicator_width = 0.30 if len(rows) <= 3 else 0.27
        period_width = (1.0 - indicator_width) / max(1, len(chunk_labels))
        table = table_ax.table(
            cellText=cell_text,
            colLabels=[indicator_header, *chunk_labels],
            colWidths=[indicator_width] + [period_width] * len(chunk_labels),
            cellLoc="center", colLoc="center", bbox=(0, 0, 1, 1),
        )
        table.auto_set_font_size(False)
        table.set_fontsize(6.2 if len(rows) <= 3 else 5.7)
        header_row_height = table[0, 0].get_height() * 1.35
        body_row_height = table[1, 0].get_height()
        for (row, column), cell in table.get_celld().items():
            cell.set_height(header_row_height if row == 0 else body_row_height)
            cell.set_edgecolor("#E2E8F0")
            cell.set_linewidth(0.35)
            cell.get_text().set_ha("left" if column == 0 else "center")
            if column > 0 and row == 0:
                cell.get_text().set_fontsize(5.4)
            if row == 0:
                cell.set_facecolor("#E2E8F0")
                cell.get_text().set_weight("bold")
            elif column == 0:
                cell.set_facecolor("#F8FAFC")
                cell.get_text().set_weight("bold")
            else:
                cell.set_facecolor("white")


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
        m = re.search(r"([0-9A-Z\-]+_[0-9]+)", str(json.loads(rj.text).get("Status", {}).get("Content", "")))
        if not m:
            raise RuntimeError(f"Job-ID nicht gefunden für {table}: {rj.text[:250]}")
        raw = ""
        for _ in range(120):
            time.sleep(3)
            txt = _unpack(requests.post(f"{G_BASE}/resultfile", headers=headers, data={"name": m.group(1), "area": "all", "compress": "false", "language": "de"}, timeout=90))
            if not txt.lstrip().startswith("{"):
                raw = txt
                break
        if not raw:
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


def render_single(key, lang, exp, imp, bal):
    t = TEXTS[lang]
    ct = t["charts"][key]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])
    months = list(exp.index)
    x = np.arange(len(months))
    ve, vi, vb = exp.values, imp.values, bal.values

    all_vals = np.concatenate([ve, vi, vb, [0.0]])
    lo_raw, hi_raw = float(np.min(all_vals)), float(np.max(all_vals))
    span = max(hi_raw - lo_raw, 0.2)
    ymin = lo_raw - span * 0.12
    ymax = hi_raw + span * 0.14
    tick_pos = [i for i, ym in enumerate(months) if ym.endswith("-01") or ym.endswith("-07")]
    tick_labels = compact_month_labels([months[i] for i in tick_pos], lang)

    fig, ax = plt.subplots(figsize=(8.6, 5.2), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.92, top=0.79, bottom=0.23)
    fig.suptitle(ct["title"], x=0.09, y=0.96, ha="left", fontsize=11.0, fontweight="bold", color="#0F172A")
    fig.text(0.09, 0.915, ct["sub"], ha="left", fontsize=7.8, color="#64748B")

    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(-0.8, len(months) + 3.2)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_axis_tick(v, use_c)))
    ax.tick_params(axis="y", colors="#475569", labelsize=8.2, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=7.8, rotation=45, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.axhline(0, color="#94A3B8", lw=0.9, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")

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
        ax.scatter([x[-1]], [val_y], color=col, s=18, zorder=6)
        ax.text(x[-1] + 0.6, y_pos, fmt_num(val_y, use_c), fontsize=7.3, fontweight="bold", color=col, va="center", ha="left", zorder=6)

    ax.set_xticks(tick_pos)
    ax.set_xticklabels(tick_labels, rotation=45, ha="right")
    ax.text(0.5, -0.22, t["xlabel"], transform=ax.transAxes, ha="center", va="top", fontsize=8.2, color="#475569")
    ax.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.01), ncol=3, frameon=False, fontsize=7.8, columnspacing=1.4)
    fig.text(0.09, 0.015, f"{t['src']}{now_str}", fontsize=7.1, color="#64748B")
    fig.text(0.94, 0.015, "T.H.", fontsize=8.0, color="#94A3B8", ha="right")
    y_ticks = np.asarray(ax.get_yticks(), dtype=float)
    add_png_data_table(
        fig,
        compact_month_labels(months, lang),
        [
            (f"{t['exp']} ({t['unit']})", ve),
            (f"{t['imp']} ({t['unit']})", vi),
            (f"{t['bal']} ({t['unit']})", vb),
        ],
        t["table_header"],
        use_c,
        max_cols=13,
    )
    plt.savefig(os.path.join(OUT_DIR, f"{key}{t['sfx']}.png"), dpi=300)
    plt.close()

    _set_mobile_axis(months, tick_pos, lang)
    fp = go.Figure()
    fp.add_trace(go.Bar(x=months, y=[round(v, 1) for v in vb], customdata=[fmt_num(v, use_c) for v in vb], name=t["bal"], marker_color=bar_colors, opacity=0.45, hovertemplate=f"{t['bal']}: <b>%{{customdata}} {t['unit']}</b><extra></extra>"))
    fp.add_trace(go.Scatter(x=months, y=[round(v, 1) for v in ve], customdata=[fmt_num(v, use_c) for v in ve], name=t["exp"], mode="lines", line=dict(color="#1B3A6B", width=2.3), hovertemplate=f"{t['exp']}: <b>%{{customdata}} {t['unit']}</b><extra></extra>"))
    fp.add_trace(go.Scatter(x=months, y=[round(v, 1) for v in vi], customdata=[fmt_num(v, use_c) for v in vi], name=t["imp"], mode="lines", line=dict(color="#DC2626", width=2.3), hovertemplate=f"{t['imp']}: <b>%{{customdata}} {t['unit']}</b><extra></extra>"))
    fp.update_layout(
        title=dict(text=f"<b>{ct['title']}</b><br><span style='font-size:11.5px;color:#475569;'>{ct['sub']}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=15, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(orientation="h", x=0.0, y=1.01, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=10.5, color="#1E293B")),
        margin=dict(l=52, r=24, t=92, b=105), height=430,
        annotations=[
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left"),
            dict(text="T.H.", x=1.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right")
        ]
    )
    fp.update_xaxes(type="category", fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", tickmode="array", tickvals=[months[i] for i in tick_pos], ticktext=tick_labels, tickfont=dict(size=10.5, color="#475569"))
    fp.update_yaxes(range=[ymin, ymax], fixedrange=True, gridcolor="#E2E8F0", zeroline=True, zerolinecolor="#94A3B8", tickvals=y_ticks, ticktext=[fmt_axis_tick(v, use_c) for v in y_ticks], tickfont=dict(size=10.5, color="#475569"))
    if use_c:
        fp.update_layout(separators=",.")
    _write_clean_html(fp, os.path.join(OUT_DIR, f"{key}{t['sfx']}.html"))


def render_dual(key, lang, exp_a, imp_a, bal_a, exp_b, imp_b, bal_b):
    t = TEXTS[lang]
    ct = t["charts"][key]
    use_c = t["comma"]
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans"})
    now_str = datetime.now().strftime(t["date_fmt"])
    months = list(exp_a.index)
    x = np.arange(len(months))
    vea, via, vba = exp_a.values, imp_a.values, bal_a.values
    veb, vib, vbb = exp_b.values, imp_b.values, bal_b.values

    all_vals = np.concatenate([vea, via, vba, veb, vib, vbb, [0.0]])
    lo_raw, hi_raw = float(np.min(all_vals)), float(np.max(all_vals))
    span = max(hi_raw - lo_raw, 0.2)
    ymin = lo_raw - span * 0.12
    ymax = hi_raw + span * 0.14
    tick_pos = [i for i, ym in enumerate(months) if ym.endswith("-01") or ym.endswith("-07")]
    tick_labels = compact_month_labels([months[i] for i in tick_pos], lang)
    name_a, name_b = ct["lbl_a"], ct["lbl_b"]

    fig, ax = plt.subplots(figsize=(8.6, 5.7), dpi=300, facecolor="white")
    plt.subplots_adjust(left=0.09, right=0.92, top=0.72, bottom=0.21)
    fig.suptitle(ct["title"], x=0.09, y=0.96, ha="left", fontsize=11.0, fontweight="bold", color="#0F172A")
    fig.text(0.09, 0.915, ct["sub"], ha="left", fontsize=7.6, color="#64748B")

    ax.set_facecolor("#F8FAFC")
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(-0.8, len(months) + 3.2)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_axis_tick(v, use_c)))
    ax.tick_params(axis="y", colors="#475569", labelsize=8.2, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=7.8, rotation=45, length=3, color="#CBD5E1")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.axhline(0, color="#94A3B8", lw=0.9, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")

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
        ax.scatter([x[-1]], [val_y], color=col, s=15, zorder=6)
        ax.text(x[-1] + 0.6, y_pos, fmt_num(val_y, use_c), fontsize=7.0, fontweight="bold", color=col, va="center", ha="left", zorder=6)

    ax.set_xticks(tick_pos)
    ax.set_xticklabels(tick_labels, rotation=45, ha="right")
    ax.text(0.5, -0.20, t["xlabel"], transform=ax.transAxes, ha="center", va="top", fontsize=8.2, color="#475569")
    ax.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.01), ncol=2, frameon=False, fontsize=7.1, columnspacing=1.2)
    fig.text(0.09, 0.015, f"{t['src']}{now_str}", fontsize=7.1, color="#64748B")
    fig.text(0.94, 0.015, "T.H.", fontsize=8.0, color="#94A3B8", ha="right")
    y_ticks = np.asarray(ax.get_yticks(), dtype=float)
    add_png_data_table(
        fig,
        compact_month_labels(months, lang),
        [
            (f"{t['exp']} {name_a}", vea),
            (f"{t['imp']} {name_a}", via),
            (f"Saldo {name_a}", vba),
            (f"{t['exp']} {name_b}", veb),
            (f"{t['imp']} {name_b}", vib),
            (f"Saldo {name_b}", vbb),
        ],
        t["table_header"],
        use_c,
        max_cols=13,
    )
    plt.savefig(os.path.join(OUT_DIR, f"{key}{t['sfx']}.png"), dpi=300)
    plt.close()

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
        common = dict(x=months, y=[round(v, 1) for v in vals], customdata=[fmt_num(v, use_c) for v in vals], name=name, hovertemplate=f"{name}: <b>%{{customdata}} {t['unit']}</b><extra></extra>")
        if is_bar:
            fp.add_trace(go.Bar(**common, marker_color=colors, opacity=0.45))
        else:
            line_kw = dict(color=colors, width=width)
            if dash:
                line_kw["dash"] = dash
            fp.add_trace(go.Scatter(**common, mode="lines", line=line_kw))
    fp.update_layout(
        title=dict(text=f"<b>{ct['title']}</b><br><span style='font-size:11.5px;color:#475569;'>{ct['sub']}</span>", x=0.03, y=0.96, yanchor="top", font=dict(size=15, color="#0F172A", family="DejaVu Sans, sans-serif")),
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False, barmode="group",
        hoverlabel=dict(bgcolor="white", bordercolor="#CBD5E1", font=dict(size=10.5, color="#0F172A"), namelength=0),
        legend=dict(orientation="h", x=0.0, y=1.01, xanchor="left", yanchor="bottom", bgcolor="rgba(255,255,255,0)", font=dict(size=9.5, color="#1E293B")),
        margin=dict(l=52, r=24, t=124, b=105), height=465,
        annotations=[
            dict(text=f"{t['src']}{now_str}", x=0.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10, color="#64748B"), xanchor="left"),
            dict(text="T.H.", x=1.0, y=-0.31, xref="paper", yref="paper", showarrow=False, font=dict(size=10.5, color="#94A3B8"), xanchor="right")
        ]
    )
    fp.update_xaxes(type="category", fixedrange=True, tickangle=-45, showgrid=False, linecolor="#94A3B8", tickmode="array", tickvals=[months[i] for i in tick_pos], ticktext=tick_labels, tickfont=dict(size=10.5, color="#475569"))
    fp.update_yaxes(range=[ymin, ymax], fixedrange=True, gridcolor="#E2E8F0", zeroline=True, zerolinecolor="#94A3B8", tickvals=y_ticks, ticktext=[fmt_axis_tick(v, use_c) for v in y_ticks], tickfont=dict(size=10.5, color="#475569"))
    if use_c:
        fp.update_layout(separators=",.")
    _write_clean_html(fp, os.path.join(OUT_DIR, f"{key}{t['sfx']}.html"))


def main(cache=False):
    cached = load_cached_series() if cache else None

    if cached is None:
        wam_keys = "WA28,WA29,WA30,WA31,WA32,WA33,WA34,WA35,WA36,WA37,WA38,WA72,WA73,WA87"
        df_tot = fetch_genesis_trade("51000-0002", "2019")
        df_cn_tot = fetch_genesis_trade("51000-0004", "2019", "STLAH", "STLAH720")
        df_wam = fetch_genesis_trade("51000-0006", "2019", "WAM2", wam_keys)
        df_cn_wam = fetch_genesis_trade("51000-0008", "2019", "STLAH", "STLAH720", "WAM2", wam_keys)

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


if __name__ == "__main__":
    main(cache="--cache" in sys.argv)
