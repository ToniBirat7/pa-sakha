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

## 6. Update 2026-10-01: what an independent review found, and what changed

A second reviewer (a model with no view of the first one's reasoning) read `pdftext.py` and `safety.visible` the same day and wrote test files for each claim; what it reproduced was fixed, and what cannot be fixed without reading the picture of the page is listed as a limit.
Measured on this machine on 2026-10-01.

Fixed:

- Faint covers passed: any one-level pixel change counted as "drawing it changed the page", so text under a 98% opaque box, in a 2% opaque group, under a soft mask, or in a Type 3 glyph that paints itself near white was kept. The two drawings must now differ by more than a shade (32 of 255) inside the character's box.
- A colour that cannot be judged from the file (a gradient fill reports no colour; white text over black letters reports white on a changed box) is settled by drawing that one text object alone over the page without text: it shows by itself or it does not. At most 24 objects a page are drawn alone; the rest count as hidden.
- Squashed and piled text passed the size test, which looked at the box's longer side: text at 1% horizontal scaling, and a sentence written on one spot with negative letter spacing. A box thinner than 6% of its longer side is a hairline, a letter that starts where the last one did or lies on the few before it is piled, and a text object with a fifth of its letters piled is hidden whole. One glyph named as a whole sentence (its own character map) comes out as hairlines and goes the same way.
- Cost: a 3.9 KB PDF of 621 page-size glyphs took 15 seconds and a 600-byte PDF with a page 60,000,000 points wide and 0.016 high took a gigabyte, all under the one PDFium lock. Now a page has at most 20,000 characters and 20,000 text objects, a drawing at most 4,096 pixels a side, a character's box is sampled in at most 96 by 96 pixels, and a document gets 20 seconds; over a cap it is kept without text. The same files take 41 ms and 1 ms. Since 2026-11-09 (hardening backlog P18) a page over a cap is left out alone, its characters counted with the hidden ones, and each page gets its share of the 20 seconds and never under 2, so one page no longer costs the others their text.
- The upload route read the file inside its database transaction; it now reads first and opens the session afterwards, and the cleaning of invisible characters runs in the same worker thread (10 MB of text took 3.6 seconds on the event loop, now 0.16).
- Visible text was dropped: inside a web page's opacity group PDFium reports the characters of a ligature or cluster in the group's own coordinates ("office" came out as "oce", and Nepali words vanished). The group's transform is recovered from the text object's two matrices and the box moved onto the page.
- Spaces inside Devanagari words: the first fix looked for ink in the gap and failed on narrow gaps ("डि प्रेसन", which also hid the word from the personal-topic screen). The cause is a glyph Chromium draws without naming, so the rule now asks the file, not the pixels: a space PDFium added is removed when the text objects no character names fill its gap. On the ten system PDFs the word count now equals PDFium's own.
- The scan rule accepted a ruled line as "something drawn"; invisible-mode text is now kept only where a picture object lies under it.
- Word files were not filtered at all: runs marked hidden, smaller than 5 points, or white with no highlight or shading behind them are now left out and counted, also when the setting comes from a style, and table cells are read in order (they were skipped).
- `safety.visible` removed only what Unicode calls format characters. Blanks filed as letters or symbols passed and split crisis words from the screen: the combining grapheme joiner, Hangul and Khmer fillers, Mongolian variation selectors, the braille blank, reserved default-ignorable code points and noncharacters. They are removed now; the Arabic and Syriac number signs, which are format characters but drawn, stay.
- Joiners and emoji selectors survived in alternation at any length; after one visible character at most one selector and then one joiner stay, and a joiner only after an Indic letter or sign or an emoji.
- The screens now fold compatibility forms (full-width and "fancy text" letters), read both curly apostrophes, and know "kill my self" written apart.
- A message made only of invisible characters is refused (422) instead of stored empty.

Limits that stay, and why a document from someone else stays untrusted whatever the reader returns (ADR 0010):

- A file can name its glyphs as other letters than they draw, through its own character map or replacement text (`ActualText`): the page shows "Total: 500 rupees" and the text layer says something else. Chromium uses the same mechanism for Devanagari clusters and ligatures, so it cannot be ignored; only reading the picture of the page (the vision tier, S16) closes it.
- Invisible-mode text over a picture, and text hidden under a box that other text is then written on.
- Near-white text crossing a thin dark rule shows as slivers on the rule, and those few letters are kept.
- A page 14,400 points wide is drawn at a seventh of a pixel per point, where ordinary text is too small to judge and is dropped.
- Thresholds are judgments: text lighter than about #DFDFDF on white, or under about 4 points, is treated as hidden.
- Cyrillic look-alikes and struck-through or spaced-out letters still pass the keyword screens; they are a keyword screen, and the model's own risk flag is the second layer.

## 7. Update 2026-10-01: web pages, and what a second independent review found

A link is fetched by the server and kept as the text a visitor reads ([ADR 0025](../adr/0025-universal-capture-and-document-ingestion.md)).
The first reader was written by hand over Python's `html.parser`, with regular expressions for the page's style rules.
A reviewer with no view of its reasoning compared it with headless Chromium on local files, with no network, and found it wrong in ways that matter:

- It disagreed with the browser on where elements end (a self-closing `<div/>`, a `<span>` closed across a `<p>`, end tags inside a table, a template or a select, a duplicate attribute, a CDATA section, a script inside a comment), and each disagreement was a way to make hidden text read as visible.
- It missed valid spellings of a hiding style (`! important` with a space, a comment inside a value, an escaped letter, a variable, an invalid later declaration that overrides nothing) and whole rule forms (`@charset` or `@layer` first, a `<!--` wrapper, a selector with a context).
- It dropped visible text: a page without `</head>` read as empty, a `<p hidden>` without `</p>` swallowed the rest, print-only rules were applied.
- It was quadratic: a 100 KB page took 20 to 40 seconds and a 2 MB one would take hours, on the server's event loop.

The reader is now built on the libraries WeasyPrint uses to lay out pages:

| Part | Library | Licence |
|---|---|---|
| Parsing as the HTML standard specifies | [html5lib](https://pypi.org/project/html5lib/) 1.1 | MIT |
| CSS syntax | [tinycss2](https://pypi.org/project/tinycss2/) 1.5.1 | BSD-3-Clause |
| Selector matching | [cssselect2](https://pypi.org/project/cssselect2/) 0.10.1 | BSD-3-Clause |

Versions and licences checked on 2026-10-01 against the installed packages.
On top of them the reader runs the cascade for the properties that decide whether text shows (author rules by specificity and order, the `style` attribute, `!important`, custom properties, inheritance of visibility, size and colour) and evaluates media queries for a desktop window.
All 51 of the reviewer's cases now match Chromium, and they are kept as tests.

Two things were needed that the libraries do not give:

- html5lib predates `<template>`, so an end tag inside a template closed an element outside it; template is added to its scope boundaries.
- No pure-Python HTML parser is linear on hostile input (200 KB of nested tags took html5lib over a minute), so a page is read in a child process with a CPU and memory limit, and a page that costs too much is kept without text.

The fetcher had its own findings:

- IPv6 forms that carry an IPv4 address inside (NAT64, IPv4-compatible, IPv4-translated, 6to4, Teredo), multicast and site-local addresses passed as public; they are refused.
- A name in another script, an empty label, a control character and an unknown charset each raised an error instead of a refusal; a charset is now decided as browsers decide it (a byte order mark, the server's label, the page's own, else UTF-8, and no UTF-7, which turns a comment into markup).
- A page was cut at the size limit, which could cut away the styles that hide text; a page over the limit is refused.
- A failed link cost a fetch that nothing counted; tries are counted per person.

Limits that stay: stylesheets the page links to are not fetched (framework class names stand in for them), nothing a script would do is seen, and text unreadable by its colour against the background comes through.
The fetcher has not requested a real page yet.
