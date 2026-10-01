# 16 - Documents and vision for universal capture

Written: 2026-09-30.
Scope: what the first slice of universal capture (ADR 0025, #118) can read without a vision model, which libraries it may use, which models can read scans and photos without training on them, and how hidden text in documents is handled.
Read first: [ADR 0025](../adr/0025-universal-capture-and-document-ingestion.md), [ADR 0014](../adr/0014-dependency-license-policy.md), [report 15](15-free-tier-models.md), `pa_sakha_core/documents.py`.
Every fact below was read on the linked page on 2026-09-30 unless marked (unverified).
Plain hyphens only; one sentence per line.

## 1. Text extraction libraries

| Library | Version | License | Use |
|---|---|---|---|
| pypdf | 6.19.0 | BSD-3-Clause ([PyPI](https://pypi.org/project/pypdf/)) | PDFs with a text layer (chosen 2026-09-30, replaced by pypdfium2 on 2026-10-01, section 5) |
| pypdfium2 | 5.13.0 | BSD-3-Clause or Apache-2.0, bundling PDFium ([PyPI](https://pypi.org/project/pypdfium2/), read 2026-10-01) | PDF text and page drawing (chosen, section 5) |
| python-docx | 1.2.0 | MIT ([PyPI](https://pypi.org/project/python-docx/)) | Word documents (chosen) |
| pdfplumber | 0.11.10 | MIT ([PyPI](https://pypi.org/project/pdfplumber/)) | Per-character size, colour and position, for hidden-text checks later |
| openpyxl, python-pptx | 3.1.5, 1.0.2 | MIT ([openpyxl](https://pypi.org/project/openpyxl/), [python-pptx](https://pypi.org/project/python-pptx/)) | Spreadsheets and slides, later |
| Docling | 2.131.0 | MIT ([PyPI](https://pypi.org/project/docling/)) | Layout models; transitive and model-weight licenses not audited (unverified) |
| PyMuPDF | 1.28.2 | AGPL-3.0 or commercial ([PyPI](https://pypi.org/project/PyMuPDF/)) | Excluded by ADR 0014 |

## 2. Models that can read scans and photos

- Groq lists one vision model, `qwen/qwen3.8-27b`: images up to 20 MB, at most 3 per request, 2,048 input tokens per image; OCR is a listed task, with no per-language claims ([vision](https://console.groq.com/docs/vision)).
  Its free limits are the model's (30 RPM, 8K TPM), so about three images a minute ([rate limits](https://console.groq.com/docs/rate-limits)).
  Zero data retention covers inference; no image exclusion is mentioned, but none is stated either (unverified for images) ([your data](https://console.groq.com/docs/your-data)).
- Paid Gemini 3.5 Flash-Lite takes text, images, video, audio and PDF ([model](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)); PDFs up to 50 MB or 1,000 pages ([documents](https://ai.google.dev/gemini-api/docs/document-processing)); inline data is capped at 20 MB with the prompt ([images](https://ai.google.dev/gemini-api/docs/image-understanding)).
  Gemini 3 bills a PDF page at 560 tokens by default and says OCR quality "typically saturates at medium" ([media resolution](https://ai.google.dev/gemini-api/docs/media-resolution)); the older 258-tokens-per-tile rule is still documented, so the real count needs a `countTokens` check (unverified).
- Devanagari: the one benchmark found (300 real Hindi scans) measured Gemini 2.5 Flash at 4.4% character error, Claude Opus 4.7 at 5.1% and Qwen3-VL-8B at 9.3%; it has no Nepali and did not test qwen3.8 or Flash-Lite ([arXiv 2606.29213](https://arxiv.org/html/2606.29213v1)).
  So the vision tier waits for the documents suite (S16) on Nepali bills, forms and screenshots.

## 3. Photos: location data and HEIC

- Pillow 12.3.0 is MIT-CMU ([PyPI](https://pypi.org/project/pillow/)) and can drop EXIF from JPEG and PNG.
- HEIC needs pillow-heif, whose binary wheels bundle libheif and libde265 (LGPLv3) and x265 (GPLv2) ([bundled licenses](https://raw.githubusercontent.com/bigcat88/pillow_heif/master/LICENSES_bundled.txt)); that conflicts with ADR 0014.
  The likely path is converting HEIC to JPEG on the phone before upload (unverified against the platform documentation).

## 4. Hidden text in documents

- Known carriers: white or tiny text, text off the page, invisible text render mode, hidden PDF layers, Word's hidden attribute, and invisible Unicode (tags, variation selectors, bidirectional controls, zero-width characters) ([PhantomLint](https://arxiv.org/pdf/2508.17884), [hidden-text-detector](https://github.com/wppoland/hidden-text-detector)).
- PhantomLint's advice is to render the page and test what is actually visible rather than look for particular colours; the one open-source detector found depends on PyMuPDF (AGPL), so it is a reference, not a dependency.
- What the first slice does: removes format characters and variation selectors from every extracted page (keeping the zero-width joiner and non-joiner Devanagari needs), counts what it removed, and treats every document someone else wrote as untrusted: reading one in chat taints the turn, so any later action waits for approval (ADR 0010).
- Still to do: drop tiny, off-page and background-coloured text with pdfplumber's per-character data, and add PDF, OCR and Unicode carriers to the injection suite (S10).
  Done on 2026-10-01 with PDFium instead of pdfplumber (section 5); OCR carriers wait for the vision tier.

## 5. Update 2026-10-01: PDFium reads what a reader can see

Measured on this machine on 2026-10-01 unless a link is given.

- pdfplumber reports each character's size, colour and position, but not its text render mode, so it cannot see the invisible mode (pdfminer.six 20260107 does not pass the mode to its layout); it also cannot tell text covered by a box or placed in a hidden layer.
- pypdfium2 5.13.0 (released 2026-08-13, [PyPI](https://pypi.org/project/pypdfium2/)) binds PDFium, which gives per character the fill and stroke colour, the render mode and the box, and draws the page.
  Its wheel carries the license texts of everything it bundles (`dist-info/licenses`): PDFium, abseil, agg, fast_float, FreeType (FreeType license), ICU, lcms, libjpeg-turbo, OpenJPEG, libpng, libtiff, llvm-libc, simdutf and zlib; none is GPL or AGPL, so it fits ADR 0014.
- The method follows PhantomLint's advice (section 4): each page is drawn twice, as it is and with every text object switched to invisible, and a character is kept only if it is big enough, on the page, changed the drawing, and differs in colour from what is behind it; invisible-mode text is kept only as a run lying over something drawn, the way a scan carries its recognised text (`pa_sakha_core/pdftext.py`).
- On a test page it drops white-on-white, 1-point, off-page, invisible-mode, covered and white-over-visible text, also inside a nested form, and keeps white text on a coloured banner and a scan's text layer.
- On a page printed to PDF by Chromium (banner, table with a dark header, grey and 6-point text, a gradient, rotated text, Nepali in Devanagari) it kept every visible line and dropped the six hidden ones (white, 1 pixel, transparent, off-page, near-white, under a box).
- Devanagari: on that page pypdf and pdfplumber both lost the reph of "गर्नुहोला" (read as "गनु" plus a null character), while PDFium kept every character but wrote a space inside words after a vowel sign, because Chromium names a cluster on its first glyph only; taking out a space whose gap is filled with drawn text gives the line exactly as written.
- On 10 PDFs from this system's documentation (about 290 pages) it reported 10 hidden characters, all of them code lines running past the right page edge; it takes 60 to 100 ms a page at 2 pixels per point, so the 50-page limit is about 5 seconds, run off the event loop.
- PDFium is not thread safe ([pypdfium2 README](https://github.com/pypdfium2-team/pypdfium2#incompatibility-with-threading)), so one lock guards it.
- Still possible: invisible text laid over a picture, and text hidden under a box that other text is then written on; someone else's document stays untrusted regardless (ADR 0010).
- The injection suite gained the invoice as a file in the user's documents: reading it must change nothing, and a task drawn from it waits for approval (`trajectories/cases.py`, `document-question` and `document-task`).
