import ast
from datetime import datetime
import math
import re

import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils.cell import column_index_from_string, get_column_letter


def pp_excel_number(value):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def pp_excel_text(value, lang):
    if lang == "en" and isinstance(value, str):
        return re.sub(r"(?<=\d),(?=\d)", ".", value)
    return value


def pp_excel_number_format(lang, decimals=1):
    separator = "," if lang == "de" else "."
    return "#,##0." + "0" * max(1, decimals)


_EXCEL_RANGE_RE = re.compile(
    r"(\$?[A-Z]{1,3}\$?\d+)\s*:\s*(\$?[A-Z]{1,3}\$?\d+)",
    re.IGNORECASE,
)
_EXCEL_CELL_RE = re.compile(r"(?<![A-Z0-9_])\$?([A-Z]{1,3})\$?(\d+)", re.IGNORECASE)
_EXCEL_PERCENT_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)%")


class _ExcelFormulaError(ValueError):
    pass


def _excel_number(value):
    if value is None or value == "":
        return 0.0
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    raise _ExcelFormulaError(f"Expected a numeric value, got {value!r}.")


def _excel_formula_value(ws, coordinate, cache, resolving):
    if coordinate in cache:
        return cache[coordinate]
    if coordinate in resolving:
        raise _ExcelFormulaError(f"Circular cell reference at {coordinate}.")
    resolving.add(coordinate)
    value = ws[coordinate].value
    if not (isinstance(value, str) and value.startswith("=")):
        resolving.remove(coordinate)
        cache[coordinate] = value
        return value

    range_refs = {}

    def replace_range(match):
        key = f"RANGE_{len(range_refs)}"
        range_refs[key] = (
            match.group(1).replace("$", "").upper(),
            match.group(2).replace("$", "").upper(),
        )
        return key

    expression = _EXCEL_RANGE_RE.sub(replace_range, value[1:].upper())
    expression = _EXCEL_CELL_RE.sub(
        lambda match: f"CELL_{match.group(1).upper()}{match.group(2)}",
        expression,
    )
    expression = _EXCEL_PERCENT_RE.sub(r"(\1/100)", expression)
    try:
        tree = ast.parse(expression, mode="eval")
        result = _evaluate_excel_expression(
            tree.body, ws, cache, resolving, range_refs
        )
    except (ArithmeticError, SyntaxError, _ExcelFormulaError, ValueError) as exc:
        raise _ExcelFormulaError(f"{coordinate} {value}: {exc}") from exc
    finally:
        resolving.remove(coordinate)
    if isinstance(result, float) and not math.isfinite(result):
        raise _ExcelFormulaError(f"{coordinate} {value}: non-finite result.")
    cache[coordinate] = result
    return result


def _evaluate_excel_expression(node, ws, cache, resolving, range_refs):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str)):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in range_refs:
            start, end = range_refs[node.id]
            start_col, start_row = re.fullmatch(r"([A-Z]+)(\d+)", start).groups()
            end_col, end_row = re.fullmatch(r"([A-Z]+)(\d+)", end).groups()
            min_col, max_col = sorted(
                (column_index_from_string(start_col), column_index_from_string(end_col))
            )
            min_row, max_row = sorted((int(start_row), int(end_row)))
            return [
                _excel_formula_value(
                    ws,
                    f"{get_column_letter(column)}{row}",
                    cache,
                    resolving,
                )
                for row in range(min_row, max_row + 1)
                for column in range(min_col, max_col + 1)
            ]
        if node.id.startswith("CELL_"):
            coordinate = node.id[5:]
            return _excel_number(
                _excel_formula_value(ws, coordinate, cache, resolving)
            )
        raise _ExcelFormulaError(f"Unsupported name {node.id}.")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _excel_number(
            _evaluate_excel_expression(node.operand, ws, cache, resolving, range_refs)
        )
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp):
        left = _excel_number(
            _evaluate_excel_expression(node.left, ws, cache, resolving, range_refs)
        )
        right = _excel_number(
            _evaluate_excel_expression(node.right, ws, cache, resolving, range_refs)
        )
        operations = {
            ast.Add: lambda: left + right,
            ast.Sub: lambda: left - right,
            ast.Mult: lambda: left * right,
            ast.Div: lambda: left / right,
            ast.Pow: lambda: left ** right,
        }
        operation = operations.get(type(node.op))
        if operation is None:
            raise _ExcelFormulaError(f"Unsupported operator {type(node.op).__name__}.")
        return operation()
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name = node.func.id
        if name == "IFERROR" and len(node.args) == 2:
            try:
                return _evaluate_excel_expression(
                    node.args[0], ws, cache, resolving, range_refs
                )
            except (ArithmeticError, _ExcelFormulaError, ValueError):
                return _evaluate_excel_expression(
                    node.args[1], ws, cache, resolving, range_refs
                )
        arguments = [
            _evaluate_excel_expression(argument, ws, cache, resolving, range_refs)
            for argument in node.args
        ]
        flattened = [
            item
            for argument in arguments
            for item in (argument if isinstance(argument, list) else [argument])
            if item is not None and item != ""
        ]
        numbers = [_excel_number(item) for item in flattened]
        if name == "AVERAGE" and numbers:
            return sum(numbers) / len(numbers)
        if name == "MIN" and numbers:
            return min(numbers)
        if name == "MAX" and numbers:
            return max(numbers)
        if name == "SQRT" and len(numbers) == 1:
            return math.sqrt(numbers[0])
        raise _ExcelFormulaError(f"Unsupported function or arguments: {name}.")
    raise _ExcelFormulaError(f"Unsupported expression: {type(node).__name__}.")


def pp_excel_standardize_series_formats(workbook, lang):
    number_format = pp_excel_number_format(lang, 1)
    period_headers = {"period", "periode", "zeitraum", "year", "jahr"}
    workbook.calculation.mode = "auto"
    workbook.calculation.fullCalcOnLoad = True
    workbook.calculation.forceFullCalc = True
    for ws in workbook.worksheets:
        if ws.title not in {"Zeitreihen (Daten)", "Time Series (Data)"}:
            continue
        header_row = next(
            (
                row
                for row in range(1, ws.max_row + 1)
                if isinstance(ws.cell(row, 1).value, str)
                and ws.cell(row, 1).value.strip().casefold() in period_headers
            ),
            None,
        )
        if header_row is None:
            continue
        cache = {}
        formulas = [
            cell.coordinate
            for row in ws.iter_rows()
            for cell in row
            if isinstance(cell.value, str) and cell.value.startswith("=")
        ]
        for coordinate in formulas:
            result = _excel_formula_value(ws, coordinate, cache, set())
            if isinstance(result, (int, float)) and not isinstance(result, bool):
                ws[coordinate].number_format = number_format
        for row in range(header_row + 1, ws.max_row + 1):
            for column in range(2, ws.max_column + 1):
                cell = ws.cell(row, column)
                if isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                    cell.number_format = number_format

    from openpyxl.cell.cell import MergedCell
    if any(s in workbook.sheetnames for s in ("Methodik & Übersicht", "Methodology & Overview")):
        pp_excel_add_recession_methodology(workbook, lang)

    for ws in workbook.worksheets:
        if ws.title in {"Zeitreihen (Daten)", "Time Series (Data)"}:
            for r_idx in range(4, ws.max_row + 1):
                val = str(ws.cell(r_idx, 1).value or "")
                if re.match(r"^[1-5]\.\s+(Berechnungsweise|Calculation)", val):
                    for rng in list(ws.merged_cells.ranges):
                        if rng.min_row == r_idx and rng.min_col == 1:
                            ws.unmerge_cells(str(rng))
                    ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=6)
                    for r_det in range(r_idx + 1, ws.max_row + 1):
                        if ws.cell(r_det, 1).value is None and ws.cell(r_det, 2).value is None:
                            break
                        if ws.cell(r_det, 2).value is not None:
                            for rng in list(ws.merged_cells.ranges):
                                if rng.min_row == r_det and rng.min_col == 2:
                                    ws.unmerge_cells(str(rng))
                            ws.merge_cells(start_row=r_det, start_column=2, end_row=r_det, end_column=6)

        for col in ws.columns:
            col_idx = col[0].column
            col_letter = get_column_letter(col_idx)
            max_len = 0
            for cell in col:
                if isinstance(cell, MergedCell) or cell.row <= 2:
                    continue
                if any(cell.coordinate in rng for rng in ws.merged_cells.ranges):
                    continue
                val = str(cell.value or "")
                if val.startswith("="):
                    val = "12345,6"
                max_len = max(max_len, max((len(part) for part in val.splitlines()), default=0))
            cap = 22 if ws.title in {"Zeitreihen (Daten)", "Time Series (Data)"} else 55
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), cap)

        for r_idx in range(4, ws.max_row + 1):
            if ws.row_dimensions[r_idx].height is not None:
                continue
            est_lines = 1
            for c_idx in range(1, ws.max_column + 1):
                c = ws.cell(r_idx, c_idx)
                if isinstance(c, MergedCell) or not isinstance(c.value, str) or c.value.startswith("="):
                    continue
                col_w = ws.column_dimensions[get_column_letter(c_idx)].width or 16
                for rng in ws.merged_cells.ranges:
                    if c.coordinate in rng and rng.min_row == r_idx and rng.min_col == c_idx:
                        col_w = sum(
                            ws.column_dimensions[get_column_letter(k)].width or 16
                            for k in range(rng.min_col, rng.max_col + 1)
                        )
                lines = sum(
                    max(1, (len(line) + int(col_w) - 1) // max(int(col_w), 1))
                    for line in c.value.splitlines()
                )
                est_lines = max(est_lines, lines)
            if est_lines > 1:
                ws.row_dimensions[r_idx].height = est_lines * 16 + 8


def pp_excel_add_recession_methodology(workbook, lang):
    sheet_name = "Methodik & Übersicht" if lang == "de" else "Methodology & Overview"
    if sheet_name not in workbook.sheetnames:
        raise ValueError(f"Missing workbook sheet: {sheet_name}")
    ws = workbook[sheet_name]
    existing = " ".join(
        str(cell.value)
        for row in ws.iter_rows()
        for cell in row
        if isinstance(cell.value, str)
    )
    marker = "Konjunkturschattierungen:" if lang == "de" else "Business-cycle shading:"
    if marker in existing:
        return

    note = (
        "Konjunkturschattierungen: Hellblau markiert Quartale mit realem BIP-Rückgang "
        "gegenüber dem Vorjahr (Statistisches Bundesamt, Destatis, VGR 81000-0002: "
        "1993, 2002, 2003, 2009, 2020, 2023 und 2024). Grau markiert Rezessions- und "
        "Schwächephasen nach SVR und Deutscher Bundesbank (BBK): 1992/93, 2001–2003, "
        "2008/09, 2012/13, 2020 und 2022–2024."
        if lang == "de" else
        "Business-cycle shading: Light blue marks quarters with real GDP declining "
        "year-on-year (Federal Statistical Office, Destatis, national accounts 81000-0002: "
        "1993, 2002, 2003, 2009, 2020, 2023 and 2024). Grey marks recession and slowdown "
        "phases dated by the German Council of Economic Experts (SVR) and Deutsche "
        "Bundesbank (BBK): 1992/93, 2001–2003, 2008/09, 2012/13, 2020 and 2022–2024."
    )
    row = ws.max_row + 2
    columns = min(max(ws.max_column, 2), 5)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, note)
    cell.font = Font(italic=True, size=9, color="475569")
    cell.fill = PatternFill("solid", fgColor="F1F5F9")
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[row].height = 68


def pp_excel_period(label, lang):
    text = str(label).strip()
    if lang == "en":
        match = re.fullmatch(r"([1-4])\. Q (\d{2})", text)
        if match:
            return f"Q{match.group(1)} {match.group(2)}"
    return text


def pp_excel_title(ws, title, subtitle, columns, lang):
    subtitle = re.sub(
        r"\s*(?:Konjunkturschattierungen|Business-cycle shading):.*$",
        "",
        str(subtitle or ""),
    ).strip()
    ws.sheet_view.showGridLines = False
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=columns)
    cell = ws.cell(1, 1, pp_excel_text(title, lang))
    cell.font = Font(bold=True, size=15, color="0F172A")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 30
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=columns)
    cell = ws.cell(2, 1, pp_excel_text(subtitle, lang))
    cell.font = Font(italic=True, size=9, color="64748B")
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 34


def pp_excel_header(ws, row, labels, lang):
    for column, label in enumerate(labels, 1):
        cell = ws.cell(row, column, pp_excel_text(label, lang))
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.fill = PatternFill("solid", fgColor="1E3A8A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=Side(style="thin", color="94A3B8"))
    ws.row_dimensions[row].height = 30


def pp_excel_row(ws, row, values, lang, decimals=1):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, pp_excel_text(value, lang))
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if decimals is not None and column > 1 and isinstance(value, (int, float)) and not isinstance(value, bool):
            cell.number_format = pp_excel_number_format(lang, decimals)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def pp_excel_section(ws, row, title, headers, rows, lang, decimals=1, note=None):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, pp_excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, pp_excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    pp_excel_header(ws, row, headers, lang)
    row += 1
    for values in rows:
        row = pp_excel_row(ws, row, values, lang, decimals)
    return row + 2


def pp_excel_formula_row(ws, row, values, lang, decimals=2):
    for column, value in enumerate(values, 1):
        cell = ws.cell(row, column, value)
        cell.alignment = Alignment(vertical="top", wrap_text=column > 1)
        if decimals is not None and column > 1 and (
            (isinstance(value, str) and value.startswith("="))
            or (isinstance(value, (int, float)) and not isinstance(value, bool))
        ):
            cell.number_format = pp_excel_number_format(lang, decimals)
        if row % 2 == 0:
            cell.fill = PatternFill("solid", fgColor="F8FAFC")
    return row + 1


def pp_excel_formula_section(ws, row, title, headers, rows, lang, decimals=2, note=None):
    columns = len(headers)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    cell = ws.cell(row, 1, pp_excel_text(title, lang))
    cell.font = Font(bold=True, size=11, color="1E3A8A")
    cell.fill = PatternFill("solid", fgColor="DBEAFE")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[row].height = 23
    row += 1
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        cell = ws.cell(row, 1, pp_excel_text(note, lang))
        cell.font = Font(italic=True, size=9, color="64748B")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 30
        row += 1
    pp_excel_header(ws, row, headers, lang)
    row += 1
    for values in rows:
        row = pp_excel_formula_row(ws, row, values, lang, decimals)
    return row + 2


def pp_excel_month_label(period, lang):
    text = str(period).strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})", text)
    if not match:
        return pp_excel_period(text, lang)
    year, month = match.group(1), int(match.group(2))
    short_de = ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")
    short_en = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{short_de[month - 1]} {year}" if lang == "de" else f"{short_en[month - 1]} {year}"


def pp_excel_quarter_label(period, lang):
    text = str(period).strip()
    match = re.fullmatch(r"(\d{4})-Q([1-4])", text)
    if not match:
        return pp_excel_period(text, lang)
    year, quarter = match.group(1), match.group(2)
    return f"{quarter}. Q {year[2:]}" if lang == "de" else f"Q{quarter} {year[2:]}"


def pp_recession_sources(chart, is_de, stand):
    return [
        [
            chart,
            "Sachverständigenrat zur Begutachtung der gesamtwirtschaftlichen Entwicklung (SVR)"
            if is_de else "German Council of Economic Experts (SVR)",
            "Konjunkturzyklus-Datierung; SVR-Arbeitspapier 13/2018 (Datierung der deutschen Konjunkturzyklen – die Methode des Sachverständigenrates)"
            if is_de else
            "Business cycle dating; SVR Working Paper 13/2018 (Dating German business cycles – the method of the German Council of Economic Experts)",
            "sachverstaendigenrat-wirtschaft.de/themen/konjunktur-und-wachstum/konjunkturzyklus-datierung.html",
            "Rezessions-/Schwächephasen 1992/93, 2001–2003, 2008/09, 2012/13, 2020 und 2022–2024 (grau schattiert)"
            if is_de else
            "Recession/weakness phases 1992/93, 2001–2003, 2008/09, 2012/13, 2020 and 2022–2024 (shaded grey)",
            stand,
        ],
        [
            chart,
            "Deutsche Bundesbank",
            "Monatsbericht August 2025 – Konjunktur in Deutschland"
            if is_de else "Monthly Report August 2025 – Economic activity in Germany",
            "publikationen.bundesbank.de/content/962162",
            "Ergänzende Einordnung der Rezessions-/Schwächephase 2022–2024 (grau schattiert) nach den BIP-Revisionen und der Kapazitätsauslastung"
            if is_de else
            "Supplementary classification of the 2022–2024 recession/weakness phase (shaded grey) based on GDP revisions and capacity utilisation",
            stand,
        ],
        [
            chart,
            "Statistisches Bundesamt (Destatis)" if is_de else "Federal Statistical Office (Destatis)",
            "Volkswirtschaftliche Gesamtrechnungen, Tabelle 81000-0002" if is_de else "National accounts, table 81000-0002",
            "GENESIS-REST: VGR014, WERTORG, VGRPKM; Quartale mit realem BIP-Rückgang unter 0 % gegenüber dem Vorjahr (hellblau schattiert)"
            if is_de else
            "GENESIS REST: VGR014, WERTORG, VGRPKM; quarters with real GDP growth below 0% year-on-year (shaded blue)",
            stand,
        ],
    ]


def pp_excel_stand():
    return datetime.now().strftime("%d.%m.%Y")
