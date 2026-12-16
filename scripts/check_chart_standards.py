#!/usr/bin/env python3


import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import chart_style as layout

SCRIPTS = [
    ("update_charts.py", "Dashboard / BIP"),
    ("update_spannungszahl.py", "Spannungszahl"),
    ("update_produktionspotenzial.py", "Produktionspotenzial"),
    ("update_michaillat_saez.py", "Konjunktur & Arbeitsmarkt (Beveridge)"),
    ("update_beschaeftigte.py", "Beschäftigte"),
    ("update_industrie_kennzahlen.py", "Industrie-Kennzahlen"),
    ("update_kapazitaetsauslastung.py", "Kapazitätsauslastung"),
    ("update_aussenhandel.py", "Außenhandel"),
    ("update_industrie_umsatz.py", "Industrie-Umsatz"),
    ("update_wechselkurse.py", "Wechselkurse"),
]

FORBIDDEN_X = [
    r"f\"\{m_short\[int\(ym\[5:7\]\) - 1\]\} \{ym\[2:4\]\}\"",
    r"f\"\{MONTH_LABELS\[lang\]\[text\[5:7\]\]\} \{text\[2:4\]\}\"",
    r"f\"\{TEXTS\[lang\]\['m'\]\[m - 1\]\} \{y\}\"",
    r"\bdraw_year_groups\s*\(",
]


def dict_keys(node, depth=0):
    if not isinstance(node, ast.Dict):
        return set()
    keys = set()
    for key, value in zip(node.keys, node.values):
        if not isinstance(key, ast.Constant):
            continue
        name = str(key.value)
        keys.add(name)
        if depth == 0 and isinstance(value, ast.Dict):
            keys |= {f"{name}.{child}" for child in dict_keys(value, depth + 1)}
    return keys


def lang_dict_keys(tree):
    result = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(target, ast.Name) and target.id in ("TEXTS", "TXT") for target in node.targets):
            continue
        if isinstance(node.value, ast.Dict):
            for key, value in zip(node.value.keys, node.value.values):
                if isinstance(key, ast.Constant) and isinstance(value, ast.Dict):
                    result[str(key.value)] = dict_keys(value)
    return result


def kwargs(call):
    return {kw.arg: kw.value for kw in call.keywords}


def check_layout(source, tree):
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else (func.id if isinstance(func, ast.Name) else "")
        if name == "subplots_adjust":
            grid = any(key in kwargs(node) for key in ("hspace", "wspace"))
            bottom = kwargs(node).get("bottom")
            if not grid:
                if not isinstance(bottom, ast.Name) or bottom.id != "PNG_BOTTOM":
                    if not (isinstance(bottom, ast.Constant) and bottom.value == 0.24):
                        problems.append(f"bottom unvereinlicht (Zeile {node.lineno})")
        if name == "text" and isinstance(func, ast.Attribute) and func.value.id == "fig":
            kw = kwargs(node)
            y = kw.get("y", node.args[1] if len(node.args) > 1 else None)
            if isinstance(y, ast.Constant) and isinstance(y.value, (int, float)) and y.value < 0.05:
                problems.append(f"Fußzeilen-y direkt gesetzt (Zeile {node.lineno})")
        if name == "legend" and "bbox_to_anchor" in kwargs(node):
            problems.append(f"Legendenanker direkt gesetzt (Zeile {node.lineno})")
    if "apply_standard_layout" not in source:
        problems.append("zentrale apply_standard_layout fehlt")
    if "subplots_adjust" in source:
        problems.append("direktes subplots_adjust — Code ist nicht zentralisiert")
    if re.search(r"\bax\d?\.legend\s*\(", source):
        problems.append("direkte Legendenposition — Code ist nicht zentralisiert")
    if "fix_chart_layout" not in source:
        problems.append("HTML-Nachbearbeitung fehlt")
    return problems


def check_x_axis(source):
    problems = []
    if "compact_period_label" not in source and "compact_period_labels" not in source:
        problems.append("shared Label-Helper fehlt")
    for pattern in FORBIDDEN_X:
        if re.search(pattern, source):
            problems.append(f"altes Label-Format: {pattern[:38]}")
    samples = {
        ("2019-01", "de"): "Jan 19",
        ("2019-05", "de"): "Mai 19",
        ("2019-09", "de"): "Sep 19",
        ("2019-03", "de"): "Mrz 19",
        ("2019-05", "en"): "May 19",
        ("2019-09", "en"): "Sep 19",
        ("2019-Q3", "de"): "3. Q 19",
        ("2019-Q1", "en"): "Q1 19",
        ("2019 IV", "de"): "4. Q 19",
    }
    for (period, lang), expected in samples.items():
        actual = layout.compact_period_label(period, lang)
        if actual != expected:
            problems.append(f"Format {period}/{lang}: {actual!r} != {expected!r}")
    return problems


def check_hover(source):
    problems = []
    if "customdata" not in source:
        problems.append("kein Hover-customdata")
    if "fmt_num_1" not in source and ".1f" not in source:
        problems.append("keine .1f-Hoverformatierung")
    for match in re.finditer(r"^\s*\w+\[[^\]]+\]\s*=\s*round\([^,]+,\s*1\)", source, re.M):
        line = source.count("\n", 0, match.start()) + 1
        problems.append(f"y-Datenpunkt vor Hover gerundet (Zeile {line})")
    return problems


def check_translations(tree):
    problems = []
    langs = lang_dict_keys(tree)
    if set(langs) != {"de", "en"}:
        return ["TEXTS/TXT de+en fehlen"]
    if langs["de"] != langs["en"]:
        missing_de = sorted(langs["en"] - langs["de"])
        missing_en = sorted(langs["de"] - langs["en"])
        problems.append(f"Key-Unterschied DE/EN: -DE {missing_de} -EN {missing_en}")
    required = {"comma", "date_fmt", "sfx"}
    for lang in ("de", "en"):
        absent = required - langs[lang]
        if absent:
            problems.append(f"{lang}: fehlende Keys {sorted(absent)}")
        if not any(key == "src" or key.startswith("src_") for key in langs[lang]):
            problems.append(f"{lang}: keine Quellen-Angabe (src/src_*)")
    return problems


def check_html(source):
    if "RESPONSIVE_XAXIS_JS" not in source or source.count("RESPONSIVE_XAXIS_JS") < 2:
        return ["globaler Responsive-X-Achsen-Guard nicht eingebunden"]
    return []


def check_r2(source):
    problems = []
    if "fmt_r2" not in source:
        problems.append("fmt_r2 fehlt")
    if layout.fmt_r2(0.0412, True) != "0,0412" or layout.fmt_r2(0.8423, False) != "0.8423":
        problems.append("R² nicht vierstellig / Trennzeichen falsch")
    if re.search(r"def fmt_r2", source):
        problems.append("lokales fmt_r2 überschreibt Standard")
    match = re.search(r"ax\.text\(0\.97,\s*0\.(\d+)", source)
    if not match or int(match.group(1)) < 12:
        problems.append("R²-Box zu nah am unteren Grafikrand")
    return problems


def main():
    print("Automatisierte Vollprüfung — 10 Rubrik-Skripte")
    print("=" * 96)
    failures = 0
    results = []
    for filename, rubrik in SCRIPTS:
        path = SCRIPTS_DIR / filename
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        checks = {
            "a) X-Achse": check_x_axis(source),
            "b) Layout": check_layout(source, tree),
            "c) Hover": check_hover(source),
            "d) DE/EN": check_translations(tree),
            "HTML": check_html(source),
        }
        if filename == "update_michaillat_saez.py":
            checks["R² (4 Stellen)"] = check_r2(source)
        if filename == "update_industrie_kennzahlen.py":
            checks["Tabelle 13 Monate"] = [] if "tail(13)" in source else ["tail(13) fehlt"]
        ok = all(not problems for problems in checks.values())
        per_check = "  ".join(f"{name}: {'OK' if not p else 'FAIL'}" for name, p in checks.items())
        status = "OK  " if ok else "FAIL"
        print(f"[{status}] {rubrik:42s} {filename}")
        print(f"       {per_check}")
        for name, problems in checks.items():
            for problem in problems:
                print(f"         ! {name}: {problem}")
        if not ok:
            failures += 1
        results.append((rubrik, ok))
    print("=" * 96)
    print("Prüf-Checkliste (je Rubrik: a/ b/ c/ d/ HTML/ Sonderprüfungen):")
    for rubrik, ok in results:
        print(f"  [{'x' if ok else ' '}] {rubrik}: " + ("alle Formalien eingehalten" if ok else "ABWEICHUNG — siehe oben"))
    if failures:
        print(f"\nERGEBNIS: {failures}/10 Rubriken mit Abweichungen.")
        return 1
    print(f"\nERGEBNIS: 10/10 Rubriken erfüllen alle Formalien.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
