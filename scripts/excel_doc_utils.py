from datetime import datetime

import numpy as np
import re
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side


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
    return "0\"" + separator + "\"" + "0" * decimals


def pp_excel_period(label, lang):
    text = str(label).strip()
    if lang == "en":
        match = re.fullmatch(r"([1-4])\. Q (\d{2})", text)
        if match:
            return f"Q{match.group(1)} {match.group(2)}"
    return text


def pp_excel_title(ws, title, subtitle, columns, lang):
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
            "Historische Rezessionsphasen 1992/93, 2001–2003, 2008/09 und 2020 (schattiert); mehrdimensionaler Wendepunktansatz in Anlehnung an NBER/CEPR"
            if is_de else
            "Historical recession phases 1992/93, 2001–2003, 2008/09 and 2020 (shaded); multidimensional turning point approach following NBER/CEPR",
            stand,
        ],
        [
            chart,
            "Deutsche Bundesbank",
            "Monatsbericht August 2025 – Konjunktur in Deutschland"
            if is_de else "Monthly Report August 2025 – Economic activity in Germany",
            "publikationen.bundesbank.de/content/962162",
            "Rezessions-/Schwächephase 2023/2024 (hellblau schattiert): Einordnung der Jahre 2023 und 2024 nach den BIP-Revisionen als Rezession bei unterausgelasteten gesamtwirtschaftlichen Kapazitäten"
            if is_de else
            "Recession/slowdown phase 2023/2024 (light blue shading): classification of 2023 and 2024 after the GDP revisions as a recession with underutilised economy-wide capacities",
            stand,
        ],
    ]


def pp_excel_stand():
    return datetime.now().strftime("%d.%m.%Y")
