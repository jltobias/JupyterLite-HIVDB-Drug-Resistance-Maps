#!/usr/bin/env python3
"""Build the one-row-per-reference HIVDB exploration table from snapshots."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "content"))
from study_matrix import (load_all_references, load_abstract_cues, load_snapshot,
                          publication_exploration_matrix)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "_build/publication_exploration_matrix.csv")
    args = parser.parse_args()
    refs, full_manifest = load_all_references(ROOT / "content/data/studies")
    abstract_cues, abstract_manifest = load_abstract_cues(ROOT / "content/data/studies")
    _, evidence, _, annotations, _ = load_snapshot(ROOT / "content/data/studies")
    table = publication_exploration_matrix(refs, evidence, annotations, abstract_cues)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(args.output, index=False)
    print(f"{len(table):,} rows x {len(table.columns)} columns -> {args.output}")
    print(f"Full reference snapshot: {full_manifest['retrieved_utc']}")
    print(f"PubMed abstracts available: {abstract_manifest['abstract_count']:,}")
    for field in ["Age Group", "Treatment Status", "Geography", "Primary Outcome",
                  "Drug Exposure", "Clinical Outcome", "Year Data Collection Start",
                  "Resistance Outcome", "Study / Sampling Design"]:
        known = table[field].notna() & ~table[field].isin(["NR/unclear", "NR/unclear*"])
        qualifier = ("with a checked or proposed label" if field in
                     {"Primary Outcome", "Drug Exposure", "Clinical Outcome", "Resistance Outcome"}
                     else "with source-supported information")
        print(f"{field}: {known.sum():,} {qualifier}")
    print("Primary outcomes by score:", table["Primary Outcome Score"].value_counts().sort_index().to_dict())


if __name__ == "__main__":
    main()
