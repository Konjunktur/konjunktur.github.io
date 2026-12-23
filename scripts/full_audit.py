import glob, re, json
from pathlib import Path
from collections import Counter
from playwright.sync_api import sync_playwright
import openpyxl

issues = []

def log_issue(cat, target, detail):
    issues.append({"cat": cat, "target": target, "detail": detail})

# 1. Markdown-Seiten prüfen (Links, doppelte Überschriften, IAB, defekte Referenzen)
for md in sorted(glob.glob("content/**/*.md", recursive=True)):
    p = Path(md)
    txt = p.read_text(encoding="utf-8")
    for i, line in enumerate(txt.splitlines(), 1):
        if "In Vollbild" in line and "Tabelle als PNG" in line:
            log_issue("MD_ROHER_LINK", f"{md}:{i}", line.strip()[:90])
        if re.search(r"\bIAB\b", line):
            log_issue("QUELLE_IAB", f"{md}:{i}", line.strip()[:90])

    # Doppelte Überschrift direkt vor Chart
    for m in re.finditer(r"^(#{1,4})\s+(.+?)\s*\n+((?:<!--.*?-->\s*\n+)*(?:<iframe[^>]+>\s*</iframe>|\{\{<[^>]+>\}\}))", txt, re.M):
        title = m.group(2).strip()
        block = m.group(3)
        src_m = re.search(r'(?:src|html)=["\']([^"\']+\.html)["\']', block)
        if src_m:
            rel = src_m.group(1).lstrip("/")
            for cand in [f"static/{rel}", f"static/{p.parent.relative_to('content')}/{rel}"]:
                if Path(cand).exists() and title in Path(cand).read_text(encoding="utf-8"):
                    log_issue("MD_DOPPELTE_UEBERSCHRIFT", md, f"'{title}'")

    # Verlinkte PNGs/HTMLs auf Existenz prüfen
    for ref in re.findall(r'(?:src|href)=["\'](/[^"\']+\.(?:html|png|xlsx))["\']', txt):
        if not Path("static" + ref).exists():
            log_issue("FEHLENDE_DATEI", md, ref)
    for ref in re.findall(r'\]\((/[^)]+\.(?:html|png|xlsx))\)', txt):
        if not Path("static" + ref).exists():
            log_issue("FEHLENDE_DATEI", md, ref)

# 2. Excel-Dateien prüfen (Formeln & Fehlerwerte)
for xlsx in sorted(glob.glob("static/**/*.xlsx", recursive=True)):
    try:
        wb_f = openpyxl.load_workbook(xlsx, data_only=False)
        wb_v = openpyxl.load_workbook(xlsx, data_only=True)
        formula_count = 0
        for sname in wb_f.sheetnames:
            ws_f, ws_v = wb_f[sname], wb_v[sname]
            for row in ws_f.iter_rows():
                for cell in row:
                    val = str(cell.value or "")
                    if val.startswith("="):
                        formula_count += 1
            for row in ws_v.iter_rows():
                for cell in row:
                    val = str(cell.value or "")
                    if val in {"#REF!", "#NAME?", "#VALUE!", "#N/A", "#DIV/0!", "#NUM!"}:
                        log_issue("EXCEL_FORMELFEHLER", f"{xlsx}:{sname}!{cell.coordinate}", val)
        if formula_count == 0:
            log_issue("EXCEL_KEINE_FORMELN", xlsx, "0 Berechnungsformeln gefunden")
    except Exception as e:
        log_issue("EXCEL_DEFEKT", xlsx, str(e))

# 3. Echter Browser-Audit über alle HTML-Charts (mit Offline-Route, kein Hängen)
html_files = sorted(glob.glob("static/**/*.html", recursive=True))
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1100, "height": 700})
    page.route("**/*", lambda r: r.continue_() if (r.request.url.startswith("file:") or "plotly" in r.request.url) else r.abort())

    for hf in html_files:
        raw = Path(hf).read_text(encoding="utf-8")
        if re.search(r"\bIAB\b", raw):
            log_issue("QUELLE_IAB", hf, "IAB im HTML-Chart")

        page.goto(Path(hf).resolve().as_uri(), wait_until="domcontentloaded", timeout=10000)
        page.wait_for_timeout(120)

        res = page.evaluate("""() => {
            const gd = document.querySelector('.js-plotly-plot');
            if (!gd || !gd._fullLayout) return {noPlot: true};
            const fl = gd._fullLayout;
            const data = gd.data || [];

            const xticks = Array.from(document.querySelectorAll('.xtick text'))
                .map(el => ({text: el.textContent.trim(), rect: el.getBoundingClientRect()}))
                .filter(t => t.text.length > 0 && t.rect.width > 0 && t.rect.height > 0);

            let xOverlap = false;
            for (let i = 1; i < xticks.length; i++) {
                if (xticks[i].rect.left < xticks[i-1].rect.right - 1) {
                    xOverlap = true; break;
                }
            }

            const legEl = document.querySelector('.legend');
            const legRect = legEl ? legEl.getBoundingClientRect() : null;
            const yTitles = Array.from(document.querySelectorAll('.ytitle, .y2title'))
                .map(el => el.getBoundingClientRect())
                .filter(r => r.width > 0);
            let legOverlap = false;
            if (legRect && legRect.height > 0) {
                for (const yr of yTitles) {
                    if (legRect.bottom > yr.top + 1 && legRect.left < yr.right && legRect.right > yr.left) {
                        legOverlap = true;
                    }
                }
            }

            const visTraces = data.filter(t => t.showlegend !== false && t.name);
            const traceNames = visTraces.map(t => t.name || '');
            const shapes = (fl.shapes || []).filter(s => s.type === 'rect');
            const pointCount = data.reduce((m, t) => Math.max(m, (t.x || []).length), 0);

            return {
                xTickCount: xticks.length,
                xTickTexts: xticks.map(t => t.text),
                xOverlap,
                legOverlap,
                legVisible: !!(legRect && legRect.height > 0),
                traceNames,
                shapeCount: shapes.length,
                pointCount,
                fullText: document.body.innerText
            };
        }""")

        if res.get("noPlot"):
            log_issue("CHART_NICHT_GERENDERT", hf, "Plotly-Grafik leer/fehlerhaft")
            continue

        if res["xTickCount"] == 0:
            log_issue("X_ACHSE_UNSICHTBAR", hf, "0 sichtbare X-Achsen-Labels")
        if res["xOverlap"]:
            log_issue("X_ACHSE_UEBERLAPPUNG", hf, f"Ticks überlappen: {res['xTickTexts'][:8]}")
        if ("_kurz" in hf or "_zoom" in hf) and res["pointCount"] <= 18 and res["xTickCount"] < res["pointCount"] - 2:
            log_issue("KURZ_CHART_UNVOLLSTAENDIG", hf, f"Nur {res['xTickCount']}/{res['pointCount']} Ticks: {res['xTickTexts']}")
        if res["legOverlap"]:
            log_issue("LEGENDE_UEBERLAPPUNG", hf, "Legende überlappt Y-Achsentitel")
        if len(res["traceNames"]) > 1 and not res["legVisible"]:
            log_issue("LEGENDE_FEHLT", hf, f"Mehrere Reihen ({len(res['traceNames'])}), aber keine Legende sichtbar")

        bad_tr = [n for n in res["traceNames"] if re.match(r"^trace\s+\d+$", n)]
        if bad_tr:
            log_issue("LEGENDE_TRACE_NAME", hf, f"Unbenannte Traces: {bad_tr}")

        ft = res["fullText"]
        if "Konjunkturschattierungen" in ft or "Business-cycle shading" in ft:
            if res["shapeCount"] == 0:
                log_issue("SCHATTIERUNG_FEHLT", hf, "Schattierung in Quelle genannt, aber 0 Flächen im Plot")
            has_svr = any("SVR/BBK" in n or "GCEE/BBK" in n for n in res["traceNames"])
            has_bip = any(("< 0" in n and ("BIP" in n or "GDP" in n)) for n in res["traceNames"])
            if not (has_svr and has_bip):
                log_issue("SCHATTIERUNG_LEGENDE_FEHLT", hf, f"Legende: {res['traceNames']}")

        if "gesamt" in hf and res["xTickTexts"]:
            m_yr = re.search(r"(19\d\d|20\d\d)", res["xTickTexts"][0])
            if m_yr and int(m_yr.group(1)) > 2002:
                log_issue("ZEITRAUM_ZU_KURZ", hf, f"Startet erst bei {res['xTickTexts'][0]}")

    browser.close()

Path("AUDIT_REPORT.json").write_text(json.dumps(issues, indent=2, ensure_ascii=False), encoding="utf-8")

counts = Counter(i["cat"] for i in issues)
print(f"\n=== VOLLSTAENDIGER AUDIT-REPORT: {len(issues)} BEFUNDE ===")
for cat, cnt in counts.most_common():
    ex = [i["target"] for i in issues if i["cat"] == cat][:3]
    print(f"  {cat}: {cnt}x  (z.B. {', '.join(ex)})")
print("Kompletter Report in: AUDIT_REPORT.json")
