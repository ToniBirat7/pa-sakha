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
| [Q-10](https://github.com/ToniBirat7/pa-sakha/issues/9) | Who is on the clinical advisory board (at least one psychologist from Nepal or India)? | Founder | Emotional-support features | ADR 0011 |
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
