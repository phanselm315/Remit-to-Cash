# Plan: OCR v2 (release candidate 2)

Status: plan only, nothing built. Each item marked **Approval** needs Peter's yes before work starts (spec section 11).

## Goal
Read scanned paper remits, the case real rollups actually face, without touching the parts that already work.
Keep the rules, the reconciliation, the exception taxonomy, the dispositions, the schema, the extractor and its
cite check, the narratives and the evaluation gates exactly as they are. Add one input step (scan to text) and one
golden-set variant (scanned copies), then measure them with the same discipline as v1.

## Design: what changes and what does not

| Area | Change | Size |
|---|---|---|
| Scanned test documents | New `data_gen/render/scan.py`. It rasterizes the existing synthetic remit PDFs (pypdfium2, already installed through pdfplumber), applies scan damage with Pillow (already installed), and saves image-only PDFs: skew, blur, noise, JPEG artifacts, black-and-white thresholding, stray marks, and a watermark crossing numbers. Damage levels are fixed and seeded before any baseline run. | New file |
| Ground truth | **No change.** A scanned twin prints exactly what its source printed, so it reuses the source case's expected outputs unchanged. | None |
| Golden set v2 | `golden/v2/`: every v1 dev case, plus a scanned twin of each dev paper case, plus a new holdout generated on a new seed, with scanned twins. The v1 holdout is spent and becomes public, so it cannot serve as a test again. | Generator flag and a seed in `data_gen/config.py` |
| OCR step | New `src/r2c/ingest/ocr.py`, called from `pdf_text.py` only when a PDF has no text layer. It returns page text in the same shape as today, with one difference: any word below an OCR confidence floor is printed with `?` in place of the uncertain characters. Everything downstream is unchanged. | New file, about 10 changed lines |
| Inventory | Today a PDF with no text layer is refused. In v2 it goes to OCR, and is refused only if OCR returns nothing. | About 5 lines |
| Extractor prompt | One sentence: a `?` marks a character the scanner could not read, so a value containing one is unreadable and stays blank. The existing "never fill" rule then routes it to a person through EX12. The prompt hash changes and is recorded. | One sentence |
| Cite check | **No change.** It checks cites against the OCR text, the same way it checks them against a text layer today. | None |
| Grader | `evaluation.py` reads page text through the same `pdf_text` function, so provenance is checked against the same OCR text the model saw. OCR output is cached per file hash, so grading never re-OCRs. | About 5 lines |
| Release gate | `release.py` points the holdout's pipeline check at the RC2 commit, and adds OCR-path failure tests to Phase 6's list. | Small |
| Rules, recon, taxonomy, dispositions, schema, narratives, evalkit, gates | **No change.** | None |

## Approvals needed
1. **New dependency: the OCR engine.** Recommended: Tesseract (local binary, installed with `winget install UB-Mannheim.TesseractOCR`, plus `pytesseract`, pinned). It is the standard, deterministic and free option. The alternative, RapidOCR (`rapidocr-onnxruntime`), installs with pip alone and needs no system binary, but it is a larger download and less standard.
2. **Golden set v2**, with a new holdout seed and scanned twins. Truth and expected-output logic stay untouched.
3. **Scope change** (spec addendum): scanned paper comes into scope. Text-less PDFs go to OCR instead of being refused, and a word below the confidence floor counts as missing (EX12, REVIEW).
4. **One holdout run for RC2**, on the new v2 holdout. It counts as RC2's single run under the existing rule.
5. **Optional: the watermark fix** as one of the two targeted changes in the v2 iteration loop: strip known watermark characters from numeric tokens before the cite check. Skip it if you want RC2 to change OCR only.
6. **Optional: a vision comparison.** On dev only, Claude reads the page image directly instead of going through OCR. Reported as a comparison and not adopted, because its cites point at image regions, not text.

## Build sequence (same gates as v1)
1. Spec addendum and approvals recorded. Damage levels and the confidence floor are locked before any run.
2. Scan renderer, golden v2 generated and verified (truth invariants, manifest hashes, privacy scan).
3. OCR step and the inventory change, with unit tests: OCR on a clean scan reproduces the text-layer values; a low-confidence word becomes `?`; a blank image is refused.
4. Dev baseline on v2 (text-layer and scanned cases side by side), then a failure taxonomy.
5. At most two targeted fixes, each with a test that fails before the fix and passes after.
6. Phase 6 failure tests for the OCR path, then one v2 holdout run, regraded by an independent verifier, then the release gate.
7. README and case study: add v2 rows to the generated tables. Text-layer and scanned results are reported separately and never averaged.

## Cost and time
- Model spend: about $0.50 to $1 (Haiku extraction plus narratives on dev, a few iterations, one holdout run). The total stays well under the $20 cap.
- Build time: about a day.

## What it will and will not show
It will show how the controls behave when the input text is wrong: whether the system refuses to guess, routes the
item to a person, and never auto-clears. It will not show performance on real payers' scans. Our damage is
synthetic, and the report will say so.
