"""Excel export for the full HIVDB publication exploration matrix.

Uses openpyxl in the JupyterLite Python kernel; the matrix itself is built by
study_matrix.publication_exploration_matrix from the shipped, dated snapshots.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def export_exploration_excel(table: pd.DataFrame, path: str | Path, manifest: dict) -> Path:
    """Write a filterable, downloadable Excel workbook with explicit caveats."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    book = Workbook()
    sheet = book.active
    sheet.title = "Exploration Matrix"
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "D2"
    sheet.append(list(table.columns))
    for values in table.itertuples(index=False, name=None):
        sheet.append([None if pd.isna(value) else value for value in values])
    header_fill = PatternFill("solid", fgColor="17365D")
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = Font(name="Aptos", size=10, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 44
    widths = {
        "Record ID": 14, "Publication Title": 72, "First Author / Year": 25,
        "Evidence Family": 25, "Age Group": 22, "Treatment Status": 21,
        "Geography": 34, "Primary Outcome": 29, "Primary Outcome Score": 22,
        "Primary Outcome Score Justification": 56, "Drug Exposure": 38,
        "Clinical Outcome": 34, "Year Data Collection Start": 20,
        "Year Data Collection End": 20, "Resistance Outcome": 37,
        "Study / Sampling Design": 34, "Gene / Target": 19, "Subtype / CRF": 20,
        "Population Notes": 27, "Collection year bound / note": 24,
        "HIVDB RefID": 16, "GenBank BLAST RefID": 21, "PMID": 16,
        "HIVDB annotation (source)": 37, "Additional annotation (source)": 26,
        "Indexed reference URL": 55,
    }
    for index, name in enumerate(table.columns, 1):
        sheet.column_dimensions[get_column_letter(index)].width = widths.get(name, 29)
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(table.columns))}{len(table)+1}"
    for name in ["Year Data Collection Start", "Year Data Collection End"]:
        column = table.columns.get_loc(name) + 1
        for row in sheet.iter_rows(min_row=2, min_col=column, max_col=column):
            row[0].number_format = "0"
    score_column = table.columns.get_loc("Primary Outcome Score") + 1
    for row in sheet.iter_rows(min_row=2, min_col=score_column, max_col=score_column):
        row[0].number_format = "0.00"
    url_col = table.columns.get_loc("Indexed reference URL") + 1
    for row in range(2, len(table)+2):
        cell = sheet.cell(row, url_col)
        if cell.value:
            cell.hyperlink = cell.value
            cell.font = Font(name="Aptos", size=10, color="0563C1", underline="single")
    notes = book.create_sheet("Methods & coverage")
    notes.sheet_view.showGridLines = False
    notes.column_dimensions["A"].width = 32
    notes.column_dimensions["B"].width = 105
    rows = [
        ("HIVDB publication exploration matrix", ""),
        ("Reference rows", len(table)),
        ("Public source", manifest["source_url"]),
        ("Retrieved UTC", manifest["retrieved_utc"]),
        ("Homepage comparison", "The HIVDB homepage says 4,704 total references; the linked live export returned 4,708 unique RefIDs at retrieval. All 4,708 are retained."),
        ("Record unit", "One indexed reference/publication record; not one cohort or independent study."),
        ("Missing values", "NR/unclear means the selected indexed metadata and source-checked annotations do not establish the field."),
        ("Source evidence", "Geography, exact sampling years and drug exposure use the repository's selected GenoRx/DTG/LEN metadata, linked by HIVDB RefID. Other fields use explicit HIVDB annotations or source-checked publication annotations."),
        ("Drug exposure", "Gene-specific drug lists do not establish overall ART status. 'None' is not promoted to ART naive or a confirmed no-exposure statement."),
        ("Primary outcome", "A source-checked publication annotation establishes a certain primary outcome. Otherwise, the label is inferred from title wording or remains NR/unclear; uncertain labels end in *."),
        ("Primary outcome score", "Subjective screening confidence, not a statistically calibrated probability: 1.00 for source-checked; 0.75 for an explicit single title phrase; 0.55 for a single mention; 0.50 for multiple title cues; 0.00 with no defensible cue."),
        ("Sampling year", "Start/end are min/max exact years among selected source records; a range alone does not imply longitudinal design. Upper bounds are displayed separately."),
        ("Title cue columns", "Cues are automated matches for screening only. They are not confirmed study classifications or meta-analysis eligibility."),
    ]
    for row in rows:
        notes.append(row)
    for cell in notes[1]:
        cell.font = Font(name="Aptos", size=14, bold=True, color="17365D")
    for row in notes.iter_rows(min_row=2):
        row[0].font = Font(name="Aptos", size=10, bold=True, color="17365D")
        row[1].font = Font(name="Aptos", size=10, color="233044")
        row[1].alignment = Alignment(vertical="top", wrap_text=True)
        notes.row_dimensions[row[0].row].height = 30 if row[0].row >= 5 else 22
    book.save(path)
    return path
