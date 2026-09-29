# Implementation plan

Written: 2026-09-25. Last updated: 2026-09-29 (day 4).
Horizon: October 2026 to September 2027.
Basis: [../research/00-synthesis.md](../research/00-synthesis.md), [../architecture/system-design.md](../architecture/system-design.md), ADRs in [../adr/](../adr/).
Each milestone maps to a GitHub milestone of the same name; exit criteria are the definition of done.

## Strategy in one paragraph

Prove that people keep doing a daily follow-through ritual with Sakha before building the rest of the vision.
Learn by hand first (concierge), then ship the smallest loop that can retain users (brain dump, morning plan, evening check-in, weekly review, editable memory) on Android and a Windows widget, then charge, then expand surfaces, languages, connectors and voice.
The hard gates are retention, safety, and cost per user, not feature count.

## Status (2026-09-29, day 4)

| Milestone | State | Closed / total | Target | Notes |
|---|---|---|---|---|
| M0 Foundations | M0 code done; waiting on founder setup and legal | 7 / 16 | 2026-10-22 | Login (#15) and tracing (#17) are code-complete and need WorkOS and Logfire accounts; staging (#18) needs an AWS account |
| M1 Concierge and discovery | Not started | 0 / 5 | 2026-11-05 | Pilot consent drafted ([docs/legal](../legal/README.md)); pilot bot (#23) built and tested against a fake Telegram; live run needs a bot token, provider keys and counsel review |
| M2 Core loop (text) | API core loop, web app, consolidation, decider, deletion outbox, debug capture and Google Calendar built | 11 / 17 | unchanged | Done: onboarding (#27), rituals and reminders (#29), user safety (#34), agent safety (#35), conversation (#86), web app with end-to-end tests (#87), consolidation and compiled pages (#31), decider with Jev on trial (#36), WorkOS deletion outbox and webhook (#65), consented debug capture (#70), Google Calendar read (#33). Partly done: memory store (#30), dump extraction (#28, precision run needs keys), "What Sakha knows" (#32), design system (#38: tokens, contrast test and web components done; waveform and the Android and desktop clients to come), evals (#37: deterministic suites in the local gate and the live gate built; baseline waits for provider keys; trajectory replays can now use the calendar fake). Open: model-backed consolidation (#101) |
| M3-M7 | M3 started: the Expo app with sign-in, 18+, capture, Today with the calendar and "Delete what I said", What Sakha knows, the audit log and pages, notifications, onboarding, and share and the quick settings tile (#39, #41 part); a debug-build cold-start crash is open (#111, P2). M4 started: the desktop capture pill (#44: capture, sign-in, a changeable shortcut, start at login). M5 KPIs (#48) and cost reporting (#71, part) built | - | unchanged | M3 device runs need the Android toolchain; the app id and scheme are placeholders until #66 |

Day-by-day record: [progress-log.md](progress-log.md).

How we build (from 2026-09-28, [ADR 0023](../adr/0023-local-quality-gate-instead-of-hosted-ci.md)): no hosted CI.
Each change is a small, tested step: write it, run `tools/check.sh` (plus the `web`, `desktop` or `stack` stage when the change touches that area), commit to `main` with `Closes #N` or `Part of #N`, and push.
Anything that can only be checked on another platform (Windows, Android hardware) is recorded as unverified in the progress log.

Build queue while founder actions are pending, in order (each item ships in small tested steps):

1. Done 2026-09-28: desktop pill part two (#44), a changeable, saved shortcut and start at login.
2. Android app (#39), in steps: sign-in, 18+ and capture, then Today with the ritual cards and open items, the calendar card and deleting a capture, then What Sakha knows (all done 2026-09-28); first run on the emulator with a device-only sign-in bug fixed (2026-09-28), the audit log and compiled pages on Memory, and ritual and reminder notifications scheduled on the phone (2026-09-29); onboarding, and quick capture from outside the app (share to Sakha, a quick settings tile, part of #41) (2026-09-29); a debug-build cold-start crash is tracked in #111 (release builds clean in 84 starts); next the rest of #41 (home-screen widget, default assistant role); each step tested with jest-expo and a Metro bundle on this machine. Device runs use a local development build (Expo Go cannot return to the app's own sign-in scheme); the toolchain is installed in a folder on the Windows drive ([apps/mobile/README.md](../../apps/mobile/README.md)); store builds wait for the #66 identifiers.
3. Desktop voice (#45) with the waveform (#38): Rust audio against a local LiveKit server in Docker; live speech-to-text waits for provider keys.
4. Desktop installer and updates (#47): the updater with a development key; signing waits for Q-3.
The M0 exit gate (signed-in user, encrypted event, traced, crypto-shredded) passes in tests with a fake WorkOS and an in-memory trace exporter; it passes live once the accounts below exist.

Founder actions that now gate progress:

1. WorkOS project, keys and redirect URIs (#15), plus a webhook endpoint for `user.deleted` at `/v1/webhooks/workos` with its secret in `PA_SAKHA_WORKOS_WEBHOOK_SECRET` (#65); product domain and app ids (#66).
2. Logfire EU project and write token (#17); Logfire lists custom DPAs only on Enterprise, so ask sales which plan includes one ([12 section 5](../research/12-legal-drafting-facts.md)).
3. AWS account with a payment method for Mumbai staging and KMS (#18); ties to the dollar-card limit and #10.
4. Provider API keys for the live model smoke test and the eval gate, which is run by hand (#37); ZDR requests to Anthropic and OpenAI (#20); until then intimate turns fail closed. Also request TypeSafe Jev early access for the decider trial (#36).
5. Google Cloud project: an OAuth client (web) with the redirect URI `/v1/connectors/google/callback`, the `calendar.events.readonly` scope and brand verification, then `PA_SAKHA_GOOGLE_CLIENT_ID` and `PA_SAKHA_GOOGLE_CLIENT_SECRET`; unverified apps are capped at 100 users and Testing-mode refresh tokens expire after 7 days ([06 section 1.1](../research/06-connectors-and-data.md)) (#33).
6. Review the policy drafts in [docs/legal](../legal/README.md) (#21), then the concierge pilot (#22, #23).
7. Take the [counsel brief](../legal/counsel-brief-nepal.md) to a Kathmandu corporate and forex lawyer (#1); team and budget (#10); DeepSeek decision (#68).

## Timeline

```mermaid
gantt
  dateFormat YYYY-MM-DD
  title pa-sakha year one
  section Foundations
  M0 Foundations            :active, m0, 2026-09-25, 2026-10-22
  M1 Concierge and discovery:m1, 2026-10-01, 5w
  section Build
  M2 Core loop (text)       :active, m2, 2026-09-26, 2026-11-06
  M3 Android app            :m3, 2026-11-02, 6w
  M4 Windows widget         :m4, 2026-11-02, 6w
  section Market
  M5 Private beta           :m5, 2027-01-04, 6w
  M6 Public launch          :m6, after m5, 6w
  M7 Expansion              :m7, 2027-03-29, 26w
```

Dates are targets for a founder-led team; they move when a gate fails, not when a feature slips.
On 2026-09-28 M2 was dated from its real start (the API core loop and web app were built on days 2 and 3), and M3 and M4 moved two weeks earlier because both shells only need the API, the generated client and the design system, which exist; the private beta date does not move, since it is gated by the M1 retention signal, Google verification and counsel, not by the shells.

## M0 Foundations (4 weeks; started 2026-09-25)

Goal: a repository, platform and legal track that make everything after it cheap and safe.

- [x] Monorepo scaffold per [system design section 7](../architecture/system-design.md): Python (uv) and TypeScript (pnpm) workspaces, tool versions pinned with mise (#11, PR #61).
- [x] CI: lint, typecheck, tests, docs style, license scan (ADR 0014) (#12, PR #61); replaced on 2026-09-28 by the local gate `tools/check.sh` ([ADR 0023](../adr/0023-local-quality-gate-instead-of-hosted-ci.md)).
- [x] Postgres with pgvector locally (compose); migrations; row-level security on `user_id` (#13, PR #62). Staging database comes with #18.
- [x] Per-user envelope encryption and crypto-shred in the data layer (ADR 0009, ADR 0017) (#14, PR #62).
- [x] Auth server side: native broker, token verification, identities, devices, 18+ gate, deletion cutoff (ADR 0016, ADR 0019) (PR #67). Live WorkOS setup and client flows remain (#15).
- [x] Model registry, tier router, per-request metering, daily budgets, ZDR fail-closed routing, Decider (ADR 0004) (#16, PR #69).
- [x] Metadata-only tracing with an allowlist exporter, telemetry subject, `usage_daily` view (ADR 0020) (PR #72). Logfire EU account and dashboard remain (#17).
- [ ] Staging deploy in Mumbai (ADR 0013) after the latency measurement (#5, #18).
- [ ] Legal and company: engage Nepal FDI/forex counsel and a US AI-product attorney; choose entity path (#1); start Google OAuth brand verification (#19); apply for ZDR with LLM vendors (#20); draft privacy policy and ToS with the ADR 0017 backup window (#21).

Exit: a signed-in test user can create an event that is encrypted with their key, traced, and deleted by crypto-shred; the quality gate passes; legal track has a written plan.

## M1 Concierge and discovery (5 weeks, parallel with M0)

Goal: learn what people actually dump, when rituals work, and what language they use, before building.

- 30 interviews: 15 Nepal early-career and final-year students (18+), 15 from ADHD and executive-function communities (global English).
- Concierge test: 20-30 users run morning plan and evening check-in through a Telegram bot backed by the founder plus an LLM, for 3 weeks.
- No transcripts from the Telegram pilot (its bot terms forbid building datasets from bot data; A-15): SakhaMemBench v0 is synthetic, and real transcript donation comes later through our own app with its own consent.
- Pilot consent, crisis resources and privacy notice: [docs/legal/pilot-consent.md](../legal/pilot-consent.md) (draft, #21); intimate topics stay out of the pilot (A-14).
- SakhaMemBench v0: 20 synthetic year-long personas, question sets for recall, updates, temporal, abstention, sycophancy and injection ([evals/README.md](../../evals/README.md); built, runs in the local gate).
- Interview guide: [docs/product/interview-guide.md](../product/interview-guide.md) (#22).
- Nepali STT and TTS benchmark on founder recordings (harness built, [evals/README.md](../../evals/README.md); pilot recordings are excluded by Telegram's bot terms, A-15) (Deepgram Nova-3, ElevenLabs Scribe, Sarvam Saaras, Gemini; ElevenLabs v3, Gemini TTS, Azure `ne-NP`).

Exit: written insight doc; 3-week concierge retention measured; ranked jobs-to-be-done; STT/TTS shortlist per language; SakhaMemBench v0 runs in the local gate.

Gate: if fewer than 30% of concierge users are still doing rituals in week 3, revisit the ritual design before M2 scope is frozen.

## M2 Core loop, text (6 weeks)

Goal: the product works end to end in text on the web, with memory users can see and correct.

- Onboarding interview (6-8 questions, under 5 minutes, first plan within 24 hours).
- Brain dump to tasks, commitments, people and notes.
- Rituals as durable per-user workflows in local time: morning plan, evening check-in, weekly review; nudge budget.
- Memory v1 (ADR 0006): events, facts with provenance, entities, episodes, compiled pages, write gate, post-session extraction, nightly consolidation.
- "What Sakha knows" with sources, one-tap correct and delete, "why did you suggest that", export.
- Google Calendar read (sensitive scope) and built-in tasks.
- Safety baseline (ADR 0011): 18+ gate, AI disclosure, crisis protocol v1 in English, Nepali, Hindi, code-mixed.
- Agent safety baseline (ADR 0010): policy engine, tiers, audit log, even before any send tool exists.
- Regression evals: memory, tool trajectories, crisis, injection, cost budgets (local gate, plus the live gate by hand).

Exit: the founder and 10 internal testers use it daily for 2 weeks; extraction precision at or above 90% on SakhaMemBench; hallucinated memory rate at or below 1%; zero crisis-suite regressions.

## M3 Android app (6 weeks, parallel with M4)

- Expo app on the shared TypeScript core: rituals, capture, memory page, push.
- Dump mode voice through LiveKit with on-device VAD; live transcript and waveform.
- Home-screen widget, quick settings tile, default digital assistant role (long-press power opens Sakha).
- Ritual notifications at the user's own times (morning plan with its three priorities, evening check-in), inside quiet hours and the nudge budget; one-tap accept, done and later from the notification.
- Opt-in "Hello Sakha" via microphone foreground service with an honest battery notice and per-OEM battery guidance (after the wake word model exists).
- Play Console: organization account or early closed testing (12 testers for 14 days rule for personal accounts).

Exit: closed testing track live; Dump voice under $0.01 per minute; crash-free sessions at or above 99.5%.

## M4 Windows widget (6 weeks, parallel with M3)

- Tauri v2 + React floating pill, global hotkey, tray, always-on-top non-activating panel.
- The pill flow: hotkey, the pill expands with a waveform, speak or type, Enter sends, "Got it", the pill collapses; focus never leaves the user's app.
- Hotkey user-changeable; the default is picked by testing against common app and system shortcuts.
- Audio in Rust via the LiveKit Rust SDK; Dump mode; live transcript.
- Opt-in on-device wake word with a verifier; activation audit view.
- Auto-update channel; code signing path decided (foreign entity for Artifact Signing, CA OV certificate, or Microsoft Store MSIX).

Exit: signed installer on the beta channel; hotkey to listening under 300 ms; wake word under 0.5 false accepts per 24 hours on household audio.

## M5 Private beta (6 weeks)

- 100-300 users: Nepal lab cohort plus global English cohort (ADR 0002).
- Google OAuth verification complete (lifts the 100-user cap).
- Paywall infrastructure and pricing experiment (Plus $9.99, Pro $19.99; NPR and INR tiers staged).
- KPI instrumentation: Weekly Ritual Users, activation, D1/D7/D30, notification opt-out, memory corrections, COGS per user.
- Voice framework bake-off decided (ADR 0007); Talk mode prototype behind a flag.
- Privacy policy, ToS, DPAs, crisis protocol published.

Exit (go/no-go for launch): D30 at or above 20% of activated users; retained users complete 4+ rituals per week; blended COGS under $2 per active user per month; zero open P0 safety bugs.

## M6 Public launch (6 weeks)

- Billing live (merchant of record and Google Play; Nepal prepaid passes via eSewa/Khalti where possible).
- Talk mode for Pro, metered.
- Waitlist conversion, Product Hunt, creator videos, founder build-in-public.
- Support: AI-first help plus self-serve billing and refunds.

Exit: 1,000+ signups; trial-to-paid measured per cohort; refund rate under 5%; Sean Ellis survey at or above 40% "very disappointed" among users active 2+ weeks.

## M7 Expansion (months 7-12)

Each item starts only when its trigger is met.

| Item | Trigger |
|---|---|
| macOS widget | Windows widget retention at or above mobile retention |
| iOS app (App Intents, Action Button, Live Activity) | Global English cohort asks for it; paid conversion proven |
| Chrome extension (history and page context) | Users rank content suggestions in top 3 jobs |
| South Asia pricing and Nepali voice output | TTS benchmark passes; local payments working |
| Gmail read (CASA) | Email ranked a top job; budget approved |
| Microsoft Graph | 15%+ of beta users on Outlook |
| Career module (jobs, courses; Nepal job-board partnership) | Nepal cohort retention at or above global cohort |
| College and employer pilots (B2B2C) | First outcome report with measurable results |
| Distilled Decider or extractor | 50k weekly active users or Nepali quality gap |

Twelve-month targets: 20-30k MAU, 1,500-2,500 payers, $15-25k MRR, gross margin 60%+ ([08 section 9.5](../research/08-business-and-gtm.md)).

## Cross-cutting rules

- No stack choice is final until its ADR is Accepted.
- Every milestone closes with evals green and the cost dashboard reviewed.
- Every new data source or action needs a privacy impact note in its issue.
- Bugs are reproduced end to end, as close to the real user trigger as possible, before fixing.
