"""The research-question citation cells stay aligned with their paper sets."""
from io import StringIO
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "content"))
from meta_analysis_tools import load_meta_inputs
from research_question_links import (catalogue_paper_links, historical_paper_links,
                                     load_paper_dois, pack_paper_links,
                                     render_paper_links)
from study_matrix import load_snapshot


def test_notebook_12_paper_link_sets_and_single_cell_roundtrip():
    catalogue, evidence, _, _, _ = load_snapshot(ROOT / "content/data/studies")
    studies, africa_areas, _ = load_meta_inputs(ROOT / "content/data/meta_analysis")
    dois = load_paper_dois(ROOT / "content/data/meta_analysis")
    africa_evidence = evidence.loc[evidence.iso3.isin(africa_areas.iso3)]
    africa_ids = set(africa_evidence.ref_id)
    eligible = studies.loc[studies.inclusion_reason.eq("Included (conditional)")]
    sets = [
        historical_paper_links(eligible, dois),
        catalogue_paper_links(africa_ids, catalogue, dois),
        catalogue_paper_links(set(africa_evidence.loc[africa_evidence.source.eq("Live DTG query"), "ref_id"]), catalogue, dois),
        catalogue_paper_links(set(), catalogue, dois),
    ]
    assert list(map(len, sets)) == [len(eligible), len(africa_ids), 26, 0]
    assert sum("S1 source; individual paper URL unavailable" in label for label, _ in sets[0]) == 5
    assert dois.loc["10826487", "doi_url"].startswith("https://doi.org/")
    assert any(url.startswith("https://doi.org/") for _, url in sets[1])
    packed = [pack_paper_links(links) for links in sets]
    assert len(packed[1]) < 32767
    assert render_paper_links(packed[1]).count("<a href=") == len(sets[1])
    table = pd.DataFrame({"Question": range(len(packed)), "Paper DOI / URL links": packed})
    buffer = StringIO()
    table.to_csv(buffer, index=False)
    reread = pd.read_csv(StringIO(buffer.getvalue()), dtype=str)
    assert len(reread) == len(sets)
    assert reread.loc[1, "Paper DOI / URL links"] == packed[1]
    assert packed[-1] == "No matching papers in this source subset."
