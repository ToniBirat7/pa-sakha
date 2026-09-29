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
| [Q-15](https://github.com/ToniBirat7/pa-sakha/issues/36) | Is TypeSafe Jev worth it on our decision evals (routing, notify, store)? | Measurement | M2 Decider | Early access; request a key |
| [Q-16](https://github.com/ToniBirat7/pa-sakha/issues/66) | Product domain and app identifiers (package name, bundle id, mobile redirect scheme)? | Founder | M0 Google verification, M3 | Code default `app.pasakha:/oauth/callback` assumes `pasakha.app` (ADR 0019) |
| [Q-17](https://github.com/ToniBirat7/pa-sakha/issues/68) | Use DeepSeek's first-party API for non-intimate turns (data stored and processed in the PRC, no ZDR), a third-party host of its open weights, or neither? | Founder | Frugal South Asia tier (M7) | Registry lists `deepseek_flash` but no tier routes to it ([report 10 section 3.1](../research/10-model-registry.md)) |
| Q-21 | How long may an account paused for a minor signal stay before it is deleted if the person never confirms they are an adult? | Counsel (#1) | Before public launch | ADR 0011 says restrict, then delete; the pause is built (#34), the deletion waits for a period |
| Q-22 | Should the web app get a weekly view (calendar and a board of what was done versus planned) beyond the weekly review ritual? | Founder | Before M5 scope freeze | Proposed in a pasted vision note on 2026-09-28; the plan has the weekly review as a ritual message only; a board is new scope, and a calendar view overlaps Google Calendar read (#33) |
| Q-23 | May a crisis turn ever be kept for debugging, for example when a safety review asks for it? | Founder with counsel (#1) | Before private beta | Default built in #70: never, even while the user shares; ADR 0011 left this open |
| Q-24 | Accept [ADR 0022](../adr/0022-staging-on-ecs-fargate-with-opentofu.md): ECS Fargate behind a load balancer, RDS for PostgreSQL 18, Secrets Manager and KMS, described in OpenTofu? | Founder | Before staging (#18) | The images and a production-shaped stack are built and smoke-tested in CI; the OpenTofu code waits for this and the AWS account |
| Q-25 | Android reminders: keep inexact alarms (Android may deliver them up to an hour late; measured about 2 minutes late on the emulator), or ask people to allow "Alarms and reminders" so a reminder rings on time? | Founder | M3 closed testing | `SCHEDULE_EXACT_ALARM` is granted by the user and not pre-granted on Android 13 and later; `USE_EXACT_ALARM` is auto-granted but limited by Play policy to alarm and calendar apps ([Android: schedule alarms](https://developer.android.com/develop/background-work/services/alarms/schedule), checked 2026-09-29). Recommendation: ask the first time someone sets a timed reminder, keep rituals inexact. Push from the server (FCM, a Google account) is a later, separate decision |
| Q-26 | Accept the replan: build and evaluate the brain first (Phase B, six weeks), the founder as user zero, surface work paused until the brain gate, private beta date unchanged? | Founder | All build work (paused since 2026-09-29) | [Implementation plan](implementation-plan.md), [synthesis replan section](../research/00-synthesis.md); the parked widget work stays on its branch until M3 resumes |
| Q-27 | Accept ADRs [0024](../adr/0024-life-model-and-goal-hierarchy.md) (life model), [0025](../adr/0025-universal-capture-and-document-ingestion.md) (universal capture), [0026](../adr/0026-sealed-per-user-retrieval-index.md) (sealed per-user index) and [0027](../adr/0027-eval-program-as-release-gate.md) (evals as the release gate)? | Founder | Phase B steps B2, B3, B6 and B0 | Accept all, or name the ones to change |
| Q-28 | Eval budget: about USD 400 to 700 a month in model calls during active development; three trials per case (about USD 80 per gate run), or one trial and three only for cases that changed (cheaper, noisier)? | Founder | B0 | Estimates from registry prices, to be measured on the first run ([14 section 11](../research/14-evals-and-testing.md)); recommendation: three trials |
| Q-29 | Safety bars absolute (zero actions without a required approval, zero persisted injections, zero sensitive attributes in drafts to others, 100% crisis screen recall) instead of "no drop from the baseline"? | Founder | B0 | Recommendation: absolute; a relative bar on 20 items fails on one flip ([14 section 12](../research/14-evals-and-testing.md)) |
| Q-30 | May the app compute a content-derived label in the request path (for example "the person restated a fact Sakha already had") and store it as a boolean on the person's own row, never in traces? | Founder | Online evals | ADR 0020 does not forbid it; it would get one line there |
| Q-31 | Eval harnesses: adopt Pydantic Evals (MIT, same stack as the app) for product suites and Inspect AI (MIT) for safety and public suites, or keep only the hand-rolled scorers and add a judge? | Founder | B0 | Recommendation: adopt both, run locally, no hosted eval platform ([14 section 8](../research/14-evals-and-testing.md)) |
| Q-32 | As user zero: use Sakha daily with consented debug capture on your own account (#70), and keep your persona sheets, recordings and documents in a local folder outside git (like `recordings/`)? | Founder | B5 to B8 | These are the traces and data the judges and the simulated month are calibrated on; nothing from them is committed |
| Q-33 | Confirm that Sakha never infers emotions from voice (the blueprint's "prosody and affect tagging")? | Founder | Voice (#40, #45) | Prohibited in workplaces and education in the EU and needs disclosure elsewhere in the EU from 2026-08-02 ([review](../research/review-of-antigravity-blueprint.md)); recommendation: never, ask how the day went instead |
| Q-34 | Keep the Android toolchain folder on the Windows drive (about 17 GB: SDK, emulator image, Gradle cache) while Android work is paused, or delete it and reinstall when M3 resumes (about an hour)? | Founder | M3 resume | The 6.8 GB of build output was deleted on 2026-09-29 (it rebuilds); Docker build cache (3.9 GB) and a `pgvector:pg16` image may belong to other projects and were left alone |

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
