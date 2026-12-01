#!/usr/bin/env python3
"""Fetch PubMed abstracts and save reproducible outcome cues, not abstract text.

Project: JupyterLite HIV Drug Resistance Maps
Input: content/data/studies/all_references.csv; NCBI PubMed EFetch XML
Output: content/data/studies/pubmed_abstract_cues.csv and its hash manifest
Dependencies: Python 3.11+, pandas, requests
Notes: One row per indexed PMID. Raw XML remains in the ignored _build cache.
      Cues are for screening and do not establish a paper's primary endpoint.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
FIELDS = ["pmid", "abstract_status", "abstract_sha256", "abstract_chars",
          "abstract_outcome_cues", "objective_outcome_cues",
          "abstract_clinical_cues", "objective_clinical_cues",
          "abstract_resistance_cues", "objective_resistance_cues",
          "abstract_drug_mentions", "abstract_regimen_cues",
          "abstract_treatment_line_cues", "pubmed_url"]
sys.path.insert(0, str(ROOT / "content"))
from study_matrix import _drug_mentions, _regimen_cues, _treatment_line_cues
PATTERNS = {
    "Mutation": re.compile(r"\bmutations?\b|\bmutational\b|\bamino[- ]acid substitutions?\b", re.I),
    "Susceptibility": re.compile(r"\bsusceptib\w*\b|\bdrug sensitivity\b", re.I),
    "Prevalence": re.compile(r"\bprevalence\b|\bprevalent\b", re.I),
}
CLINICAL_PATTERNS = {
    "Non-Suppression": re.compile(r"\bnon[- ]?suppress\w*\b", re.I),
    "Unsuppressed": re.compile(r"\bunsuppress\w*\b", re.I),
    "Suppressed": re.compile(r"(?<!non-)(?<!non )\bsuppress\w*\b", re.I),
    "Viremic": re.compile(r"\bvira?emi\w*\b", re.I),
    "Treatment failure": re.compile(r"\b(?:treatment|virologic\w*|therapy)\s+fail\w*\b|\bfailing\b", re.I),
}
RESISTANCE_PATTERNS = {
    "Transmitted DRM prevalence": re.compile(
        r"\b(?:prevalence|frequency)\b[^.!?]{0,120}\b(?:transmitted drug resistance|TDR|transmitted[^.!?]{0,35}(?:DRM|mutations?))\b|"
        r"\b(?:transmitted drug resistance|TDR|transmitted[^.!?]{0,35}(?:DRM|mutations?))\b[^.!?]{0,120}\b(?:prevalence|frequency)\b", re.I),
    "Emergent R263K": re.compile(
        r"\b(?:emerg\w*|develop\w*|select\w*)\b[^.!?]{0,100}\bR263K\b|"
        r"\bR263K\b[^.!?]{0,100}\b(?:emerg\w*|develop\w*|select\w*)\b", re.I),
    "Fold-change susceptibility": re.compile(
        r"\bfold[ -]?change\b[^.!?]{0,100}\bsusceptib\w*\b|"
        r"\bsusceptib\w*\b[^.!?]{0,100}\bfold[ -]?change\b", re.I),
}
OBJECTIVE_LABELS = {"OBJECTIVE", "OBJECTIVES", "AIM", "AIMS", "PURPOSE"}
OBJECTIVE_SENTENCE = re.compile(
    r"\b(?:aim(?:ed|s)? to|objective(?:s)?\s+(?:was|were|is)|"
    r"purpose\s+(?:was|is)|we sought to|this study (?:assessed|determined|"
    r"examined|investigated|evaluated))\b", re.I)


def _cues(text: str, patterns: dict[str, re.Pattern] = PATTERNS) -> str:
    return " | ".join(label for label, pattern in patterns.items() if pattern.search(text))


def _abstract_fields(article: ET.Element) -> tuple[str, str]:
    parts = []
    objective_parts = []
    for node in article.findall("./MedlineCitation/Article/Abstract/AbstractText"):
        text = " ".join("".join(node.itertext()).split())
        if not text:
            continue
        label = (node.get("Label") or node.get("NlmCategory") or "").strip()
        parts.append(f"{label}: {text}" if label else text)
        if label.upper() in OBJECTIVE_LABELS:
            objective_parts.append(text)
    abstract = " ".join(parts)
    if not objective_parts and abstract:
        objective_parts = [sentence for sentence in re.split(r"(?<=[.!?])\s+", abstract)
                           if OBJECTIVE_SENTENCE.search(sentence)]
    return abstract, " ".join(objective_parts)


def parse_batch(raw: bytes) -> dict[str, dict[str, str | int]]:
    root = ET.fromstring(raw)
    records = {}
    for article in root.findall("PubmedArticle"):
        pmid = article.findtext("./MedlineCitation/PMID")
        if not pmid:
            continue
        abstract, objective = _abstract_fields(article)
        records[pmid] = {
            "pmid": pmid,
            "abstract_status": "Available" if abstract else "No abstract",
            "abstract_sha256": hashlib.sha256(abstract.encode("utf-8")).hexdigest() if abstract else "",
            "abstract_chars": len(abstract),
            "abstract_outcome_cues": _cues(abstract),
            "objective_outcome_cues": _cues(objective),
            "abstract_clinical_cues": _cues(abstract, CLINICAL_PATTERNS),
            "objective_clinical_cues": _cues(objective, CLINICAL_PATTERNS),
            "abstract_resistance_cues": _cues(abstract, RESISTANCE_PATTERNS),
            "objective_resistance_cues": _cues(objective, RESISTANCE_PATTERNS),
            "abstract_drug_mentions": _drug_mentions(abstract),
            "abstract_regimen_cues": _regimen_cues(abstract),
            "abstract_treatment_line_cues": _treatment_line_cues(abstract),
            "pubmed_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        }
    return records


def fetch_batch(pmids: list[str], cache: Path, refresh: bool, session: requests.Session) -> bytes:
    key = hashlib.sha256(",".join(pmids).encode("ascii")).hexdigest()[:20]
    path = cache / f"{key}.xml"
    if path.exists() and not refresh:
        return path.read_bytes()
    params = {"db": "pubmed", "id": ",".join(pmids), "retmode": "xml",
              "tool": "HIVDBStudyMatrix"}
    for attempt in range(4):
        response = session.get(SOURCE, params=params, timeout=120)
        if response.status_code in {429, 500, 502, 503, 504} and attempt < 3:
            time.sleep(2 ** attempt)
            continue
        response.raise_for_status()
        ET.fromstring(response.content)  # Reject malformed response before caching it.
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
        time.sleep(0.4)  # Stay below NCBI's three-request-per-second limit.
        return response.content
    raise RuntimeError("PubMed request failed after retries")


def build(output_dir: Path, cache: Path, refresh: bool = False) -> dict:
    refs_path = output_dir / "all_references.csv"
    references = pd.read_csv(refs_path, dtype=str, keep_default_na=False)
    numeric_pmid = references.PMID.str.fullmatch(r"\d+")
    pmids = sorted(set(references.loc[numeric_pmid, "PMID"]), key=int)
    found = {}
    hashes = []
    with requests.Session() as session:
        for start in range(0, len(pmids), 150):
            batch = pmids[start:start + 150]
            raw = fetch_batch(batch, cache, refresh, session)
            hashes.append(hashlib.sha256(raw).hexdigest())
            found.update(parse_batch(raw))
            print(f"PubMed IDs processed: {min(start + 150, len(pmids)):,}/{len(pmids):,}", flush=True)
    records = [found.get(pmid, {
        "pmid": pmid, "abstract_status": "Not found", "abstract_sha256": "",
        "abstract_chars": 0, "abstract_outcome_cues": "", "objective_outcome_cues": "",
        "abstract_clinical_cues": "", "objective_clinical_cues": "",
        "abstract_resistance_cues": "", "objective_resistance_cues": "",
        "abstract_drug_mentions": "", "abstract_regimen_cues": "",
        "abstract_treatment_line_cues": "",
        "pubmed_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    }) for pmid in pmids]
    out = output_dir / "pubmed_abstract_cues.csv"
    with out.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    manifest = {
        "source_url": SOURCE,
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "reference_csv_sha256": hashlib.sha256(refs_path.read_bytes()).hexdigest(),
        "pmid_count": len(pmids),
        "retrieved_count": len(found),
        "abstract_count": sum(row["abstract_status"] == "Available" for row in records),
        "response_sha256": hashes,
        "csv_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "note": "Derived cue labels and abstract hashes only; full abstract text is not redistributed. Cues are unverified primary-outcome screening aids.",
    }
    (output_dir / "pubmed_abstract_cues_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "content/data/studies")
    parser.add_argument("--cache", type=Path, default=ROOT / "_build/pubmed_abstracts")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    result = build(args.output_dir, args.cache, args.refresh)
    print(f"Saved {result['abstract_count']:,} available abstracts from "
          f"{result['pmid_count']:,} PMID records")


if __name__ == "__main__":
    main()
