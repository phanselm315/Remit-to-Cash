# Spec addendum v2: scanned paper remits (D-032)

Approved by Peter on 2026-11-25. This addendum adds to the locked spec. It does not edit it. Where the two differ,
this addendum governs v2 work. Everything not named here is unchanged: rules, tolerances, exception taxonomy,
dispositions, schema, gates and the approval policy in spec section 11.

1. **Scope.** Scanned paper remits come into scope. A PDF with no text layer goes to OCR (Tesseract, pinned through
   `pytesseract`) instead of being refused. It is refused only when OCR is unavailable or finds no text.
2. **Confidence floor.** OCR words below the confidence floor (`OCR_CONF_FLOOR` in `src/r2c/config.py`, fixed
   before the baseline) are passed to the extractor as `?` characters. A value containing `?` is unreadable and stays
   null. The existing missing-field rule raises EX12 and the item goes to REVIEW.
3. **Provenance.** Cites on a scanned document are checked against the OCR text, exactly as cites on a text-layer
   document are checked against its text layer. The cite check itself is unchanged.
4. **Golden set v2** (`golden/v2/`). It contains:
   - the v1 dev cases unchanged;
   - a scanned twin of every paper case, which reuses the source case's expected outputs because it prints the same
     values;
   - a new holdout drawn on a new seed (`HOLDOUT_SEED_V2`), with scanned twins.

   Scan damage is seeded and fixed before any baseline run: skew, blur, speckle, stray marks, a diagonal watermark,
   and JPEG artifacts or a fax threshold.
5. **Holdout.** The v2 holdout is frozen until its own phase (`v2-7`) opens; the guard hook enforces this. Release
   candidate 2 gets one pipeline run on it.
6. **Iteration.** As in v1: at most two targeted changes, each with a regression test that fails before the fix.
   The first is approved: strip known watermark characters from numeric tokens before the cite check.
7. **Reporting.** Text-layer and scanned results are reported separately and never averaged. v1 results stay in the
   version table as history.
