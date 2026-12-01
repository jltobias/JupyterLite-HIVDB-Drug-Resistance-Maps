#!/usr/bin/env python3
"""Snapshot PubMed DOI metadata for Notebook 12's African paper sets.

Uses the NCBI EFetch PubMed XML service in small batches. The notebook reads
only the versioned CSV; it does not make network requests in JupyterLite.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def requested_pmids() -> list[str]:
    data = ROOT / "content/data"
    evidence = pd.read_csv(data / "studies/evidence.csv", dtype=str, keep_default_na=False)
    catalogue = pd.read_csv(data / "studies/catalogue.csv", dtype=str, keep_default_na=False)
    frame = pd.read_csv(data / "meta_analysis/africa_country_areas.csv", dtype=str, keep_default_na=False)
    studies = pd.read_csv(data / "meta_analysis/harmonized_studies.csv", dtype=str, keep_default_na=False)
    africa_refs = set(evidence.loc[evidence.iso3.isin(frame.iso3), "ref_id"])
    catalogue_pmids = catalogue.loc[catalogue.ref_id.isin(africa_refs), "pmid"]
    eligible_pmids = studies.loc[studies.inclusion_reason.eq("Included (conditional)"), "pmid"]
    return sorted((set(catalogue_pmids) | set(eligible_pmids)) - {""}, key=int)


def fetch_batch(pmids: list[str], cache: Path, refresh: bool) -> bytes:
    key = hashlib.sha256(",".join(pmids).encode()).hexdigest()[:16]
    cached = cache / f"{key}.xml"
    if refresh or not cached.exists():
        response = requests.get(SOURCE, params={"db": "pubmed", "id": ",".join(pmids),
                                                "retmode": "xml", "tool": "HIVDBStudyMatrix"}, timeout=120)
        response.raise_for_status()
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(response.content)
        time.sleep(0.4)  # Keep requests below NCBI's unauthenticated rate limit.
    return cached.read_bytes()


def doi_records(pmids: list[str], cache: Path, refresh: bool) -> tuple[list[dict], list[str]]:
    found: dict[str, str] = {}
    hashes = []
    for start in range(0, len(pmids), 150):
        batch = pmids[start:start + 150]
        raw = fetch_batch(batch, cache, refresh)
        hashes.append(hashlib.sha256(raw).hexdigest())
        for article in ET.fromstring(raw).findall("PubmedArticle"):
            pmid = article.findtext("./MedlineCitation/PMID")
            dois = [node.text.strip() for node in article.findall("./PubmedData/ArticleIdList/ArticleId")
                    if node.get("IdType") == "doi" and node.text]
            if not dois:
                dois = [node.text.strip() for node in article.findall("./MedlineCitation/Article/ELocationID")
                        if node.get("EIdType") == "doi" and node.text]
            if pmid:
                found[pmid] = dois[0] if dois else ""
    records = [{"pmid": pmid, "doi": found.get(pmid, ""),
                "doi_url": f"https://doi.org/{found[pmid]}" if found.get(pmid) else "",
                "pubmed_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"} for pmid in pmids]
    return records, hashes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    pmids = requested_pmids()
    records, hashes = doi_records(pmids, ROOT / "_build/pubmed_doi", args.refresh)
    folder = ROOT / "content/data/meta_analysis"
    out = folder / "paper_doi_links.csv"
    with out.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["pmid", "doi", "doi_url", "pubmed_url"],
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    manifest = {
        "source_url": SOURCE,
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "pmid_count": len(pmids),
        "doi_count": sum(bool(row["doi"]) for row in records),
        "response_sha256": hashes,
        "csv_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "note": "DOIs are from NCBI PubMed metadata; missing DOIs retain PubMed or source-record links in the notebook.",
    }
    (folder / "paper_doi_links_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{len(pmids)} PMIDs; {manifest['doi_count']} DOI links; {len(pmids)-manifest['doi_count']} PubMed fallbacks")


if __name__ == "__main__":
    main()
