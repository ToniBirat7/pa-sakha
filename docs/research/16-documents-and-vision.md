# 16 - Documents and vision for universal capture

Written: 2026-09-30.
Scope: what the first slice of universal capture (ADR 0025, #118) can read without a vision model, which libraries it may use, which models can read scans and photos without training on them, and how hidden text in documents is handled.
Read first: [ADR 0025](../adr/0025-universal-capture-and-document-ingestion.md), [ADR 0014](../adr/0014-dependency-license-policy.md), [report 15](15-free-tier-models.md), `pa_sakha_core/documents.py`.
Every fact below was read on the linked page on 2026-09-30 unless marked (unverified).
Plain hyphens only; one sentence per line.

## 1. Text extraction libraries

| Library | Version | License | Use |
|---|---|---|---|
| pypdf | 6.19.0 | BSD-3-Clause ([PyPI](https://pypi.org/project/pypdf/)) | PDFs with a text layer (chosen) |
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
