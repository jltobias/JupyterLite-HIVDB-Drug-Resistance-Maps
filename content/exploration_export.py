"""Excel export for the full HIVDB publication exploration matrix.

Uses openpyxl in the JupyterLite Python kernel; the matrix itself is built by
study_matrix.publication_exploration_matrix from the shipped, dated snapshots.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd


def export_exploration_excel(table: pd.DataFrame, path: str | Path, manifest: dict,
                             abstract_manifest: dict | None = None) -> Path:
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
        "Primary Outcome Score Justification": 56, "Drug Exposure": 65,
        "Drug Exposure Evidence": 38, "Treatment Line Cue (unverified)": 34,
        "Drug mention cue (abstract; unverified)": 38,
        "Regimen cue (abstract; unverified)": 55,
        "Treatment line cue (abstract; unverified)": 38,
        "Abstract availability": 22, "Abstract outcome cues (unverified)": 42,
        "Abstract objective cues (unverified)": 42, "PubMed abstract URL": 52,
        "Abstract SHA256": 66,
        "Clinical Outcome": 44, "Clinical Outcome Evidence": 34,
        "Clinical cues (abstract; unverified)": 40,
        "Clinical objective cues (abstract; unverified)": 40,
        "Year Data Collection Start": 20,
        "Year Data Collection End": 20, "Resistance Outcome": 44,
        "Resistance Outcome Evidence": 34,
        "Resistance cues (abstract; unverified)": 42,
        "Resistance objective cues (abstract; unverified)": 42,
        "Study / Sampling Design": 34, "Gene / Target": 19, "Subtype / CRF": 20,
        "Population Notes": 27, "Collection year bound / note": 24,
        "HIVDB RefID": 16, "GenBank BLAST RefID": 21, "PMID": 16,
        "HIVDB annotation (source)": 37, "Additional annotation (source)": 26,
        "Indexed reference URL": 55,
        "Resistance cue (title; unverified)": 42,
        "Regimen cue (title; unverified)": 55,
        "Treatment line cue (title; unverified)": 38,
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
    for url_name in ["Indexed reference URL", "PubMed abstract URL"]:
        url_col = table.columns.get_loc(url_name) + 1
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
        ("Drug exposure", "Only D4T, NVP, TDF, DTG and LEN appear in Drug Exposure. A + joins selected drugs listed together in one source record or explicitly combined in a title/abstract. Semicolons separate distinct regimens or unlinked mentions. [selected component(s)] means other drugs in that source combination are omitted by this five-drug view. Text-only cues end in *."),
        ("Treatment line", "First line and Second line are shown only as starred title/abstract cues unless linked to an explicit text regimen. The source metadata do not establish a regimen's treatment line. Do not infer line from drug identity."),
        ("Primary outcome", "Only Mutation, Susceptibility and Prevalence are proposed. A checked primary endpoint outside these types stays NR/unclear*. Title and abstract cues are screening evidence, not verified primary endpoints."),
        ("Primary outcome score", "Uncalibrated screening confidence from 0.00 to 1.00. Title and abstract objective agreement scores 0.90; title and abstract agreement 0.80; a unique abstract objective cue 0.70; a single abstract cue 0.50. Title-only and conflicting cues receive lower scores. Only a source-checked primary outcome in the three types scores 1.00. All lower scores carry *."),
        ("Clinical outcomes", "Source-checked annotations are retained. Otherwise Suppressed, Viremic, Treatment failure, Non-Suppression and Unsuppressed are listed when title or abstract wording matches; these candidate labels end in * and are not clinical results."),
        ("Resistance outcomes", "Source-checked annotations are retained. Otherwise title/abstract cues for Transmitted DRM prevalence, Emergent R263K and Fold-change susceptibility are listed with *; they do not establish an observed resistance effect."),
        ("Abstract evidence", "Derived from PubMed EFetch for numeric PMIDs. Full abstract text is not redistributed; the workbook shows cue labels, availability, a PubMed link and a text hash. Records without a valid PMID or available abstract are flagged."),
        ("Sampling year", "Start/end are min/max exact years among selected source records; a range alone does not imply longitudinal design. Upper bounds are displayed separately."),
        ("Title cue columns", "Cues are automated matches for screening only. They are not confirmed study classifications or meta-analysis eligibility."),
    ]
    if abstract_manifest:
        rows.insert(4, ("Abstract snapshot retrieved UTC", abstract_manifest["retrieved_utc"]))
        rows.insert(5, ("Abstract coverage", f"{abstract_manifest['abstract_count']:,} abstracts available among {abstract_manifest['pmid_count']:,} numeric PubMed IDs."))
    for row in rows:
        notes.append(row)
    for cell in notes[1]:
        cell.font = Font(name="Aptos", size=14, bold=True, color="17365D")
    for row in notes.iter_rows(min_row=2):
        row[0].font = Font(name="Aptos", size=10, bold=True, color="17365D")
        row[1].font = Font(name="Aptos", size=10, color="233044")
        row[1].alignment = Alignment(vertical="top", wrap_text=True)
        lines = max(1, math.ceil(len(str(row[1].value or "")) / 95))
        notes.row_dimensions[row[0].row].height = max(24, 15 * lines + 8)
    book.save(path)
    return path
