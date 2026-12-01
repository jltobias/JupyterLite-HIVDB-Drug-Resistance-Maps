"""Scientific invariants for real metadata and labelled synthetic edge cases."""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "content"))
from study_matrix import (UNKNOWN, build_domains, country_matrix, country_membership,
                          load_snapshot, country_summary, load_all_references,
                          publication_exploration_matrix, _primary_outcome_with_score)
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
    assert len(c) == m["catalogue_references"]
    assert e.ref_id.nunique() == m["evidence_references"]
    for q in m["queries"]:
        data = e.loc[e.source.eq(f"Live {q['drug']} query")]
        assert data.ref_id.nunique() == q["totals"]["reference_count"]
        assert pd.to_numeric(data.source_record_count).sum() == q["totals"]["isolates"]
    facts = build_domains(c,e,a)
    assert set(facts.ref_id) == set(c.ref_id)
    assert "Unverified title cue" not in facts.status.values
    assert country_summary(c,e).Publications.max() <= len(c)
    # CALIBRATE trial sites include Dominican Republic, but its selected LEN
    # isolates are US samples. Do not assign those query isolates to all sites.
    assert set(e.loc[e.source.eq("Live LEN query") & e.ref_id.eq("3448"),"iso3"]) == {"USA"}


def test_full_reference_matrix_preserves_records_and_separates_title_cues():
    refs, manifest = load_all_references(ROOT / "content/data/studies")
    _, evidence, _, annotations, _ = load_snapshot(ROOT / "content/data/studies")
    matrix = publication_exploration_matrix(refs, evidence, annotations)
    assert len(matrix) == manifest["reference_count"] == refs.RefID.nunique()
    assert matrix["Record ID"].is_unique
    assert matrix["Publication Title"].ne("").all()
    # A title alone never establishes a primary endpoint or drug exposure.
    title_only = refs.loc[refs.Title.str.contains("dolutegravir", case=False)
                          & refs.HIVDB_RefID.eq("")]
    assert not title_only.empty
    row = matrix.loc[matrix["Record ID"].eq(title_only.iloc[0].RefID)].iloc[0]
    assert row["Primary Outcome Score"] < 1.0
    assert row["Primary Outcome"].endswith("*")
    assert row["Drug Exposure"] == "NR/unclear"
    assert "DTG" in row["Drug mention cue (title; unverified)"]
    assert matrix["Primary Outcome Score"].between(0.0, 1.0).all()
    assert matrix["Primary Outcome Score Justification"].str.len().gt(0).all()
    assert (matrix["Primary Outcome"].str.endswith("*") ==
            matrix["Primary Outcome Score"].ne(1.0)).all()
    # Retain, and visibly flag, an implausible source year rather than silently fixing it.
    anomaly = matrix.loc[matrix["Record ID"].eq("A3076")].iloc[0]
    assert anomaly["Year Data Collection Start"] == 1905
    assert "Check unusual source year: 1905" in anomaly["Collection year bound / note"]


def test_primary_outcome_scores_distinguish_checked_and_title_only_evidence():
    assert _primary_outcome_with_score("Virological suppression", "Prevalence of mutations") == (
        "Virological suppression", 1.0, "Source-checked annotation names the primary outcome.")
    explicit = _primary_outcome_with_score("", "Prevalence of resistance in a cohort")
    mention = _primary_outcome_with_score("", "HIV drug resistance mutation analysis")
    mixed = _primary_outcome_with_score("", "Prevalence of resistance mutations")
    unknown = _primary_outcome_with_score("", "HIV molecular epidemiology in Botswana")
    assert (explicit[0], explicit[1]) == ("Prevalence*", 0.75)
    assert (mention[0], mention[1]) == ("Mutation*", 0.55)
    assert (mixed[0], mixed[1]) == ("Prevalence*", 0.5)
    assert (unknown[0], unknown[1]) == ("NR/unclear*", 0.0)
