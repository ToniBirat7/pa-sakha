# 51. The way to real users: what stands between the laptop and a closed beta

Asked 2026-11-07 by the founder: "We're not building ASS project, i want it to reach real world users. So research, plan and continue in that direction".
This report says what a first closed beta of 10 to 50 people in Nepal needs, from the repository as it stands at fbc828f and from the providers' and Nepal's own texts.
Every external fact was checked on 2026-11-07; a line marked "unconfirmed" comes from a secondary source only.
The plan it leads to is the [replan of 2026-11-07](../plan/replan-2026-11-07.md); the decision is proposed in [ADR 0039](../adr/0039-a-closed-beta-on-one-host-and-paid-routes.md).

## 1. The short answer

Sakha today is a single-person system: it runs on the founder's laptop behind `tailscale serve`, signs in with `auth_mode=dev` (whoever reaches it is the founder), and calls models on free Gemini keys that train on what they get.
Three things have to change before a stranger can use it, and only the third is mostly the founder's:

1. Another person's life may not go to Gemini's free tier.
   Google's terms for it say "Do not submit sensitive, confidential, or personal information to the Unpaid Services", and human reviewers may read what it gets ([Gemini API Additional Terms](https://aistudio.google.com/docs/terms), effective 2026-03-23).
   The founder chose that for themselves (A-92, A-97); nobody else has.
   So a beta user's turns, memory, plans and speech go only to endpoints that do not train: paid Gemini (no training, logs kept 7 to 55 days by the project's choice) and Groq (no training, zero retention as a setting).
2. It has to run somewhere that is not the laptop, with real sign-in and an invite gate.
3. Accounts and money: a card Google Cloud billing accepts, a host, a domain, WorkOS, Google's OAuth client, and Play's internal testing track.

Nepal's law asks less than the drafts assumed: informed consent before collecting (Privacy Act 2075 s.23), no use beyond it (s.26), and nothing about registration, a regulator, breach notice or data stored abroad (section 6).

## 2. What the repository lacks (inventory of 2026-11-07)

| Area | Missing | Who |
|---|---|---|
| Hosting | `infra/tofu` (AWS, about USD 143 a month) never applied; staging and production refuse to start without an S3 bucket, a KMS key and a cookie secret (`blobs.py`, `keys.py`, `settings.py`) | founder for an account; code for a smaller shape |
| Sign-in | WorkOS not live; the first sign-in creates an account for anyone (`routes/auth.py`); the dev sign-in is one subject for everyone | founder for WorkOS; code for the gate |
| Routing | the router lets the founder's decisions (`allowed_by`) open the free keys for every user (`llm/router.py`); Talk is on by default with no server gate though A-99 says nobody else before Q-76 | code |
| Spend | a per-user cap of 300,000 tokens a day, larger than a Groq organisation's day, and no cap across users | code |
| Limits | three turns, three sockets and two Talk sessions a person, counted in each process's memory | code (fine on one process) |
| Phone | release builds signed with the debug key, version 0.0.0, the API address baked in as the laptop's tailnet name | founder for an upload key; code for the build |
| Legal | the privacy policy and terms are drafts with placeholders; the policy's provider table omits Groq, Cerebras, NVIDIA, Mistral, Azure Speech and Pushover; no link to either from the apps; no terms acceptance in onboarding | code for drafts and links; founder for the operator's name and contact |
| Operations | no monitoring account, backups by hand into a folder beside the repo, no support or feedback channel in the apps | both |
| Product | the interface is English only; Google Calendar needs Google's verification beyond 100 users | code; founder |

## 3. Models for other people

### 3.1 What the free tier allows

- It may serve an app's users; the only region rule is that users in the EEA, Switzerland and the UK must be on paid services, and users must be 18 or older ([terms](https://aistudio.google.com/docs/terms)).
- It trains on prompts and answers and lets human reviewers read them, and it asks for no personal information (same page).
- Limits are per project, not per key ([rate limits](https://aistudio.google.com/docs/rate-limits)), and the Google APIs Terms section 2(d) say "You agree to, and will not attempt to circumvent, such limitations documented with each API" ([Google APIs Terms](https://developers.google.com/terms)).
  No clause names many projects; that 42 projects used in rotation could be read as circumventing the limits is this report's reading, not a ruling, and it is a reason not to build a business on them.

### 3.2 Paid Gemini

- Tier 1 needs only an active billing account on the project ([rate limits](https://aistudio.google.com/docs/rate-limits)); Nepal is a supported region ([available regions](https://aistudio.google.com/docs/available-regions)).
- Google Cloud billing takes Visa and Mastercard debit cards but not prepaid cards nor debit cards that need two-factor authentication for each charge, and checks that the bank allows recurring charges ([payment methods](https://docs.cloud.google.com/billing/docs/how-to/payment-methods)); whether a Nepali dollar card passes is not published.
- Paid requests are not used for training; logs are kept 55 days by default and can be set to 7, 14 or 28 ([logs policy](https://aistudio.google.com/docs/logs-policy)).
- Prices per million tokens ([pricing](https://aistudio.google.com/docs/pricing)): 3.5 Flash-Lite USD 0.30 in and 2.50 out, 3.1 Flash-Lite 0.25 and 1.50, 2.5 Flash-Lite 0.10 and 0.40; 3.6 and 3.8 Flash 0.75 and 3.75 until 2026-12-31, then double.

### 3.3 Groq

- The services agreement lets a customer make the services "available to End Users through your Customer Applications", Groq may not train on inputs or outputs, and liability for free services is capped at USD 5,000 ([services agreement](https://console.groq.com/docs/legal/services-agreement), modified 2026-06-22).
- Nothing is kept by default but abuse and reliability logs of up to 30 days; zero retention is a switch in Data Controls ([your data](https://console.groq.com/docs/your-data)).
- Limits are per organisation (30 a minute, 1,000 a day, 8,000 tokens a minute and 200,000 a day for the models Sakha uses, [rate limits](https://console.groq.com/docs/rate-limits); that these are the free plan's figures is unconfirmed), so a second key adds nothing.
  200,000 tokens is about 30 chat requests: enough for intimate turns of a few people, not 50.

### 3.4 What a beta person costs

Assumptions (report 45's request size, not measured on strangers): an active person sends 15 turns a day at two requests of about 6,300 tokens in and 150 out, four sittings are read into memory (4,000 in, 300 out each) and one morning plan is made (8,000 in, 400 out): about 213,000 tokens in and 6,100 out a day, before any cache discount.

| Model (paid) | A day | Thirty days | 10 people | 50 people |
|---|---|---|---|---|
| 3.1 Flash-Lite | USD 0.062 | USD 1.87 | USD 19 | USD 94 |
| 3.5 Flash-Lite | USD 0.079 | USD 2.37 | USD 24 | USD 118 |
| 2.5 Flash-Lite | USD 0.024 | USD 0.71 | USD 7 | USD 36 |

These are heavy users; most beta users will use less.
Against Q-12's USD 500 a year on the dollar card, 3.1 Flash-Lite carries about ten heavy users or twenty ordinary ones with hosting on top, which is the size of a first closed beta; more needs revenue or funding (Q-12).
Speech for beta users goes to Groq's Whisper (no training) and the phone's own voice; paid Gemini speech is priced separately and not counted here.
Talk (the Live front) runs only on free keys today, so it stays the founder's until Q-76 or a paid Live route.

## 4. Where it runs

| Option | What it gives | Catch |
|---|---|---|
| Oracle Cloud Always Free, Ampere A1 | 2 OCPU and 12 GB (cut from 4 and 24 in 2026), free | an instance idle under 20% CPU, network and memory for 7 days may be reclaimed; capacity errors are common; no prepaid or virtual cards ([Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), [FAQ](https://www.oracle.com/cloud/free/faq/)) |
| DigitalOcean droplet, Bangalore or Singapore | USD 12 a month for 2 GB, USD 24 for 4 GB | paid by card ([pricing](https://www.digitalocean.com/pricing/droplets)) |
| Hetzner, Singapore | cheaper per GB | prices conflict between sources (unconfirmed) |
| Managed free Postgres (Supabase, Neon) | no server to run | 500 MB to 1 GB, pauses when idle, Supabase without Postgres 18 (unconfirmed), and Sakha needs its own roles, forced RLS, `SECURITY DEFINER` functions and DBOS's schema |
| AWS as `infra/tofu` | the production shape of ADR 0022 | about USD 143 a month fixed |

Latency from Kathmandu is about 28 to 65 ms to Mumbai and 80 to 120 ms to Singapore (unconfirmed, [cloudnepal speed test](https://cloudnepal.net/vps-speed-test-2026)); model calls dominate a turn either way.
For a closed beta the right shape is one VM in India running what the laptop runs (Postgres 18 with pgvector, the API, a TLS proxy), with sealed blobs on its disk, a root key in a file only the service reads, and a nightly backup copied off the machine: ADR 0022's AWS shape stays for production.

## 5. Sign-in and the phone

- WorkOS AuthKit is free up to one million monthly users ([pricing](https://workos.com/pricing)); production Google sign-in needs the founder's own Google OAuth client, since WorkOS's shared one works only in staging ([Google OAuth](https://workos.com/docs/integrations/google-oauth)).
- Asking Google only for `openid`, `email` and `profile` needs no verification; Calendar's scopes need it past 100 users ([OAuth production readiness](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview)), so the calendar stays off for beta users until it is verified.
- Play: a new personal account pays USD 25 by a card that is not prepaid, and Nepal allows a developer account but no merchant account, so the app is free ([supported locations](https://support.google.com/googleplay/android-developer/answer/9306917)).
- Internal testing takes up to 100 testers, a build is "available immediately", and it "might not be subject to standard Play policy or security reviews" ([internal testing](https://support.google.com/googleplay/android-developer/answer/9845334)); production needs a closed test with at least 12 testers opted in for 14 days first ([new personal accounts](https://support.google.com/googleplay/android-developer/answer/14151465)).
- A generative AI app must let people report offensive output in the app ([AI-generated content](https://support.google.com/googleplay/android-developer/answer/13985936)); Sakha's report button is built on the server (A-87), so the phone's button has to ship with the beta.
- Without Play, Firebase App Distribution is free for up to 500 testers ([Firebase pricing](https://firebase.google.com/pricing)), and an APK installed by hand stays possible in Nepal until Android's developer verification goes global in 2027 ([developer verification](https://developer.android.com/developer-verification)).

## 6. Nepal's law for a beta

Read from the Law Commission's English text of the Individual Privacy Act 2075 ([ADB copy](https://lpr.adb.org/sites/default/files/resource/%5Bnid%5D/nepal-the-privacy-act-2075-2018-english.pdf)):
- s.23: personal data may be collected only with consent, after the person is fully told the purpose, and the notice covers what is collected, why, how, for how long and how it is protected.
- s.26: no use or disclosure beyond the consent.
- s.19(3): no recording of a conversation between two or more people without their consent; Sakha never stores audio, and Talk hears only the person.
- s.27 lists sensitive data (caste, origin, politics, religion, health, sexual life, property); its ban binds public bodies only.
- s.29: up to three years or NPR 30,000 or both; s.33: a guardian's consent under 18, which Sakha's 18+ gate avoids.
- No regulator, registration, breach notice or rule on data stored abroad; the Regulation 2077 adds none (unconfirmed; [Regulation](https://lawcommission.gov.np/content/12982/12982-personal-privacy-regulation-2/)).
- The Social Media Bill was withdrawn in February 2026 ([Kathmandu Post](https://kathmandupost.com/national/2026/02/07/government-moves-to-withdraw-social-media-bill)) and the IT and Cyber Security Bill is not law; neither reaches this app on this report's reading.

So the beta's legal floor is a plain notice and consent in onboarding that names what goes where, the policy published with the founder named as operator, and the in-app means to see, delete and export; counsel's review (A-92's condition) and an entity (Q-1) matter for the paid launch more than for ten invited people, which is the founder's call.

## 7. What follows

The [replan of 2026-11-07](../plan/replan-2026-11-07.md) orders the work in five lanes: routes that keep other people off the free keys, a gate and a budget, one host, a phone build for testers, and the notice; the founder's part is listed there as Q-80 to Q-83.
