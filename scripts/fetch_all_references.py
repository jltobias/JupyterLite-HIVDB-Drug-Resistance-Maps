#!/usr/bin/env python3
"""Snapshot Stanford HIVDB's complete public reference-search export.

The source is https://ref.hivdb.org/hiv/api/refs, linked from HIVDB's
homepage. The JSON response is factual bibliography/index metadata; this
script stores a compact CSV and a hash/provenance manifest for JupyterLite.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

SOURCE_URL = "https://ref.hivdb.org/hiv/api/refs"
FIELDS = [
    "RefID", "HIVDB_RefID", "Blasthit_RefID", "AuthorYr", "PMID", "Title",
    "Journal", "DateEntered", "Annotation", "Additional_Anno",
    "TotalOnHIVDB", "ByGeneHIVDB", "TotalAccessions", "ByGene",
]
ROOT = Path(__file__).resolve().parents[1]


def snapshot(raw: bytes, output_dir: Path) -> dict:
    data = json.loads(raw)
    if not isinstance(data, list) or not data:
        raise ValueError("The reference export is empty or is not a JSON list")
    ids = [item.get("RefID") for item in data]
    if any(not item.get("Title") or not item.get("AuthorYr") for item in data):
        raise ValueError("A reference lacks a title or author/year label")
    if any(not ref for ref in ids) or len(ids) != len(set(ids)):
        raise ValueError("Missing or duplicate RefID in the reference export")
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "all_references.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows({key: "" if item.get(key) is None else item[key] for key in FIELDS}
                         for item in data)
    manifest = {
        "source_url": SOURCE_URL,
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "reference_count": len(data),
        "source_json_sha256": hashlib.sha256(raw).hexdigest(),
        "csv_sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        "note": "Reference records include HIVDB and GenBank BLAST links; not every indexed publication is a drug-resistance study. The public homepage may show a lagged total.",
    }
    (output_dir / "all_references_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-json", type=Path, help="Replay a saved public JSON response")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "content/data/studies")
    args = parser.parse_args()
    if args.source_json:
        raw = args.source_json.read_bytes()
    else:
        import requests
        response = requests.get(SOURCE_URL, timeout=120, headers={"Cache-Control": "no-cache"})
        response.raise_for_status()
        raw = response.content
    result = snapshot(raw, args.output_dir)
    print(f"Saved {result['reference_count']:,} unique references to {args.output_dir}")


if __name__ == "__main__":
    main()
