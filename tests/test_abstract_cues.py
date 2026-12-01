"""Check structured and unstructured PubMed abstract cue extraction."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_pubmed_abstract_cues import parse_batch


def test_pubmed_abstract_cues_keep_objective_separate_from_body():
    xml = b"""<PubmedArticleSet>
    <PubmedArticle><MedlineCitation><PMID>1</PMID><Article><Abstract>
      <AbstractText Label="OBJECTIVE">To estimate the prevalence of resistance.</AbstractText>
      <AbstractText Label="RESULTS">Three mutations reduced susceptibility.</AbstractText>
    </Abstract></Article></MedlineCitation></PubmedArticle>
    <PubmedArticle><MedlineCitation><PMID>2</PMID><Article><Abstract>
      <AbstractText>We aimed to assess drug susceptibility in adults.</AbstractText>
    </Abstract></Article></MedlineCitation></PubmedArticle>
    <PubmedArticle><MedlineCitation><PMID>3</PMID><Article /></MedlineCitation></PubmedArticle>
    <PubmedArticle><MedlineCitation><PMID>4</PMID><Article><Abstract>
      <AbstractText Label="OBJECTIVES">Estimate prevalence of transmitted drug resistance, emergent R263K, and fold-change in susceptibility for first-line D4T + NVP.</AbstractText>
      <AbstractText Label="RESULTS">Unsuppressed patients had non-suppression and treatment failure.</AbstractText>
    </Abstract></Article></MedlineCitation></PubmedArticle>
    </PubmedArticleSet>"""
    rows = parse_batch(xml)
    assert rows["1"]["objective_outcome_cues"] == "Prevalence"
    assert rows["1"]["abstract_outcome_cues"] == "Mutation | Susceptibility | Prevalence"
    assert rows["2"]["objective_outcome_cues"] == "Susceptibility"
    assert rows["3"]["abstract_status"] == "No abstract"
    assert rows["4"]["abstract_resistance_cues"] == (
        "Transmitted DRM prevalence | Emergent R263K | Fold-change susceptibility")
    assert rows["4"]["objective_resistance_cues"] == rows["4"]["abstract_resistance_cues"]
    assert rows["4"]["abstract_clinical_cues"] == (
        "Non-Suppression | Unsuppressed | Treatment failure")
    assert rows["4"]["abstract_drug_mentions"] == "D4T | NVP"
    assert rows["4"]["abstract_regimen_cues"] == "D4T + NVP (First line)"
    assert rows["4"]["abstract_treatment_line_cues"] == "First line"
