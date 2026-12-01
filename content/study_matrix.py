"""
Project: JupyterLite HIV Drug Resistance Maps
Script: study_matrix.py
Purpose: Build auditable publication-country matrices across eight study domains.
Author: [Repository contributors; generated with Codex]
Email / Organization: [Not supplied]
Created / Updated: 2026-11-16
Input: data/studies/{catalogue,evidence,signals,annotations}.csv and manifest.json.
Output: pandas tables; notebooks export CSV/semantic HTML and Plotly figures.
Dependencies: Python 3.11+; pandas (tested 2.3.3), standard library.
Notes: Descriptive inventory, not a population sample or meta-analysis. RefID is
       a publication record; repeated cohorts are not resolved. Count distinct
       refs per country/category. Multi-country and multi-category totals overlap.
       Unknown fields remain explicit. No imputation or prevalence estimation.
Change log: 2026-11-16 - Initial matrix pipeline with evidence-status separation.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pandas as pd

DOMAINS = {
    "age_group": "1a. Population: age group",
    "art_status": "1b. Population: ART status at baseline",
    "geography": "2. Geography of sampled isolates",
    "primary_outcome": "3. Primary outcome",
    "drug_exposure": "4. Recorded drug exposure",
    "clinical_outcome": "5. Clinical outcome / eligibility",
    "collection_year": "6. Year of data collection",
    "resistance_outcome": "7. Resistance outcome",
    "study_design": "8. Study / sampling design",
}
UNKNOWN = "Not reported in selected sources"
EXPLORATION_UNKNOWN = "NR/unclear"
PRIMARY_OUTCOMES = ("Mutation", "Susceptibility", "Prevalence")


def load_all_references(folder: str | Path = "data/studies") -> tuple[pd.DataFrame, dict]:
    """Load the complete HIVDB reference-search snapshot, checking its hash."""
    folder = Path(folder)
    manifest = json.loads((folder / "all_references_manifest.json").read_text(encoding="utf-8"))
    csv_bytes = (folder / "all_references.csv").read_bytes()
    if hashlib.sha256(csv_bytes).hexdigest() != manifest["csv_sha256"]:
        raise ValueError("Full reference snapshot hash mismatch")
    refs = pd.read_csv(folder / "all_references.csv", dtype=str, keep_default_na=False)
    if len(refs) != manifest["reference_count"] or refs.RefID.duplicated().any():
        raise ValueError("Full reference snapshot count or unique IDs changed")
    return refs, manifest


def load_abstract_cues(folder: str | Path = "data/studies") -> tuple[pd.DataFrame, dict]:
    """Load derived PubMed abstract cues and verify both source and output hashes."""
    folder = Path(folder)
    manifest = json.loads((folder / "pubmed_abstract_cues_manifest.json").read_text(encoding="utf-8"))
    if hashlib.sha256((folder / "all_references.csv").read_bytes()).hexdigest() != manifest["reference_csv_sha256"]:
        raise ValueError("Abstract cues do not match the full reference snapshot")
    csv_path = folder / "pubmed_abstract_cues.csv"
    if hashlib.sha256(csv_path.read_bytes()).hexdigest() != manifest["csv_sha256"]:
        raise ValueError("PubMed abstract cue snapshot hash mismatch")
    cues = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    if len(cues) != manifest["pmid_count"] or cues.pmid.duplicated().any():
        raise ValueError("PubMed abstract cue count or PMID keys changed")
    if not cues.pmid.str.fullmatch(r"\d+").all():
        raise ValueError("PubMed abstract cue file has a nonnumeric PMID")
    return cues.set_index("pmid", drop=False), manifest


_TITLE_CUES = {
    "Age cue (title; unverified)": {
        "Children / adolescents": r"\b(child\w*|pa?ediatric\w*|adolescen\w*|infant\w*|youth\w*)\b",
        "Adults": r"\badults?\b",
    },
    "Treatment cue (title; unverified)": {
        "ART naive": r"\b(?:antiretroviral|ART|treatment|drug)[ -](?:na[iï]ve|untreated)\b|\b(?:treatment|ART)[ -]naive\b",
        "ART experienced": r"\b(?:antiretroviral|ART|treatment)[ -](?:experienced|treated)\b|\bheavily treated\b",
    },
    "Outcome topic cue (title; unverified)": {
        "Mutation": r"\bmutations?\b", "Prevalence": r"\bprevalence\b",
        "Susceptibility": r"\bsusceptibil\w*\b",
    },
    "Clinical cue (title; unverified)": {
        "Non-Suppression": r"\bnon[- ]?suppress\w*\b",
        "Unsuppressed": r"\bunsuppress\w*\b",
        "Suppressed": r"(?<!non-)(?<!non )\bsuppress\w*\b", "Viremic": r"\bvira?emi\w*\b",
        "Treatment failure": r"\b(?:treatment|virologic\w*|therapy)\s+fail\w*\b|\bfailing\b",
    },
    "Resistance cue (title; unverified)": {
        "Transmitted DRM prevalence":
            r"\b(?:prevalence|frequency)\b[^.!?]{0,120}\b(?:transmitted drug resistance|TDR|transmitted[^.!?]{0,35}(?:DRM|mutations?))\b|\b(?:transmitted drug resistance|TDR|transmitted[^.!?]{0,35}(?:DRM|mutations?))\b[^.!?]{0,120}\b(?:prevalence|frequency)\b",
        "Emergent R263K":
            r"\b(?:emerg\w*|develop\w*|select\w*)\b[^.!?]{0,100}\bR263K\b|\bR263K\b[^.!?]{0,100}\b(?:emerg\w*|develop\w*|select\w*)\b",
        "Fold-change susceptibility":
            r"\bfold[ -]?change\b[^.!?]{0,100}\bsusceptib\w*\b|\bsusceptib\w*\b[^.!?]{0,100}\bfold[ -]?change\b",
    },
    "Design cue (title; unverified)": {
        "Cross-sectional": r"\bcross[ -]sectional\b", "Longitudinal": r"\blongitudinal\b",
        "Cohort": r"\bcohort\b", "Randomized trial": r"\brandomi[sz]ed\b",
    },
}
_DRUG_NAMES = {
    "NVP": "nevirapine", "TDF": "tenofovir disoproxil", "D4T": "stavudine",
    "DTG": "dolutegravir", "LEN": "lenacapavir",
}
_TARGET_DRUGS = frozenset(_DRUG_NAMES)
_OTHER_REGIMEN_CODES = ("3TC", "FTC", "AZT", "EFV", "ABC", "DDI", "TAF", "RAL", "CAB", "RPV", "DOR", "LPV", "RTV")
_DRUG_TOKEN = r"(?:" + "|".join(
    re.escape(part) for part in [*_DRUG_NAMES, *_DRUG_NAMES.values(), *_OTHER_REGIMEN_CODES]) + r")"
_EXPLICIT_REGIMEN = re.compile(
    rf"\b{_DRUG_TOKEN}\b(?:\s*(?:\+|/|\bplus\b)\s*\b{_DRUG_TOKEN}\b)+", re.I)
_REGIMEN_PART = re.compile(rf"\b{_DRUG_TOKEN}\b", re.I)
_TREATMENT_LINES = {"First line": r"\bfirst[- ]line\b", "Second line": r"\bsecond[- ]line\b"}


def _drug_mentions(text: str) -> str:
    return _joined(code for code, name in _DRUG_NAMES.items()
                   if re.search(rf"\b(?:{re.escape(code)}|{re.escape(name)})\b", text, re.I))


def _treatment_line_cues(text: str) -> str:
    return _joined(label for label, pattern in _TREATMENT_LINES.items()
                   if re.search(pattern, text, re.I))


def _regimen_cues(text: str) -> str:
    """Find explicit +, slash or 'plus' combinations; a mere list is insufficient."""
    found = set()
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        line = _treatment_line_cues(sentence)
        for match in _EXPLICIT_REGIMEN.finditer(sentence):
            tokens = _REGIMEN_PART.findall(match.group(0))
            codes = []
            for token in tokens:
                code = next((key for key, name in _DRUG_NAMES.items()
                             if token.casefold() in {key.casefold(), name.casefold()}), "")
                if code in _TARGET_DRUGS and code not in codes:
                    codes.append(code)
            if not codes:
                continue
            label = " + ".join(codes)
            if len(codes) < len(tokens):
                label += " [selected component(s)]"
            if line and " | " not in line:
                label += f" ({line})"
            found.add(label)
    return " | ".join(sorted(found))


def _source_regimens(values) -> str:
    """Keep five selected drugs together only when the same source row lists them."""
    regimens = set()
    for value in values:
        tokens = [part.strip().upper() for part in str(value).split(",") if part.strip()]
        selected = sorted(set(tokens) & _TARGET_DRUGS)
        if not selected:
            continue
        label = " + ".join(selected)
        if len(selected) < len([part for part in tokens if part not in {"NONE", "UNKNOWN"}]):
            label += " [selected component(s)]"
        regimens.add(label)
    return "; ".join(sorted(regimens))


def _joined(values) -> str:
    return " | ".join(sorted({str(value).strip() for value in values if str(value).strip()}))


def _title_cues(title: str) -> dict[str, str]:
    result = {}
    for column, rules in _TITLE_CUES.items():
        result[column] = _joined(label for label, pattern in rules.items()
                                 if re.search(pattern, title, flags=re.IGNORECASE))
    result["Drug mention cue (title; unverified)"] = _drug_mentions(title)
    result["Regimen cue (title; unverified)"] = _regimen_cues(title)
    result["Treatment line cue (title; unverified)"] = _treatment_line_cues(title)
    return result


_PRIMARY_TITLE_RULES = [
    ("Prevalence", r"\bprevalence\b|\bprevalent\b", r"\bprevalence\s+(?:of|among|in)\b"),
    ("Susceptibility", r"\bsusceptib\w*\b|\bdrug sensitivity\b",
     r"\b(?:phenotypic\s+)?susceptib\w*\s+(?:of|to)\b"),
    ("Mutation", r"\bmutations?\b|\bmutational\b|\bamino[- ]acid substitutions?\b",
     r"\b(?:drug resistance|resistance-associated|hiv[- ]1)\s+mutations?\b"),
]


def _cue_labels(value: str) -> set[str]:
    labels = {part.strip() for part in value.split("|") if part.strip()}
    if not labels.issubset(PRIMARY_OUTCOMES):
        raise ValueError(f"Unexpected abstract outcome cue: {sorted(labels - set(PRIMARY_OUTCOMES))}")
    return labels


def _abstract_record(pmid: str, abstract_cues: pd.DataFrame | None) -> dict[str, str]:
    if not re.fullmatch(r"\d+", pmid):
        return {"abstract_status": "No valid PMID", "abstract_outcome_cues": "",
                "objective_outcome_cues": "", "abstract_clinical_cues": "",
                "objective_clinical_cues": "", "abstract_resistance_cues": "",
                "objective_resistance_cues": "", "abstract_drug_mentions": "",
                "abstract_regimen_cues": "", "abstract_treatment_line_cues": "",
                "pubmed_url": "", "abstract_sha256": ""}
    if abstract_cues is None:
        return {"abstract_status": "Abstract cues not loaded", "abstract_outcome_cues": "",
                "objective_outcome_cues": "", "abstract_clinical_cues": "",
                "objective_clinical_cues": "", "abstract_resistance_cues": "",
                "objective_resistance_cues": "", "abstract_drug_mentions": "",
                "abstract_regimen_cues": "", "abstract_treatment_line_cues": "",
                "pubmed_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                "abstract_sha256": ""}
    if pmid not in abstract_cues.index:
        return {"abstract_status": "Not in abstract snapshot", "abstract_outcome_cues": "",
                "objective_outcome_cues": "", "abstract_clinical_cues": "",
                "objective_clinical_cues": "", "abstract_resistance_cues": "",
                "objective_resistance_cues": "", "abstract_drug_mentions": "",
                "abstract_regimen_cues": "", "abstract_treatment_line_cues": "",
                "pubmed_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                "abstract_sha256": ""}
    return abstract_cues.loc[pmid].to_dict()


def _primary_outcome_with_score(checked_outcome: str, title: str,
                                abstract_cues: str = "", objective_cues: str = "",
                                abstract_status: str = "No abstract") -> tuple[str, float, str]:
    """Classify only three outcomes using a transparent, uncalibrated screen.

    A source-checked primary endpoint outside these three classes takes
    precedence over incidental title/abstract words and remains unclassified.
    """
    if checked_outcome:
        if checked_outcome in PRIMARY_OUTCOMES:
            return checked_outcome, 1.0, "Source-checked primary outcome."
        return "NR/unclear*", 0.0, "Checked primary outcome is outside the three target types."
    title_matches = [(label, bool(strong and re.search(strong, title, re.I)))
                     for label, pattern, strong in _PRIMARY_TITLE_RULES
                     if re.search(pattern, title, re.I)]
    title_labels = {label for label, _ in title_matches}
    body = _cue_labels(abstract_cues)
    objective = _cue_labels(objective_cues)
    if len(title_matches) == 1:
        label, strong = title_matches[0]
        if label in objective:
            return f"{label}*", 0.9, "Title and abstract objective agree; primacy unverified."
        if label in body:
            return f"{label}*", 0.8, "Title and abstract agree; primacy unverified."
        if abstract_status == "Available":
            return f"{label}*", 0.45, "Title cue is absent from available abstract."
        if strong:
            return f"{label}*", 0.75, "Explicit title cue; abstract unavailable."
        return f"{label}*", 0.55, "Title cue only; abstract unavailable."
    if len(title_matches) > 1:
        agreement = title_labels & objective
        if len(agreement) == 1:
            label = next(iter(agreement))
            return f"{label}*", 0.78, "Abstract objective resolves multiple title cues."
        agreement = title_labels & body
        if len(agreement) == 1:
            label = next(iter(agreement))
            return f"{label}*", 0.65, "Abstract resolves multiple title cues; primacy unverified."
        return "NR/unclear*", 0.0, "Multiple competing outcome cues; no clear primary type."
    if len(objective) == 1:
        label = next(iter(objective))
        return f"{label}*", 0.7, "Abstract objective cue only; primacy unverified."
    if len(body) == 1:
        label = next(iter(body))
        return f"{label}*", 0.5, "Single abstract cue; primacy unverified."
    return "NR/unclear*", 0.0, "No unique primary-outcome cue in title or abstract."


def _screened_outcome(checked: str, title_cues: str, abstract_cues: str) -> tuple[str, str]:
    """Retain checked outcomes or list distinctly marked screening cues."""
    if checked:
        return checked, "Source-checked annotation"
    title = {part.strip() for part in title_cues.split("|") if part.strip()}
    abstract = {part.strip() for part in abstract_cues.split("|") if part.strip()}
    labels = sorted(title | abstract)
    if not labels:
        return "NR/unclear*", "No matching title or abstract cue"
    source = ("Title and abstract cues" if title and abstract else
              "Title cue" if title else "Abstract cue")
    return " | ".join(f"{label}*" for label in labels), f"{source} (unverified)"


def publication_exploration_matrix(references: pd.DataFrame, evidence: pd.DataFrame,
                                   annotations: pd.DataFrame,
                                   abstract_cues: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per full-index reference, with supported facts and separate cues.

    Selected isolate metadata are joined only by the current HIVDB RefID.
    A title mention never becomes a confirmed exposure, outcome or design.
    Exact collection years from separate countries or samples are a range of
    observed source years, not a longitudinal design classification.
    """
    by_evidence = {key: group for key, group in evidence.groupby("ref_id", sort=False)}
    by_annotation = {key: group for key, group in annotations.groupby("ref_id", sort=False)}
    records = []
    for ref in references.itertuples(index=False):
        key = str(ref.HIVDB_RefID)
        ev = by_evidence.get(key)
        ann = by_annotation.get(key)
        tags = {tag.strip().casefold() for tag in ref.Annotation.split(";") if tag.strip()}
        def checked(domain):
            if ann is None:
                return ""
            return _joined(ann.loc[ann.domain.eq(domain), "value"])
        countries = _joined(ev.country if ev is not None else [])
        exact_years = sorted({int(y) for y in (ev.collection_year_exact if ev is not None else [])
                              if re.fullmatch(r"\d{4}", y)})
        bounds = _joined(ev.loc[ev.collection_year_status.eq("Upper bound only"),
                                "collection_year_raw"] if ev is not None else [])
        unusual_years = [year for year in exact_years if year < 1950 or year > 2030]
        year_note = _joined([bounds] +
                            [f"Check unusual source year: {year}" for year in unusual_years])
        source_regimens = _source_regimens(ev.drug_exposure if ev is not None else [])
        genes = set(ev.gene) if ev is not None else set()
        genes.update(re.findall(r"\b(?:PR|RT|IN|CA)\b", ref.ByGeneHIVDB))
        if not genes:
            genes.update(re.findall(r"\d+(PR|RT|IN|CA)\b", ref.ByGene))
        age = checked("age_group") or ("Children" if "children" in tags else "")
        status = checked("art_status") or ("ART naive" if "art-naive" in tags else "")
        design = checked("study_design")
        if not design:
            design = _joined(label for tag, label in [
                ("clinical trial", "Clinical trial"), ("case report", "Case report"),
                ("in vitro selection", "In vitro selection")]
                if tag in tags)
        source_family = ("HIVDB + GenBank BLAST" if ref.HIVDB_RefID and ref.Blasthit_RefID
                         else "HIVDB" if ref.HIVDB_RefID else "GenBank BLAST")
        abstract = _abstract_record(ref.PMID, abstract_cues)
        title_cues = _title_cues(ref.Title)
        text_regimens = sorted({part.strip() for text in
                                [title_cues["Regimen cue (title; unverified)"],
                                 abstract["abstract_regimen_cues"]]
                                for part in text.split("|") if part.strip()})
        exposure_parts = [source_regimens] if source_regimens else []
        exposure_parts.extend(f"{regimen}*" for regimen in text_regimens)
        mentions = {part.strip() for text in
                    [title_cues["Drug mention cue (title; unverified)"],
                     abstract["abstract_drug_mentions"]]
                    for part in text.split("|") if part.strip()}
        represented = {code for code in _TARGET_DRUGS
                       if re.search(rf"\b{code}\b", "; ".join(exposure_parts))}
        exposure_parts.extend(f"{code}*" for code in sorted(mentions - represented))
        exposure = "; ".join(exposure_parts) or "NR/unclear*"
        exposure_status = ("Source metadata + unverified text cue" if source_regimens and
                           (text_regimens or mentions - represented) else
                           "Source metadata" if source_regimens else
                           "Title/abstract cue (unverified)" if exposure_parts else
                           "No selected drug evidence")
        line_cues = sorted({part.strip() for text in
                            [title_cues["Treatment line cue (title; unverified)"],
                             abstract["abstract_treatment_line_cues"]]
                            for part in text.split("|") if part.strip()})
        primary_outcome, primary_score, primary_justification = _primary_outcome_with_score(
            checked("primary_outcome"), ref.Title, abstract["abstract_outcome_cues"],
            abstract["objective_outcome_cues"], abstract["abstract_status"])
        clinical_outcome, clinical_status = _screened_outcome(
            checked("clinical_outcome"), title_cues["Clinical cue (title; unverified)"],
            abstract["abstract_clinical_cues"])
        resistance_outcome, resistance_status = _screened_outcome(
            checked("resistance_outcome"), title_cues["Resistance cue (title; unverified)"],
            abstract["abstract_resistance_cues"])
        record = {
            "Record ID": ref.RefID,
            "Publication Title": ref.Title,
            "First Author / Year": ref.AuthorYr,
            "Evidence Family": source_family,
            "Age Group": age or EXPLORATION_UNKNOWN,
            "Treatment Status": status or EXPLORATION_UNKNOWN,
            "Geography": countries or EXPLORATION_UNKNOWN,
            "Primary Outcome": primary_outcome,
            "Primary Outcome Score": primary_score,
            "Primary Outcome Score Justification": primary_justification,
            "Abstract availability": abstract["abstract_status"],
            "Abstract outcome cues (unverified)": abstract["abstract_outcome_cues"],
            "Abstract objective cues (unverified)": abstract["objective_outcome_cues"],
            "PubMed abstract URL": abstract["pubmed_url"],
            "Abstract SHA256": abstract["abstract_sha256"],
            "Drug Exposure": exposure,
            "Drug Exposure Evidence": exposure_status,
            "Treatment Line Cue (unverified)": "; ".join(f"{line}*" for line in line_cues),
            "Drug mention cue (abstract; unverified)": abstract["abstract_drug_mentions"],
            "Regimen cue (abstract; unverified)": abstract["abstract_regimen_cues"],
            "Treatment line cue (abstract; unverified)": abstract["abstract_treatment_line_cues"],
            "Clinical Outcome": clinical_outcome,
            "Clinical Outcome Evidence": clinical_status,
            "Clinical cues (abstract; unverified)": abstract["abstract_clinical_cues"],
            "Clinical objective cues (abstract; unverified)": abstract["objective_clinical_cues"],
            "Year Data Collection Start": exact_years[0] if exact_years else None,
            "Year Data Collection End": exact_years[-1] if exact_years else None,
            "Resistance Outcome": resistance_outcome,
            "Resistance Outcome Evidence": resistance_status,
            "Resistance cues (abstract; unverified)": abstract["abstract_resistance_cues"],
            "Resistance objective cues (abstract; unverified)": abstract["objective_resistance_cues"],
            "Study / Sampling Design": design or EXPLORATION_UNKNOWN,
            "Gene / Target": _joined(genes) or EXPLORATION_UNKNOWN,
            "Subtype / CRF": EXPLORATION_UNKNOWN,
            "Population Notes": EXPLORATION_UNKNOWN,
            "Collection year bound / note": year_note,
            "HIVDB RefID": ref.HIVDB_RefID,
            "GenBank BLAST RefID": ref.Blasthit_RefID,
            "PMID": ref.PMID,
            "HIVDB annotation (source)": ref.Annotation,
            "Additional annotation (source)": ref.Additional_Anno,
            "Indexed reference URL": (
                f"https://ref.hivdb.org/hiv/refs/{ref.Blasthit_RefID}"
                if ref.Blasthit_RefID else
                f"https://hivdb.stanford.edu/cgi-bin/Reference.cgi?SelectedRefs={ref.HIVDB_RefID}"),
        }
        record.update(title_cues)
        records.append(record)
    matrix = pd.DataFrame.from_records(records)
    if len(matrix) != references.RefID.nunique() or matrix["Record ID"].duplicated().any():
        raise ValueError("Publication exploration matrix lost or duplicated references")
    return matrix


def load_snapshot(folder: str | Path = "data/studies") -> tuple:
    """Read the shipped factual snapshot and verify its generated hashes."""
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["outputs_sha256"].items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Snapshot hash mismatch: {name}; rerun retrieval or restore the file")
    tables = [pd.read_csv(folder / f"{name}.csv", dtype=str, keep_default_na=False)
              for name in ["catalogue", "evidence", "signals", "annotations"]]
    catalogue, evidence, _, annotations = tables
    if catalogue.ref_id.duplicated().any() or not set(evidence.ref_id).issubset(catalogue.ref_id):
        raise ValueError("Catalogue reference IDs are not a valid unique parent key")
    if not set(annotations.ref_id).issubset(catalogue.ref_id):
        raise ValueError("Annotation references are absent from this catalogue snapshot")
    return (*tables, manifest)


def country_membership(catalogue: pd.DataFrame, evidence: pd.DataFrame) -> pd.DataFrame:
    """Return distinct reference-country rows, including explicit unmapped rows.

    A publication without selected-source geography is retained. Multi-country
    publications occur in each evidenced country, once per country.
    """
    membership = evidence[["ref_id", "iso3", "country"]].drop_duplicates()
    missing = catalogue.loc[~catalogue.ref_id.isin(membership.ref_id), ["ref_id"]].copy()
    missing["iso3"], missing["country"] = "", "No geography in selected sources"
    result = pd.concat([membership, missing], ignore_index=True)
    return result.merge(catalogue, on="ref_id", how="left", validate="many_to_one")


def build_domains(catalogue: pd.DataFrame, evidence: pd.DataFrame, annotations: pd.DataFrame,
                  references: pd.DataFrame | None = None,
                  abstract_cues: pd.DataFrame | None = None) -> pd.DataFrame:
    """Construct long-form country/domain facts with field-level provenance.

    Bibliographic annotations describe the publication, not country-specific
    estimates. Drug/year facts retain their actual source-country scope.
    Title/abstract outcome candidates are labeled unverified and retain their
    separate provenance from factual source fields.
    """
    membership = country_membership(catalogue, evidence)
    rows = []
    for r in membership.itertuples(index=False):
        geo = r.country if r.iso3 else UNKNOWN
        rows.append((r.ref_id, r.iso3, r.country, "geography", geo, "Source metadata", r.source_url))
    for r in evidence.itertuples(index=False):
        if r.collection_year_exact:
            value = r.collection_year_exact
        elif r.collection_year_status == "Upper bound only":
            value = f"Before {re.search(r'[0-9]{4}', r.collection_year_raw).group(0)} (bound)"
        else:
            value = UNKNOWN
        rows.append((r.ref_id, r.iso3, r.country, "collection_year", value, "Source metadata", r.source))
        # A + joins selected drugs recorded together in one source row. Other
        # source rows remain separate and cannot imply a patient-level regimen.
        regimen = _source_regimens([r.drug_exposure])
        if regimen:
            rows.append((r.ref_id, r.iso3, r.country, "drug_exposure", regimen,
                         "Source metadata; selected drug components", r.source))
    for a in annotations.itertuples(index=False):
        if a.domain not in DOMAINS or a.domain in {"primary_outcome", "clinical_outcome", "resistance_outcome"}:
            continue  # Outcome-focus fields remain available in the annotation audit.
        for r in membership.loc[membership.ref_id.eq(a.ref_id)].itertuples(index=False):
            rows.append((r.ref_id, r.iso3, r.country, a.domain, a.value, "Source-checked annotation", a.source_url))
    outcome_by_ref = {}
    if references is not None:
        full = publication_exploration_matrix(references, evidence, annotations, abstract_cues)
        current = full.loc[full["HIVDB RefID"].ne("")]
        if current["HIVDB RefID"].duplicated().any():
            raise ValueError("Full reference index has duplicate HIVDB RefIDs")
        outcome_by_ref = current.set_index("HIVDB RefID").to_dict("index")
    checked_outcomes = (annotations.loc[annotations.domain.isin(
        ["primary_outcome", "clinical_outcome", "resistance_outcome"])]
        .groupby(["ref_id", "domain"]).value.agg(_joined).to_dict())
    checked_sources = (annotations.loc[annotations.domain.isin(
        ["primary_outcome", "clinical_outcome", "resistance_outcome"])]
        .groupby(["ref_id", "domain"]).source_url.agg(_joined).to_dict())
    for r in membership.itertuples(index=False):
        matched = outcome_by_ref.get(r.ref_id)
        for domain, column, evidence_column in [
            ("primary_outcome", "Primary Outcome", ""),
            ("clinical_outcome", "Clinical Outcome", "Clinical Outcome Evidence"),
            ("resistance_outcome", "Resistance Outcome", "Resistance Outcome Evidence"),
        ]:
            checked = checked_outcomes.get((r.ref_id, domain), "")
            if matched:
                label = matched[column]
                if domain == "primary_outcome":
                    status = ("Source-checked annotation" if matched["Primary Outcome Score"] == 1.0 else
                              "Missing" if label == "NR/unclear*" else
                              "Title/abstract screen (unverified)")
                else:
                    status = matched[evidence_column]
                source = (checked_sources.get((r.ref_id, domain), r.source_url)
                          if status == "Source-checked annotation" else
                          matched["PubMed abstract URL"] or r.source_url)
            elif domain == "primary_outcome":
                label, score, _ = _primary_outcome_with_score(checked, "")
                status = "Source-checked annotation" if score == 1.0 else "Missing"
                source = checked_sources.get((r.ref_id, domain), r.source_url)
            else:
                label = checked or "NR/unclear*"
                status = "Source-checked annotation" if checked else "Missing"
                source = checked_sources.get((r.ref_id, domain), r.source_url)
            rows.append((r.ref_id, r.iso3, r.country, domain, label, status, source))
    cols = ["ref_id", "iso3", "country", "domain", "value", "status", "source"]
    facts = pd.DataFrame(rows, columns=cols).drop_duplicates()
    # Generate explicit unknowns independently for each reference-country-domain.
    full = membership[["ref_id", "iso3", "country"]].merge(pd.DataFrame({"domain": list(DOMAINS)}), how="cross")
    known_keys = facts[["ref_id", "iso3", "country", "domain"]].drop_duplicates()
    absent = full.merge(known_keys, how="left", indicator=True).query('_merge == "left_only"').drop(columns="_merge")
    absent["value"], absent["status"], absent["source"] = UNKNOWN, "Missing", "Selected sources do not supply this field"
    facts = pd.concat([facts, absent], ignore_index=True)
    # Keep partial missingness when one isolate has a year and another does not.
    return facts.drop_duplicates().sort_values(["country", "ref_id", "domain", "value"]).reset_index(drop=True)


def country_matrix(facts: pd.DataFrame, domains: list[str] | None = None, *, mapped_only: bool = False) -> pd.DataFrame:
    """Count distinct publication IDs per country/domain/value, not source rows."""
    data = facts.copy()
    if domains is not None:
        data = data.loc[data.domain.isin(domains)]
    if mapped_only:
        data = data.loc[data.iso3.ne("")]
    return data.pivot_table(index=["iso3", "country"], columns=["domain", "value"], values="ref_id",
                            aggfunc="nunique", fill_value=0).astype(int).sort_index()


def coverage_table(facts: pd.DataFrame, catalogue: pd.DataFrame) -> pd.DataFrame:
    """Summarize whether each publication has any information for each domain."""
    known = facts.value.ne(UNKNOWN) & ~(
        facts.domain.isin(["primary_outcome", "clinical_outcome", "resistance_outcome"])
        & facts.value.eq("NR/unclear*"))
    supported = facts.loc[known].groupby("domain").ref_id.nunique()
    return pd.DataFrame({"Domain": list(DOMAINS.values()),
                         "With information": [int(supported.get(d, 0)) for d in DOMAINS],
                         "Not reported": [len(catalogue) - int(supported.get(d, 0)) for d in DOMAINS]})


def country_summary(catalogue: pd.DataFrame, evidence: pd.DataFrame) -> pd.DataFrame:
    """Summarize mapped countries; query membership requires that geography."""
    membership = country_membership(catalogue, evidence)
    mapped = membership.loc[membership.iso3.ne("")]
    result = mapped.groupby(["iso3", "country"]).ref_id.nunique().rename("Publications").to_frame()
    for drug in ["DTG", "LEN"]:
        selected = evidence.loc[evidence.source.eq(f"Live {drug} query") & evidence.iso3.ne("")]
        result[f"{drug} query publications"] = selected.groupby(["iso3", "country"]).ref_id.nunique()
    exact = evidence.loc[evidence.collection_year_exact.ne("") & evidence.iso3.ne("")]
    result["Publications with exact sample year"] = exact.groupby(["iso3", "country"]).ref_id.nunique()
    return result.fillna(0).astype(int).reset_index()


def evidence_ledger(catalogue: pd.DataFrame, evidence: pd.DataFrame, annotations: pd.DataFrame,
                    references: pd.DataFrame | None = None,
                    abstract_cues: pd.DataFrame | None = None) -> pd.DataFrame:
    """Create one readable audit row per publication and evidenced geography."""
    facts = build_domains(catalogue, evidence, annotations, references, abstract_cues)
    wide = facts.groupby(["ref_id", "iso3", "country", "domain"]).value.agg(lambda x: " | ".join(sorted(set(x))))
    wide = wide.unstack("domain").reset_index()
    return wide.merge(catalogue[["ref_id", "author_year", "publication_year", "pmid", "source_url"]], on="ref_id", validate="many_to_one")
