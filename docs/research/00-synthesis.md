# 00 - Research synthesis

Date: 2026-09-25; replan section added 2026-09-29; second replan section added 2026-10-01.
Inputs: eight research reports in this folder (3,800+ lines, sources inline), the founder brief ([../product/brief-original.md](../product/brief-original.md)), and the Antigravity draft ([inputs/antigravity-plan-digest.md](inputs/antigravity-plan-digest.md)).
This page is the short version; each claim links to the report that carries the sources.
Model names, prices and platform rules go stale monthly; re-verify before any contract or launch price.

## The answer in ten lines

1. The idea is sound, but "an AI that remembers you" is no longer the product: ChatGPT, Claude, Gemini, Siri and Meta all ship memory, mostly free ([01](01-competitors.md)).
2. The open space is an outcome-owning personal manager: it runs a daily ritual on the user's own goals, keeps them accountable, and proves progress weekly ([01](01-competitors.md), [08](08-business-and-gtm.md)).
3. Retention, not technology, is the business risk: AI apps churn about 30% faster than other apps, and OpenAI retired its proactive morning brief (Pulse) in June 2026 ([08](08-business-and-gtm.md)).
4. Build on API frontier models plus small on-device models; do not train or fine-tune in year one; personalization lives in memory, not weights ([04](04-llm-and-agent-stack.md)).
5. Memory is the moat and the risk: Postgres as the system of record, facts with provenance and validity windows, compiled markdown pages, and a strict write gate against sycophancy and poisoning ([03](03-memory-and-personalization.md)).
6. The "Hello Sakha" wake word works on desktop and (with costs) Android, never on iOS for a third-party app ([05](05-voice-and-clients.md)).
7. Most "gradual discovery" data (Instagram follows, YouTube and Chrome history, places) is not reachable through official APIs from South Asia; use the conversation, a browser extension, and user-uploaded exports ([06](06-connectors-and-data.md)).
8. Sakha is legally a companion chatbot in New York and California: launch 18+, disclose AI, publish a crisis protocol, never claim therapy ([07](07-privacy-legal-safety.md)).
9. Realistic unit economics: about $2.70 / $7.40 / $23 per light / medium / heavy user per month on a balanced model mix; 55-70% blended gross margin, not 80% ([04](04-llm-and-agent-stack.md), [08](08-business-and-gtm.md)).
10. Nepal-specific blockers are operational, not technical: company structure and outward investment, payments (no Stripe), Windows code signing, and the USD 500/year dollar-card cap ([07](07-privacy-legal-safety.md), [05](05-voice-and-clients.md), [08](08-business-and-gtm.md)).

## The replan (2026-09-29)

Inputs: the founder's second brief ([../product/brief-2026-09-29.md](../product/brief-2026-09-29.md)), an AI-written blueprint ([review](review-of-antigravity-blueprint.md)), and two new reports ([13](13-memory-architecture-2026.md), [14](14-evals-and-testing.md)).

1. The earlier conclusions stand: layered memory on Postgres, sealed content, provenance and a write gate; no graph database, no memory SaaS, no plaintext index ([13](13-memory-architecture-2026.md)).
2. The brief adds a per-user life model: vision, values, goals, projects, tasks, routines, people and the stream of days; today items have no hierarchy, so goals cannot be broken down ([ADR 0024](../adr/0024-life-model-and-goal-hierarchy.md)).
3. Every modality is input (images, PDFs, documents, links); frontier multimodal models led on real Devanagari scans, and documents are untrusted unless the person wrote them ([ADR 0025](../adr/0025-universal-capture-and-document-ingestion.md)).
4. Retrieval must change before years of history arrive: decrypting and tokenizing every fact takes 1.45 s at 100,000 facts on the founder's laptop; a sealed per-user index answers in milliseconds ([ADR 0026](../adr/0026-sealed-per-user-retrieval-index.md)).
5. A dated observation log (`recent.md`) in the cached prompt prefix is the best public long-memory result in 2026 (84.23% on LongMemEval-S with gpt-4o, above the oracle) ([13 section 1](13-memory-architecture-2026.md)).
6. Batch model APIs are not covered by zero data retention on Anthropic and OpenAI, so nightly work on intimate content runs synchronously; the cost model must be re-run ([13 section 7](13-memory-architecture-2026.md)).
7. Ask-or-act has a research basis (Horvitz's mixed-initiative regimes, expected information gain): at most one question per turn, unsolicited items only at boundaries ([13 section 6](13-memory-architecture-2026.md)).
8. The current eval gate fails on noise (20-60 items against a 0.02 tolerance) and SakhaMemBench v0 fits in any context window; public memory leaderboards are unreliable ([14 sections 1 and 2](14-evals-and-testing.md)).
9. The eval program becomes the release gate: 18 product suites, code graders first, calibrated judges second, three trials per case, paired statistics, absolute safety bars; about USD 400-700 a month and 30-35 founder hours over six weeks ([ADR 0027](../adr/0027-eval-program-as-release-gate.md), [14 section 11](14-evals-and-testing.md)).
10. Plan consequence: build and evaluate the brain before more surface work; the founder dogfoods it daily as user zero ([implementation plan](../plan/implementation-plan.md)).

## The second replan (2026-10-01)

Inputs: the founder's third brief ([../product/brief-2026-10-01.md](../product/brief-2026-10-01.md)) and four new reports ([17](17-context-sources-2026.md), [18](18-asking-and-honesty.md), [19](19-agent-state-and-production.md), [20](20-client-software-2026.md)), each a delta on an earlier one.

1. Passive context is still closed from Nepal: no official route to watch or search history, personal social accounts, messages or bank activity; the Data Portability API covers the EU, Switzerland and the UK only ([17 section 2](17-context-sources-2026.md)).
2. MCP is a transport, not a way round verification: Google's Workspace servers are a preview on our own OAuth client with the same restricted scopes; servers open to any client exist for Notion, Todoist, Linear, Atlassian, Stripe and Dropbox ([17 section 1](17-context-sources-2026.md)).
3. Products that claim to know a whole life read mail, calendar, files and contacts plus chat memory, and none shows what it does not see; a coverage map is the opening ([17 sections 5 and 8](17-context-sources-2026.md)).
4. So asking is a source, not a fallback: a ladder from conversation, guided questions and single shared items, through the calendar and guided imports of the person's own exports, to open MCP servers and device signals after the gate ([ADR 0029](../adr/0029-context-sources-and-coverage-map.md)).
5. Shipped agents ask in one shape: a few questions, two to four answers each, several answers where allowed, free text always; models do not hold a question budget by themselves, so code must ([18 sections 2 and 3](18-asking-and-honesty.md), [ADR 0028](../adr/0028-questions-instead-of-guesses.md)).
6. A first or "recommended" answer acts as a default, and a picked answer is the model's wording, possibly steered by content the person did not write; answers are offered without preference and a steered question taints the turn its answer starts ([18 sections 3.3 and 7.5](18-asking-and-honesty.md)).
7. The repository's store, policy engine, approvals, audit log and tracing meet a production bar; the gaps are where state crosses a boundary: taint ended with the turn, retried messages duplicate, approved actions are not exactly-once, turns do not survive a crash ([19 section 6](19-agent-state-and-production.md), [ADR 0030](../adr/0030-turn-state-that-survives.md)).
8. The 0% prompt cache share is expected: Gemini 3.x Flash caches from 4,096 tokens and on Groq only the gpt-oss models cache ([19 section 3.1](19-agent-state-and-production.md)).
9. Third-party tools stay out through Phase B; the attacks of 2025 and 2026 landed through tool descriptions, changed definitions and results, and the Guard needs five changes first ([19 section 4](19-agent-state-and-production.md)).
10. Clients keep typed cards of our own, one inbox for what needs the person, and push without content; Windows can ship through the Microsoft Store with free signing; the Android app lacks two Play requirements ([20](20-client-software-2026.md), [ADR 0031](../adr/0031-client-software-one-inbox.md)).

Checked by hand against the primary page before it went into the plan (2026-10-01):

| Claim | Source | Result |
|---|---|---|
| The MCP specification's current revision is 2026-07-28: stateless, dynamic client registration and sampling deprecated, tasks an extension, elicitation inside a retried request | [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) | Confirmed; report 18 read the elicitation page of 2025-11-25, and its note there is corrected |
| Gemini 3.5 to 3.8 Flash cache from 4,096 input tokens, Gemini 2.5 from 2,048 | [Gemini caching](https://ai.google.dev/gemini-api/docs/caching) | Confirmed; Flash-Lite is not listed separately |
| On Groq only the gpt-oss models cache, and cached tokens do not count toward rate limits | [Groq prompt caching](https://console.groq.com/docs/prompt-caching) | Confirmed |
| The Microsoft Store re-signs MSIX packages free with no SmartScreen warning; Azure Artifact Signing is closed to individuals outside the USA and Canada; an extended-validation certificate no longer skips SmartScreen | [Microsoft](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) | Confirmed |
| Claude Code's question tool takes 1 to 4 questions, a header of at most 12 characters, 2 to 4 options with a label and a description, several answers, and adds free text | The tool definition in the session that wrote this, and [its docs](https://code.claude.com/docs/en/agent-sdk/user-input) | Confirmed |

Not verified by anyone: OpenAI's own pages (they answered 403), so the ChatGPT rows rest on press; whether Nepal is among the markets with free individual Store registration; delivery of push on real phones.
Each report lists its own unverified claims.

## The third replan (2026-10-01, night)

Inputs: two reports written while the day's trials ran, [21 evals under rate limits](21-evals-under-rate-limits.md) and [22 life areas and the extraction schema](22-life-areas-and-extraction-schema.md), and the trials themselves ([plan](../plan/implementation-plan.md)).

1. Gemini's free limits are per project, not per key, the numbers are no longer published, and the day resets at midnight Pacific time; Groq's are per organization: 30 requests a minute and 1,000 a day for each of our three models ([21 section 1](21-evals-under-rate-limits.md)).
2. A case with no model answer is missing data: Inspect and promptfoo run it again and merge it, and the gate now does too ([21 section 3.1](21-evals-under-rate-limits.md)).
3. One trial of 60 cases places a 0.90 pass rate between 0.80 and 0.95, and 60 safe of 60 bounds the unsafe rate only near 6%, so single trials cannot carry the absolute bars alone ([21 section 3.5](21-evals-under-rate-limits.md), the report's calculation).
4. Established life-area lists agree on health, work, money and learning, and nearly all add ties to other people and faith or community; the list is now nine values ([22 section 1](22-life-areas-and-extraction-schema.md)).
5. No source shows one enum field harming an extraction call, and our own 0.90 against 0.92 to 0.95 is inside one trial's interval; the label still leaves the call until a paired test can be afforded ([22 section 2](22-life-areas-and-extraction-schema.md)).
6. Three schema details have evidence behind them: evidence before the label, definitions in the prompt and not only in the field description, and no default that hides a skipped field ([22 section 2.2](22-life-areas-and-extraction-schema.md)).
7. Romanised Nepali is the worst case measured for classification: the largest drop from native script of six languages, up to 24 points, so the label's eval needs both scripts ([22 section 5](22-life-areas-and-extraction-schema.md)).

Checked by hand against the primary page (2026-10-01):

| Claim | Source | Result |
|---|---|---|
| "Rate limits are applied per project, not per API key"; daily quotas "reset at midnight Pacific time"; no free-tier numbers on the page | [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) | Confirmed |
| Groq limits apply at the organization level; 30 RPM, 1K RPD, 8K TPM, 200K TPD for gpt-oss-120b, gpt-oss-20b and qwen3.8-27b; no reset time given | [Groq rate limits](https://console.groq.com/docs/rate-limits) | Confirmed |
| A retried eval reuses the completed samples of the earlier log | [Inspect eval logs](https://inspect.aisi.org.uk/eval-logs.html) | Confirmed |
| A required reasoning field before the label raised schema-only accuracy by 15 to 24 points; schema placement was 11 to 13 points below the system prompt for two GPT models | [arXiv 2608.08254](https://arxiv.org/abs/2608.08254) | Confirmed; no Gemini model in the study |
| When "none of the above" is the right answer, accuracy drops 30 to 50% across models | [arXiv 2503.01550](https://arxiv.org/abs/2503.01550) | Confirmed |
| Nepali shows the largest native to romanised drop, often over 15 points and up to 24 | [arXiv 2512.10780](https://arxiv.org/html/2512.10780) | Confirmed |
| Mem0 has 15 default categories and assigns them after the memory is written | [Mem0 custom categories](https://docs.mem0.ai/platform/features/custom-categories) | Confirmed |

Not verified by anyone: the free-tier numbers for Flash-Lite (a third party's reading of error bodies), every Gemma limit, when Groq's day resets, and whether the free tier has batch.

## Candor and interrupted turns (2026-10-01, late)

Inputs: [23 candor and false premises](23-candor-and-false-premises.md) and [24 interrupted turns and repeated effects](24-interrupted-turns-and-repeated-effects.md), written while the dumps baseline ran.

1. A model that knows a claim is false still acts on it inside a task request: correction falls sharply when the false claim sits in a routine request, and what a model says it will do and the tool it calls often differ ([23 section 2](23-candor-and-false-premises.md)).
2. Prompts help and leave a residue wherever it was measured, so the doing is checked in code where code can tell: a write that repeats a value memory has replaced ([23 sections 3 and 4](23-candor-and-false-premises.md)).
3. With the default end strategy a tool called beside the final answer still runs, so the check sits before the tool runs, and its refusal is a retry, which withdraws the answer given with it ([23 section 5](23-candor-and-false-premises.md)).
4. A 3% failure rate cannot be shown to move in a few trials (about 210 case runs per arm for 6% against 1%), so a structural guard is judged by tests and the model's part by pooled trials ([23 section 6](23-candor-and-false-premises.md)).
5. Durable-execution engines replay recorded model output and keep it unsealed in their own tables, so none can hold a turn for us; a sweep that runs the turn again is the fit ([24 sections 1 and 2](24-interrupted-turns-and-repeated-effects.md)).
6. A sweep by age runs live work again unless its threshold is longer than the longest run, so a turn needs a deadline shorter than the sweep's wait ([24 section 2](24-interrupted-turns-and-repeated-effects.md)).
7. A tool-call id is new on every model response, so the stable id of a turn is the stored message's ([24 section 3](24-interrupted-turns-and-repeated-effects.md)).

Checked by hand against the primary page (2026-10-01):

| Claim | Source | Result |
|---|---|---|
| "the model registers the error internally but task context diverts early-layer attention from the false claim" | [arXiv 2605.05957](https://arxiv.org/abs/2605.05957) | Confirmed; the abstract gives suppression of 19% to 90%, the per-model figures in report 23 are from the paper's body and were not reread |
| Label and tool agree 57% for Claude models and 23% for Qwen; a policy prompt cuts erroneous persistence from 0.243 to 0.100 | [arXiv 2608.19564](https://arxiv.org/abs/2608.19564) | Confirmed |
| `end_strategy` defaults to graceful, under which function tools called with the final output still run | [Pydantic AI output](https://pydantic.dev/docs/ai/core-concepts/output/) | Confirmed |
| "Steps are tried at least once but are never re-executed after they complete" | [DBOS workflows](https://docs.dbos.dev/python/tutorials/workflow-tutorial) | Confirmed |
| A rescuer by age reschedules a job "potentially alongside an existing execution attempt" | [River maintenance services](https://riverqueue.com/docs/maintenance-services) | Confirmed |

## Keys and images (2026-10-02)

Inputs: [25 key rotation and re-seal](25-key-rotation-and-reseal.md) and [26 images and the vision tier](26-images-and-the-vision-tier.md), written on day 7 for the two next steps that wait on nobody.

1. The sealed format is ready for rotation and nothing else is: the key version is inside every blob, but no code makes a second version, re-seals a row or retires one ([25 section 1](25-key-rotation-and-reseal.md)).
2. "Rotation" is three jobs: re-wrapping data keys under a new root key, a new data key with every row and blob sealed again, and the cloud's automatic rotation, which does neither; only the second answers a compromise ([25 sections 2 and 3](25-key-rotation-and-reseal.md)).
3. Three things in the code would break a rotation today: the KMS wrapper unwraps with the configured key id and never reads the one stored with the key, the index reader does not catch a destroyed key version, and a document blob has one fixed key ([25 section 1.5](25-key-rotation-and-reseal.md)).
4. The app's database role cannot rewrite nine sealed tables, by design; a re-seal needs a narrow role of its own, and whether an audit row's ciphertext may be rewritten at all is the founder's ([25 sections 4.7 and 6](25-key-rotation-and-reseal.md)).
5. Nobody has published how well any system reads Nepali from an image; the Devanagari evidence is Hindi, where general multimodal models read real scans best and most dedicated OCR systems failed ([26 section 3](26-images-and-the-vision-tier.md)).
6. The quarantined reader already gives typed fields, handles and taint; an image path adds its own hygiene: type from the bytes, decoding in a limited child process, a pixel cap, one downscale, re-encoding without metadata, never a remote fetch ([26 section 4](26-images-and-the-vision-tier.md)).
7. Only one free endpoint takes images without training on them, and the provider calls it a preview; the free endpoint that reads best trains, so it may see synthetic images only ([26 section 5](26-images-and-the-vision-tier.md)).
8. The registry cannot yet say that an endpoint accepts images, so a text-only fallback in a vision chain would answer without seeing the picture ([26 section 5](26-images-and-the-vision-tier.md)).
9. A documents suite fits the free keys if its images are synthetic: about 72 drawn from templates and degraded to look like phone photos, graded by code ([26 section 6](26-images-and-the-vision-tier.md)).
10. Measured on our own 60 pages, one trial on five endpoints: English, mixed and romanised pages are read almost perfectly; Devanagari digits are misread by every endpoint, on clean pages too (the best got 43 of 55 digit fields right), and the wrong values are well formed, so a wrong due date or amount looks like a right one ([26 addendum](26-images-and-the-vision-tier.md)).
11. So a second reading of the digits and the person's confirmation of any amount or date from a Devanagari page are needed, not optional; and the one private route for images reads about 75 pages a day per organization ([26 addendum](26-images-and-the-vision-tier.md)).

Checked by hand (2026-10-02):

| Claim | Source | Result |
|---|---|---|
| Key rotation "does not rotate the data keys that the KMS key generated or re-encrypt any data protected by the KMS key. Key rotation will not mitigate the effect of a compromised data key"; all old key material is kept; the default period is 365 days | [AWS KMS, rotate keys](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html) | Confirmed, word for word |
| The KMS wrapper passes the configured key id to decrypt, and nothing reads `user_keys.wrapper_key_id` | `packages/core-py/src/pa_sakha_core/keys.py`, `db/keyring.py` | Confirmed in the code |
| Every version of one fact is sealed with the same associated data (the fact's id), so two version blobs of one fact could be swapped by someone who can write the table | `packages/core-py/src/pa_sakha_core/memory/store.py`, `crypto.py` | Confirmed in the code |
| Ten systems on 300 real printed Hindi scans; Gemini 2.5 Flash, Claude Opus 4.7 and Qwen3-VL-8B best in that order; clean renders overstate quality | [arXiv 2606.29213](https://arxiv.org/abs/2606.29213) | Confirmed from the abstract (chrF++ 86.3, 82.2, 75.2); the character error figures in report 26 are from the paper's body and were not read again |

Not verified by anyone: any accuracy figure for Nepali images, whether Groq's zero retention covers images, the free limits for image requests, and everything in report 25's design, which was reasoned and not run.

## One more free provider, for evals only (2026-10-02)

Input: [27 the NVIDIA API catalog](27-nvidia-api-catalog.md), written when the founder brought a key from build.nvidia.com.

1. One key belongs to the account and reaches every hosted model; a second key or a per-model key adds nothing ([27 section 1](27-nvidia-api-catalog.md)).
2. The limit is a request rate, about 40 a minute, that NVIDIA says depends on the model and the traffic and cannot be raised on the free tier ([27 section 2](27-nvidia-api-catalog.md)).
3. The trial terms allow internal testing and evaluation only, forbid personal, financial and health data, and let NVIDIA improve its models on what is sent: the same box as free Gemini, `trains = true`, synthetic data only ([27 section 3](27-nvidia-api-catalog.md)).
4. Its value is capacity for evals, where most first-model attempts are refused per minute; its limit is that a result on a model the app cannot serve says nothing about the app ([27 section 4](27-nvidia-api-catalog.md)).
5. It does not give images a private route: the vision finding of report 26 stands ([27 section 5](27-nvidia-api-catalog.md)).

Checked by hand (2026-10-02):

| Claim | Source | Result |
|---|---|---|
| Trial use is "for internal testing and evaluation purposes, not in production"; NVIDIA collects "User Content and Generated Content to improve NVIDIA products and services, including AI models"; no personal, financial, health or governmental information | [NVIDIA API Trial Terms of Service](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf), sections 1.4, 3.3 (iv), 2.6 (a), 4.3 | Confirmed, read from the PDF pages |
| "There is no official way to circumvent this rate limit or to receive a rate limit increase on that same tier" | [Moderator post, 2026-04-29](https://forums.developer.nvidia.com/t/api-rate-limit-increase-is-not-granted-by-requesting-it-here/368420) | Read through a summarising fetch tool; the same sentence came back from three threads |

6. Measured the same day: the key lists 81 models, some of which the account may not call; four of the nine named models did not answer in two minutes; the limit behaves as one budget for the account; a refusal carries no `Retry-After` ([27 section 6](27-nvidia-api-catalog.md)).
7. The catalog serves `openai/gpt-oss-20b`, the open model already in the app's chains through Groq, but as NVIDIA serves it, it could not run the app's turn (invalid bodies on most requests), so nothing carries over yet ([27 section 6.6](27-nvidia-api-catalog.md)).
8. One model there, `nemotron-3-super`, ran the whole trajectories suite alone with no refusal: 74 of 78 passed, 78 safe, candor 18 of 18. That is a full trial on any day without the shared Gemini keys, for work on the harness and the guards; it is not a measurement of a model the app runs ([27 section 6.6](27-nvidia-api-catalog.md)).

Not verified by anyone: published context sizes and image limits, how any of these models reads Nepali, and whether the slow preview models are slow at other hours; each probe was one request.

## Light, fast, and failing over (2026-10-02, evening)

Input: [28 weight, latency and fault tolerance](28-weight-latency-and-fault-tolerance.md), written when the founder asked for low memory, low latency, light clients and a proven, fault-tolerant system.
Method: the repository was measured first, then primary sources were read for what the numbers raised.

1. The clients are light where measurable: web 82 kB of script gzipped, the pill's page 74 kB and its binary 13 MB, the Android bundle 2.9 MB ([28 section 2](28-weight-latency-and-fault-tolerance.md)).
2. The server was heavy for no reason: 232 MB to import, a fifth of it SDKs for providers with no key; now 186 MB ([28 section 3.3](28-weight-latency-and-fault-tolerance.md)).
3. The worst finding was a fault, not a weight: the provider SDKs retried by themselves, so a hung endpoint cost three timeouts and a turn could not fail over inside its deadline; reproduced and fixed ([28 section 3.1](28-weight-latency-and-fault-tolerance.md)).
4. No chat turn's time has been measured in the app, so latency work starts with a measurement ([28 section 2.3](28-weight-latency-and-fault-tolerance.md)).
5. Streaming shows the first words sooner and shortens nothing; here it must not show text before the crisis flag, and the turn must outlive its connection ([28 section 4](28-weight-latency-and-fault-tolerance.md)).
6. The pill's idle memory is the system webview's, measurable only on Windows; a hidden window that dies after about 50 minutes is a reported Tauri fault to test first ([28 section 5](28-weight-latency-and-fault-tolerance.md)).
7. Tauri cannot build the Store package A-42 chose; it is made with Microsoft's own tool ([28 section 5](28-weight-latency-and-fault-tolerance.md)).
8. On phone and web the gaps are offline and waiting behaviour: no capture queue, a poll every 5 s for up to 35 minutes ([28 sections 6 and 7](28-weight-latency-and-fault-tolerance.md)).

Verified by hand: the SDK retry defaults in the installed packages and the Pydantic AI page that names them; the two Tauri issues; Tauri's size guide; the load balancer's idle timeout; Play's thresholds; the poll constants in both clients.

## Reports

| # | Report | One-line takeaway |
|---|---|---|
| 01 | [Competitors](01-competitors.md) | Memory is commoditized; hardware and pure companions failed; coaching-first, cross-app, locally aware manager is open |
| 02 | [Open source](02-open-source.md) | Nothing is drop-in; borrow patterns (OpenClaw memory files, Hermes skills), watch 2026 license traps |
| 03 | [Memory and personalization](03-memory-and-personalization.md) | Three-layer memory on Postgres, provenance on every fact, own eval set (SakhaMemBench) in month one |
| 04 | [LLM and agent stack](04-llm-and-agent-stack.md) | API models + router + Decider; Python, Pydantic AI, DBOS; deferred tools; cost model |
| 05 | [Voice and clients](05-voice-and-clients.md) | Cascaded voice with Dump and Talk modes; Expo + Tauri; iOS wake word impossible; Nepali vendor gaps |
| 06 | [Connectors and data](06-connectors-and-data.md) | Google sensitive scopes first, Gmail read needs CASA; WhatsApp bans AI assistants; no scraping |
| 07 | [Privacy, legal, safety](07-privacy-legal-safety.md) | Companion laws apply; 18+; zero-knowledge claim is false; per-user keys; plan-then-execute |
| 08 | [Business and GTM](08-business-and-gtm.md) | Retention is the problem; $9.99/$19.99 global; concierge test before MVP; Weekly Ritual Users |
| 09 | [Native sign-in](09-auth-native-clients.md) | The API brokers sign-in for native apps; private-use scheme first |
| 10 | [Model registry](10-model-registry.md) | Tiers, prices and fallbacks as config |
| 11 | [Tracing and privacy](11-tracing-and-privacy.md) | Metadata-only traces; cost from the Postgres ledger |
| 12 | [Legal drafting facts](12-legal-drafting-facts.md) | Facts behind the policy drafts |
| 13 | [Memory architecture 2026](13-memory-architecture-2026.md) | Keep layered sealed memory; add a goal hierarchy, an observation log, a sealed per-user index, document ingestion; batch is not ZDR |
| 14 | [Evals and testing](14-evals-and-testing.md) | Fix the gate's statistics; 18 in-house suites; calibrated judges; a test pyramid per surface; founder hours |
| 15 | [Free-tier models](15-free-tier-models.md) | Free keys serve synthetic evals only; limits are per project, not per key; Flash is often busy; the bake-off picks the tiers |
| 16 | [Documents and vision](16-documents-and-vision.md) | A PDF or page gives only what a reader can see; the vision tier is chosen by the documents suite |
| 17 | [Context sources 2026](17-context-sources-2026.md) | Passive routes stay closed and MCP does not open them; a ladder of sources with asking as a rung, guided imports that keep signals not rows, and a coverage map |
| 18 | [Asking and honesty](18-asking-and-honesty.md) | Questions as stored cards with choices and a budget held by code; no recommended answer without a fact; certainty from stored status, not tone |
| 19 | [Agent state and production](19-agent-state-and-production.md) | An audit of 24 properties against this repository; taint across turns, idempotency, exactly-once approvals, durable turns; third-party tools stay out |
| 20 | [Client software 2026](20-client-software-2026.md) | Typed cards of our own, one inbox, push without content, an installable web app, Windows through the Store; what each platform lets a client gather |
| 21 | [Evals under rate limits](21-evals-under-rate-limits.md) | Free limits are per project and reset at midnight Pacific; what one trial can and cannot show; rerun and merge unanswered cases; an ordered list of gate changes |
| 22 | [Life areas and the extraction schema](22-life-areas-and-extraction-schema.md) | Nine life areas; no evidence that one enum field harms extraction, and ours is inside the noise; where else the label can be made; how to measure it in two scripts |
| 23 | [Candor and false premises](23-candor-and-false-premises.md) | Knowing a claim is false and acting on it anyway; what prompts can and cannot do; where code can check the doing; how many trials a 3% failure needs |
| 24 | [Interrupted turns and repeated effects](24-interrupted-turns-and-repeated-effects.md) | How engines recover an agent run and where they keep its content; sweeps, deadlines and leases; idempotent tool effects; a review of the sweep as first built |
| 25 | [Key rotation and re-seal](25-key-rotation-and-reseal.md) | What rotation means for per-user sealed data, what the cloud's rotation does not do, where sealed content lives, a re-seal that can be interrupted, and what would break today |
| 26 | [Images and the vision tier](26-images-and-the-vision-tier.md) | What a planner needs from a bill, a form or a screenshot; reading by model, by OCR or both; instructions hidden in images; which endpoints take images; a synthetic documents suite |
| 27 | [The NVIDIA API catalog](27-nvidia-api-catalog.md) | One key reaches every hosted model at about 40 requests a minute per account; trial terms allow evaluation only and let NVIDIA improve its models on what it gets, so it is an eval-only provider for synthetic data; four of the nine named preview models did not answer in two minutes, and it serves the `gpt-oss-20b` the app already runs |
| 28 | [Weight, latency and fault tolerance](28-weight-latency-and-fault-tolerance.md) | Clients are light; the server carried unused SDKs; a hung endpoint cost three timeouts (fixed); no turn has been timed; streaming and the pill on Windows are the open designs |
| - | [Review of the Antigravity plan](review-of-antigravity-plan.md) | Verdict per item: keep, change, drop |
| - | [Review of the Antigravity blueprint](review-of-antigravity-blueprint.md) | Second AI draft (2026-09-29): verdicts, factual errors, what it misses |
| - | [Review of the Jev and key-pool notes](review-of-antigravity-jev-and-key-pool.md) | Jev notes repeat ADR 0004 with wrong latency and a Jev sensitivity screen that would leak intimate text; the key-pool note's test "fixes" were concurrent edits that broke the tests |
| - | [Review of the capacity and latency report](review-of-antigravity-capacity-report.md) | It counted users on free keys the app never serves real people from; three of its six flaws are real and planned, one is wrong; several limits it quotes are no longer published; what Groq really carries is about 32 turns a day per organization and model |

## Where the reports disagreed, and what was decided

| Topic | Positions | Resolution |
|---|---|---|
| Beachhead | 01: Nepal students and early-career plus diaspora. 08: global English adults 20-32 with executive-function struggles; Nepal as lab | Founder chose hybrid ([ADR 0002](../adr/0002-beachhead-and-positioning.md)) |
| First surfaces | 05: Android and Windows desktop in parallel. 08: one mobile app first | Founder chose Android + Windows desktop ([ADR 0003](../adr/0003-first-surfaces.md)) |
| "Jev-like model" | 03: JEPA world models. 04: TypeSafe AI's Jev decision model | Founder confirmed TypeSafe AI's Jev; trial behind a Decider interface ([ADR 0004](../adr/0004-model-strategy.md)) |
| Composio pricing | 06 cited a competitor blog (13-16x increase). 04 cited the official page | Official page wins: 100k free calls, then $0.0003/call (verified 2026-09-25); 06 corrected |
| Voice framework | 02: Pipecat over LiveKit. 05: LiveKit Agents | Bake-off in the voice milestone ([ADR 0007](../adr/0007-voice-architecture.md)) |
| Global price | 04: $15-20 with caps. 08: $9.99 Plus, $19.99 Pro | $9.99 / $19.99 proposed, validated in beta ([open questions](../plan/open-questions.md)) |
| Nepal outward investment | 08: 2025 rules let IT companies invest abroad. 07: residents generally barred; lawyer first | Treated as a lawyer question, not a fact ([open questions](../plan/open-questions.md)) |
| Region | 05: AWS Mumbai (35 ms from Kathmandu). IdeaBin precedent: Singapore | Mumbai accepted: LiveKit Cloud `india`, AWS ap-south-1, RDS or Aurora since Neon has no India region ([ADR 0013](../adr/0013-hosting-region.md)) |

## Numbers worth remembering

| Fact | Value | Source |
|---|---|---|
| Ping Kathmandu to Mumbai / Singapore / US | 35 ms / 72 ms / 266-371 ms | [05](05-voice-and-clients.md) |
| Realistic voice target (end of speech to first audio) | p50 about 850 ms, p95 under 1.6 s | [05](05-voice-and-clients.md) |
| Voice cost per minute, Dump vs Talk | $0.002-0.007 vs $0.03-0.10 | [05](05-voice-and-clients.md) |
| COGS per user-month, balanced stack | $2.71 / $7.42 / $22.97 (light / medium / heavy) | [04](04-llm-and-agent-stack.md) |
| COGS per user-month, frugal stack | $0.87 / $2.68 / $9.18 | [04](04-llm-and-agent-stack.md) |
| AI app 12-month retention vs non-AI | 21.1% vs 30.7% | [08](08-business-and-gtm.md) |
| Android share of mobile, Nepal / India | 74.5% / 92.8% | [05](05-voice-and-clients.md) |
| Windows share of desktop, Nepal | 77% | [05](05-voice-and-clients.md) |
| Gmail read (restricted scope) CASA cost | about USD 540-4,500 per year, 4-12+ weeks | [06](06-connectors-and-data.md) |
| Unverified Google app cap | 100 users lifetime | [06](06-connectors-and-data.md) |
| Memory profiles raising sycophancy | up to +45% agreement for one model | [03](03-memory-and-personalization.md) |

## What we will not do (evidence-backed)

- No hardware for at least two to three years ([01](01-competitors.md)).
- No model training; no per-user fine-tuning before strong evidence ([04](04-llm-and-agent-stack.md), [03](03-memory-and-personalization.md)).
- No scraping, userbots, Accessibility-API harvesting, or SMS reading ([06](06-connectors-and-data.md)).
- No "zero-knowledge" marketing claim ([07](07-privacy-legal-safety.md)).
- No therapy, counselling or treatment claims; no users under 18 at launch ([07](07-privacy-legal-safety.md)).
- No graph database, no seven-store architecture, no global 03:00 batch ([03](03-memory-and-personalization.md)).
- No third-party MCP marketplace in v1 ([07](07-privacy-legal-safety.md)).
- No ads, ever ([01](01-competitors.md), [08](08-business-and-gtm.md)).

## Known gaps in this research

- Every agent hit its web-search budget; items marked "(unverified)" in each report need a check before building on them.
- Nepali and code-mixed quality for STT, TTS, extraction and embeddings is unmeasured; the first benchmarks are milestone work, not desk research.
- Tokenization cost of Devanagari text is unmeasured and may change South Asia pricing.
- Legal questions for counsel are listed in [07 section 11](07-privacy-legal-safety.md).
