import argparse
import csv
import io
import os
import re
import sys
import time
import zipfile
from datetime import datetime

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import plotly.graph_objects as go
import requests
from openpyxl import Workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from chart_style import (
    PNG_LEFT, PNG_RIGHT, PNG_BOTTOM, PNG_TOP,
    PNG_TITLE_Y, PNG_TITLE_FONTSIZE, PNG_SUBTITLE_FONTSIZE, PNG_LEGEND_FONTSIZE,
    HTML_TITLE_Y, HTML_LEGEND_Y, HTML_MARGIN_BOTTOM, HTML_FOOTER_Y,
    RESPONSIVE_XAXIS_JS, compact_period_label, fmt_num_1, add_png_footer,
    legend_kwargs, place_end_labels, png_subtitle_top,
)
from excel_doc_utils import (
    pp_excel_title, pp_excel_section, pp_excel_formula_section,
    pp_recession_sources, pp_excel_stand,
)

CACHE_PATH = os.path.join(ROOT, "data", "cache", "loehne_serien.csv")
OUT_DIR = os.path.join(ROOT, "static", "loehne")
DOWN_DIR = os.path.join(ROOT, "static", "downloads")
G_BASE = "https://www-genesis.destatis.de/genesisWS/rest/2020/data"
D_USER = os.environ.get("DESTATIS_USER", "")
D_PASS = os.environ.get("DESTATIS_PASS", "")
DESTATIS_TABLES = ["81000-0032", "61111-0001", "62221-0001"]

NAVY = "#1B3A6B"
TEAL = "#0E7490"
AMBER = "#D97706"
GREEN = "#059669"
RED = "#DC2626"
SLATE = "#64748B"
VIOLET = "#7C3AED"

SVR_SPANS = [(1992, 1993), (2001, 2003), (2008, 2009), (2020, 2020)]
BIP_SPANS = [(2023, 2024)]
SVR_COLOR = "#E2E8F0"
BIP_COLOR = "#93C5FD"
GAP_SLOTS = 3

TXT = {
    "de": {
        "comma": True,
        "date_fmt": "%d.%m.%Y",
        "src": "Quelle: Statistisches Bundesamt (Destatis), eigene Berechnungen | Stand: ",
        "src_mw": "Quelle: Statistisches Bundesamt (Destatis), Mindestlohnkommission/BMAS, eigene Berechnungen | Stand: ",
        "sfx": "",
        "gap": "",
        "annual": "Jahreswerte",
        "quarter": "Quartalswerte",
        "trennung": "Jahreswerte | vorliegende Quartale des laufenden Jahres",
        "c1_t": "Löhne und Verteilungsspielraum",
        "c1_s": "Veränderung gegenüber dem Vorjahr in % | 1992–aktuell, rechts neben der Trennlücke die vorliegenden Quartale des laufenden Jahres",
        "c1_l": ["Arbeitnehmerentgelt je Stunde (Inland)", "Verteilungsspielraum (VPI)", "Stabilitätsorientierter Verteilungsspielraum (2-%-Ziel EZB)"],
        "c1_e": "Die nominalen Stundenlöhne steigen im Schnitt um die Summe aus Produktivitätsfortschritt und Teuerung; der stabilitätsorientierte Spielraum unterstellt statt der tatsächlichen Inflation das 2-%-Ziel der EZB und liegt deshalb darüber, solange die Inflation unter dem Ziel bleibt. Nachdem die Löhne 1992 noch über dem Spielraum lagen, blieben sie in der Folge fast durchgehend dahinter zurück. Die Pandemiejahre 2020 und 2021 markierten eine vorübergehende Ausnahme mit Einbrüchen und anschließenden Nachholeffekten.",
        "c2_t": "Ausschöpfung des Verteilungsspielraums",
        "c2_s": "Verteilungsspielraum ausgeschöpft (+) / nicht ausgeschöpft (-)",
        "c2_l": ["Lohnlücke gegenüber VPI-Spielraum", "Lohnlücke gegenüber 2-%-Ziel"],
        "c2_e": "Die Lohnlücke misst, inwieweit die Löhne den kosten- und preisneutralen Spielraum ausschöpfen; negative Werte zeigen Nachholbedarf. Nach den Arbeitsmarktreformen 2003–2005 rutschte die Ausschöpfung 2004–2007 tief ins Negative – Ausdruck einer stark geschwächten Verhandlungsmacht der Beschäftigten. In den letzten drei Jahren war der Zuwachs mehr als ausreichend, um den Spielraum voll auszuschöpfen; den kumulierten Rückstand des Gesamtzeitraums konnte er jedoch nicht schließen.",
        "c3_t": "Lohnentwicklung und Verteilungsspielraum seit 1991",
        "c3_s": "Index 1991 = 100 | 1991–aktuell, rechts neben der Trennlücke die vorliegenden Quartale des laufenden Jahres",
        "c3_l": ["Arbeitnehmerentgelt je Stunde (Inland)", "Verteilungsspielraum (VPI)", "Stabilitätsorientierter Verteilungsspielraum (2-%-Ziel EZB)"],
        "c3_e": "Seit der Wiedervereinigung 1991 ist die Lohnentwicklung hinter dem kosten- und preisneutralen Spielraum zurückgeblieben; 2025 liegt das Arbeitnehmerentgelt je Stunde deutlich unter dem VPI- und dem EZB-Ziel-Spielraum. Der Abstand zwischen dem 2-%-Ziel und dem tatsächlichen Verbraucherpreisindex belegt, dass die Inflation über weite Strecken unter dem Ziel blieb. Die Beschäftigten erhielten damit nicht nur einen Teil des Produktivitätsfortschritts nicht, sie trugen auch die Inflationslast. Die kumulierte Betrachtung macht deutlich, dass die jüngste Aufholphase den historischen Rückstand bislang nicht aufgeholt hat.",
        "c4_t": "Lohnentwicklung und Verteilungsspielraum seit Beginn der EWU",
        "c4_s": "Index 1999 = 100 | Beginn der Europäischen Währungsunion, rechts neben der Trennlücke die vorliegenden Quartale des laufenden Jahres",
        "c4_l": ["Arbeitnehmerentgelt je Stunde (Inland)", "Verteilungsspielraum (VPI)", "Stabilitätsorientierter Verteilungsspielraum (2-%-Ziel EZB)"],
        "c4_e": "Auch wenn man mit dem Beginn der Europäischen Währungsunion 1999 ansetzt, bleibt eine Lücke zwischen der Lohnentwicklung und dem Verteilungsspielraum bestehen. Die auseinanderlaufenden Linien des 2-%-Ziel-Spielraums und des VPI-Spielraums zeigen, dass die Inflation über lange Zeit unter dem Ziel der EZB lag. Über niedrige Inflationsraten hat dies zu einer realen Abwertung gegenüber den Handelspartnern und zu hohen Export- und Leistungsbilanzüberschüssen beigetragen. Das 2-%-Ziel ist deshalb der geeignete Maßstab für stabilitätsorientiertes Lohnwachstum, um Lohn-Preis- und Deflationsspiralen zu vermeiden.",
        "c5_t": "Nominale Stundenlöhne und Konsumausgaben der privaten Haushalte",
        "c5_s": "Veränderung gegenüber dem Vorjahr in % | 1992–aktuell, rechts neben der Trennlücke die vorliegenden Quartale des laufenden Jahres",
        "c5_l": ["Arbeitnehmerentgelt je Stunde (Inland)", "Konsumausgaben der privaten Haushalte"],
        "c5_e": "Von 1992 bis 2025 sind die nominalen Stundenlöhne und die privaten Konsumausgaben über Jahrzehnte hinweg eng gleichgelaufen; allein die Pandemiejahre 2020/2021 bilden eine vorübergehende Ausnahme. Der enge Gleichlauf unterstreicht, dass Löhne die Kaufkraft und damit den privaten Konsum unmittelbar bestimmen. Trotz nomineller Zuwächse bleibt der Konsum schwach: Im zweiten Quartal 2026 stiegen die privaten Konsumausgaben real nur um 0,1 % gegenüber dem Vorjahr. Angemessene Lohnzuwächse sind daher nicht nur für die Haushalte, sondern für eine ausgewogene gesamt- wirtschaftliche Entwicklung entscheidend.",
        "c6_t": "Reale Arbeitnehmerentgelte je Stunde",
        "c6_s": "Index 2019 = 100 | nominales Arbeitnehmerentgelt je Stunde, deflationiert mit dem VPI",
        "c6_l": ["Reales Arbeitnehmerentgelt je Stunde"],
        "c6_e": "Die mit dem Verbraucherpreisindex deflationierten Arbeitnehmerentgelte je Stunde fielen 2021 in der Nachwelle der Pandemie und 2022 infolge der durch den Ukraine-Krieg ausgelösten hohen Inflation. Seit 2023 erholen sich die realen Löhne deutlich und liegen zuletzt rund 5 % über dem Niveau von 2019. Damit haben die Beschäftigten einen erheblichen Teil der Kaufkraftverluste der energiepreisgetriebenen Teuerungsphase wieder aufgeholt. Die Entwicklung zeigt, dass kräftige Lohnabschlüsse in der Aufholphase die Binnennachfrage gestützt haben.",
        "c7_t": "Gesetzlicher Mindestlohn nominal und real",
        "c7_s": "Ab 2015 | Euro je Stunde / Index 2015 = 100 (real, deflationiert mit dem VPI)",
        "c7_l": ["Mindestlohn nominal (EUR je Stunde)", "Mindestlohn real (2015 = 100)"],
        "c7_e": "Der gesetzliche Mindestlohn ist seit seiner Einführung 2015 mehrfach angehoben worden und lag zuletzt bei knapp 14 Euro je Stunde. Real, also um die Teuerung bereinigt, blieb er zeitweise hinter der nominalen Entwicklung zurück, hat aber insgesamt deutlich an Kaufkraft gewonnen. Er gilt als wesentlicher Treiber der Lohnzuwächse im Niedriglohnbereich und erklärt einen erheblichen Teil der jüngsten realen Lohnzuwächse. Die Mindestlohnentwicklung verdeutlicht, dass gezielte Eingriffe an der unteren Einkommensgrenze die Einkommensverteilung und den privaten Konsum spürbar beeinflussen.",
        "c8_t": "Reale Tarifverdienste je Stunde",
        "c8_s": "Index 2019 = 100 | tariflicher Stundenverdienst ohne Sonderzahlungen, deflationiert mit dem VPI",
        "c8_l": ["Reale Tarifverdienste je Stunde"],
        "c8_e": "Die realen Tarifverdienste je Stunde – der tarifliche Stundenverdienst ohne Sonderzahlungen, bereinigt um den VPI – sind bis 2022 deutlich gefallen und ab 2023 wieder gestiegen. Ihr Vorkrisenniveau von 2019 haben sie bis zuletzt jedoch noch nicht wieder erreicht. Damit haben sich die tariflich vereinbarten Entgelte deutlich schwächer entwickelt als die allgemeine Arbeitnehmervergütung. Das deutet auf eine schwache Verhandlungsposition der Gewerkschaften hin, deren Abschlüsse hinter der Lohnentwicklung insgesamt zurückbleiben.",
        "c9_t": "Verwendungsanteile am nominalen BIP in %",
        "c9_s": "Anteil am nominalen Bruttoinlandsprodukt in % | 1991–aktuell, rechts neben der Trennlücke die vorliegenden Quartale des laufenden Jahres",
        "c9_l": ["Konsumausgaben der privaten Haushalte", "Exporte", "Importe", "Bruttoanlageinvestitionen", "Ausrüstungsinvestitionen"],
        "c9_e": "Der private Konsum stellte 1991 mit mehr als 50 % den mit Abstand größten Verwendungsanteil dar und liegt auch heute darüber; seine Bedeutung ist seit der Wiedervereinigung nur leicht gesunken. Die Exporte sind dagegen deutlich gestiegen, und die Schere zwischen Exporten und Importen hat sich ab 2003 – mit Beginn der Arbeitsmarktreformen und des damit verbundenen „Wage Dumping“ – geöffnet und ist seither nicht wieder geschlossen. Gleichzeitig blieben die Bruttoanlageinvestitionen hinter dem Niveau der 1990er-Jahre zurück. Besonders markant ist der Rückgang der Ausrüstungsinvestitionen von 9,9 % des BIP 1991 über 7,6 % im Jahr 1999 auf 6,1 % im Jahr 2025; niedrige Löhne verringern den Anreiz, in arbeitssparende Technik zu investieren.",
        "c10_t": "Gesamtwirtschaftliche Entwicklung im Vergleich",
        "c10_s": "Index 1991 = 100 | nominale Werte | 1991–aktuell, rechts neben der Trennlücke die vorliegenden Quartale des laufenden Jahres",
        "c10_l": ["Exporte", "Arbeitnehmerentgelte", "Konsumausgaben der privaten Haushalte", "Bruttoanlageinvestitionen"],
        "c10_e": "Im langfristigen Vergleich seit 1991 zeigt sich ein beeindruckender Anstieg der Exporte, während die Arbeitnehmerentgelte und die privaten Konsumausgaben nur vergleichsweise moderat und weitgehend parallel gewachsen sind. Die Bruttoanlageinvestitionen hinken der Gesamtentwicklung deutlich hinterher. Die Schere zwischen exportgetriebenem Wachstum und schwacher Binnennachfrage belegt die außenwirtschaftlichen Ungleichgewichte. Ein stabiles, produktivitätsorientiertes Lohnwachstum wäre der zentrale Hebel, um Konsum, Kapazitätsauslastung und private Investitionen zugleich zu stärken.",
        "leg_svr": "Rezession/Schwäche (SVR)",
        "leg_bip": "Reales BIP < 0 % gg. Vj. (2023/2024)",
        "eur": "EUR je Stunde",
        "idx": "Index",
        "pct": "%",
        "pp": "Prozentpunkte",
    },
    "en": {
        "comma": False,
        "date_fmt": "%Y-%m-%d",
        "src": "Source: Federal Statistical Office (Destatis), own calculations | As of: ",
        "src_mw": "Source: Federal Statistical Office (Destatis), Minimum Wage Commission/BMAS, own calculations | As of: ",
        "sfx": "_en",
        "gap": "",
        "annual": "Annual values",
        "quarter": "Quarterly values",
        "trennung": "Annual values | available quarters of the current year",
        "c1_t": "Wages and Scope for Distribution",
        "c1_s": "Year-on-year change in % | 1992 to present, available quarters of the current year to the right of the break",
        "c1_l": ["Compensation of employees per hour (domestic)", "Scope for distribution (CPI)", "Stability-oriented scope (ECB 2% target)"],
        "c1_e": "On average, nominal hourly wages rise by productivity growth plus inflation; the stability-oriented scope substitutes the ECB's 2% target for actual inflation and is therefore higher as long as inflation stays below target. After exceeding the scope in 1992, wages subsequently remained below it almost continuously. The pandemic years 2020 and 2021 were a temporary exception, with sharp declines followed by catch-up effects.",
        "c2_t": "Utilisation of the Scope for Distribution",
        "c2_s": "Scope for distribution utilised (+) / not utilised (-)",
        "c2_l": ["Wage gap vs. CPI-based scope", "Wage gap vs. 2% target"],
        "c2_e": "The wage gap measures the extent to which wages utilise the cost- and price-neutral scope; negative values indicate a need to catch up. After the labour-market reforms of 2003–2005, utilisation slipped deep into negative territory in 2004–2007, reflecting a sharply weakened bargaining position of employees. Wage growth in the last three years was more than sufficient to fully utilise the scope, but it did not close the cumulative shortfall over the whole period.",
        "c3_t": "Wage Trends and Scope for Distribution since 1991",
        "c3_s": "Index 1991 = 100 | 1991 to present, available quarters of the current year to the right of the break",
        "c3_l": ["Compensation of employees per hour (domestic)", "Scope for distribution (CPI)", "Stability-oriented scope (ECB 2% target)"],
        "c3_e": "Since reunification in 1991, wage growth has fallen behind the cost- and price-neutral scope; by 2025 compensation per hour is clearly below both the CPI-based and the ECB-target-based scope. The distance between the 2% target and the actual consumer price index shows that inflation remained below target for long periods. Employees therefore not only missed out on part of the productivity gains, they also bore the burden of inflation. The cumulative view makes clear that the recent catch-up has not yet offset the historical shortfall.",
        "c4_t": "Wage Trends and Scope for Distribution since the Start of EMU",
        "c4_s": "Index 1999 = 100 | start of Economic and Monetary Union, available quarters of the current year to the right of the break",
        "c4_l": ["Compensation of employees per hour (domestic)", "Scope for distribution (CPI)", "Stability-oriented scope (ECB 2% target)"],
        "c4_e": "Even when the starting point is the beginning of Economic and Monetary Union in 1999, a gap remains between wage growth and the scope for distribution. The widening distance between the scope based on the ECB's 2% target and the CPI-based scope shows that inflation stayed below target for an extended period. Through low inflation rates this contributed to a real depreciation vis-à-vis trading partners and to large export and current account surpluses. The 2% target is therefore the appropriate benchmark for stability-oriented wage growth in order to avoid upward and downward wage and price spirals.",
        "c5_t": "Nominal Hourly Wages and Private Household Consumption Expenditure",
        "c5_s": "Year-on-year change in % | 1992 to present, available quarters of the current year to the right of the break",
        "c5_l": ["Compensation of employees per hour (domestic)", "Private household consumption expenditure"],
        "c5_e": "From 1992 to 2025, nominal hourly wages and nominal private consumption expenditure moved closely in tandem over decades; only the pandemic years 2020/2021 were a temporary exception. This close co-movement underlines that wages directly determine purchasing power and thus private consumption. Despite nominal gains, consumption remains weak: in the second quarter of 2026 real private household consumption rose by a mere 0.1% year-on-year. Adequate wage growth is therefore crucial not only for households but for balanced overall economic development.",
        "c6_t": "Real Compensation per Hour",
        "c6_s": "Index 2019 = 100 | nominal compensation per hour deflated by the CPI",
        "c6_l": ["Real compensation per hour"],
        "c6_e": "Real compensation per hour, deflated by the consumer price index, fell in 2021 in the aftermath of the pandemic and in 2022 because of the high inflation triggered by the war in Ukraine. Since 2023 real wages have recovered markedly and are now around 5% above their 2019 level. Employees have thus regained a substantial part of the purchasing power lost during the energy-price-driven inflation phase. The recovery shows that strong wage settlements supported domestic demand.",
        "c7_t": "Statutory Minimum Wage, Nominal and Real",
        "c7_s": "From 2015 | EUR per hour / index 2015 = 100 (real, deflated by the CPI)",
        "c7_l": ["Minimum wage nominal (EUR per hour)", "Minimum wage real (2015 = 100)"],
        "c7_e": "The statutory minimum wage has been raised several times since its introduction in 2015 and recently stood at just under 14 euros per hour. In real terms, adjusted for inflation, it at times lagged the nominal increases but has overall gained considerable purchasing power. It is a major driver of wage growth in the low-wage segment and explains a significant share of recent real wage gains. The minimum wage trend shows that targeted interventions at the lower end of the income distribution noticeably affect both the distribution of income and private consumption.",
        "c8_t": "Real Negotiated Wages per Hour",
        "c8_s": "Index 2019 = 100 | negotiated hourly wages excluding special payments, deflated by the CPI",
        "c8_l": ["Real negotiated wages per hour"],
        "c8_e": "Real negotiated wages per hour — the negotiated hourly wage excluding special payments, adjusted for the CPI — fell markedly until 2022 and have risen again since 2023. They have not yet regained their pre-crisis level of 2019, however. Collectively agreed pay has therefore developed significantly more weakly than overall employee compensation. This points to a weak bargaining position of trade unions, whose settlements lag behind wage growth more generally.",
        "c9_t": "Expenditure Shares of Nominal GDP in %",
        "c9_s": "Share of nominal GDP in % | 1991 to present, available quarters of the current year to the right of the break",
        "c9_l": ["Private household consumption expenditure", "Exports", "Imports", "Gross fixed capital formation", "Equipment investment"],
        "c9_e": "In 1991 private consumption accounted for more than 50% of GDP and remained by far the largest component; its importance has declined only slightly since reunification. Exports, by contrast, rose substantially and the gap between exports and imports widened from 2003, when the labour-market reforms and the associated wage dumping took effect; it has not closed since. At the same time, gross fixed capital formation stayed below its 1990s level. Most striking is the decline in equipment investment from 9.9% of GDP in 1991 via 7.6% in 1999 to 6.1% in 2025; low wages reduce the incentive to invest in labour-saving technology.",
        "c10_t": "Overall Economic Development in Comparison",
        "c10_s": "Index 1991 = 100 | nominal values | 1991 to present, available quarters of the current year to the right of the break",
        "c10_l": ["Exports", "Compensation of employees", "Private household consumption expenditure", "Gross fixed capital formation"],
        "c10_e": "The long-run comparison from 1991 shows an impressive rise in exports, while compensation of employees and private consumption grew only moderately and roughly in parallel. Gross fixed capital formation has clearly lagged the overall trend. The divergence between export-driven growth and weak domestic demand illustrates Germany's external imbalances. Stable, productivity-oriented wage growth would be the key lever to strengthen consumption, capacity utilisation and private investment at the same time.",
        "leg_svr": "Recession/weakness (GCEE)",
        "leg_bip": "Real GDP < 0% YoY (2023/2024)",
        "eur": "EUR per hour",
        "idx": "Index",
        "pct": "%",
        "pp": "percentage points",
    },
}


def _extract_payload(resp):
    if resp.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            return zf.read(next(n for n in zf.namelist() if n.endswith(".csv"))).decode("utf-8", errors="replace")
    return resp.text


def get_destatis(table, startyear="1991"):
    if not D_USER or not D_PASS:
        raise RuntimeError("DESTATIS_USER oder DESTATIS_PASS fehlt.")
    headers = {"username": D_USER, "password": D_PASS, "Content-Type": "application/x-www-form-urlencoded"}
    data = {"name": table, "area": "all", "compress": "false", "format": "ffcsv", "language": "de", "startyear": startyear}
    r = requests.post(f"{G_BASE}/tablefile", headers=headers, data=data, timeout=90)
    r.raise_for_status()
    raw = _extract_payload(r)
    if raw.lstrip().startswith("{"):
        job = requests.post(f"{G_BASE}/tablefile", headers=headers, data={**data, "job": "true"}, timeout=90)
        match = re.search(r"([0-9A-Z\-]+_[0-9]+)", str(job.json().get("Status", {}).get("Content", "")))
        if not match:
            raise RuntimeError(f"Destatis-Job-ID nicht gefunden für {table}")
        raw = ""
        for _ in range(36):
            time.sleep(2.5)
            txt = _extract_payload(requests.post(
                f"{G_BASE}/resultfile", headers=headers,
                data={"name": match.group(1), "area": "all", "compress": "false", "language": "de"}, timeout=90,
            ))
            if not txt.lstrip().startswith("{"):
                raw = txt
                break
        if not raw:
            raise RuntimeError(f"Destatis-Job für {table} nicht rechtzeitig fertig.")
    rows = [row for row in csv.reader(io.StringIO(raw), delimiter=";", quotechar='"') if len(row) >= 5]
    header = [str(h).strip() for h in rows.pop(0)]
    return pd.DataFrame([row[:len(header)] for row in rows if len(row) >= len(header)], columns=header)


def load_cache():
    if not os.path.isfile(CACHE_PATH):
        raise FileNotFoundError(f"Lohn-Cache fehlt: {CACHE_PATH}")
    df = pd.read_csv(CACHE_PATH, sep=";", dtype={"period": str, "series": str})
    out = {}
    for period, group in df.groupby("period"):
        out[str(period)] = dict(zip(group["series"], [float(v) for v in group["value"]]))
    return out


def fetch_live_tables():
    tables = {}
    for table in DESTATIS_TABLES:
        try:
            tables[table] = get_destatis(table)
        except Exception as exc:
            print(f"[WARN] Destatis {table} nicht abrufbar: {exc}")
    return tables


def series_value(cache, period, key, default=np.nan):
    return float(cache.get(str(period), {}).get(key, default))


def years(cache):
    return sorted(int(p) for p in cache if re.fullmatch(r"\d{4}", p))


def quarters(cache, n=None):
    qs = sorted(p for p in cache if re.fullmatch(r"\d{4}-Q[1-4]", p))
    if not qs:
        return []
    current = [q for q in qs if q.startswith(qs[-1][:4])]
    return current[-n:] if n else current


def axis(annual_years, qtrs):
    labels = [str(y) for y in annual_years] + [""] + [compact_period_label(q, "de") for q in qtrs]
    return labels, len(annual_years)


def yoy(series, periods):
    out = []
    for i, period in enumerate(periods):
        if not period:
            out.append(np.nan)
            continue
        prior = str(int(period[:4]) - 1) + period[4:]
        if i > 0 and re.fullmatch(r"\d{4}", period) and prior in series:
            out.append((series[period] / series[prior] - 1.0) * 100.0)
        elif i > 0 and re.fullmatch(r"\d{4}-Q[1-4]", period) and prior in series:
            out.append((series[period] / series[prior] - 1.0) * 100.0)
        else:
            out.append(np.nan)
    return np.array(out, dtype=float)


def build_series(cache, qtrs):
    annual_years = years(cache)
    q_comp = {}
    q_prod = {}
    q_cons_growth = {}
    all_tariff_q = sorted(p for p in cache if re.fullmatch(r"\d{4}-Q[1-4]", p) and "q_tariff" in cache[p])
    last_tariff = series_value(cache, all_tariff_q[-1], "q_tariff", np.nan) if all_tariff_q else np.nan
    for q in qtrs:
        year = q[:4]
        tq = series_value(cache, q, "q_tariff", np.nan)
        if not np.isfinite(tq):
            tq = last_tariff
        base = [series_value(cache, f"{year}-Q{i}", "q_tariff", np.nan) for i in range(1, 5)]
        base = [v if np.isfinite(v) else last_tariff for v in base]
        base = [v for v in base if np.isfinite(v)]
        comp_base = series_value(cache, year, "comp_hour", np.nan)
        if not np.isfinite(comp_base):
            comp_years = [y for y in years(cache) if np.isfinite(series_value(cache, y, "comp_hour", np.nan))]
            comp_base = series_value(cache, max(comp_years), "comp_hour", np.nan) if comp_years else np.nan
        if np.isfinite(tq) and base and np.isfinite(comp_base):
            q_comp[q] = comp_base * tq / float(np.mean(base))
        prod_now, prod_prev = series_value(cache, year, "prod_hour", np.nan), series_value(cache, int(year) - 1, "prod_hour", np.nan)
        q_prod[q] = (prod_now / prod_prev - 1.0) * 100.0 if np.isfinite(prod_now) and np.isfinite(prod_prev) and prod_prev else np.nan
        prev = f"{int(year) - 1}-Q{q[-1]}"
        cq, cp = series_value(cache, q, "q_cons"), series_value(cache, prev, "q_cons")
        if np.isfinite(cq) and np.isfinite(cp) and cp:
            q_cons_growth[q] = (cq / cp - 1.0) * 100.0

    comp, cons, gdp = {}, {}, {}
    for y in annual_years:
        comp[str(y)] = series_value(cache, y, "comp_hour")
        cons[str(y)] = series_value(cache, y, "cons")
        gdp[str(y)] = series_value(cache, y, "gdp_nom")
    comp.update({q: v for q, v in q_comp.items() if np.isfinite(v)})
    cons.update({q: series_value(cache, q, "q_cons") for q in qtrs})
    gdp.update({q: series_value(cache, q, "q_gdp_nom") for q in qtrs})

    return {
        "comp": comp, "cons": cons, "gdp": gdp, "prod": q_prod,
        "q_comp_growth": q_comp, "q_cons_growth": q_cons_growth,
        "q_infl": {q: (series_value(cache, q, "q_cpi_rate") if np.isfinite(series_value(cache, q, "q_cpi_rate", np.nan))
                       else series_value(cache, q[:4], "cpi_rate", np.nan)) for q in qtrs},
        "infl": {str(y): series_value(cache, y, "cpi_rate") for y in annual_years},
        "tariff": {str(y): series_value(cache, y, "tariff") for y in annual_years},
        "q_tariff": {q: series_value(cache, q, "q_tariff") for q in qtrs},
        "minwage": {str(y): series_value(cache, y, "minwage") for y in annual_years},
    }


def combined(values, annual_years, qtrs):
    arr = [values.get(str(y), np.nan) for y in annual_years] + [np.nan]
    arr += [values.get(q, np.nan) for q in qtrs]
    return np.array(arr, dtype=float)


def effective_vpi(cache, year):
    """VPI-Stand; für das laufende Jahr ohne Teuerungsrate mit der letzten Rate fortgeschrieben."""
    value = series_value(cache, year, "vpi", np.nan)
    rate = series_value(cache, year, "cpi_rate", np.nan)
    if not np.isfinite(value) or np.isfinite(rate):
        return value
    prior = [series_value(cache, y, "cpi_rate", np.nan) for y in years(cache) if y < int(year)]
    prior = [r for r in prior if np.isfinite(r)]
    last_rate = prior[-1] if prior else 0.0
    previous = series_value(cache, int(year) - 1, "vpi", np.nan)
    return previous * (1.0 + last_rate / 100.0) if np.isfinite(previous) else value


def cumulative_index(growth, periods, base):
    """Kumulierter Index eines Zuwachses in %; Basisjahr = 100.

    Jahreswerte werden mit (1 + Zuwachs/100) fortgeschrieben, Quartalswerte
    mit der vierten Wurzel des Jahreszuwachses. Fehlende Werte werden mit dem
    zuletzt verfügbaren Zuwachs fortgeschrieben.
    """
    base_year = int(base)
    annual_years = [int(p) for p in periods if re.fullmatch(r"\d{4}", p)]
    last_year = max(annual_years)
    annual = {}
    level = 100.0
    last_g = np.nan
    for y in range(base_year, last_year + 1):
        if y > base_year:
            g = growth.get(str(y), np.nan)
            if np.isfinite(g):
                last_g = g
            if np.isfinite(last_g):
                level *= 1.0 + last_g / 100.0
        annual[str(y)] = level

    out = {}
    for p in periods:
        if not p:
            continue
        if re.fullmatch(r"\d{4}", p):
            out[p] = annual.get(p, np.nan)
            continue
        match = re.fullmatch(r"(\d{4})-Q([1-4])", p)
        if not match:
            continue
        y, q = int(match.group(1)), int(match.group(2))
        value = annual.get(str(y - 1), np.nan)
        if not np.isfinite(value):
            value = annual.get(str(y), np.nan)
        for k in range(1, q + 1):
            g = growth.get(f"{y}-Q{k}", np.nan)
            if not np.isfinite(g):
                g = growth.get(str(y), np.nan)
            if not np.isfinite(g):
                g = last_g
            if np.isfinite(g):
                value *= (1.0 + g / 100.0) ** 0.25
        out[p] = value
    return out


def build_charts(cache, s):
    years_all = [y for y in years(cache) if y >= 1991 and np.isfinite(series_value(cache, y, "comp_hour"))]
    qtrs = quarters(cache)
    qset = set(qtrs)
    periods = [str(y) for y in years_all] + [""] + qtrs

    prod_growth = {}
    for y in years_all:
        a, b = series_value(cache, y, "prod_hour", np.nan), series_value(cache, y - 1, "prod_hour", np.nan)
        prod_growth[str(y)] = (a / b - 1.0) * 100.0 if np.isfinite(a) and np.isfinite(b) and b else np.nan
    prod_growth.update(s["prod"])

    wage_growth = yoy(s["comp"], periods)
    cons_growth = yoy(s["cons"], periods)
    scope_vpi = np.array([
        (prod_growth.get(p, np.nan) if p else np.nan)
        + (s["infl"].get(p, s["q_infl"].get(p, np.nan)) if p else np.nan)
        for p in periods
    ], dtype=float)
    scope_2 = np.array([
        (prod_growth.get(p, np.nan) if p else np.nan) + 2.0 if p else np.nan
        for p in periods
    ], dtype=float)

    def idx_map(values, base):
        b = values.get(str(base), np.nan)
        return {p: (v / b * 100.0 if np.isfinite(v) and np.isfinite(b) and b else np.nan) for p, v in values.items()}

    vpi_growth = {p: v for p, v in zip(periods, scope_vpi) if p}
    ecb_growth = {p: v for p, v in zip(periods, scope_2) if p}

    wage_91, wage_99 = idx_map(s["comp"], 1991), idx_map(s["comp"], 1999)
    vpi_91, ecb_91 = cumulative_index(vpi_growth, periods, 1991), cumulative_index(ecb_growth, periods, 1991)
    vpi_99, ecb_99 = cumulative_index(vpi_growth, periods, 1999), cumulative_index(ecb_growth, periods, 1999)

    comp_2019_real = series_value(cache, 2019, "comp_hour") / series_value(cache, 2019, "vpi")
    tariff_2019_real = series_value(cache, 2019, "tariff") / series_value(cache, 2019, "vpi")
    real_comp = {p: (v / effective_vpi(cache, p[:4]) / comp_2019_real * 100.0 if p else np.nan)
                 for p, v in s["comp"].items()}
    real_tariff = {p: (v / effective_vpi(cache, p[:4]) / tariff_2019_real * 100.0 if re.fullmatch(r"\d{4}", p) else np.nan) for p, v in s["tariff"].items()}
    real_tariff.update({q: (v / effective_vpi(cache, q[:4]) / tariff_2019_real * 100.0) for q, v in s["q_tariff"].items()})

    mw_years = [y for y in years(cache) if np.isfinite(s["minwage"].get(str(y), np.nan))]
    mw_nom = {str(y): s["minwage"][str(y)] for y in mw_years}
    mw_2015_real = s["minwage"]["2015"] / series_value(cache, 2015, "vpi")
    mw_real = {str(y): (s["minwage"][str(y)] / effective_vpi(cache, y) / mw_2015_real * 100.0) for y in mw_years}

    shares = {}
    for key in ("cons", "exp", "imp", "gfc", "equip"):
        vals = {}
        for p in periods:
            if not p:
                continue
            v = series_value(cache, p, "q_" + key if p in qset else key, np.nan)
            g = s["gdp"].get(p, np.nan)
            if np.isfinite(v) and np.isfinite(g) and g:
                vals[p] = v / g * 100.0
        shares[key] = vals

    index10 = {}
    for key in ("exp", "comp", "cons", "gfc"):
        vals = {}
        base = series_value(cache, 1991, "exp" if key == "exp" else key if key != "comp" else "comp_hour")
        for p in periods:
            if not p:
                continue
            v = s[key].get(p, np.nan) if key in ("comp", "cons") else series_value(cache, p, "q_exp" if p in qset else key, np.nan)
            if np.isfinite(v) and np.isfinite(base) and base:
                vals[p] = v / base * 100.0
        index10[key] = vals

    def series(label, values, color, dash="solid", width=2.1):
        return {"label": label, "values": combined(values, years_all, qtrs), "color": color, "dash": dash, "width": width}

    wage_label, vpi_label, ecb_label = TXT["de"]["c3_l"]
    c1 = [
        series(wage_label, {p: v for p, v in zip(periods, wage_growth) if p}, NAVY),
        series(vpi_label, vpi_growth, TEAL, "dash"),
        series(ecb_label, ecb_growth, AMBER, "dot", 1.8),
    ]
    c2 = [
        series(TXT["de"]["c2_l"][0], {p: wage_growth[i] - scope_vpi[i] for i, p in enumerate(periods) if p}, NAVY),
        series(TXT["de"]["c2_l"][1], {p: wage_growth[i] - scope_2[i] for i, p in enumerate(periods) if p}, AMBER, "dash"),
    ]
    c3 = [series(wage_label, wage_91, NAVY), series(vpi_label, vpi_91, AMBER, "dash"),
          series(ecb_label, ecb_91, GREEN, "dot", 1.8)]
    c4 = [series(wage_label, wage_99, NAVY), series(vpi_label, vpi_99, AMBER, "dash"),
          series(ecb_label, ecb_99, GREEN, "dot", 1.8)]
    c5 = [series(TXT["de"]["c5_l"][0], {p: v for p, v in zip(periods, wage_growth) if p}, NAVY),
          series(TXT["de"]["c5_l"][1], {p: v for p, v in zip(periods, cons_growth) if p}, TEAL)]
    c6 = [series(TXT["de"]["c6_l"][0], real_comp, NAVY)]
    c7 = [
        {"label": TXT["de"]["c7_l"][0], "values": combined(mw_nom, mw_years, []), "color": NAVY, "dash": "solid", "width": 2.1},
        {"label": TXT["de"]["c7_l"][1], "values": combined(mw_real, mw_years, []), "color": TEAL, "dash": "solid", "width": 2.1},
    ]
    c8 = [series(TXT["de"]["c8_l"][0], real_tariff, GREEN)]
    c9 = [series(TXT["de"]["c9_l"][i], shares[k], c) for i, (k, c) in enumerate(zip(("cons", "exp", "imp", "gfc", "equip"), (NAVY, TEAL, RED, GREEN, VIOLET)))]
    c10 = [series(TXT["de"]["c10_l"][i], index10[k], c) for i, (k, c) in enumerate(zip(("exp", "comp", "cons", "gfc"), (NAVY, TEAL, GREEN, AMBER)))]

    return [
        {"key": "01_nominale_stundenloehne", "series": c1, "ncol": 3, "hline": 0.0},
        {"key": "02_verteilungsspielraum_luecke", "series": c2, "ncol": 2, "hline": 0.0, "bars": True},
        {"key": "03_kumulierter_rueckstand_1991", "series": c3, "ncol": 3},
        {"key": "04_kumulierter_rueckstand_ewu", "series": c4, "ncol": 3, "start_year": 1999},
        {"key": "05_stundenloehne_konsum", "series": c5, "ncol": 2, "hline": 0.0},
        {"key": "06_reale_arbeitnehmerentgelte", "series": c6, "ncol": 1},
        {"key": "07_mindestlohn", "series": c7, "ncol": 2, "annual_only": True,
         "start_year": 2015, "secondary": 1, "src_key": "src_mw", "years": mw_years},
        {"key": "08_reale_tarifverdienste", "series": c8, "ncol": 1},
        {"key": "09_verwendungsanteile", "series": c9, "ncol": 3},
        {"key": "10_gesamtwirtschaftlicher_vergleich", "series": c10, "ncol": 2},
    ], periods, years_all, qtrs


def plot_labels(periods, lang, gap_at):
    labels = [compact_period_label(p, lang) if re.fullmatch(r"\d{4}-Q[1-4]", p) else str(p) if p else TXT[lang]["gap"]
              for p in periods]
    if gap_at is not None:
        labels[gap_at] = TXT[lang]["gap"]
    return labels


def mpl_linestyle(style):
    return {"solid": "-", "dash": "--", "dot": ":"}.get(style, "-")


def shade_indices(plot_periods, spans):
    out = []
    for start, end in spans:
        idx = [i for i, p in enumerate(plot_periods) if p and start <= int(p[:4]) <= end]
        if idx:
            out.append((min(idx), max(idx)))
    return out


MOBILE_LAYOUT_JS = r"""
(function(gd) {
  if (!gd) return;
  var srcKey = "annotations[0].";
  var thKey = "annotations[1].";
  var desktopHeight = gd.layout.height || 465;
  var desktopDivHeight = gd.style.height;
  var setContainerHeight = function(h) {
    if (window.frameElement) window.frameElement.style.height = h + "px";
    if (gd.parentElement) gd.parentElement.style.height = h + "px";
  };
  setContainerHeight(desktopHeight);
  var desktopLegend = gd.layout.legend || { y: 1.01, yanchor: "bottom", font: { size: 9.8 } };
  var desktopLayout = {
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
  var mobileBase = {
    "legend.orientation": "h",
    "legend.x": 0,
    "legend.xanchor": "left",
    "legend.y": 1.02,
    "legend.yanchor": "top",
    "legend.font.size": 8.6,
    "margin.t": 140,
    "margin.b": 76,
    "margin.l": 40,
    "margin.r": 18,
    "margin.autoexpand": false,
    "height": 430,
    "title.y": 0.95,
    "xaxis.tickfont.size": 8.8,
    [srcKey + "y"]: -0.1,
    [srcKey + "yanchor"]: "top",
    [srcKey + "align"]: "left",
    [srcKey + "font.size"]: 8.5,
    [thKey + "y"]: -0.1,
    [thKey + "yanchor"]: "top",
    [thKey + "align"]: "right",
    [thKey + "font.size"]: 9
  };
  var desktopTitle = gd.layout.title.text;
  var wrapLines = function(text, maxChars) {
    var lines = [], line = "";
    String(text).replace(/<br\s*\/?>/gi, " ").split(/\s+/).filter(Boolean).forEach(function(word) {
      if (!line) { line = word; return; }
      if ((line + " " + word).length > maxChars) { lines.push(line); line = word; }
      else { line += " " + word; }
    });
    if (line) lines.push(line);
    return lines;
  };
  var buildMobileTitle = function() {
    var parts = desktopTitle.match(/^(<b>[\s\S]*?<\/b>)(?:<br><span[^>]*>([\s\S]*)<\/span>)?$/i);
    var titleChars = Math.max(18, Math.floor((window.innerWidth - 76) / 6.4));
    var subChars = Math.max(26, Math.floor((window.innerWidth - 76) / 5.6));
    if (!parts) {
      var plain = wrapLines(desktopTitle.replace(/<[^>]*>/g, " "), subChars);
      return { html: plain.join("<br>"), titleRows: 0, subRows: plain.length };
    }
    var titleLines = wrapLines(parts[1].replace(/^<b>([\s\S]*)<\/b>$/, "$1"), titleChars);
    var subLines = parts[2] === undefined ? [] : wrapLines(parts[2], subChars);
    return {
      html: "<b>" + titleLines.join("<br>") + "</b>" + (subLines.length ? "<br><span style='font-size:11.5px;color:#475569;'>" + subLines.join("<br>") + "</span>" : ""),
      titleRows: titleLines.length,
      subRows: subLines.length
    };
  };
  var mobileMode = null;
  var layoutToken = 0;
  var applyLayout = function() {
    var isMobile = window.innerWidth < 680;
    if (isMobile === mobileMode) return;
    mobileMode = isMobile;
    var token = ++layoutToken;
    if (!isMobile) {
      gd.style.height = desktopDivHeight;
      setContainerHeight(desktopHeight);
      Plotly.relayout(gd, desktopLayout);
      return;
    }
    var mobileTitle = buildMobileTitle();
    var srcMaxChars = Math.max(16, Math.floor((window.innerWidth - 100) / 4.6));
    var srcLines = wrapLines(gd.layout.annotations[0].text, srcMaxChars);
    var fitMobileLayout = function() {
      if (token !== layoutToken) return Promise.resolve();
      var svg = gd.querySelector(".main-svg");
      if (!svg) return Promise.resolve();
      var size = gd._fullLayout._size;
      var svgTop = svg.getBoundingClientRect().top;
      var plotBottom = size.t + size.h;
      var ticksBottom = plotBottom;
      gd.querySelectorAll(".xaxislayer-above .xtick").forEach(function(tick) {
        var rect = tick.getBoundingClientRect();
        if (rect.height > 0) ticksBottom = Math.max(ticksBottom, rect.bottom - svgTop);
      });
      var ticksGap = Math.max(6, Math.ceil(ticksBottom - plotBottom) + 4);
      var titleHeight = Math.max(20, (mobileTitle.titleRows + mobileTitle.subRows) * 19);
      var legend = gd.querySelector(".legend");
      var groupTops = legend ? Array.from(legend.querySelectorAll(".traces"))
        .map(function(g) { return g.getBoundingClientRect(); })
        .filter(function(r) { return r.height > 0; })
        .map(function(r) { return r.top; }).sort(function(a, b) { return a - b; }) : [];
      var legendRows = 0, lastTop = -Infinity;
      groupTops.forEach(function(top) {
        if (top - lastTop > 4) { legendRows += 1; lastTop = top; }
      });
      legendRows = Math.max(1, legendRows);
      var legendRect = legend ? legend.getBoundingClientRect() : null;
      var rowHeight = legendRect && legendRect.height > 0 ? legendRect.height / legendRows : 16;
      var legendTop = 4 + titleHeight + 14;
      var marginT = Math.ceil(legendTop + legendRows * rowHeight + 12);
      var sourceOffset = ticksGap + 10;
      var marginB = Math.ceil(sourceOffset + Math.max(16, srcLines.length * 12) + 12);
      var plotHeight = Math.max(220, size.h);
      var height = Math.ceil(marginT + plotHeight + marginB);
      gd.style.height = height + "px";
      setContainerHeight(height);
      return Plotly.relayout(gd, {
        "height": height,
        "margin.t": marginT,
        "margin.b": marginB,
        "title.y": 0.97,
        "legend.y": 1 + (marginT - legendTop) / plotHeight,
        [srcKey + "y"]: -sourceOffset / plotHeight,
        [thKey + "y"]: -sourceOffset / plotHeight
      });
    };
    Plotly.relayout(gd, Object.assign({}, mobileBase, {
      "title.text": mobileTitle.html,
      [srcKey + "text"]: srcLines.join("<br>")
    })).then(fitMobileLayout).then(fitMobileLayout);
  };
  window.addEventListener("resize", applyLayout);
  applyLayout();
})(document.getElementById("@PLOT_ID@"));
"""


def render(chart, cfg, lang, periods, years_all, qtrs):
    t = TXT[lang]
    now_str = datetime.now().strftime(t["date_fmt"])
    no = cfg["no"]
    key_t, key_s, key_l = f"c{no}_t", f"c{no}_s", f"c{no}_l"
    title_main, title_sub = t[key_t], t[key_s]
    series = []
    for i, item in enumerate(chart["series"]):
        item = dict(item)
        item["label"] = t[key_l][i]
        series.append(item)
    annual_only = bool(chart.get("annual_only"))
    bars = bool(chart.get("bars"))
    years_chart = chart.get("years", years_all)
    annual_part = [str(y) for y in years_chart] if chart.get("years") else periods[:len(years_all)]
    if chart.get("start_year"):
        annual_part = [p for p in annual_part if p and int(p) >= chart["start_year"]]
    gap_slots = [] if annual_only else [""] * GAP_SLOTS
    quarter_part = [] if annual_only else list(qtrs)
    plot_periods = annual_part + gap_slots + quarter_part
    annual_n = len(annual_part)
    gap_line = annual_n + (GAP_SLOTS - 1) / 2.0
    quarter_start = annual_n + GAP_SLOTS
    labels = plot_labels(plot_periods, lang, None)
    x = np.arange(len(plot_periods), dtype=float)
    if annual_only:
        ticks = list(range(0, len(plot_periods), 2))
    else:
        ticks = [i for i, p in enumerate(annual_part) if int(p) % 4 == 0 and int(p) >= 1992]
        ticks += list(range(quarter_start, len(plot_periods)))
    comma = t["comma"]

    def values_for(item):
        arr = np.asarray(item["values"], dtype=float)
        if chart.get("start_year"):
            cut = years_chart.index(chart["start_year"])
            head = arr[cut:cut + annual_n]
            tail = arr[len(years_chart) + 1:] if not annual_only else np.array([], dtype=float)
        else:
            head = arr[:annual_n]
            tail = arr[len(years_all) + 1:] if not annual_only else np.array([], dtype=float)
        if annual_only:
            return head
        return np.concatenate([head, np.full(GAP_SLOTS, np.nan), tail])

    fig, ax = plt.subplots(figsize=(9.4, 5.4), dpi=300, facecolor="white")
    plot_top = 0.76 if bars else PNG_TOP
    plt.subplots_adjust(left=PNG_LEFT, right=PNG_RIGHT, top=plot_top, bottom=PNG_BOTTOM)
    fig.text(PNG_LEFT, PNG_TITLE_Y, title_main, fontsize=PNG_TITLE_FONTSIZE, fontweight="bold", color="#0F172A", va="top")
    fig.text(PNG_LEFT, png_subtitle_top(1), title_sub, fontsize=PNG_SUBTITLE_FONTSIZE, color="#475569", va="top")
    ax.set_facecolor("#F8FAFC")
    ax.yaxis.grid(True, color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    ax.tick_params(axis="y", colors="#475569", labelsize=8.6, length=0)
    ax.tick_params(axis="x", colors="#475569", labelsize=7.8, length=3, color="#CBD5E1")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, pos: fmt_num_1(v, comma)))
    if "hline" in chart:
        ax.axhline(chart["hline"], color="#64748B", linewidth=1.0, zorder=1)
    svr_spans = shade_indices(plot_periods, SVR_SPANS)
    bip_spans = shade_indices(plot_periods, BIP_SPANS)
    for first, last in svr_spans:
        ax.axvspan(first - 0.5, last + 0.5, color=SVR_COLOR, alpha=0.85, zorder=0)
    for first, last in bip_spans:
        ax.axvspan(first - 0.5, last + 0.5, color=BIP_COLOR, alpha=0.45, zorder=0.5)
    if not annual_only:
        ax.axvline(gap_line, color="#94A3B8", linewidth=1.0, linestyle="--", zorder=2)

    ax2 = ax.twinx() if "secondary" in chart else None
    if ax2 is not None:
        ax2.set_facecolor("none")
        ax2.tick_params(axis="y", colors=TEAL, labelsize=8.6, length=0)
        for side in ("top", "left", "bottom"):
            ax2.spines[side].set_visible(False)
        ax2.spines["right"].set_color(TEAL)

    handles = []
    end_labels = []
    bar_width = 0.38
    for si, item in enumerate(series):
        target = ax2 if ax2 is not None and si == chart["secondary"] else ax
        values = values_for(item)
        if bars:
            offset = (si - (len(series) - 1) / 2.0) * bar_width
            handle = target.bar(x + offset, values, width=bar_width, color=item["color"],
                                label=item["label"], zorder=3)
        else:
            handle, = target.plot(x, values, color=item["color"], lw=item["width"],
                                  linestyle=mpl_linestyle(item["dash"]), label=item["label"], zorder=3)
            finite = np.where(np.isfinite(values))[0]
            if len(finite):
                last = finite[-1]
                target.scatter([x[last]], [values[last]], color=item["color"], s=16, zorder=5)
                end_labels.append({"x": x[last] + 1.0, "value": values[last],
                                   "text": fmt_num_1(values[last], comma), "color": item["color"]})
        handles.append(handle)
    ax.set_xticks([x[i] for i in ticks])
    ax.set_xticklabels([labels[i] for i in ticks], rotation=0, ha="center")
    if not annual_only:
        for tick_label, i in zip(ax.get_xticklabels(), ticks):
            if i >= quarter_start:
                tick_label.set_rotation(60)
                tick_label.set_ha("right")
                tick_label.set_fontsize(6.6)
    ax.set_xlim(-0.9 if bars else -1.5, len(plot_periods) - 0.2 if bars else len(plot_periods) + 6)
    if not bars:
        place_end_labels(ax, end_labels, fig=fig, space="display", min_gap=11, fontsize=7.2,
                         fontweight="bold", va="center", zorder=6,
                         bbox={"facecolor": "white", "alpha": 0.88, "edgecolor": "none", "pad": 0.6})
    if svr_spans:
        handles.append(mpatches.Patch(color=SVR_COLOR, label=t["leg_svr"]))
    if bip_spans:
        handles.append(mpatches.Patch(color=BIP_COLOR, alpha=0.55, label=t["leg_bip"]))
    legend_extra = {"bbox_to_anchor": (-0.01, 1.09)} if bars else {}
    ax.legend(handles=handles, **legend_kwargs(ncol=chart.get("ncol", 2),
                                               fontsize=PNG_LEGEND_FONTSIZE, **legend_extra))
    add_png_footer(fig, t[chart.get("src_key", "src")], now_str)
    png = os.path.join(OUT_DIR, f"{chart['key']}{t['sfx']}.png")
    fig.savefig(png, dpi=300)
    plt.close(fig)

    fp = go.Figure()
    for i, item in enumerate(series):
        values = values_for(item)
        dash = {"solid": None, "dash": "dash", "dot": "dot"}.get(item["dash"])
        custom = [fmt_num_1(v, comma) if np.isfinite(v) else "" for v in values]
        ys = [float(v) if np.isfinite(v) else None for v in values]
        yaxis = "y2" if "secondary" in chart and i == chart["secondary"] else "y"
        hover = f"{item['label']}: <b>%{{customdata}}</b><extra></extra>"
        if chart.get("bars"):
            fp.add_trace(go.Bar(
                x=x, y=ys, name=item["label"], customdata=custom,
                marker={"color": item["color"]}, yaxis=yaxis, hovertemplate=hover,
            ))
        else:
            fp.add_trace(go.Scatter(
                x=x, y=ys, name=item["label"], mode="lines", connectgaps=False,
                customdata=custom, yaxis=yaxis,
                line={"color": item["color"], "width": item["width"] + 0.2, "dash": dash},
                hovertemplate=hover,
            ))
    if "hline" in chart:
        fp.add_hline(y=chart["hline"], line_color="#64748B", line_width=1.0)
    if not annual_only:
        fp.add_vline(x=gap_line, line_color="#94A3B8", line_width=1.0, line_dash="dash")
    for first, last in svr_spans:
        fp.add_vrect(x0=first - 0.5, x1=last + 0.5, fillcolor="rgba(203, 213, 225, 0.45)",
                     line_width=0, layer="below")
    for first, last in bip_spans:
        fp.add_vrect(x0=first - 0.5, x1=last + 0.5, fillcolor="rgba(147, 197, 253, 0.40)",
                     line_width=0, layer="below")
    if svr_spans:
        fp.add_trace(go.Scatter(
            x=[None], y=[None], mode="markers", hoverinfo="skip",
            marker={"size": 10, "symbol": "square", "color": "rgba(203, 213, 225, 0.85)"},
            name=t["leg_svr"],
        ))
    if bip_spans:
        fp.add_trace(go.Scatter(
            x=[None], y=[None], mode="markers", hoverinfo="skip",
            marker={"size": 10, "symbol": "square", "color": "rgba(147, 197, 253, 0.75)"},
            name=t["leg_bip"],
        ))
    legend_y = 1.08 if bars else HTML_LEGEND_Y
    footer_y = -0.22 if not annual_only else HTML_FOOTER_Y
    fp.update_layout(
        title={"text": f"<b>{title_main}</b><br><span style='font-size:11.5px;color:#475569;'>{title_sub}</span>",
               "x": 0.02, "y": HTML_TITLE_Y, "yanchor": "top", "font": {"size": 15, "color": "#0F172A"}},
        plot_bgcolor="#F8FAFC", paper_bgcolor="white", hovermode="x unified", dragmode=False,
        hoverlabel={"bgcolor": "white", "bordercolor": "#CBD5E1", "font": {"size": 10.5}, "namelength": 0},
        legend={"orientation": "h", "x": 0, "y": legend_y, "xanchor": "left", "yanchor": "bottom",
                "bgcolor": "rgba(255,255,255,0)", "font": {"size": 9.8, "color": "#1E293B"}},
        barmode="group", bargap=0.22,
        margin={"l": 52, "r": 24, "t": 120, "b": HTML_MARGIN_BOTTOM}, height=465,
        separators=",." if comma else ".,",
        annotations=[
            {"text": f"{t[chart.get('src_key', 'src')]}{now_str}", "x": 0.0, "y": footer_y,
             "xref": "paper", "yref": "paper", "showarrow": False,
             "font": {"size": 10, "color": "#64748B"}, "xanchor": "left", "align": "left"},
            {"text": "T.H.", "x": 1.0, "y": footer_y, "xref": "paper", "yref": "paper",
             "showarrow": False, "font": {"size": 10.5, "color": "#94A3B8"}, "xanchor": "right"},
        ],
    )
    fp.update_xaxes(fixedrange=True, showgrid=False, linecolor="#94A3B8",
                    tickmode="array", tickvals=[x[i] for i in ticks], ticktext=[labels[i] for i in ticks],
                    tickangle=-45 if not annual_only else 0,
                    tickfont={"size": 8.6 if not annual_only else 10, "color": "#475569"})
    fp.update_yaxes(fixedrange=True, gridcolor="#E2E8F0", zeroline="hline" in chart,
                    zerolinecolor="#64748B", tickfont={"size": 10, "color": "#475569"})
    if "secondary" in chart:
        fp.update_layout(yaxis2={"overlaying": "y", "side": "right", "showgrid": False,
                                 "zeroline": False, "fixedrange": True,
                                 "tickfont": {"size": 10, "color": TEAL}})
    html = os.path.join(OUT_DIR, f"{chart['key']}{t['sfx']}.html")
    plot_id = f"loehne-{chart['key']}{t['sfx']}"
    mobile = MOBILE_LAYOUT_JS.replace("@PLOT_ID@", plot_id)
    fp.write_html(html, include_plotlyjs="cdn", config={"displayModeBar": False, "responsive": True},
                  div_id=plot_id, post_script=mobile + "\n" + RESPONSIVE_XAXIS_JS)
    with open(html, "r", encoding="utf-8") as fh:
        text = fh.read().replace("<html>", "<!doctype html>\n<html>", 1)
        text = text.replace("<head>", "<head>\n    <style>html, body {height:100%;}</style>", 1)
        text = text.replace("<body>", '<body style="margin:0;padding:0;overflow:hidden;">')
    with open(html, "w", encoding="utf-8") as fh:
        fh.write(text)


def write_excel(lang, cache, s, kind):
    is_de = lang == "de"
    wb = Workbook()
    wb.properties.language = "de-DE" if is_de else "en-US"
    wb.properties.title = "Löhne – Berechnungen" if is_de else "Wages – Calculations"
    ws = wb.active
    ws.title = "Methodik & Übersicht" if is_de else "Methodology & Overview"
    pp_excel_title(ws, "Löhne in Deutschland – Berechnungen" if is_de else "Wages in Germany – Calculations",
                   "Berechnungen / Calculations", 4, lang)
    qtrs = quarters(cache)
    years_all = [y for y in years(cache) if y >= 1991]
    period_de = f"{min(years_all)}–{max(years_all)} + Quartale {qtrs[0][:4]}" if qtrs else f"{min(years_all)}–{max(years_all)}"
    period_en = f"{min(years_all)}–{max(years_all)} + quarters of {qtrs[0][:4]}" if qtrs else f"{min(years_all)}–{max(years_all)}"
    overview = [
        ["Bereich / Scope",
         "Lohnentwicklung und Verteilungsspielraum seit 1991 (5 Grafiken)" if kind == "verteilung"
         else "Reallöhne, Tarifverdienste, Mindestlohn und die Bedeutung des Konsums der privaten Haushalte, der Investitionen und der Exporte für die gesamtwirtschaftliche Nachfrage (5 Grafiken)",
         "Scope",
         "Wage Trends and Scope for Distribution since 1991 (5 charts)" if kind == "verteilung"
         else "Real Wages, Negotiated Wages, Minimum Wage and the Significance of Household Consumption, Investment and Exports for Aggregate Demand (5 charts)"],
        ["Zeitraum / Period", period_de, "Period", period_en],
        ["Schattierung / Shading",
         "Grau: SVR-Rezessionen; hellblau: rückläufiges reales BIP 2023/2024 (Bundesbank, Monatsbericht August 2025)",
         "Shading",
         "Grey: GCEE recessions; light blue: declining real GDP 2023/2024 (Bundesbank, Monthly Report August 2025)"],
        ["Maßstab 1 / Yardstick 1", "Arbeitsproduktivität je Erwerbstätigenstunde (Lohnstückkosten konstant)",
         "Yardstick 1", "Labour productivity per hour worked (constant unit labour costs)"],
        ["Maßstab 2 / Yardstick 2", "Inflationsrate (VPI) bzw. 2-%-Ziel der EZB (stabilitätsorientierter Spielraum)",
         "Yardstick 2", "Inflation (CPI) or ECB 2% target (stability-oriented scope)"],
        ["Wirkungskanäle / Channels", "Privater Konsum, Kapazitätsauslastung, Staatseinnahmen und Sozialaufwand, Investitionsanreiz, reale Abwertung",
         "Channels", "Private consumption, capacity utilisation, public revenue and social spending, investment incentives, real depreciation"],
        ["Formeln / Formulas", "Alle abgeleiteten Reihen sind Excel-Formeln", "Formulas", "All derived series are Excel formulas"],
    ]
    pp_excel_section(ws, 4, "Berechnungen / Calculations" if is_de else "Calculations / Calculations",
                     ["Größe", "Beschreibung", "Item", "Description"], overview, lang)

    ws_g = wb.create_sheet("Grafiken & Erläuterungen" if is_de else "Charts & Explanations")
    ws_g.sheet_properties.tabColor = "1D4ED8"
    first_no = 1 if kind == "verteilung" else 6
    chart_rows = []
    for no in range(first_no, first_no + 5):
        src_key = "src_mw" if no == 7 else "src"
        chart_rows.append([
            f"Grafik {no}" if is_de else f"Chart {no}",
            TXT[lang][f"c{no}_t"],
            TXT[lang][f"c{no}_s"],
            TXT[lang][f"c{no}_e"],
            TXT[lang][src_key],
        ])
    pp_excel_section(ws_g, 4, "Grafiken und Einordnung" if is_de else "Charts and interpretation",
                     ["Nr.", "Titel / Title", "Untertitel / Subtitle", "Erläuterung / Explanation", "Quelle / Source"],
                     chart_rows, lang)
    for column, width in (("A", 11), ("B", 42), ("C", 58), ("D", 100), ("E", 60)):
        ws_g.column_dimensions[column].width = width

    ws2 = wb.create_sheet("Amtliche Quellen" if is_de else "Official Sources")
    ws2.sheet_properties.tabColor = "059669"
    stand = pp_excel_stand()
    no_label = "1–5" if kind == "verteilung" else "6–10"
    no_label = no_label.replace("–", "-") if not is_de else no_label

    def src_row(table, desc_de, desc_en):
        return [no_label, "Destatis", table, "", desc_de if is_de else desc_en, stand]

    sources = [
        src_row("81000-0032",
                "VGR: BIP, Arbeitsvolumen, Arbeitnehmerentgelt, Konsum, Exporte, Importe, Investitionen",
                "National accounts: GDP, hours worked, compensation, consumption, exports, imports, investment"),
        src_row("61111-0001", "Verbraucherpreisindex", "Consumer price index"),
        src_row("62221-0001", "Tarifliche Stundenverdienste", "Negotiated hourly wages"),
        src_row("VGR 81000-0019/0020", "Nominale Verwendungsreihen ab 2018", "Nominal expenditure series from 2018"),
    ]
    if kind == "nachfrage":
        sources.append([
            no_label, "Mindestlohnkommission / BMAS" if is_de else "Minimum Wage Commission / BMAS",
            "Mindestlohnbekanntermachung", "",
            "Gesetzliche Mindestlohnsätze ab 2015" if is_de else "Statutory minimum wage rates from 2015", stand,
        ])
    sources += pp_recession_sources("1–10" if is_de else "1-10", is_de, stand)
    source_headers = (["Grafik", "Quelle", "Tabellennummer", "Link", "Beschreibung", "Stand"] if is_de else
                      ["Chart", "Source", "Table number", "Link", "Description", "Retrieved"])
    pp_excel_section(ws2, 4, "Quellen / Sources", source_headers, sources, lang)
    for column, width in (("A", 10), ("B", 26), ("C", 24), ("D", 42), ("E", 72), ("F", 14)):
        ws2.column_dimensions[column].width = width

    ws3 = wb.create_sheet("Zeitreihen (Daten)" if is_de else "Time Series (Data)")
    ws3.sheet_properties.tabColor = "0284C7"
    headers = ["Jahr", "Stundenlohn", "VPI", "Produktivität", "Tarif", "Konsum", "BIP", "Exporte", "Importe", "Anlageinv.", "Ausrüstung"]
    if not is_de:
        headers = ["Year", "Hourly wage", "CPI", "Productivity", "Negotiated", "Consumption", "GDP", "Exports", "Imports", "GFCF", "Equipment"]
    rows = []
    for y in years_all:
        rows.append([y] + [series_value(cache, y, k) for k in
                           ("comp_hour", "vpi", "prod_hour", "tariff", "cons", "gdp_nom", "exp", "imp", "gfc", "equip")])
    row = pp_excel_section(ws3, 4, "Ausgangsdaten / Source data", headers, rows, lang, decimals=2)
    formula_headers = (
        ["Jahr", "Lohnzuwachs %", "Produktivität %", "Inflation %", "Spielraum VPI %", "Spielraum EZB %",
         "Lohnlücke Ppkt.", "Kum. Lohn (1991=100)", "Kum. VPI (1991=100)", "Kum. EZB (1991=100)"]
        if is_de else
        ["Year", "Wage growth %", "Productivity %", "Inflation %", "Scope CPI %", "Scope ECB %",
         "Wage gap pp", "Cum. wages (1991=100)", "Cum. CPI scope (1991=100)", "Cum. ECB scope (1991=100)"]
    )
    frows = []
    for i, y in enumerate(years_all):
        sr, fr = 6 + i, row + 2 + i
        if i == 0:
            frows.append([y, "", "", "", "", "", "", f"=B{sr}/$B$6*100", 100, 100])
        else:
            frows.append([
                y,
                f"=(B{sr+1}/B{sr}-1)*100",
                f"=(D{sr+1}/D{sr}-1)*100",
                f"=(C{sr+1}/C{sr}-1)*100",
                f"=C{fr}+D{fr}",
                f"=C{fr}+2",
                f"=B{fr}-E{fr}",
                f"=B{sr}/$B$6*100",
                f"=I{fr-1}*(1+E{fr}/100)",
                f"=J{fr-1}*(1+F{fr}/100)",
            ])
    pp_excel_formula_section(ws3, row, "Formeln / Formulas", formula_headers, frows, lang, decimals=2,
                             note="Kumulierte Spielräume: Fortschreibung mit (1 + Zuwachs/100), Basis 1991 = 100."
                             if is_de else "Cumulative scopes: compounded with (1 + growth/100), base 1991 = 100.")
    for column, width in (("A", 10), ("B", 16), ("C", 16), ("D", 16), ("E", 17),
                          ("F", 17), ("G", 16), ("H", 22), ("I", 24), ("J", 24)):
        ws3.column_dimensions[column].width = width

    name = "dokumentation_loehne_verteilung_de.xlsx" if kind == "verteilung" and is_de else \
           "documentation_wages_distribution_en.xlsx" if kind == "verteilung" else \
           "dokumentation_loehne_nachfrage_de.xlsx" if is_de else "documentation_wages_demand_en.xlsx"
    wb.save(os.path.join(DOWN_DIR, name))
    print(f"Excel-Dokumentation erstellt: static/downloads/{name}")


def main(cache=False):
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(DOWN_DIR, exist_ok=True)
    if not cache and D_USER and D_PASS:
        fetch_live_tables()
    data = load_cache()
    s = build_series(data, quarters(data))
    charts, periods, years_all, qtrs = build_charts(data, s)
    for no, chart in enumerate(charts, 1):
        for lang in ("de", "en"):
            render(chart, {"no": no}, lang, periods, years_all, qtrs)
    for lang in ("de", "en"):
        write_excel(lang, data, s, "verteilung")
        write_excel(lang, data, s, "nachfrage")
    print(f"[OK] Löhne: {len(charts)} Grafiken x DE/EN x PNG/HTML erzeugt.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="store_true", help="nur lokale Caches verwenden")
    args = parser.parse_args()
    main(cache=args.cache)
