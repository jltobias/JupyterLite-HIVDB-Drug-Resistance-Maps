"""Scientific invariants for real metadata and labelled synthetic edge cases."""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "content"))
from study_matrix import (UNKNOWN, build_domains, country_matrix, country_membership,
                          load_snapshot, country_summary, load_all_references,
                          load_abstract_cues, publication_exploration_matrix,
                          _primary_outcome_with_score, _screened_outcome,
                          _title_cues, _source_regimens, _regimen_cues,
                          _DRUG_NAMES, PRIMARY_OUTCOMES)
from study_query import country_code


def test_distinct_counts_unknowns_and_country_scope():
    """Synthetic fixture: repeated genes/records and a two-country publication."""
    catalogue = pd.DataFrame({"ref_id":["A","B","C"],"source_url":["a","b","c"]})
    evidence = pd.DataFrame([
        ["A","NGA","Nigeria","< 2003","","Upper bound only","None","IN","GenoRx IN"],
        ["A","NGA","Nigeria","< 2003","","Upper bound only","None","IN","GenoRx IN"],
        ["A","ZAF","South Africa","= 2002","2002","Exact year","DTG","IN","Live DTG query"],
        ["B","NGA","Nigeria","= 2004","2004","Exact year","DTG","IN","Live DTG query"],
    ], columns=["ref_id","iso3","country","collection_year_raw","collection_year_exact",
                "collection_year_status","drug_exposure","gene","source"])
    annotations = pd.DataFrame(columns=["ref_id","domain","value","source_url"])
    facts = build_domains(catalogue,evidence,annotations)
    matrix = country_matrix(facts)
    assert matrix.loc[("NGA","Nigeria"),("art_status",UNKNOWN)] == 2
    assert matrix.loc[("NGA","Nigeria"),("drug_exposure","DTG")] == 1
    assert matrix.loc[("ZAF","South Africa"),("drug_exposure","DTG")] == 1
    assert "Before 2003 (bound)" in facts.value.values
    assert "2003" not in facts.value.values
    assert "ART naive" not in facts.value.values
    membership = country_membership(catalogue,evidence)
    assert len(membership) == 4  # A in two countries, B in one, C has no geography.
    assert set(membership.ref_id) == {"A","B","C"}


def test_ambiguous_countries_are_not_guessed():
    assert country_code("Korea")[0] == ""
    assert country_code("Africa")[0] == ""
    assert country_code("Congo-Brazzaville")[0] == "COG"
    assert country_code("Zaire")[0] == "COD"


def test_real_snapshot_conserves_query_and_publication_counts():
    c,e,s,a,m = load_snapshot(ROOT / "content/data/studies")
    refs,_ = load_all_references(ROOT / "content/data/studies")
    abstracts,abstract_manifest = load_abstract_cues(ROOT / "content/data/studies")
    assert len(abstracts) == abstract_manifest["pmid_count"]
    assert abstracts.abstract_status.eq("Available").sum() == abstract_manifest["abstract_count"]
    assert len(c) == m["catalogue_references"]
    assert e.ref_id.nunique() == m["evidence_references"]
    for q in m["queries"]:
        data = e.loc[e.source.eq(f"Live {q['drug']} query")]
        assert data.ref_id.nunique() == q["totals"]["reference_count"]
        assert pd.to_numeric(data.source_record_count).sum() == q["totals"]["isolates"]
    facts = build_domains(c,e,a,refs,abstracts)
    assert set(facts.ref_id) == set(c.ref_id)
    primary = facts.loc[facts.domain.eq("primary_outcome")]
    assert set(primary.value).issubset({"NR/unclear*", *(f"{label}*" for label in PRIMARY_OUTCOMES)})
    assert set(primary.status).issubset({"Missing", "Title/abstract screen (unverified)",
                                        "Source-checked annotation"})
    assert country_summary(c,e).Publications.max() <= len(c)
    # CALIBRATE trial sites include Dominican Republic, but its selected LEN
    # isolates are US samples. Do not assign those query isolates to all sites.
    assert set(e.loc[e.source.eq("Live LEN query") & e.ref_id.eq("3448"),"iso3"]) == {"USA"}


def test_full_reference_matrix_preserves_records_and_separates_title_cues():
    refs, manifest = load_all_references(ROOT / "content/data/studies")
    abstracts, abstract_manifest = load_abstract_cues(ROOT / "content/data/studies")
    _, evidence, _, annotations, _ = load_snapshot(ROOT / "content/data/studies")
    matrix = publication_exploration_matrix(refs, evidence, annotations, abstracts)
    assert len(matrix) == manifest["reference_count"] == refs.RefID.nunique()
    assert matrix["Record ID"].is_unique
    assert matrix["Publication Title"].ne("").all()
    # A title alone never establishes a confirmed primary endpoint or exposure.
    title_only = refs.loc[refs.Title.str.contains("dolutegravir", case=False)
                          & refs.HIVDB_RefID.eq("")]
    assert not title_only.empty
    row = matrix.loc[matrix["Record ID"].eq(title_only.iloc[0].RefID)].iloc[0]
    assert row["Primary Outcome Score"] < 1.0
    assert row["Primary Outcome"].endswith("*")
    assert "DTG*" in row["Drug Exposure"]
    assert row["Drug Exposure Evidence"] == "Title/abstract cue (unverified)"
    assert "DTG" in row["Drug mention cue (title; unverified)"]
    assert matrix["Primary Outcome Score"].between(0.0, 1.0).all()
    assert matrix["Primary Outcome Score Justification"].str.len().gt(0).all()
    assert matrix["Abstract availability"].eq("Available").sum() == abstract_manifest["abstract_count"]
    assert set(matrix["Primary Outcome"]).issubset({"NR/unclear*", *(f"{label}*" for label in PRIMARY_OUTCOMES)})
    assert matrix["Clinical Outcome"].str.contains("Non-Suppression", regex=False).any()
    assert matrix["Clinical Outcome"].str.contains("Unsuppressed", regex=False).any()
    for label in ["Transmitted DRM prevalence", "Emergent R263K", "Fold-change susceptibility"]:
        assert matrix["Resistance Outcome"].str.contains(label, regex=False).any()
    assert matrix.loc[matrix["Clinical Outcome Evidence"].str.contains("unverified"),
                      "Clinical Outcome"].str.contains("*", regex=False).all()
    assert matrix.loc[matrix["Resistance Outcome Evidence"].str.contains("unverified"),
                      "Resistance Outcome"].str.contains("*", regex=False).all()
    assert (matrix["Primary Outcome"].str.endswith("*") ==
            matrix["Primary Outcome Score"].ne(1.0)).all()
    # Retain, and visibly flag, an implausible source year rather than silently fixing it.
    anomaly = matrix.loc[matrix["Record ID"].eq("A3076")].iloc[0]
    assert anomaly["Year Data Collection Start"] == 1905
    assert "Check unusual source year: 1905" in anomaly["Collection year bound / note"]


def test_primary_outcome_scores_use_abstract_and_limit_categories():
    assert _primary_outcome_with_score("Mutation", "Prevalence of mutations")[:2] == ("Mutation", 1.0)
    assert _primary_outcome_with_score("Virological suppression", "Prevalence of mutations")[:2] == (
        "NR/unclear*", 0.0)
    assert _primary_outcome_with_score("", "Prevalence of resistance", "Prevalence",
                                       "Prevalence", "Available")[:2] == ("Prevalence*", 0.9)
    assert _primary_outcome_with_score("", "Drug susceptibility analysis", "Susceptibility",
                                       "", "Available")[:2] == ("Susceptibility*", 0.8)
    assert _primary_outcome_with_score("", "HIV epidemiology", "Mutation", "",
                                       "Available")[:2] == ("Mutation*", 0.5)
    assert _primary_outcome_with_score("", "Prevalence of mutations", "Mutation | Prevalence",
                                       "", "Available")[:2] == ("NR/unclear*", 0.0)
    assert _primary_outcome_with_score("", "HIV epidemiology", "", "",
                                       "Available")[:2] == ("NR/unclear*", 0.0)


def test_clinical_and_resistance_title_cues_are_separate_unverified_outcomes():
    cues = _title_cues("Prevalence of transmitted drug resistance in unsuppressed patients; "
                       "emergent R263K and fold-change in susceptibility")
    assert "Unsuppressed" in cues["Clinical cue (title; unverified)"]
    assert set(cues["Resistance cue (title; unverified)"].split(" | ")) == {
        "Transmitted DRM prevalence", "Emergent R263K", "Fold-change susceptibility"}
    label, evidence = _screened_outcome("", "Unsuppressed", "Treatment failure")
    assert label == "Treatment failure* | Unsuppressed*"
    assert evidence == "Title and abstract cues (unverified)"
    assert _screened_outcome("Suppression measured", "Unsuppressed", "") == (
        "Suppression measured", "Source-checked annotation")


def test_five_drug_regimens_preserve_combination_and_line_uncertainty():
    assert set(_DRUG_NAMES) == {"D4T", "NVP", "TDF", "DTG", "LEN"}
    assert _source_regimens(["3TC,D4T,NVP", "TDF,DTG", "AZT,EFV"]) == (
        "D4T + NVP [selected component(s)]; DTG + TDF")
    assert _regimen_cues("First-line d4T + 3TC + NVP was used.") == (
        "D4T + NVP [selected component(s)] (First line)")
    assert _regimen_cues("NVP and TDF were compared") == ""
    title = _title_cues("First-line d4T + NVP versus AZT + EFV")
    assert title["Drug mention cue (title; unverified)"] == "D4T | NVP"
    assert title["Regimen cue (title; unverified)"] == "D4T + NVP (First line)"
