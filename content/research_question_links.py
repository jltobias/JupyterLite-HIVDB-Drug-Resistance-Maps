"""Trace Notebook 12 research-question rows to their individual source links."""
from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import pandas as pd

S1_URL = "https://doi.org/10.1371/journal.pmed.1001810.s004"


def load_paper_dois(folder: str | Path = "data/meta_analysis") -> pd.DataFrame:
    """Read the dated PubMed DOI map, rejecting a changed source snapshot."""
    folder = Path(folder)
    manifest = json.loads((folder / "paper_doi_links_manifest.json").read_text(encoding="utf-8"))
    raw = (folder / "paper_doi_links.csv").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["csv_sha256"]:
        raise ValueError("Paper DOI snapshot hash mismatch")
    dois = pd.read_csv(folder / "paper_doi_links.csv", dtype=str, keep_default_na=False)
    if len(dois) != manifest["pmid_count"] or dois.pmid.duplicated().any():
        raise ValueError("Paper DOI snapshot count or PMID keys changed")
    return dois.set_index("pmid", drop=False)


def _paper_url(pmid: str, doi_by_pmid: pd.DataFrame, fallback: str) -> tuple[str, str]:
    if pmid:
        if pmid in doi_by_pmid.index:
            doi_url = doi_by_pmid.loc[pmid, "doi_url"]
            if doi_url:
                return doi_url, "DOI"
        return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", "PubMed"
    return fallback, "source record"


def catalogue_paper_links(ref_ids: set[str], catalogue: pd.DataFrame,
                          doi_by_pmid: pd.DataFrame) -> list[tuple[str, str]]:
    """Return one traceable link per selected HIVDB reference ID."""
    rows = catalogue.loc[catalogue.ref_id.isin(ref_ids)].sort_values(["author_year", "ref_id"])
    if len(rows) != len(ref_ids):
        raise ValueError("A requested reference ID is absent from the catalogue")
    links = []
    for row in rows.itertuples(index=False):
        url, kind = _paper_url(row.pmid, doi_by_pmid, row.source_url)
        # Keep the largest 511-paper cell below Excel's 32,767-character limit.
        links.append((f"{row.ref_id} [{kind}]", url))
    return links


def historical_paper_links(eligible: pd.DataFrame,
                           doi_by_pmid: pd.DataFrame) -> list[tuple[str, str]]:
    """Return one link per eligible study row, flagging missing article IDs."""
    links = []
    for row in eligible.itertuples(index=False):
        url, kind = _paper_url(row.pmid, doi_by_pmid, row.source_url or S1_URL)
        if not row.pmid:
            kind = "S1 source; individual paper URL unavailable"
        links.append((f"{row.study_id} {row.study_label} [{kind}]", url))
    return links


def pack_paper_links(links: list[tuple[str, str]]) -> str:
    """Keep a whole question's links in one CSV/notebook cell."""
    if not links:
        return "No matching papers in this source subset."
    return "\n".join(f"{label}\t{url}" for label, url in links)


def render_paper_links(packed: str) -> str:
    """Render the single cell as a compact expandable list of clickable URLs."""
    if "\t" not in packed:
        return html.escape(packed)
    lines = [line.split("\t", 1) for line in packed.splitlines()]
    items = []
    for label, url in lines:
        safe_url = html.escape(url, quote=True)
        items.append(f'<div>{html.escape(label)}: <a href="{safe_url}" target="_blank" '
                     f'rel="noopener noreferrer">{html.escape(url)}</a></div>')
    return (f'<details><summary>{len(lines)} links</summary>'
            '<div style="max-height:240px;overflow-y:auto;min-width:360px">'
            + "".join(items) + "</div></details>")
