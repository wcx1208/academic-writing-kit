# Reference Manager Bridge (Zotero / NoteExpress -> Clean BibTeX)

Connect your preferred reference manager with `academic-writing-kit` using standard `.bib` or `.ris` exports.

## Workflow: Export -> Normalize -> Verify

1.Export references from Zotero (with Better BibTeX recommended) or NoteExpress as UTF-8 `.bib` or `.ris` into your project directory (e.g., `01-data-refs/raw_export.bib`).
2.Normalize citation keys, field hygiene, and Chinese `langid = {zh}` tags:
```bash
python -B tools/writing_pipeline.py ref-sync raw_export.bib --out references.bib
```
3.Verify DOIs, titles, authors, years, and retraction status against Crossref, OpenAlex, Semantic Scholar, and arXiv:
```bash
python -B tools/writing_pipeline.py cite-verify references.bib --json cite_report.json
```
Add `--offline` to check against the local cache only without making network requests. Entries missing from the offline cache are marked `UNVERIFIED_OFFLINE` (never falsely marked verified).

## Zotero Tips

1.Install Better BibTeX to pin deterministic citation keys and auto-export `.bib` on collection changes.
2.Enable Zotero's Local API (default `127.0.0.1:23119`) if you use local Zotero integrations; `python -B tools/writing_pipeline.py doctor` automatically detects whether port `23119` is reachable.
