# data/ — local data lake (contents are not in Git)

| Folder | Contents | Rules |
|---|---|---|
| `raw/` | Exactly what each source returned, plus a `.meta.json` per file (source, URL, fetch time UTC, sha256, size) | **Immutable** — never edit or overwrite; new fetches create new files. `raw/manual/<source>/` holds files you download by hand. |
| `interim/` | Parsed, typed tables not yet standardised (Parquet) | Re-creatable from `raw/` |
| `processed/` | Validated, standardised datasets for analysis and ML (Parquet/CSV) | Re-creatable; record the code version that produced them |
| `external/` | Enrichment data, e.g. weather | Keep source + retrieval metadata |
| `sample/` | Small samples for quick local checks | Committed to Git only if the source licence clearly allows it (decided per source in Sprint 1) |

Layout for raw files: `raw/<source>/<YYYY>/<MM>/<DD>/<fetch_timestamp>_<sha8>.<ext>` (+ `.meta.json`).
Nothing in this folder may be fabricated. Demo/synthetic data, if ever needed, goes in a clearly named
`demo_*` file and is labelled as demo everywhere it is used.
