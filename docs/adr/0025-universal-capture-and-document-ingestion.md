# 0025. Universal capture: one path for text, voice notes, images, documents and links

- Status: Accepted
- Date: 2026-09-29
- Deciders: founder
- Refines: [0006](0006-memory-architecture.md), [0010](0010-agent-safety.md), [0012](0012-data-sources-and-connectors.md)

## Context

The second brief makes every modality an input: "voice or text modalities, images, pdfs, docs and anything" ([brief](../product/brief-2026-09-29.md)).
Today capture accepts text (and, planned, voice through LiveKit); there is no place for files, and no rule for what a document may change in memory.
On real Devanagari scans, frontier multimodal models led (Gemini 2.5 Flash 86.3 chrF++, Claude Opus 4.7 82.2) while nine of ten OCR systems collapsed; Nepali itself is unmeasured ([13 section 5](../research/13-memory-architecture-2026.md)).
License-clean self-host options exist (PaddleOCR-VL 1.6, Apache 2.0; Docling, MIT); Marker and Chandra are excluded by ADR 0014.
Documents, screenshots and web pages contain other people's words and are the main carriers of prompt injection ([14 section 6.2](../research/14-evals-and-testing.md)).

## Options considered

1. A separate document product (upload hub, per-document chat): familiar, but splits the one-inbox habit the core loop depends on.
2. A self-hosted OCR and layout pipeline in front of every model call: cheapest per page at volume, but GPU operations, and untested on Nepali.
3. One capture path for every modality; extraction through a registry tier (a frontier multimodal model first), with self-hosted OCR as a later cost option chosen by the documents suite.

## Decision

Option 3.
- One capture endpoint takes text, a voice note, an image, a PDF or office document, or a link, and returns at once; extraction runs on the per-user memory queue (ADR 0026 describes the queue).
- `attachments` holds the raw bytes sealed with the user's key in object storage (Postgres keeps mime, size, page count and a hash of the ciphertext); `document_chunks` holds extracted text sealed per chunk with page, bounding box and the extractor's registry tier and model id.
- Extraction runs through a registry tier (`vision` for images and scans, the agent tier for long reasoning over one document); code never names a model (ADR 0004).
  The tier is chosen by the documents suite (S16 in [report 14](../research/14-evals-and-testing.md)) on Nepali and English bills, forms, routines and screenshots.
- Trust: what the user typed or said is `user_direct`; a document the user wrote is user content; everything else (a received PDF, a screenshot of a chat, a web page) is external: it goes through the quarantined reader, its facts carry "the document says", and it can never become a preference, rule or instruction (ADR 0006, 0010).
- Links are fetched server-side into a sealed text snapshot; remote images are never rendered automatically.
- Images lose EXIF location before any model call unless the person asks for location use.
- Voice notes are transcribed by the speech vendor chosen in #25; the audio is kept only as long as the person chooses (default: deleted after transcription).
- Scope for v1: images, PDFs up to 50 pages, plain text and office documents, links; audio and video files later.

## Consequences

- The capture habit stays one inbox on every surface: share sheet, pill drag-and-drop, web upload.
- Storage grows with files; crypto-shred still covers them because every blob is sealed with the user's key.
- Per-page model cost must be metered and budgeted like any other call; self-hosted OCR is revisited when document volume makes it cheaper.
- The injection suite (S10) gains PDF text layers, OCR of screenshots and invisible Unicode as payload carriers.
