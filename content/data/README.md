# Generated data

The `studies/` and `meta_analysis/` directories additionally contain versioned factual snapshots for Notebooks 09–12. Their manifests, source links and hashes identify the exact inputs. See [study sources and definitions](../study_matrix_methods.md). Refresh with `python scripts/fetch_study_metadata.py --refresh` and `python scripts/build_meta_inputs.py --refresh` from the repository root. The following build-generated 2015 CSVs remain a separate dataset.

The `studies/all_references.csv` snapshot is the full public HIVDB reference-search export used by Notebook 10's Excel exploration matrix. Refresh it with `python scripts/fetch_all_references.py`; its separate manifest records the source URL, retrieval time, count and hash. The companion `studies/pubmed_abstract_cues.csv` records derived primary, clinical and resistance outcome cues from available PubMed abstracts, plus source hashes and availability. Full abstract text is not redistributed. Refresh with `python scripts/fetch_pubmed_abstract_cues.py` after changing the reference snapshot.

The `meta_analysis/paper_doi_links.csv` snapshot maps PubMed IDs used by Notebook 12's African research-question table to article DOIs. Its manifest records the NCBI EFetch source, retrieval time and hash. Refresh with `python scripts/fetch_paper_dois.py --refresh`. Notebook 12 retains PubMed, HIVDB-reference or S1-source fallbacks when an individual DOI is unavailable.

The GitHub Pages build populates this directory by running:

```bash
python scripts/fetch_plos_2015.py --output-dir content/data
```

Generated CSV/XLSX files are intentionally not committed in this starter bundle. This keeps provenance explicit and allows the build to retrieve the public source directly.
