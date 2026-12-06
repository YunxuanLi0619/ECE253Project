# Reviewed ground truth for pages whose pdftotext order is not the reading order

ADR-0001 takes ground truth from `pdftotext` without `-layout`. On two of the own-capture two-column paper pages (p07, p09) that order is not a reading order at all: pdftotext emits the upper left column, then the right column, then the rest of the left column. Tesseract (PSM 3) reads column by column, so the clean photos of those pages scored 41% and 60% CER even though every word was recognized. That number measured the extraction tool, not the photo.

Decision: a page may carry a reviewed ground-truth file `<page label>.txt` (e.g. `p07.txt`) in a directory passed to `report --gt`. When present it replaces the pdftotext text for that page; the same normalization applies. The results-file header lists the pages under `reviewed_gt_pages`, so a change of ground truth invalidates the stored results and is visible in every report.

For two-column pages the file is produced by `pdf_ground_truth(pdf, page, columns=2)`: text blocks from `pdftotext -bbox-layout` that cross the page centre above the columns (title, authors), then the left column top to bottom, then the right column, then centre-crossing blocks below (page number). Same characters as pdftotext, only the order changes. With it the clean CER of p07/p09 is 0.3%.

A page gets a reviewed file only when its pdftotext order is wrong as text (checked by reading it), never because its photo scores badly. p08, also two-column, keeps the plain pdftotext text, which already reads column by column.

## Not changed

Tables (p23–p26) and receipts (p31–p33) keep the pdftotext text. Their pdftotext order is already the natural row-by-row order; it is Tesseract's PSM 3 layout analysis that reads a table column by column, and on receipts drops the right-hand price column. That is OCR behaviour, which ADR-0001 deliberately keeps in the measurement. These types stay flagged (clean CER > 20%) and are discussed separately.

## Considered Options

- `pdftotext -layout` for every page: row order for tables, but interleaves the two columns of paper pages line by line; worse.
- An order-insensitive metric (bag-of-words): would hide real layout failures caused by perspective and shadow, which the project wants to measure.
- Equal-width vertical strips: cuts centred titles in half.
