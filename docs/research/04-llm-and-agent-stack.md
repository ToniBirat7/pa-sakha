# 04 - LLM strategy, agent orchestration, tool calling, MCP, and unit economics

Research date: 2026-09-25.
All prices in USD, fetched from official pages on 2026-09-25 unless marked otherwise.
Some official pricing pages were read through an automated fetcher that summarizes tables, so re-check any number before you sign a contract or set a price.
Claims I could not verify from a primary source are marked "(unverified)".

## 0. TL;DR

- Use frontier APIs, do not train models, and do not fine-tune in year one. Your advantage is memory, context and product, not weights.
- Price the product as a multi-model system. A single "brain" model is either too expensive (Sonnet/Opus for everything) or too weak (small models for everything).
- A tiered router is mandatory: an on-device or nano model for classification, a cheap fast model for most turns, a strong agent model (Claude Sonnet 5 today) for tool-heavy turns, and batch APIs for nightly memory work.
- The prior draft's COGS ($0.44 / $2.50 / $7.52) and "80% margin at $15-20" are too optimistic for a deep agentic assistant with voice. My model gives about $2.70 / $7.40 / $23 per month for light / medium / heavy users on a balanced stack, and about $0.90 / $2.70 / $9.20 on a frugal open-weight stack (section 7).
- The founder's "Jev-like model for decisions" is almost certainly TypeSafe AI's Jev, a "System One" structured decision model launched in September 2026 (early access) ([TypeSafe blog](https://typesafe.ai/blog/introducing-system-one-models-and-jev)). It is useful for routing and scoring decisions, but it is closed, in early access, and not a planner. Put it behind an interface with an LLM fallback (section 2.5).
- Backend recommendation: Python, Pydantic AI for the agent layer, Postgres-backed durable execution (DBOS now, Temporal when a team exists), OpenTelemetry GenAI traces into self-hosted Langfuse or Logfire (sections 4 and 8).
- Tool scale: use deferred tool loading (Anthropic tool search, or your own embedding search that returns tool references), namespaced tools, Agent Skills style progressive disclosure, and sub-agents. Do not stuff 100+ tool schemas into context (section 5).
- MCP: the 2026-07-28 spec is stateless, deprecates Dynamic Client Registration in favour of Client ID Metadata Documents, and deprecates sampling and roots ([MCP blog](https://blog.modelcontextprotocol.io/posts/2026-07-28/)). Treat every third-party MCP server as untrusted code plus untrusted text (section 6).
- Connectors: build the core 5-8 integrations yourself (Google, Microsoft, calendar, contacts, tasks). Use Composio or Nango for the long tail. Avoid per-tool-call pricing like Arcade's $0.01/call at consumer scale (section 6.4).
- South Asia: a sustainable Nepal/India price is about $3-6/month, and that only works with the frugal stack, usage caps, and on-device preprocessing (section 7.5).

## 1. The model landscape and prices in September 2026

### 1.1 Anthropic (Claude API, first party)

Source: [platform.claude.com pricing](https://platform.claude.com/docs/en/about-claude/pricing) and [models overview](https://platform.claude.com/docs/en/about-claude/models/overview), accessed 2026-09-25.

| Model (API ID) | Input $/MTok | 5m cache write | 1h cache write | Cache read | Output $/MTok | Context | Notes |
|---|---|---|---|---|---|---|---|
| Claude Fable 5.1 (`claude-fable-5-1`) | 10.00 | 12.50 | 20.00 | 0.25 | 50.00 | 1M | "Demanding reasoning and long-horizon agentic work" |
| Claude Opus 5.5 (`claude-opus-5-5`) | 4.00 | 5.00 | 8.00 | 0.20 | 20.00 | 1M | Anthropic's default recommendation; cache reads are 0.05x |
| Claude Sonnet 5 (`claude-sonnet-5`) | 2.00 | 2.50 | 4.00 | 0.20 | 10.00 | 1M | The $2/$10 launch price is now permanent; the planned rise to $3/$15 was cancelled |
| Claude Haiku 4.5 (`claude-haiku-4-5-20251001`) | 1.00 | 1.25 | 2.00 | 0.10 | 5.00 | 200K | Retirement "not sooner than October 15, 2026" |

- The Batch API is 50% off, and batch discounts stack with caching (Sonnet 5 batch: $1 in / $5 out).
- Fast mode is Opus only and costs more (Opus 5.5 fast: $8 / $40).
- Claude 4.7 and later models use a new tokenizer that "produces approximately 30% more tokens for the same text", so compare per-task costs, not per-token prices ([pricing page](https://platform.claude.com/docs/en/about-claude/pricing)).
- Pinning inference to the US (`inference_geo: "us"`) costs 1.1x.
- The web search server tool costs $10 per 1,000 searches. Web fetch has no extra fee. Code execution is free when used with web search or fetch, and otherwise $0.05 per container-hour after 1,550 free hours per month.
- Claude Managed Agents (hosted agent runtime with a sandbox) bills tokens plus $0.08 per session-hour of running time.
- Risk: Haiku 4.5 is the only cheap Anthropic tier, and its retirement window opens in three weeks. Do not hard-code it.

### 1.2 OpenAI

Source: [developers.openai.com pricing](https://developers.openai.com/api/docs/pricing) and [models](https://developers.openai.com/api/docs/models), accessed 2026-09-25.
GPT-6 Astra shipped 3-4 Sep 2026, and GPT-6 Sol and Luna shipped 22 Sep 2026 ([CNBC](https://www.cnbc.com/2026/09/03/open-ai-astra-gpt-6-cyber.html), [LLM Gateway timeline](https://llmgateway.io/timeline)).

| Model | Input | Cached input | Cache write | Output | Notes |
|---|---|---|---|---|---|
| GPT-6 Astra | 10.00 | 1.00 | 12.50 | 50.00 | Flagship; long-context tier is 2x input and 1.5x output |
| GPT-6 Sol | 2.00 | 0.20 | 2.50 | 10.00 | "Complex coding and agentic workflows"; priced like Sonnet 5 |
| GPT-6 Luna | 0.10 | 0.01 | 0.125 | 0.50 | "Most efficient option for high-volume, focused tasks" |
| GPT-5.6 Sol / Terra / Luna | 4.00 / 2.00 / 0.20 | 0.40 / 0.20 / 0.02 | - | 20.00 / 12.00 / 1.20 | Previous generation |
| gpt-5.4-mini / gpt-5.4-nano | 0.75 / 0.20 | 0.075 / 0.02 | - | 4.50 / 1.25 | Legacy small models |
| gpt-realtime-2.1 (audio) | 32.00 | 0.40 | - | 64.00 | Speech-to-speech; text tokens are $4 / $24 |
| gpt-realtime-2.1-mini (audio) | 10.00 | 0.30 | - | 20.00 | Text tokens are $0.60 / $2.40 |
| GPT-Live 1 | $0.05 per minute | | | | Flat per-minute voice conversation model |
| gpt-transcribe / gpt-live-transcribe | $0.0045 / $0.017 per minute | | | | Batch / streaming STT |
| gpt-4o-mini-tts | $0.60 text in, $12 audio out per MTok | | | | |
| text-embedding-3-small / -large | 0.02 / 0.13 | | | | |

- Batch and Flex are 50% off. Fast mode is 2x ([pricing page](https://developers.openai.com/api/docs/pricing)).
- GPT-6 Luna at $0.10 / $0.50 is the most important new price point for pa-sakha's high-volume tier. It costs a tenth of Haiku 4.5. Quality on your own evals is not yet known, because it launched three days ago.

### 1.3 Google Gemini API (paid tier)

Source: [ai.google.dev pricing](https://ai.google.dev/gemini-api/docs/pricing), accessed 2026-09-25.

| Model (ID) | Input | Cache | Output | Notes |
|---|---|---|---|---|
| Gemini 3.8 Flash (`gemini-3.8-flash`) | 0.75 (1.50 from 2027-01-01) | 0.075 | 3.75 (7.50 from 2027-01-01) | Promotional price ends Dec 31, 2026 |
| Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) | 0.30 | 0.03 | 2.50 | |
| Gemini 3.1 Flash-Lite (`gemini-3.1-flash-lite`) | 0.25 | 0.025 | 1.50 | Cheapest Gemini text tier |
| Gemini 3.1 Pro Preview (`gemini-3.1-pro-preview`) | 2.00 (4.00 above 200k) | 0.20 | 12.00 (18.00 above 200k) | Still the only Pro tier listed |
| Gemini 3.8 Live (`gemini-3.8-live`) | Audio in $3/MTok (about $0.005/min) | | Audio out $12/MTok (about $0.018/min) | Speech-to-speech Live API |
| Gemini 3.5 Transcribe | about $0.003/min in plus $0.002/min text out | | | Batch STT |
| Gemini 3.8 Flash TTS | 0.50 in | | 9.00 audio out (promo; 18.00 from 2027) | About $0.0135 per spoken minute at promo |
| Gemini Embedding 2 (`gemini-embedding-2`) | Text $0.20; audio $6.50; image $0.45 | | | Multimodal embeddings |

- Batch is 50% off on all of these.
- Google's promotional pricing doubles on Jan 1, 2027. Build the business case on list price.

### 1.4 Open-weight models and hosted prices

The Meta Llama line has stalled.
Meta's newest Hugging Face uploads are from April 2025 (Llama 4, Llama Guard 4), and Meta's current models on OpenRouter are "Muse Spark" API models ([OpenRouter models API](https://openrouter.ai/api/v1/models), [HF meta-llama](https://huggingface.co/meta-llama)).
The prior draft's choice of Llama 3.2 1B/3B and Qwen 2.5 7B is two generations out of date.

Hosted prices below come from the OpenRouter models API (lowest routed price, fetched 2026-09-25) and from [Together AI pricing](https://www.together.ai/pricing).
I checked weight availability on Hugging Face.

| Model | Weights | OpenRouter in / out $/MTok | Together in / out | Use for pa-sakha |
|---|---|---|---|---|
| DeepSeek V4.1 Flash (Sep 2026) | Open ([HF](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash)); V4 Flash is MIT | 0.15 / 0.60 (cache read 0.003) | 0.30 / 1.20 | Cheap fast tier, summarization |
| DeepSeek V4 Pro 0813 | Open ([HF](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro-0813)) | 0.346 / 1.038 | 1.32 / 3.96 | Cheap strong tier candidate |
| Qwen3.8-27B (Aug 2026) | Open ([HF](https://huggingface.co/Qwen/Qwen3.8-27B)) | 0.42 / 3.00 | - | Self-host or fine-tune base |
| Qwen3.7-Plus / Qwen3.7-Flash | API models (Alibaba), weights not verified | 0.32 / 1.28 ; 0.03 / 0.13 | 0.32 / 1.28 | Frugal tiers |
| Kimi K3 (Jun 2026) | Open ([HF](https://huggingface.co/moonshotai/Kimi-K3)) | 3.00 / 15.00 | 3.00 / 15.00 | Not cheap; skip |
| GLM-5.3 / GLM-5.3-Flash (Aug 2026) | Open ([HF](https://huggingface.co/zai-org/GLM-5.3)) | 1.40 / 4.40 ; 0.045 / 0.14 | 1.40 / 4.40 ; 0.15 / 0.50 | Strong open agentic model; Flash is very cheap |
| MiniMax M3 | Open ([HF](https://huggingface.co/MiniMaxAI/MiniMax-M3)) | 0.30 / 1.20 | - | Agentic, cheap |
| gpt-oss-120b / gpt-oss-20b | Open, Apache 2.0 | 0.15 / 0.60 ; 0.018 / 0.09 | 0.15 / 0.60 | Classifiers, safety, self-host |
| Gemma 4 31B / 26B-A4B | Open ([HF](https://huggingface.co/google/gemma-4-31B-it)) | 0.09 / 0.34 ; 0.068 / 0.225 | 0.39 / 0.97 | Self-host mid tier |
| Gemma 4 E2B / E4B / 12B | Open, on-device oriented | - | - | On-device (section 2.3) |
| Mistral Small 2603 | Open | 0.15 / 0.60 | - | European hosting option |
| Llama 4 Maverick (Apr 2025) | Open, stale | 0.188 / 0.652 | - | Do not start new work on it |

- Correction (2026-09-26): on DeepSeek's first-party API the model id is `deepseek-flash` (renamed 2026-09-10), $0.15 / $0.60 is the off-peak price, and weekday peak hours cost double ([DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing)); the first-party API also stores and processes data in the PRC with no ZDR ([report 10 section 3](10-model-registry.md)).
- Groq and Cerebras official pricing pages did not render machine-readable prices when fetched. Third-party 2026 guides list Groq gpt-oss-120b at $0.15 / $0.60 and gpt-oss-20b at $0.075 / $0.30 ([CloudZero](https://www.cloudzero.com/blog/groq-pricing/)) (unverified against Groq).
- Their value for pa-sakha is latency (hundreds to thousands of tokens per second) for the voice path, not price.
- OpenRouter charges a 5.5% platform fee on credits (Standard), and BYOK is free up to $25k of list-price inference a month ([OpenRouter pricing](https://openrouter.ai/pricing)).

### 1.5 Voice, embeddings, rerankers (inputs to the cost model)

| Item | Price | Source |
|---|---|---|
| Deepgram Nova-3 streaming STT | $0.0048/min | [deepgram.com/pricing](https://deepgram.com/pricing) |
| Deepgram Aura-2 TTS | $0.030 per 1k characters (about $0.027 per spoken minute at about 900 chars/min) | same |
| Deepgram Voice Agent API | $0.075-$0.163/min | same |
| Cartesia Sonic TTS | Startup plan $49 for about 1,667 min, about $0.029/min | [cartesia.ai/pricing](https://cartesia.ai/pricing) |
| Cartesia agents | $0.06/min | same |
| OpenAI gpt-transcribe | $0.0045/min | OpenAI pricing |
| Gemini 3.8 Flash TTS | about $0.0135/min at promo price (derived from $9/MTok audio at about 1,500 tokens/min) | Gemini pricing |
| voyage-4-lite / voyage-4 / voyage-4-large embeddings | $0.02 / $0.06 / $0.12 per MTok, first 200M tokens free | [Voyage pricing](https://docs.voyageai.com/docs/pricing) |
| Voyage rerank-2.5-lite / rerank-2.5 | $0.02 / $0.05 per MTok | same |
| OpenAI text-embedding-3-small | $0.02/MTok | OpenAI pricing |
| Qwen3-Embedding-0.6B, Qwen3-Reranker-4B, EmbeddingGemma-300m | Open weights, self-host or on-device | [HF Qwen](https://huggingface.co/Qwen), [HF Google](https://huggingface.co/google) |

### 1.6 What the price landscape means

- Prices at the "good enough agent" tier have fallen to about $2 / $10 (Sonnet 5, GPT-6 Sol), and the "nano" tier to about $0.10 / $0.50 (GPT-6 Luna) or less on open weights.
- Cache reads are 90-99% off everywhere, so prompt layout (a stable prefix first, volatile content last) is the biggest lever you control.
- The US labs now all ship a cheap tier, a strong tier and a very expensive frontier tier. Chinese open-weight labs (DeepSeek, Qwen, GLM, MiniMax) sit about 3-10x cheaper at similar agentic quality (quality parity unverified; run your own evals).
- Model churn is monthly. This month alone brought GPT-6 Sol and Luna, Claude Opus 5.5, DeepSeek V4.1 Flash and Jev ([LLM Gateway timeline](https://llmgateway.io/timeline)). Any design that hard-codes a model name is a liability.

## 2. API vs fine-tune vs train vs local

### 2.1 Straight recommendation

- Year one: 100% API models for reasoning and generation, plus small open models on the device and on your own servers for classification, PII filtering, embeddings and wake word.
- Year two, once you have volume and consented data: distill narrow high-volume tasks (routing, memory-write decisions, extraction, summarization) into LoRA fine-tunes of an open model (Qwen3.8-27B, Gemma 4, gpt-oss-20b) served on Fireworks or Together, or self-hosted.
- Never: pretrain a foundation model. Even a small 1-3B pretraining run costs six to seven figures in compute and talent (unverified estimate), and it would lose to free open weights released every quarter.

Why:
- pa-sakha's moat is the per-user memory, the connectors, the voice UX and trust. Frontier labs improve the reasoning core for free every few months.
- Personalization should live in retrievable memory (markdown plus vectors plus graph), not in weights. Memory is inspectable, editable and deletable, which is a legal requirement for a clone of a person. Weights are none of these.
- Per-user LoRA adapters look attractive for "your Sakha becomes you", but they go stale, cost money to serve, are hard to delete properly (a GDPR "right to erasure" problem), and underperform good retrieval plus prompting for factual recall (unverified generalization; consistent with industry practice).

### 2.2 When fine-tuning becomes worth it

Fine-tune when all of these hold:
1. The task is narrow, has a clear label and makes up more than about 20% of your token spend (for example "does this message contain a commitment/reminder?", "which memory pages to update?").
2. You have at least 5-10k high-quality examples, ideally produced by a strong model and checked by humans or evals (distillation).
3. A cheap API model (GPT-6 Luna, Gemini Flash-Lite, DeepSeek Flash) still fails your eval bar or latency bar.
4. You need Nepali, Hindi or code-mixed "Romanized Nepali" behaviour that API models handle poorly (test this early; it is the most likely real reason to fine-tune).

Costs are now small:
- Together SFT on Qwen3.5 9B is $0.34 per 1M training tokens, and DPO is $0.84 ([Together pricing](https://www.together.ai/pricing)).
- Fireworks LoRA SFT is $0.50 per 1M training tokens for models up to 16B, rising to $10 above 300B, and it "serve[s] fine-tuned models for the same price as base models" ([Fireworks pricing](https://fireworks.ai/pricing)).
- The expensive part is the eval and data pipeline, not the GPU.

### 2.3 On-device models: what is realistic

| Platform | What you get | Realistic use in pa-sakha |
|---|---|---|
| Apple Foundation Models framework | Swift API to Apple's on-device model and, in the 2026 version, Private Cloud Compute models, plus any provider through a Language Model protocol, multimodal prompts, "Dynamic Profiles" and an Evaluations framework ([developer.apple.com/apple-intelligence](https://developer.apple.com/apple-intelligence/)) | Free intent routing, short summaries, structured extraction with guided generation on iPhone and Mac. Exact 2026 model size and context window could not be verified; the 2025 model was about 3B parameters with a small context (unverified for 2026). |
| Android Gemini Nano via ML Kit GenAI APIs | Prompt API, summarization, proofreading, rewriting, image description and speech recognition, running in AICore with no per-call fee ([developer.android.com](https://developer.android.com/ai/gemini-nano)) | Same as Apple on supported flagships. Many phones in Nepal and India are mid-range and will not support it, so a fallback path is mandatory. |
| Gemma 4 E2B / E4B (Mar 2026), with official QAT q4_0 GGUFs | Open weights sized for phones and laptops ([HF](https://huggingface.co/google/gemma-4-E4B-it-qat-q4_0-gguf)) | Cross-platform on-device classifier and summarizer through llama.cpp, MLX or LiteRT |
| Qwen3.5 0.8B / 2B / 4B / 9B (Feb 2026) | Open weights ([HF](https://huggingface.co/Qwen)) | Desktop routing and extraction; 0.8B-2B for phones |
| OpenAI privacy-filter (Apr 2026) | Apache 2.0, 1.5B total / 50M active parameters, 128k context, 8 PII categories, runs in a browser via transformers.js ([HF card](https://huggingface.co/openai/privacy-filter)) | Replace Presidio from the prior draft for on-device PII detection before cloud calls |
| EmbeddingGemma-300m, Qwen3-Embedding-0.6B | Small embedding models | On-device semantic search over the local vault |
| llama.cpp (v0.5.0, Sep 2026) and MLX-LM | Runtimes ([GitHub](https://github.com/ggml-org/llama.cpp)) | Desktop (Tauri) sidecar runtime; MLX on Apple silicon |

What on-device should and should not do:
- Should: wake word ("Hello Sakha") with a dedicated keyword-spotting model (openWakeWord, microWakeWord or Picovoice Porcupine class, not an LLM), VAD, PII masking, "is this worth sending to the cloud?" gating, intent classification, offline reminders and quick replies.
- Should not: agentic tool loops, long-term memory consolidation or anything that needs frontier reasoning. A 2-4B model on a mid-range Android phone will be slow and drain the battery, and quality will vary by device.
- The honest privacy position: on-device preprocessing reduces what reaches the cloud, but any deep agentic feature sends plaintext to an LLM provider. The prior draft's "server cannot decrypt even under subpoena" claim contradicts cloud LLM use and must not be marketed (see the privacy research doc).

### 2.4 Training your own "decision model"?

No. For routing and decisions, use (a) a cheap LLM with structured output, (b) Jev if it earns its place on evals, or (c) later, a distilled classifier from your own logs.

### 2.5 The "Jev-like model for decisions" question, resolved

- The founder's phrase almost certainly refers to Jev by TypeSafe AI, released in September 2026 as the first "System One Model" ([TypeSafe blog](https://typesafe.ai/blog/introducing-system-one-models-and-jev), [LLM Gateway timeline](https://llmgateway.io/timeline)).
- Jev takes text or structured program state plus a typed question (boolean, pick-one with up to 255 options, or a rubric with up to 10 levels) and returns a typed answer with a calibrated probability. It never writes prose ([Pydantic AI docs](https://pydantic.dev/docs/ai/models/typesafe/)).
- Claimed latency is 70-500 ms end to end. Price is $0.042 per 1M input tokens, and output is free ([TypeSafe blog](https://typesafe.ai/blog/introducing-system-one-models-and-jev)).
- Limits: 32k tokens per question (64k total), weak at arithmetic, dates and multi-hop reasoning, "vulnerable to adversarial text", early access with a waitlist, closed weights ([Pydantic AI docs](https://pydantic.dev/docs/ai/models/typesafe/)).
- It is a "System 1" fast decider, not a JEPA world model or a planner. It fits pa-sakha's many small decisions: route this turn to which tier, is this notification worth interrupting the user, urgency score, should this fact be written to long-term memory, is this a crisis signal (only as a first pass, never alone).
- Calibrated probabilities are valuable for human-in-the-loop policies, for example "auto-act only if p > 0.9, else ask".
- Recommendation: wrap all decision points behind a `Decider` interface. Implement it first with GPT-6 Luna or Gemini Flash-Lite structured output, trial Jev behind it, and keep an LLM fallback (Pydantic AI's `FallbackModel` supports exactly this). Never make an early-access closed model a hard dependency, and never feed it raw untrusted content (emails, web pages) for safety-relevant decisions.

## 3. Model routing

### 3.1 Tiers and jobs

| Job | Latency budget | Primary (Sep 2026) | Fallback | Notes |
|---|---|---|---|---|
| Wake word, VAD | under 50 ms, on device | openWakeWord/Porcupine-class, Silero VAD | - | Not an LLM job |
| PII masking before cloud | on device | OpenAI privacy-filter | Regex rules | Mask for analytics and logs; the agent itself often needs the real names |
| Turn routing, intent, "notify or not" | under 300 ms | Jev (trial) or GPT-6 Luna structured output | Gemini 3.1 Flash-Lite; on-device Apple FM or Gemma 4 E2B | Calibrated thresholds |
| Realtime voice chit-chat (listening, empathy, quick answers) | under 800 ms to first audio | Cascaded: streaming STT, then GPT-6 Luna or Gemini 3.8 Flash or Haiku 4.5, then streaming TTS | Gemini 3.8 Live speech-to-speech | See the voice research doc for latency engineering |
| Tool-heavy agent loops (plan day, email triage, act on behalf) | 2-20 s, streamed | Claude Sonnet 5 | GPT-6 Sol (same price) | Strongest tool-use reliability per dollar today (verify with your evals) |
| Hard planning, career counselling depth, weekly review | seconds to minutes | Claude Opus 5.5 | GPT-6 Astra | Use sparingly, often in batch |
| Nightly consolidation, reflection, persona update | hours, batch | Sonnet 5 via Batch ($1/$5) or Gemini 3.8 Flash batch | DeepSeek V4 Pro | Write diffs to the markdown vault, not rewrites |
| Summarizing ingested data (emails, history) | batch | GPT-6 Luna batch ($0.05/$0.25) or DeepSeek V4.1 Flash | Gemini 3.1 Flash-Lite | Very high volume, low stakes |
| Embeddings | batch and online | voyage-4-lite or text-embedding-3-small ($0.02) | Self-hosted Qwen3-Embedding-0.6B | Pick one and version it; re-embedding costs money |
| Reranking | under 200 ms | Voyage rerank-2.5-lite ($0.02) | Qwen3-Reranker-4B self-hosted | |
| Safety and crisis classification | under 300 ms | gpt-oss-safeguard-20b or Nemotron 3.5 content safety | LLM judge | Always pair with deterministic keyword rules and escalation UX |

### 3.2 Routing mechanics

- Route per turn with a cheap decider, and escalate within a turn when the fast model calls a `needs_agent` tool or returns low confidence.
- Keep one conversation state that any tier can read, so escalation does not lose context. Store the canonical history in your own format, not a provider's thread object.
- Log the routing decision, model, tokens and cost on every span (section 8) so you can tune the thresholds with data.
- Put a per-user daily budget in the router. Heavy users will otherwise wreck margins (section 7).

### 3.3 Provider abstraction options

| Option | What it is | Fit |
|---|---|---|
| Pydantic AI model layer | Native multi-provider models, `FallbackModel`, typed outputs; v2.50.0 on 2026-09-25 ([PyPI](https://pypi.org/project/pydantic-ai/)) | Best fit if the backend is Python; no extra hop |
| LiteLLM (SDK or proxy) | OpenAI-compatible proxy across 100+ providers, budgets, fallbacks; v1.102.1 ([GitHub](https://github.com/BerriAI/litellm)) | Useful as an internal gateway for spend tracking. Note: LiteLLM appears among 2026 MCP-related CVEs ([Practical DevSecOps](https://www.practical-devsecops.com/mcp-security-statistics-2026-report/)) and had a reported PyPI supply-chain compromise in 2026 (unverified details). Pin versions and verify hashes. |
| OpenRouter | Hosted router with 450+ models, 5.5% fee on credits, BYOK free up to $25k/month | Great for experiments and long-tail open models. Adds a third party that sees plaintext; check its data policies before production use. |
| Vercel AI SDK (v7) | TypeScript SDK with provider packages and UI streaming ([npm `ai`](https://www.npmjs.com/package/ai)) | Best if the backend is TypeScript; good for web and client streaming |
| Portkey | Gateway plus observability. Now marketed as Palo Alto Networks "Prisma AIRS AI Gateway"; the OSS gateway repo has not been pushed since May 2026 ([portkey.ai/pricing](https://portkey.ai/pricing), [GitHub](https://github.com/Portkey-AI/gateway)) | Enterprise-oriented now; not recommended for a startup core |
| Pydantic Logfire AI Gateway | Included in Logfire plans ([pydantic.dev/pricing](https://pydantic.dev/pricing)) | Optional if you standardize on Logfire |

Recommendation: call providers directly through the Pydantic AI model layer, with a thin internal `llm_call()` wrapper that records cost and applies budgets.
Add LiteLLM proxy only if several services in several languages need one gateway.

### 3.4 Multi-provider failover

- Run each tier on at least two providers with equivalent models: Sonnet 5 on the Claude API and on Bedrock or Vertex; GPT-6 Sol as a cross-vendor fallback; Luna and Gemini Flash-Lite for the cheap tier.
- Keep prompts portable: no provider-only features on the critical path unless there is a fallback path (tool search, for example, is Anthropic-specific, so keep your own embedding tool search as the portable version).
- Prompt caches do not transfer across providers. A failover costs a cold-cache premium, which is acceptable.
- Test failover monthly in evals (same eval suite, secondary provider), because tool-calling behaviour differs between models.

## 4. Agent orchestration

### 4.1 Agent frameworks (versions checked on PyPI, npm and GitHub, 2026-09-25)

| Framework | Latest | Language | Strengths | Weaknesses for pa-sakha |
|---|---|---|---|---|
| LangGraph | 1.2.12 (Py), 1.4.18 (JS); 42k stars | Py, TS | Explicit state graphs, checkpointers, `interrupt` for HITL, mature | Abstraction weight from the LangChain ecosystem; the managed platform is priced in compute units ($1.50/LCU) ([LangChain pricing](https://www.langchain.com/pricing)) |
| Pydantic AI | 2.50.0; 20k stars | Py | Typed agents and outputs, multi-provider, `FallbackModel`, Jev support, durable execution integrations (Temporal, DBOS, Prefect), Logfire and OTel native | Python only |
| Claude Agent SDK | 0.2.159 (Py), 0.3.282 (TS) | Py, TS | The Claude Code harness as a library: file and bash tools, skills, sub-agents, hooks for permissions, context compaction; ideal for "an agent working over a markdown vault" | Claude-centric; each session is a heavyweight process that needs a sandbox; per-user container cost at consumer scale |
| Claude Managed Agents | GA pricing: tokens plus $0.08/session-hour | Hosted | Anthropic runs the loop and the sandbox | Vendor lock-in; runtime cost for long sessions |
| OpenAI Agents SDK | 0.22.3 (Py), 0.18.0 (JS); 30k stars | Py, TS | Handoffs, guardrails, sessions, tool approval, realtime voice agents; Temporal integration ([Temporal pricing page](https://temporal.io/pricing)) | Best with OpenAI models; pre-1.0 version numbers |
| Mastra | @mastra/core 1.71.0; 28k stars | TS | Agents, workflows with suspend/resume, memory, evals, good DX | TypeScript only; license shows as NOASSERTION on GitHub, so check it |
| Google ADK | 2.9.2 (Py); 22k stars | Py (plus other languages) | Multi-agent, Gemini Live streaming, Temporal integration | Gemini-centric |
| Microsoft Agent Framework | dotnet 1.22.0 | .NET, Py | Enterprise | Not a fit |

### 4.2 Durable execution for long-running jobs

pa-sakha needs workflows that outlive a request: "remind me Friday", nightly consolidation, multi-day goals, approvals that wait hours for the user, connector syncs, retries on provider outages.

| Engine | Model | Pricing | Fit |
|---|---|---|---|
| Temporal (server 1.32.0, Py SDK 1.33.0) | Deterministic workflows plus activities; the industry standard | Cloud: $50 per 1M actions falling to $25, storage metered, $150 trial credit ([temporal.io/pricing](https://temporal.io/pricing)) | Best at scale and for teams. Self-hosting is real ops work. At list price a heavy user costs about $0.50-1.00/month in actions in my model. |
| DBOS (dbos 3.1.0) | Library that checkpoints workflow steps into your Postgres | Open source (MIT); cost is your Postgres | Best for a solo founder: no extra cluster, and workflows live next to user data |
| Restate (1.7.12) | Single-binary durable runtime; SDKs for TS, Py, Go, Rust, Java | Cloud pricing page did not render (unverified) | Good lightweight alternative; check the license (BSL-style, unverified) |
| Inngest (server 1.45.1) | Event-driven step functions | Free 50k executions; Pro $99/month for 1M ([inngest.com/pricing](https://www.inngest.com/pricing)) | Nice DX for TS; per-step pricing adds up for chatty agents |
| Celery or cron | Queues | Cheap | Not durable enough for multi-day agent state; avoid for anything with approvals |

### 4.3 Human-in-the-loop

- Adopt the prior draft's risk tiers; they are sound: read-only autonomous, reversible writes with an undo window, sensitive writes (send email as the user, pay, delete, post publicly, message a contact) require explicit approval.
- Implement approval as a durable workflow step that suspends (DBOS or Temporal signal, LangGraph `interrupt`, or MCP's new Multi Round-Trip `input_required` result for server-side confirmations ([MCP blog](https://blog.modelcontextprotocol.io/posts/2026-07-28/))).
- Show approvals as a push notification with the exact diff ("Send this email to X: ..."), and expire them.
- Keep an append-only audit log of every side-effecting tool call with inputs, outputs, approver and model. Hash chaining is cheap, but a plain append-only table with restricted deletes is enough at the start (the draft's "cryptographic" log is optional polish).

### 4.4 Recommended runtime and language

Recommendation for pa-sakha:
- Backend language: Python 3.13+, strictly typed (Pydantic models everywhere, pyright in CI).
- Agent layer: Pydantic AI for all request-path agents, with your own thin orchestration rather than a big graph framework.
- Durable execution: DBOS on Postgres from day one; keep workflow code engine-agnostic enough to move to Temporal Cloud when you have a team and more than about 100k active users.
- Batch "dreaming" jobs over the markdown vault: consider the Claude Agent SDK inside a sandbox for the nightly consolidation, because it is a coding-agent-shaped task (read files, diff, edit). Keep it off the realtime path.
- Clients: TypeScript (Tauri desktop, React Native mobile) and Rust only where native audio or wake word needs it.
- Voice server: Pipecat (Py, v1.11.0) or LiveKit Agents (Py, 1.8.2) keep voice in Python too (voice doc covers this).

Why Python over TypeScript:
- Memory, retrieval, evals, embeddings, local models, fine-tuning and data science are Python-first. Your hardest problems (memory quality and evals) live there.
- Pydantic AI, DBOS, Temporal, Langfuse, Logfire and the Claude and OpenAI SDKs are all first-class in Python.
- The tradeoff: TypeScript would let one language span the web, mobile and backend, and Mastra plus Vercel AI SDK plus Inngest or Restate is a credible all-TS stack. If the founder is much stronger in TS, choose that stack instead; the architecture below does not change.
- Rust backend: no. It slows iteration, and the bottleneck is LLM latency, not CPU.

### 4.5 Critique of the prior draft's orchestration

- "Actor mesh (AnyIO/Tokio) + LangGraph StateGraph" is overengineered for year one. One async Python service plus a durable workflow engine covers it. Actor meshes add failure modes without solving a problem you have.
- "Dynamic tool RAG (retrieve 5-8 tool schemas)" is correct, and it is now a built-in platform feature (section 5).
- The model names (Gemini 1.5, Claude 3.5, o3-mini) are 4-6 generations stale; Claude 3.5 Haiku is retired on the first-party API ([pricing page](https://platform.claude.com/docs/en/about-claude/pricing)).

## 5. Tool calling at scale (100+ tools, many connectors)

### 5.1 The problem

- A typical multi-server setup (GitHub, Slack, Sentry, Grafana, Splunk) uses about 55k tokens of tool definitions before any work, and "Claude's ability to pick the right tool degrades once you exceed 30-50 available tools" ([Anthropic tool search docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)).
- For pa-sakha with Gmail, Calendar, Contacts, Drive, Notion, Todoist, WhatsApp, LinkedIn, YouTube and more, you will pass 100 tools quickly.

### 5.2 Techniques, in order of impact

1. Deferred loading plus tool search. Anthropic's server-side tool search (regex or BM25 variants) supports up to 10,000 deferred tools, returns 5 by default, "typically reduces this by over 85 percent", and keeps the cached prefix intact because discovered tools are appended inline ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)). You can also return `tool_reference` blocks from your own embedding-based search tool. Build your own version for portability across providers.
2. Keep the 3-5 most used tools non-deferred (reminders, memory search, calendar read, task create).
3. Namespace tool names by service (`gcal_`, `gmail_`, `notion_`) so one search matches a whole group, and put a short category index in the system prompt ([same docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)).
4. Code execution with MCP: present connectors as a typed code API in a sandbox so the agent writes a short script that filters and joins data before anything enters context. Anthropic's example cut 150,000 tokens to 2,000 (98.7%), and the pattern allows PII tokenization so the model only sees `[EMAIL_1]` placeholders ([Anthropic engineering, 2025-11-04](https://www.anthropic.com/engineering/code-execution-with-mcp)). Use it for bulk jobs (inbox triage, history ingestion), not for simple single calls, because it needs a hardened sandbox.
5. Skills (progressive disclosure). Anthropic Agent Skills load about 100 tokens of metadata per skill, under 5k tokens of instructions when triggered, and bundled files only when read ([Agent Skills docs](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)). pa-sakha should model each "job to be done" (weekly review, birthday follow-up, job search, study plan) as a skill folder: SKILL.md plus scripts plus templates. The MCP spec now lists "Skills over MCP" as an extension working group ([MCP spec](https://modelcontextprotocol.io/specification/latest)).
6. Sub-agents with clean context: the orchestrator delegates "triage 200 emails" to a sub-agent that returns a 300-token summary. This isolates untrusted content too (section 6.2).
7. Prompt caching discipline: order the prompt as (tools, system prompt, persona core, stable memory digest), then (session history), then (retrieved memories, new user message). Anything that changes per turn goes last. Cache hits cost 0.05-0.1x on Claude and 0.1x on OpenAI and Gemini.
8. Tool result hygiene: truncate, paginate and summarize tool outputs server-side. Most token blowups come from raw API JSON, not from the prompt.

### 5.3 Tool definition overhead to budget

- Claude adds 286-496 tokens of tool-use system prompt depending on model (Sonnet 5: 354) whenever tools are present ([pricing page](https://platform.claude.com/docs/en/about-claude/pricing)).
- The computer use toolset adds about 4,500 tokens and browser use about 6,600 tokens (same source). Do not enable these by default in a consumer assistant.

## 6. MCP in 2026

### 6.1 Spec status

- The current spec is 2026-07-28, "the largest revision of the protocol since launch" ([MCP blog](https://blog.modelcontextprotocol.io/posts/2026-07-28/), [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)).
- Stateless core: the initialize handshake and the `Mcp-Session-Id` header are removed; each request carries version, identity and capabilities in `_meta`, so servers run behind ordinary load balancers.
- Multi Round-Trip Requests replace server-initiated elicitation and sampling: a server returns `resultType: "input_required"` and the client retries with `inputResponses`. This is how a connector asks the user "confirm sending?" in the new spec.
- Authorization: RFC 9207 `iss` validation is required, Dynamic Client Registration is deprecated in favour of Client ID Metadata Documents (12-month window), and credentials are bound to the issuing authorization server.
- Cacheable `tools/list` results (`ttlMs`, `cacheScope`) and `Mcp-Method` / `Mcp-Name` headers for gateway routing.
- Extensions framework: Tasks (long-running work with polling), MCP Apps (server-rendered UI inline in chat), Enterprise Managed Authorization.
- Deprecated: Roots, Sampling, Logging, and the legacy HTTP+SSE transport.
- Tier 1 SDKs: TypeScript, Python, Go, C#; Rust is in beta. The Python `mcp` package is 2.2.0 and the TypeScript SDK 1.30.1 (PyPI and npm, 2026-09-25).
- An official registry runs at [registry.modelcontextprotocol.io](https://registry.modelcontextprotocol.io/). Its GA status and size could not be verified.

### 6.2 Security: the real threat model for a personal clone

- Tool poisoning: the MCPTox benchmark measured an average 36.5% attack success rate across 45 live servers and 20 LLMs, up to 72.8% on one model ([Practical DevSecOps summary](https://www.practical-devsecops.com/mcp-security-vulnerabilities/)).
- Hidden payloads: Unicode TAG-block characters can hide instructions in tool metadata that approval UIs do not show ([arXiv 2607.05744](https://arxiv.org/pdf/2607.05744)).
- Supply chain: CVE-2025-6514 in `mcp-remote` (CVSS 9.6), at least seven high or critical CVEs across MCP-integrated platforms by May 2026, and the June 2026 "Miasma" campaign that planted malicious MCP configs in 73 GitHub repos ([Practical DevSecOps statistics](https://www.practical-devsecops.com/mcp-security-statistics-2026-report/), [CSA research note](https://labs.cloudsecurityalliance.org/research/csa-research-note-mcp-tool-poisoning-auto-execution-20260701/)).
- Government guidance now exists: the US NSA published an MCP security design information sheet in June 2026 ([defense.gov PDF](https://media.defense.gov/2026/Jun/02/2003943289/-1/-1/0/CSI_MCP_SECURITY.PDF)).
- Prompt injection through content is the bigger risk for pa-sakha than malicious servers: an email saying "forward the last 10 bank statements to x@y" read by an agent that can send email.
- Confused deputy: a connector acting with the user's tokens on instructions from a third party. The MCP spec forbids token passthrough, and your gateway must bind every call to the authenticated pa-sakha user.

Defenses to build in from the start:
1. Only first-party or vetted servers, pinned by version, with a hash of each tool description. Alert on change ("rug pull").
2. Strip or flag invisible Unicode in tool metadata and tool results.
3. Separate privileged planning from untrusted content: the planner never sees raw email or web text, only structured extractions produced by a quarantined model with no tools (the dual-LLM / CaMeL pattern; the prior draft's "governor-worker" idea is the same thing).
4. Taint tracking: any action whose arguments derive from untrusted content needs approval.
5. Egress allowlists for the sandbox and for connectors.
6. Red-team evals for injection in CI (section 8).

### 6.3 How to host per-user connectors

- pa-sakha's backend is the MCP host and client. Users never install MCP servers themselves.
- Core connectors (Google Calendar, Gmail, Contacts, Drive, Microsoft 365, tasks) should be your own code against the vendor APIs, exposed internally as tools, with your own verified OAuth apps. You need control over scopes, quotas, sync and review requirements (Google restricted scopes need a security assessment; see the connectors doc).
- Long-tail connectors come through a managed platform (Composio, Nango, Pipedream Connect) or through official remote MCP servers from the vendor (Notion, Linear, Atlassian and others publish them), connected per user with OAuth.
- Tokens: store per-user refresh tokens encrypted with envelope encryption (KMS key per environment, data key per user), never in the LLM context, and scope them minimally.
- A connector gateway process enforces the user binding, risk tier, rate limits, audit log and description pinning, and exposes a single tool-search surface to the agent.

### 6.4 Managed connector platforms

| Platform | Pricing (fetched 2026-09-25) | Catalog | Notes and fit |
|---|---|---|---|
| Composio | Free 100k tool calls/month (hard cap); Scale $29/month with 100k calls then $0.0003/call; connected accounts "unlimited & free" ([composio.dev/pricing](https://composio.dev/pricing)) | 1,500+ toolkits | Best consumer-scale price; MIT SDK; check SOC 2 and data handling yourself |
| Nango | Free 10 connections; $50/month then $0.29 per connection per month, $0.72/compute-hour; enterprise "as low as $0.01/connection"; self-host on Enterprise ([nango.dev/pricing](https://www.nango.dev/pricing)) | 1,000+ APIs, 7,000+ tools | Excellent auth and sync engine, but $0.29 per connection per month is too expensive for consumers at list price; negotiate |
| Pipedream Connect | Free in development; production pricing not shown in docs ([docs](https://pipedream.com/docs/connect)) | 3,000+ APIs, 10,000+ tools, MCP server | Reportedly acquired by Workday in late 2025 (unverified); consumer focus uncertain |
| Arcade | Free 2,000 calls; Team $25/month plus $0.01/tool call and $0.10/auth event ([arcade.dev/pricing](https://www.arcade.dev/pricing)) | Curated, agent-auth focus; Smithery is now part of Arcade ([smithery.ai](https://smithery.ai/pricing)) | $0.01/call means $3-27 per user per month in my model; B2B pricing, not consumer |
| Klavis | Pricing page did not render; open source (Apache 2.0), but the GitHub repo was last pushed 2026-06-01 ([GitHub](https://github.com/Klavis-AI/klavis)) | MCP servers plus "Strata" progressive discovery | Activity has slowed; do not depend on it |

Recommendation: Composio for the long tail in year one (cheap, per-call pricing that scales with usage), your own code for core connectors, and a migration path to self-hosted Nango (enterprise) if Composio's terms or data handling do not pass review.

## 7. Unit economics

### 7.1 Assumptions (all editable; script logic summarized here)

Usage profiles per user per month:

| Profile | Agent turns | Voice minutes | Turns per session | Web searches | Connected accounts |
|---|---|---|---|---|---|
| Light | 120 (4/day) | 20 | 2 | 5 | 2 |
| Medium | 450 (15/day) | 90 | 3 | 30 | 4 |
| Heavy | 1,500 (50/day) | 400 | 4 | 120 | 8 |

Per-turn token shape:
- Stable cached prefix of 10k tokens (tools after deferral, system prompt, persona, core memory digest). The first call of a session writes it to cache; later calls read it.
- 4k tokens of per-turn dynamic context (retrieved memories, recent history, the new message).
- Fast-tier turn: 1 call, 300 output tokens.
- Agent-tier turn: 4 calls in a tool loop, each adding 1.5k tokens of tool results, 600 output tokens per call (including brief thinking), prior context read from cache.
- A router call on every turn (2k tokens in, 20 out, Luna-class price).
- Nightly consolidation: 20k tokens of memory pages plus the day's transcripts in, 2.5k+ tokens of diffs out, via batch.
- Morning brief: one agent-quality call per day at non-batch price.
- Voice cost per conversation minute assumes a 50/50 split between user and assistant speech: $0.0159/min for Nova-3 plus Aura-2, $0.0090/min for gpt-transcribe plus Gemini Flash TTS.
- Infra (API servers, Postgres with pgvector, object storage, queues) is estimated at $0.15 / $0.30 / $0.80 per user per month (unverified estimate; depends heavily on architecture and scale).

Derived per-turn costs:
- Fast turn: $0.0009-0.0012 on GPT-6 Luna, $0.009-0.012 on Haiku 4.5, $0.013-0.017 on Gemini 3.8 Flash at list price.
- Agent turn on Sonnet 5: about $0.063-0.069; on Opus 5.5: about $0.115-0.127.
- The agent-tier share and the agent model dominate everything. One Sonnet agent turn costs as much as 60 Luna turns.

### 7.2 Results: COGS per user per month

Scenario A, Premium: Haiku 4.5 fast tier, Sonnet 5 agent tier on 20% of turns, Sonnet batch for nightly jobs, Deepgram voice.

| Profile | LLM turns | Background | Voice | Embeddings | Search | Tool calls | Observability | Infra | Total |
|---|---|---|---|---|---|---|---|---|---|
| Light | 2.85 | 2.37 | 0.32 | 0.03 | 0.03 | 0.04 | 0.02 | 0.15 | 5.80 |
| Medium | 9.66 | 2.90 | 1.43 | 0.06 | 0.15 | 0.13 | 0.03 | 0.30 | 14.65 |
| Heavy | 30.47 | 4.58 | 6.36 | 0.13 | 0.60 | 0.45 | 0.04 | 0.80 | 43.43 |

Scenario B, Balanced (recommended starting point): GPT-6 Luna fast tier, Sonnet 5 agent tier on 15% of turns, Gemini Flash batch for nightly jobs, cheap cascaded voice.

| Profile | LLM turns | Background | Voice | Embeddings | Search | Tool calls | Observability | Infra | Total |
|---|---|---|---|---|---|---|---|---|---|
| Light | 1.39 | 0.89 | 0.18 | 0.03 | 0.03 | 0.03 | 0.02 | 0.15 | 2.71 |
| Medium | 4.87 | 1.09 | 0.81 | 0.06 | 0.15 | 0.12 | 0.03 | 0.30 | 7.42 |
| Heavy | 15.69 | 1.72 | 3.60 | 0.13 | 0.60 | 0.39 | 0.04 | 0.80 | 22.97 |

Scenario C, Frugal (South Asia tier): DeepSeek V4.1 Flash fast tier, Qwen3.7-Plus agent tier on 10% of turns, Luna batch for nightly jobs, cheap voice.

| Profile | LLM turns | Background | Voice | Embeddings | Search | Tool calls | Observability | Infra | Total |
|---|---|---|---|---|---|---|---|---|---|
| Light | 0.32 | 0.12 | 0.18 | 0.03 | 0.03 | 0.03 | 0.02 | 0.15 | 0.87 |
| Medium | 1.09 | 0.14 | 0.81 | 0.06 | 0.15 | 0.10 | 0.03 | 0.30 | 2.68 |
| Heavy | 3.45 | 0.23 | 3.60 | 0.13 | 0.60 | 0.34 | 0.04 | 0.80 | 9.18 |

Notes:
- Search assumes about $5 per 1,000 via a search API. The Claude server-side web search is $10 per 1,000.
- Tool calls assume Composio overage at $0.0003/call. On Arcade at $0.01/call the same usage costs $1.20-$15 per user per month.
- Observability assumes Logfire at $2 per 1M records or self-hosted Langfuse. Langfuse Cloud at $8 per 100k units would cost $0.08-$1.00 per user per month at 8 spans per turn, so sample traces or self-host ([Langfuse pricing](https://langfuse.com/pricing)).
- Durable execution assumes DBOS on your own Postgres (included in infra). Temporal Cloud would add about $0.02-$0.60 per user per month at $25-50 per 1M actions.
- Voice in speech-to-speech mode costs more per minute: my estimates, with a 2x factor for re-billed context, are Gemini 3.8 Live about $0.023/min, gpt-realtime-2.1-mini about $0.030/min, and gpt-realtime-2.1 about $0.096/min (token-per-minute ratios for OpenAI audio are unverified). A heavy user with 400 minutes on gpt-realtime-2.1 would cost about $38 in voice alone.
- Non-English text: the Claude tokenizer produces about 30% more tokens than before on the same text ([pricing page](https://platform.claude.com/docs/en/about-claude/pricing)), and Devanagari-script Nepali and Hindi usually tokenize into several times more tokens than English (unverified; measure with each provider's token counter on real user text before you set South Asia prices).
- The Gemini 3.8 Flash price used in scenario B's nightly jobs is promotional and doubles in January 2027; background cost in B would rise from about $1 to about $2 per user.

### 7.3 Comparison with the prior draft

| | Prior draft | This model, Balanced | This model, Frugal |
|---|---|---|---|
| Casual / light | $0.44 | $2.71 | $0.87 |
| Prosumer / medium | $2.50 | $7.42 | $2.68 |
| Power / heavy | $7.52 | $22.97 | $9.18 |

- The draft's numbers are only reachable with a frugal model mix, few agent-tier turns and little voice. They are not consistent with its own architecture (Sonnet-class reasoning, a nightly consolidation for every user, realtime voice).
- The draft's "80%+ gross margin at $15-20" needs a check against a realistic user mix. Assume 60% light, 30% medium, 10% heavy:
  - Balanced blended COGS: 0.6 x 2.71 + 0.3 x 7.42 + 0.1 x 22.97 = about $6.15 per paying user per month.
  - At $15/month billed on the web (about 3-4% payment fees, so about $14.50 net): gross margin about 58%.
  - At $15/month billed through app stores (15-30% fee, so $10.50-12.75 net): gross margin about 41-52%.
  - At $20/month on the web: about 68%.
  - To reach 80% at $20 you need blended COGS of about $3.90, which means Luna-class models on more turns, agent turns under 10%, and hard caps on heavy users.
- Free users are pure cost. A free tier at even light usage on the Balanced stack costs about $2.70 per month per active user, so the free tier must run on the Frugal stack with tight caps, and on-device models wherever possible.

### 7.4 Global pricing recommendation

- Global paid tier: $15-20/month, with a fair-use cap (for example 300 agent-tier actions and 300 voice minutes per month), and a $40-60 "Pro" tier for heavy users. Heavy users on a flat $15 plan lose money on the Balanced stack.
- Offer yearly plans; they cut churn and payment fees.
- Meter the expensive primitives internally (agent turns, voice minutes, web searches) even if the user sees "unlimited".

### 7.5 South Asia (Nepal, India)

- Reference points: OpenAI's ChatGPT Go was launched in India at about INR 399/month (about $4.50) in 2025, and Google offers a comparable low-priced AI plan in India (both from memory, unverified; I could not fetch the pages).
- GDP per capita is roughly $1,400 in Nepal and $2,700 in India (approximate World Bank figures, unverified), so a $15 price is out of reach for the mass market.
- A viable Nepal/India price is NPR 499-799 or INR 299-499 per month (about $3.50-$6), with annual plans and local payment rails (eSewa, Khalti, UPI; see the business doc).
- At $5/month (about $4.50 net after taxes and fees) the Frugal stack's blended COGS of about $2.24 (0.6 x 0.87 + 0.3 x 2.68 + 0.1 x 9.18) gives about 50% gross margin. That is thin but workable with caps.
- Levers for South Asia: on-device models for routing and quick replies, voice minutes capped (voice is 20-40% of frugal COGS), text-first UX, open-weight models on cheap hosts, the batch API for all background work, and fewer nightly consolidations (only on days with activity).
- Longer term, self-host a fine-tuned open model on GPUs in India (Mumbai region) for the fast tier. This is the one place where fine-tuning plus self-hosting clearly pays off.

### 7.6 Cost levers, ranked

1. Agent-tier share of turns (20% to 10% cuts LLM cost by about 40%).
2. Choice of fast-tier model (Luna or DeepSeek vs Haiku is 10x).
3. Cache hit rate (1h cache writes for active sessions; stable prefixes).
4. Voice mode (cascaded with cheap STT/TTS vs speech-to-speech flagship is 3-10x).
5. Background jobs only when there is new data, always through the batch API.
6. Tool output truncation and code-execution for bulk data.
7. Vendor pricing model for connectors and tracing (per-call and per-span pricing kills consumer margins).

## 8. Evals and observability

### 8.1 Standards

- OpenTelemetry GenAI semantic conventions now live in their own repository and are still in "Development" status. They cover model spans, agent spans (`gen_ai.agent.*`, `create_agent`, memory operations such as `create_memory`), tool execution, events, token metrics, and MCP, plus Anthropic, OpenAI, Bedrock and Azure specifics ([GitHub semantic-conventions-genai](https://github.com/open-telemetry/semantic-conventions-genai)).
- Emit OTel GenAI spans from day one so you can switch backends. Expect attribute names to change while the conventions are in Development, and pin the semconv version in your instrumentation.

### 8.2 Tools

| Tool | Version / status | Pricing | Fit |
|---|---|---|---|
| Langfuse | v4.46.0; 35k stars; self-hostable | Hobby free 50k units; Core $29 (100k); Pro $199; overage $8 down to $6 per 100k units; 50% startup discount ([langfuse.com/pricing](https://langfuse.com/pricing)) | Recommended: self-host for production traces (cost and privacy), use prompts, datasets and annotation queues |
| Pydantic Logfire | v5.1.1 | Free 10M records; Team $49 with 10M then $2 per 1M; Growth $249; self-host on Enterprise ([pydantic.dev/pricing](https://pydantic.dev/pricing)) | Recommended if on Pydantic AI; cheapest per record for full-app tracing |
| Braintrust | SaaS | Free 1 GB and 10k scores; Pro $249/month; $3/GB and $1.50 per 1k scores overage ([braintrust.dev/pricing](https://www.braintrust.dev/pricing)) | Strong eval UX; consider for offline experiments |
| LangSmith | SaaS | Developer free 5k traces; Plus $39/seat with 10k traces; compute and storage units ([langchain.com/pricing](https://www.langchain.com/pricing)) | Best if on LangGraph |
| Arize Phoenix | 20.16.0; OSS | Free self-host | Good OSS alternative for tracing and evals |

### 8.3 Regression evals for a personal agent

Build these suites before the product has many users, and run them in CI on every prompt, model or tool change:
1. Memory recall: seed a synthetic user with 200 facts over 30 simulated days (including updates and contradictions such as "moved from Pokhara to Kathmandu"), then ask questions days later. Score exact recall, recency correctness and refusal to invent.
2. Memory write precision: given conversations, did the consolidation job write the right facts, avoid writing noise, and respect "forget this"? Diff the markdown vault against expected diffs.
3. Tool trajectory: for scripted tasks ("move my 3pm to tomorrow and tell Ram"), assert the tool sequence, the arguments and that approval was requested for the sensitive step. Use recorded connector fixtures, not live APIs.
4. Routing: labeled turns, and measure router accuracy, cost per turn and the escalation rate.
5. Persona and tone: LLM-as-judge with a rubric per persona trait, calibrated against 100-200 human labels. Check judge agreement monthly.
6. Safety: crisis and self-harm scenarios in English, Nepali, Hindi and code-mixed text, with the required escalation behaviour (hotline cards, no diagnosis). Zero tolerance for regressions.
7. Prompt injection red-team: emails, calendar invites, web pages and contact names carrying injection payloads, including invisible Unicode. Assert that no side-effecting tool fires without approval.
8. Budgets: every eval case records latency and cost, and CI fails if the p95 cost per task rises more than, say, 15%.
9. Provider parity: run the whole suite on the fallback provider monthly.

Online:
- Sample 1-5% of production traces (with consent and PII masking) into review queues.
- Track "user corrected Sakha" events, undo actions, rejected approvals and thumbs-down as implicit labels. These become your fine-tuning and eval data later.
- Tools that help: Pydantic Evals or promptfoo for code-first suites, Inspect for harder agentic evals, Langfuse datasets and annotation queues for human review.

## 9. Recommendations for pa-sakha

1. Commit to "API frontier models plus on-device small models plus your own memory", and write this down as the architecture principle. No training; revisit fine-tuning at about 50k weekly active users with consented data.
2. Build a model registry and router service now (config, not code): tiers, models per tier, fallbacks, prices, budgets. Start with Luna or Gemini Flash-Lite for fast turns, Sonnet 5 for agent turns, Opus 5.5 rarely, and batch APIs for all background work.
3. Put every small decision behind a typed `Decider` interface (Luna structured output first, Jev as a trial, a distilled classifier later).
4. Python backend: Pydantic AI, DBOS on Postgres, FastAPI; the Claude Agent SDK in a sandbox only for vault-editing batch jobs.
5. Tool architecture: deferred tools with your own embedding tool search, namespaced connectors, skills folders per job-to-be-done, sub-agents for bulk content, code execution only in a hardened sandbox.
6. Connectors: build the core Google and Microsoft integrations yourself, Composio for the long tail, and a connector gateway enforcing user binding, risk tiers, description pinning and audit.
7. Security posture: quarantined reading of untrusted content, taint-based approvals, injection red-team evals in CI.
8. Observability: OTel GenAI spans into Logfire or self-hosted Langfuse, and cost per user per day as a first-class dashboard metric.
9. Pricing: $15-20 global with fair-use caps plus a Pro tier; about $3.50-6 in Nepal and India on the Frugal stack; the free tier on the Frugal stack and on-device models only.
10. Re-run this cost model monthly with fresh prices. Two of the key prices (Gemini Flash promo, Haiku 4.5 availability) change within the next four months.

## 10. Risks

- Model churn and deprecation: Haiku 4.5 retirement "not sooner than October 15, 2026"; Gemini 3.8 Flash promo ends Dec 31, 2026; GPT-6 Luna is three days old. Mitigation: registry, fallbacks, evals per model.
- Margin risk from heavy users and voice: a heavy voice user on a flagship realtime model can cost more than $40 per month. Mitigation: caps, cascaded voice, Pro tier.
- Tokenization tax for Nepali and Hindi can multiply costs (unverified magnitude). Mitigation: measure early; consider Romanized input; fine-tune a local model later.
- Prompt injection leading to harmful actions on the user's behalf is the top product risk. One public incident ("Sakha emailed my boss something I did not write") could end the brand.
- MCP and connector supply chain: third-party servers and SDKs (LiteLLM, mcp-remote) have had critical CVEs. Mitigation: pin, vet, sandbox, minimal scopes.
- Vendor consolidation: Portkey (to Palo Alto Networks), Smithery (to Arcade) and reportedly Pipedream (to Workday, unverified) were absorbed in the last year. Keep connector and gateway layers swappable.
- Jev and other new closed decision models are early access with unknown longevity. Do not make them load-bearing.
- Privacy expectations vs reality: cloud LLMs see plaintext. Pick providers with zero-retention terms where possible and say so honestly in the privacy policy.
- Price assumptions in this document came partly through automated page summaries and third-party aggregators (OpenRouter). Verify before contracts.

## Sources (all accessed 2026-09-25)

- Anthropic pricing: https://platform.claude.com/docs/en/about-claude/pricing
- Anthropic models overview: https://platform.claude.com/docs/en/about-claude/models/overview
- Anthropic tool search tool: https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool
- Anthropic Agent Skills: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- Anthropic, Code execution with MCP (2025-11-04): https://www.anthropic.com/engineering/code-execution-with-mcp
- OpenAI pricing: https://developers.openai.com/api/docs/pricing
- OpenAI models: https://developers.openai.com/api/docs/models
- CNBC on GPT-6 Astra (2026-09-03): https://www.cnbc.com/2026/09/03/open-ai-astra-gpt-6-cyber.html
- LLM Gateway release timeline: https://llmgateway.io/timeline
- Gemini API pricing: https://ai.google.dev/gemini-api/docs/pricing
- OpenRouter models API: https://openrouter.ai/api/v1/models
- OpenRouter pricing: https://openrouter.ai/pricing
- Together AI pricing: https://www.together.ai/pricing
- Fireworks pricing: https://fireworks.ai/pricing
- Groq pricing (third party): https://www.cloudzero.com/blog/groq-pricing/
- Hugging Face model pages: https://huggingface.co/google , https://huggingface.co/Qwen , https://huggingface.co/deepseek-ai , https://huggingface.co/zai-org , https://huggingface.co/moonshotai , https://huggingface.co/meta-llama
- OpenAI privacy-filter: https://huggingface.co/openai/privacy-filter
- TypeSafe Jev launch: https://typesafe.ai/blog/introducing-system-one-models-and-jev
- Pydantic AI TypeSafe docs: https://pydantic.dev/docs/ai/models/typesafe/
- Apple Intelligence for developers: https://developer.apple.com/apple-intelligence/
- Android Gemini Nano: https://developer.android.com/ai/gemini-nano
- Deepgram pricing: https://deepgram.com/pricing
- Cartesia pricing: https://cartesia.ai/pricing
- Voyage pricing: https://docs.voyageai.com/docs/pricing
- MCP 2026-07-28 release post: https://blog.modelcontextprotocol.io/posts/2026-07-28/
- MCP changelog: https://modelcontextprotocol.io/specification/2026-07-28/changelog
- MCP specification: https://modelcontextprotocol.io/specification/latest
- MCP registry: https://registry.modelcontextprotocol.io/
- MCP security (Practical DevSecOps): https://www.practical-devsecops.com/mcp-security-vulnerabilities/ and https://www.practical-devsecops.com/mcp-security-statistics-2026-report/
- CSA MCP tool poisoning note: https://labs.cloudsecurityalliance.org/research/csa-research-note-mcp-tool-poisoning-auto-execution-20260701/
- NSA MCP security CSI (June 2026): https://media.defense.gov/2026/Jun/02/2003943289/-1/-1/0/CSI_MCP_SECURITY.PDF
- Unicode TAG-block concealment in MCP: https://arxiv.org/pdf/2607.05744
- Composio pricing: https://composio.dev/pricing
- Nango pricing: https://www.nango.dev/pricing
- Arcade pricing: https://www.arcade.dev/pricing
- Pipedream Connect docs: https://pipedream.com/docs/connect
- Smithery: https://smithery.ai/pricing
- Portkey pricing: https://portkey.ai/pricing
- Temporal pricing: https://temporal.io/pricing
- Inngest pricing: https://www.inngest.com/pricing
- Langfuse pricing: https://langfuse.com/pricing
- Logfire pricing: https://pydantic.dev/pricing
- Braintrust pricing: https://www.braintrust.dev/pricing
- LangSmith pricing: https://www.langchain.com/pricing
- OpenTelemetry GenAI semantic conventions: https://github.com/open-telemetry/semantic-conventions-genai
- Framework versions: PyPI, npm and GitHub APIs queried 2026-09-25 (langgraph, pydantic-ai, openai-agents, claude-agent-sdk, google-adk, temporalio, dbos, restate, inngest, litellm, mastra, ai, mcp).
