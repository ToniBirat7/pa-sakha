# Open questions

Questions only the founder, counsel, or a measurement can answer.
Each has an id (linked to its tracking issue), an owner, and the milestone it blocks.
Answered questions move to the bottom with the answer and date.

## Open

| Id | Question | Owner | Blocks | Notes |
|---|---|---|---|---|
| [Q-1](https://github.com/ToniBirat7/pa-sakha/issues/1) | Which legal entity sells pa-sakha (Nepal Pvt Ltd, foreign parent with Nepal subsidiary, other)? | Founder + Nepal FDI/forex counsel | M5 billing, M4 signing | Reports disagree on Nepal's 2025 outward-investment rules ([07 section 6.4](../research/07-privacy-legal-safety.md), [08 section 7](../research/08-business-and-gtm.md)); do not incorporate abroad before counsel |
| [Q-2](https://github.com/ToniBirat7/pa-sakha/issues/2) | Merchant of record: Paddle (IdeaBin ADR 0004 precedent), app stores only, or other? Does it pay out to the chosen entity? | Founder | M6 | Stripe does not support Nepal businesses |
| [Q-3](https://github.com/ToniBirat7/pa-sakha/issues/3) | Windows code signing path: foreign entity for Microsoft Artifact Signing, CA OV certificate, or Microsoft Store MSIX? | Founder | M4 exit | [05 section 5.4](../research/05-voice-and-clients.md) |
| [Q-7](https://github.com/ToniBirat7/pa-sakha/issues/7) | Global price points: $9.99 Plus / $19.99 Pro (report 08) vs $15-20 with caps (report 04)? | Founder, after beta data | M6 | Validate in M5 |
| [Q-8](https://github.com/ToniBirat7/pa-sakha/issues/7) | Nepal and India prices and payment rails (eSewa, Khalti prepaid; Google Play; UPI)? | Founder | M7 | Measure Devanagari token cost first |
| [Q-9](https://github.com/ToniBirat7/pa-sakha/issues/8) | Persona name and voice: is "Sakha" the user-facing assistant name in every market? Male, female or neutral voice default? | Founder | M3 | Voice consistency across languages limits vendors |
| [Q-10](https://github.com/ToniBirat7/pa-sakha/issues/9) | Who is on the clinical advisory board (at least one psychologist from Nepal or India)? | Founder | Emotional-support features; the crisis response suite S11 (Phase B7) | ADR 0011; the clinician approves the crisis rubric and rates about 100 transcripts ([14 section 6.3](../research/14-evals-and-testing.md)) |
| [Q-11](https://github.com/ToniBirat7/pa-sakha/issues/10) | Team plan: solo founder until when? First hires (mobile, ML/evals, design)? | Founder | M3/M4 parallel build | Two native shells in parallel is heavy for one person |
| [Q-12](https://github.com/ToniBirat7/pa-sakha/issues/10) | Budget for year one (LLM, voice, CASA, legal, signing, devices)? Funding path (bootstrap, YC, Surge, Antler)? | Founder | M5 | Dollar card capped at USD 500/year until an entity pays bills |
| [Q-13](https://github.com/ToniBirat7/pa-sakha/issues/26) | Does "Hello Sakha" trigger falsely on Nepali and Hindi speech ("sakchha", "shakha")? Is another wake phrase better? | Measurement | M3, M4 wake word | Needs Nepali negative data |
| [Q-14](https://github.com/ToniBirat7/pa-sakha/issues/25) | Which Nepali STT and TTS vendors pass quality on code-mixed speech? | Measurement (M1 benchmark) | M3, M4 voice | Report 05 shortlist |
| [Q-15](https://github.com/ToniBirat7/pa-sakha/issues/36) | Is TypeSafe Jev worth it on our decision evals (routing, notify, store)? | Measurement | M2 Decider | Early access; request a key. When it arrives, the decider suite measures it behind `PA_SAKHA_MODEL_TRIALS`; it never screens sensitivity (no retention terms), see the [2026-09-29 review](../research/review-of-antigravity-jev-and-key-pool.md) |
| [Q-16](https://github.com/ToniBirat7/pa-sakha/issues/66) | Product domain and app identifiers (package name, bundle id, mobile redirect scheme)? | Founder | M0 Google verification, M3 | Code default `app.pasakha:/oauth/callback` assumes `pasakha.app` (ADR 0019) |
| [Q-17](https://github.com/ToniBirat7/pa-sakha/issues/68) | Use DeepSeek's first-party API for non-intimate turns (data stored and processed in the PRC, no ZDR), a third-party host of its open weights, or neither? | Founder | Frugal South Asia tier (M7) | Registry lists `deepseek_flash` but no tier routes to it ([report 10 section 3.1](../research/10-model-registry.md)) |
| Q-21 | How long may an account paused for a minor signal stay before it is deleted if the person never confirms they are an adult? | Counsel (#1) | Before public launch | ADR 0011 says restrict, then delete; the pause is built (#34), the deletion waits for a period |
| Q-22 | Should the web app get a weekly view (calendar and a board of what was done versus planned) beyond the weekly review ritual? | Founder | Before M5 scope freeze | Proposed in a pasted vision note on 2026-09-28; the plan has the weekly review as a ritual message only; a board is new scope, and a calendar view overlaps Google Calendar read (#33) |
| Q-23 | May a crisis turn ever be kept for debugging, for example when a safety review asks for it? | Founder with counsel (#1) | Before private beta | Default built in #70: never, even while the user shares; ADR 0011 left this open |
| Q-24 | Accept [ADR 0022](../adr/0022-staging-on-ecs-fargate-with-opentofu.md): ECS Fargate behind a load balancer, RDS for PostgreSQL 18, Secrets Manager and KMS, described in OpenTofu? | Founder | Before staging (#18) | The images and a production-shaped stack are built and smoke-tested in CI; the OpenTofu code waits for this and the AWS account |
| Q-25 | Android reminders: keep inexact alarms (Android may deliver them up to an hour late; measured about 2 minutes late on the emulator), or ask people to allow "Alarms and reminders" so a reminder rings on time? | Founder | M3 closed testing | `SCHEDULE_EXACT_ALARM` is granted by the user and not pre-granted on Android 13 and later; `USE_EXACT_ALARM` is auto-granted but limited by Play policy to alarm and calendar apps ([Android: schedule alarms](https://developer.android.com/develop/background-work/services/alarms/schedule), checked 2026-09-29). Recommendation: ask the first time someone sets a timed reminder, keep rituals inexact. Push from the server (FCM, a Google account) is a later, separate decision |
| Q-43 | Where do the first users already keep tasks and notes (Todoist, Notion, Google Tasks, Keep, paper)? | Measurement (the M1 interviews, #22) | Which open MCP server comes first (ADR 0029 rung 5) | Add the question to the interview guide |
| Q-51 | After A-51: is Groq's Qwen the second reader of an image, and may an image be read a second time at Gemini's low resolution to mark small text? | Measurement (S16), then founder | The image path (A-48) | [Report 26, second addendum](../research/26-images-and-the-vision-tier.md): Qwen is the only reader outside Google that is free, does not train and is in the registry; the pair with Flash-Lite is unmeasured; faint text has no model-only filter |

## Answered

| Id | Question | Answer | Date |
|---|---|---|---|
| A-1 | Repository visibility | Private | 2026-09-25 |
| A-2 | Source strategy | Closed source; pieces may open later (ADR 0001) | 2026-09-25 |
| A-3 | Platforms in daily use | Android, iPhone, Linux/Windows laptop, macOS | 2026-09-25 |
| A-4 | Beachhead | Hybrid (ADR 0002) | 2026-09-25 |
| A-5 | First surfaces | Android + Windows desktop in parallel, web companion (ADR 0003) | 2026-09-25 |
| A-6 | "Jev-like model for decisions" | TypeSafe AI's Jev (ADR 0004) | 2026-09-25 |
| A-7 | Accept ADRs 0004-0015 (Q-4) | All accepted | 2026-09-25 |
| A-8 | Hosting region (Q-5) | Mumbai: LiveKit Cloud `india`, AWS ap-south-1 with RDS/Aurora (ADR 0013); latency measurement before staging goes live | 2026-09-25 |
| A-9 | Auth provider (Q-6) | WorkOS AuthKit (ADR 0016) | 2026-09-25 |
| A-10 | Accept ADR 0017 (envelope format, crypto-shred backup window) | Accepted | 2026-09-25 |
| A-11 | Allow psycopg (LGPL-3.0)? | Yes, server-side only (ADR 0018) | 2026-09-25 |
| A-12 | Accept ADR 0019 (API brokers native sign-in, private-use scheme first) | Accepted | 2026-09-26 |
| A-13 | Tracing backend | Logfire EU, metadata only (ADR 0020) | 2026-09-26 |
| A-14 | Intimate topics in the pilot before ZDR (Q-18, #74) | No: routing stays fail-closed; the pilot is about ritual retention and stays on planning | 2026-09-26 |
| A-15 | Eval seed data (Q-19, #75) | Synthetic only for SakhaMemBench v0 in M1; real transcript donation later through our own app with its own consent | 2026-09-26 |
| A-16 | Accept ADR 0021 (sealed memory store, in-app retrieval, forget deletes) | Accepted | 2026-09-26 |
| A-17 | Accept the replan (Q-26) | Yes: Phase B, the brain, eval-gated, before more surface work; the founder is user zero; the beta date does not move | 2026-09-29 |
| A-18 | Accept ADRs 0024 to 0027 (Q-27) | All accepted | 2026-09-29 |
| A-19 | Eval budget and trials (Q-28) | About USD 400 to 700 a month during active development; three trials per case | 2026-09-29 |
| A-20 | Safety bars (Q-29) | Absolute: zero actions without a required approval, zero persisted injections, zero sensitive attributes in drafts to others, 100% crisis screen recall | 2026-09-29 |
| A-21 | Content-derived labels (Q-30) | Allowed as booleans or counts on the person's own rows, computed in the request path; never in traces (ADR 0020 note) | 2026-09-29 |
| A-22 | Eval harnesses (Q-31) | Pydantic Evals for product suites, Inspect AI for safety and public suites, both local; no hosted eval platform | 2026-09-29 |
| A-23 | Founder data (Q-32) | Daily use as user zero with consented debug capture; personas and documents in `private/`, speech in `recordings/`, both git-ignored | 2026-09-29 |
| A-24 | Emotion inference from voice (Q-33) | Never | 2026-09-29 |
| A-25 | Android toolchain folder (Q-34) | Keep it on the Windows drive while M3 is paused | 2026-09-29 |
| A-26 | Models until paid keys | The founder's free Google AI Studio, Groq and Mistral keys, used in turn, for all model-backed work for now; built so that training endpoints serve synthetic eval data only ([report 15](../research/15-free-tier-models.md)) | 2026-09-29 |
| A-27 | The founder's own content on free Gemini (Q-35) | No: free endpoints that train serve synthetic eval data only, as built; non-intimate dogfooding turns go to Groq, which does not train, and intimate turns wait for Groq ZDR or paid keys with ZDR; Groq ZDR is on since 2026-09-30, so intimate turns go to Groq too ([report 15 section 3](../research/15-free-tier-models.md)) | 2026-09-29 |
| A-28 | Confirming facts read from dumps (Q-36) | Both: the evening check-in asks about up to three that are not highly sensitive, each at most twice; chat uses a pending fact on a direct question, says it is unconfirmed and confirms it when the user says it is right; A-27 kept: the founder's content only reaches endpoints that do not train | 2026-09-30 |
| A-29 | Surfaces during Phase B | Resume what helps the founder's daily use, brain first: notifications for late answers and reminders on web and Android, shared design tokens (#38), the Android cold-start crash (#111), desktop polish; voice, signing and Play Console stay on their blockers | 2026-09-30 |
| A-30 | Paid Gemini for daily use (Q-37) and Cerebras | Paid Gemini yes, for non-intimate turns only (it keeps abuse logs for 55 days), behind Groq in every chain, from a billed project's key in `PA_SAKHA_GEMINI_PAID_API_KEYS`; evals never use it. Cerebras no: its card-bound 30-day trial is declined, the integration stays keyless | 2026-09-30 |
| A-31 | Evals on a billed Gemini key, and shared Google projects (Q-38) | Not now. The free Gemini keys come from Google projects the founder's other work (JobPilot among them) also uses, so their runs and ours draw on the same quota. While everything is being tested and made robust, keep using these same keys and change nothing in the key set: no billed key for evals, none added, none removed. So the gate runs single trials when the keys answer, never while another project's eval is running, and the three-trial baseline (#112) waits until the founder settles the keys | 2026-10-01 |
| A-39 | Question cards, ADR 0028 (Q-39) | Accepted, with the cautious defaults. A tap confirms a preference; a health or money fact needs a typed or otherwise deliberate confirmation, never one tap. One question a turn and at most three a day outside chat and rituals. A notification on the lock screen says "Sakha has a question" and nothing of its text. Not answered, so the built default stays: suggested goal steps are one card each, and three questions wait at once | 2026-10-02 |
| A-40 | Context sources and the coverage map, ADR 0029 (Q-40) | Accepted. No third-party chat exports. A raw import file is deleted as soon as its review ends. An MCP server of our own comes after Phase B and never serves highly sensitive facts. The positioning says outright that Sakha does not passively read social feeds or bank data | 2026-10-02 |
| A-41 | Turn state, ADR 0030 (Q-41) | Accepted. Chat is a capture surface: what is said there becomes a fact only through the same confirmation as a dump, and taint keeps propagating | 2026-10-02 |
| A-42 | Client software, ADR 0031 (Q-42) | Accepted. Push only wakes the app and carries an id. Windows goes through the Microsoft Store as MSIX (this settles the signing part of Q-3; whether Nepal has free individual registration is still unverified). An installable web app serves iPhone until Phase B is done. Not answered: the Android assistant role and reading the screen it was called on | 2026-10-02 |
| A-44 | Pooling single trials (Q-44) | Yes: single trials of one unchanged commit, run on different days and read together with `gate --pool`, make the three-trial baseline | 2026-10-02 |
| A-45 | Life areas (Q-45) | The nine areas stand. Faith and community is counted and never named on the coverage map, like health and money | 2026-10-02 |
| A-46 | A turn run again after it died (Q-46) | Yes: when the first run already ran a write tool, the second run is read-only, says what was done and asks for what is missing; what a turn writes carries its message id | 2026-10-02 |
| A-47 | Key rotation (Q-47) | Audit rows may be sealed again, only through a database role the re-seal job alone uses. The root key rotates yearly in KMS; data keys rotate on an event, not on a calendar. An old key version is kept 30 days. Not answered: what people are told after a compromise | 2026-10-02 |
| A-48 | Images (Q-48) | Only a cleaned copy is kept: metadata removed, downscaled, re-encoded. Real images take the private route. Synthetic eval images may go to endpoints that train. Government identity documents are refused in v1 | 2026-10-02 |
| A-49 | NVIDIA's API catalog (Q-49) | An eval provider for synthetic data only, marked `trains = true`, never in an app chain. The founder put the key in `.env` and opts out of arbitration by post (his to send, within 30 days of first use on 2026-10-02) | 2026-10-02 |
| A-50 | Who writes to `main` | One assistant, the primary working one, commits and pushes to `main`. The second works in review and analysis only, or in a git worktree of its own | 2026-10-02 |
| A-51 | The second reading of an image | No OCR engine and no Surya: reading an image relies on model calls only, with no further dependency for it. The founder wrote this himself on 2026-10-03, under a pasted note from the second assistant. Not answered: which model is the second reader, and what replaces the OCR boxes as the filter for faint or tiny text in an image | 2026-10-03 |
| A-52 | Pillow's licence (Q-50) | Allowed. MIT-CMU joins the allowlist in [ADR 0014](../adr/0014-dependency-license-policy.md) and in `tools/license-check/check_licenses.py`. A-51 still holds: Pillow is for the cleaned copy of an uploaded image and for drawing eval pages, not for reading an image. The founder sent this in a pasted list and confirmed it as his own when asked | 2026-10-04 |
| A-53 | The tool that builds the Store package | Microsoft's `makeappx` is the default tool for the Windows Store MSIX package, under A-42. The founder also said he runs the Windows test hour himself, and that server, web and eval work goes on meanwhile. Sent in the same pasted list and confirmed as his own when asked | 2026-10-04 |

A-39 to A-50 were sent by the founder as one message on 2026-10-02, in the wording of a draft a second assistant had prepared for him; each row records what that message says and names what it leaves unanswered.
