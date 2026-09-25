# 08 - Business model, market, go-to-market and product strategy

Research date: 2026-09-25.
Scope: market sizing, segments and beachhead, business models and pricing, the big-tech threat and moats, why consumer assistants fail, GTM and fundraising for a Nepal-based founder, and a critique of the Antigravity draft's business claims.
Confidence convention: a claim with a URL was read in a source during this research; "(unverified)" means it came from a secondary or search-snippet source I could not confirm, or it is my own estimate.
Many market-data sites in 2026 are themselves AI-generated aggregators, so I weight primary sources (a16z, Sensor Tower, RevenueCat, CDC, peer-reviewed papers, vendor pricing pages) far above blog roundups.

## TL;DR

1. The money in consumer AI is real but concentrated: ChatGPT and Gemini own the horizontal assistant, and the long tail monetizes through narrow, emotionally sharp jobs (companionship, journaling, ADHD planning, coding).
2. AI apps convert to paid better than non-AI apps but churn faster; retention, not acquisition, is the business problem pa-sakha must solve first.
3. OpenAI already tried the "proactive morning brief" (ChatGPT Pulse) and retired it in June 2026; a generic daily brief is not a moat or even a hook.
4. Recommended beachhead: English-speaking young adults (roughly 20-32) with ADHD or ADHD-like executive-function struggles, sold as a "personal manager that helps you follow through", not as a general assistant or a digital clone.
5. Nepal and India are the founder's research lab and second market, not the year-one revenue engine, because willingness to pay there is anchored near zero by ChatGPT Go and Google AI Plus promotions.
6. Price at $9.99-12.99/month globally (not $15-20), with a $19.99+ Pro tier for real-time voice, and roughly INR 299 / NPR 399-499 in South Asia with annual-first plans.
7. The draft's 80% gross margin at $15-20 is plausible only for light text users on cheap models; voice-heavy and agent-heavy users can be margin-negative, and a realistic blended target is 55-70%.
8. The 16-week, 4-phase infrastructure roadmap should be replaced by a concierge test, then an 8-10 week single-surface MVP that proves 30-day retention before any desktop HUD, wake word, knowledge graph or zero-knowledge sync work.

## 1. Market sizing (what the money actually looks like)

### 1.1 Horizontal AI assistants (the ceiling and the competition)

- a16z's 6th Top 100 Gen AI Consumer Apps (March 9, 2026) reports ChatGPT at 900 million weekly active users, 2.7x Gemini on web and 2.5x on mobile ([a16z, Mar 2026](https://a16z.com/100-gen-ai-apps-6/)).
- Same report: Claude paid subscribers growing 200% YoY and Gemini 258% YoY, and roughly 20% of weekly ChatGPT web users also use Gemini in a given week ([a16z, Mar 2026](https://a16z.com/100-gen-ai-apps-6/)).
- India ranks among the top markets for Western AI tools alongside the US, Brazil, UK and Indonesia ([a16z, Mar 2026](https://a16z.com/100-gen-ai-apps-6/)).
- Sensor Tower says ChatGPT became the fastest app to 1 billion mobile MAU in May 2026, and ChatGPT, Gemini and DeepSeek hold nearly 90% of time spent in AI assistant apps in Q1 2026 ([Sensor Tower State of AI 2026](https://sensortower.com/blog/state-of-ai-2026)).
- Global in-app purchase revenue from AI apps is expected to pass $4 billion in H1 2026, up 36% over H2 2025 ([Sensor Tower press release, Jun 2026](https://sensortower.com/press/sensor-tower-state-of-ai-2026-report-global-time-spent-on-generative-ai-apps-projected-to-more-than-double-year-over-year)).
- Time spent in generative AI apps is projected at 36 billion hours in H1 2026 versus 17.2 billion in H1 2025 ([Sensor Tower](https://sensortower.com/press/sensor-tower-state-of-ai-2026-report-global-time-spent-on-generative-ai-apps-projected-to-more-than-double-year-over-year)).
- ChatGPT reportedly has 50 million+ paid consumer subscribers across Go, Plus and Pro in 2026 ([Nerdynav aggregation, Aug 2026](https://nerdynav.com/chatgpt-statistics/)) (unverified).
- A reported OpenAI internal projection shows $20 Plus subscribers falling from 44 million (2025) to 9 million (2026) while cheaper Go subscribers grow from 3 million to 112 million ([Where's Your Ed At, citing leaked projections](https://www.wheresyoured.at/openai-projects-chatgpt-plus-subscriptions-to-drop-by-80-from-44-million-in-2025-to-9-million-in-2026-made-up-using-cheaper-subscriptions-somehow/)) (unverified, but directionally important).
- Implication: the price anchor for "an AI that talks to me" is collapsing toward $5-8 globally and about $4.50 in India, so pa-sakha cannot charge for generic chat.

### 1.2 AI companions (the closest emotional analog)

- Appfigures: companion apps made $82 million in H1 2025 (+64% YoY), were on track for $120 million in 2025, and had $221 million lifetime spend and 220 million downloads by July 2025 ([TechCrunch, Aug 12 2025](https://techcrunch.com/2025/08/12/ai-companion-apps-on-track-to-pull-in-120m-in-2025)).
- Revenue per download rose from $0.52 (2024) to $1.18 (2025), and the top 10% of 337 revenue-generating apps took 89% of revenue ([TechCrunch, Aug 2025](https://techcrunch.com/2025/08/12/ai-companion-apps-on-track-to-pull-in-120m-in-2025)).
- Appfigures data reported by Decrypt put romantic companion spending at $162.8 million in H1 2026 across 214 apps ([aicompanionguides summary](https://aicompanionguides.com/blog/ai-companion-statistics-2026/)) (unverified, secondary).
- Tolan (Portola) went from $1M ARR in March 2025 to $12M ARR in July 2025, with a paywall added 2-3 weeks after launch and TikTok/Instagram-driven growth ([ARR Club](https://www.arr.club/tolan/tolan-arr-hit-12m)).
- Portola raised a $10M seed (Feb 2025) and $20M Series A (Jul 2025) ([GeekWire](https://www.geekwire.com/2025/ai-companionship-app-tolan-raises-20m-to-help-more-people-grow-with-a-virtual-alien-friend/)).
- Takeaway: the whole companion category is roughly a few hundred million dollars a year, winner-take-most, and fragile; it is a useful signal of willingness to pay for "someone who knows me", not a market to enter head-on.

### 1.3 Productivity and ADHD-planning apps

- RevenueCat 2026: productivity monthly prices cluster around $8-10, productivity earns 77% of revenue from monthly plans (the highest of any category), and year-one realized LTV per payer is a median $24.95 ([RevenueCat Productivity 2026](https://www.revenuecat.com/state-of-subscription-apps-2026-productivity/)).
- North America's median monthly price is $9.99 across categories while India/SEA is about $3.75 ([RevenueCat Productivity 2026](https://www.revenuecat.com/state-of-subscription-apps-2026-productivity/)).
- Tiimo, a visual ADHD planner, claims over half a million users, charges $7.99/month or $79.99/year for Pro, and won iPhone App of the Year at the 2025 App Store Awards ([Tiimo](https://www.tiimoapp.com/), [Lifestack pricing summary](https://lifestack.ai/blog/tiimo-pricing)).
- Saner.AI positions itself as an "AI personal assistant for ADHD" with Starter at $8 and Standard at $16 per month billed yearly ($12 / $20 monthly) ([eesel summary](https://www.eesel.ai/blog/saner-ai-pricing), [Saner.AI](https://www.saner.ai/)).
- Goblin Tools keeps its web tools free with no ads, sells low-cost mobile apps and a Pro subscription, and targets neurodivergent people ([goblin.tools/About](https://goblin.tools/About)).
- Inflow, a CBT-based ADHD program app from clinicians, is YC-backed and reported a $2.3M seed ([getinflow.io](https://www.getinflow.io/)).
- I found no trustworthy top-down "AI coaching market" number; analyst TAM figures for coaching and productivity software vary by 10x and should not be put in a pitch deck (unverified category).

### 1.4 Bottom-up sizing for the recommended beachhead

- Global symptomatic adult ADHD prevalence is 6.76%, about 366 million adults in 2020, with persistent ADHD at 2.58% (140 million); the 18-24 age group contributes most cases ([Song et al., J Glob Health 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC7916320/)).
- In the US, about 15.5 million adults (6.0%) have a current ADHD diagnosis and 55.9% were diagnosed as adults ([CDC MMWR, Oct 10 2024](https://www.cdc.gov/mmwr/volumes/73/wr/mm7340a1.htm)).
- Rough SAM (my estimate): 15.5M diagnosed US adults plus a similar self-identified population across UK, Canada, Australia and English-speaking India gives 30-50 million reachable adults.
- Rough SOM (my estimate): 0.1% of that SAM paying $80/year is 30-50 thousand payers and $2.4-4M ARR, which is a credible seed-stage proof, not the endgame.
- The endgame market is "everyone who wants a personal manager", but that market is exactly where OpenAI, Google and Apple are strongest, so it must be entered from a wedge.

### 1.5 Retention benchmarks

- a16z (Dec 18, 2025): ChatGPT DAU/MAU is 36% vs Gemini 21%; month-12 paid retention is 68% for ChatGPT and 57% for Gemini; top consumer apps retain 30%+ at day 30, while Sora was below 8% at day 30 ([a16z State of Consumer AI 2025](https://a16z.com/state-of-consumer-ai-2025-product-hits-misses-and-whats-next/)).
- RevenueCat 2026: AI apps convert trials better (8.5% vs 5.6%) and earn higher realized LTV ($18.92 vs $13.59 on monthly plans), but annual-plan retention is 21.1% vs 30.7% and monthly-plan 12-month retention is 6.1% vs 9.5% for non-AI apps ([TechCrunch on RevenueCat, Mar 10 2026](https://techcrunch.com/2026/03/10/ai-powered-apps-struggle-with-long-term-retention-new-report-shows)).
- AI apps also have higher refund rates (4.2% vs 3.5%) ([TechCrunch, Mar 2026](https://techcrunch.com/2026/03/10/ai-powered-apps-struggle-with-long-term-retention-new-report-shows)).
- 55% of 3-day trial cancellations happen on day 0, so the first session decides the subscription ([RevenueCat 2026](https://www.revenuecat.com/state-of-subscription-apps)).
- Hard paywalls convert about 5x better than freemium by day 35 (10.7% vs 2.1%) ([RevenueCat Productivity 2026](https://www.revenuecat.com/state-of-subscription-apps-2026-productivity/)).
- Companion apps are commonly quoted at 8-18% day-30 retention with Chai near 22% ([Agnost blog](https://agnost.ai/blog/ai-companion-retention-benchmarks/)) (unverified, I could not read the article body).
- Generic productivity apps are quoted at about 33% day-1 and 9.6% day-30 retention, and global day-30 app retention at 5.8% in 2026 ([Userpilot](https://userpilot.com/blog/mobile-app-retention/), [UXCam](https://uxcam.com/blog/mobile-app-retention-benchmarks/)) (unverified, secondary).
- Target for pa-sakha: 25%+ day-30 retention of activated users in beta and 40%+ day-30 retention of paying users; anything under 15% means the core loop is not working, regardless of how smart the memory is.

## 2. Who pays and why (segment analysis)

| Segment | Pain intensity | Willingness to pay | Reachability for a Nepal founder | Big-tech overlap | Verdict |
|---|---|---|---|---|---|
| Students (South Asia) | Medium (exams, career confusion) | Very low; ChatGPT Go and Gemini promos free or ~$4.50 | Very high (in-person, colleges, Facebook) | High (study modes, free student plans) | Lab and later B2B2C, not first revenue |
| Early-career professionals (global) | Medium-high | Medium ($8-12) | Medium (online) | High | Good expansion segment |
| Freelancers / creators | Medium | Medium, prefer tools with direct ROI | Medium | Medium | Better served by vertical tools |
| Knowledge workers | High, but employer tools cover it | High but employer-paid | Low (enterprise sales) | Very high (Copilot, Gemini in Workspace) | Avoid initially |
| Adults with ADHD / executive-function struggles | Very high, daily | Proven ($8-20 for Tiimo, Saner, Inflow) | Medium-high (online communities, creators) | Low-medium (generic assistants do not run rituals or accountability well) | Beachhead |
| Busy parents | High | Medium-high | Low for this founder | Medium (family calendars, Google/Apple) | Later |
| Nepal / India general users | Varies | Low; RevenueCat IN/SEA median ~$3.75/month | Very high | High | Second market with local pricing |

### 2.1 Why the ADHD / executive-function wedge

- The founder's own list of jobs (day planning, reminders, deadlines, accountability, motivation, weekly review, "someone who listens and guides") is almost exactly the executive-function support job.
- The pain is daily, so a daily ritual is natural rather than forced, which directly addresses the retention cliff.
- Willingness to pay is proven by multiple paid apps in the $8-20 band, and Tiimo's App of the Year award shows platform editorial support for the category ([Tiimo](https://www.tiimoapp.com/)).
- The community is concentrated and vocal (ADHD subreddits, TikTok creators, ADHD coaches), which lowers CAC through word of mouth (community sizes unverified).
- Generic assistants wait to be asked; people with executive-function struggles are the users least likely to remember to ask, so proactivity is a feature here rather than an annoyance.
- Competitors are mostly planners (Tiimo), note/task tools (Saner) or clinical programs (Inflow); few combine voice brain-dump, long-term memory of the person, and a coach-like daily check-in (my assessment).

### 2.2 What makes this wedge dangerous

- Health-adjacent positioning invites medical-device and advertising scrutiny; pa-sakha must say "executive-function support" and never "treats ADHD" (see the legal/privacy report).
- ADHD users churn from tools too; novelty-seeking cuts both ways, so the product must stay low-friction and forgiving (no shame-based streaks).
- ADHD-related data can be treated as health data (special category under GDPR), which raises the bar on privacy engineering.
- The segment is English-first and iOS-heavy in the US, which means the first surface should probably be cross-platform mobile, not Android-only.

### 2.3 South Asia specifics

- Nepal has 29.6 million people, median age 25.3, 16.6 million internet users (56%), 14.8 million Facebook users and 4.35 million Instagram users ([DataReportal Digital 2026 Nepal](https://datareportal.com/reports/digital-2026-nepal)).
- Nepal is small as a revenue market but excellent as a research lab: the founder can run in-person interviews, cohorts and college pilots at near-zero CAC.
- India prices: ChatGPT Go is INR 399/month (about $4.50) and ran a 12-month free promotion from November 2025 that has now ended; Plus is INR 1,999 and Pro INR 19,900 ([aisubscriptioncomparison](https://aisubscriptioncomparison.com/pricing/chatgpt-india/), [Yahoo Tech](https://tech.yahoo.com/ai/chatgpt/articles/openai-offer-chatgpt-free-india-131032734.html)).
- Google AI Plus launched in India at INR 399/month with an INR 199 introductory price for six months ([TechCrunch, Dec 10 2025](https://techcrunch.com/2025/12/10/google-launches-sub-5-ai-plus-plan-in-india-to-compete-with-chatgpt-go)).
- Implication: in India, a pa-sakha tier above INR 399 must be clearly more useful than ChatGPT Go for a specific job, and INR 199-299 is the realistic range.
- Nepal payments: Google Play subscriptions can reportedly be paid with eSewa, Khalti, ConnectIPS or internet banking in NPR ([Royalsewa blog](https://www.royalsewa.com/blog/how-to-buy-youtube-premium-in-nepal-2026)) (unverified).
- Nepali prepaid dollar cards are capped at USD 500 per person per year ([NepInsights](https://nepinsights.com/technology/dollar-card-in-nepal-2026)), which constrains both users paying foreign apps and the founder paying API and cloud bills personally.
- Wallet payments (eSewa, Khalti) are mostly one-time rather than auto-renewing (unverified), so in Nepal sell prepaid monthly, quarterly and annual passes through direct web checkout plus Google Play.
- India has mature recurring rails (UPI AutoPay mandates via Razorpay/Cashfree and Google Play billing with UPI) (unverified details, standard practice).
- Apple App Store in Nepal generally requires an international card (unverified), so Android and web checkout carry Nepal.

## 3. Business models and pricing benchmarks

### 3.1 Pricing benchmarks (USD per month unless noted)

| Product | Price | Notes / source |
|---|---|---|
| ChatGPT Go | ~$8 (US, reported); INR 399 India | [Nerdynav](https://nerdynav.com/chatgpt-statistics/) (unverified US), [India](https://aisubscriptioncomparison.com/pricing/chatgpt-india/) |
| ChatGPT Plus / Pro | $20 / $200; INR 1,999 / 19,900 | [India pricing](https://aisubscriptioncomparison.com/pricing/chatgpt-india/) |
| Claude Pro / Max | $20 ($17 annual) / from $100 | [claude.com/pricing](https://claude.com/pricing) |
| Google AI Plus (India) | INR 399 (INR 199 intro) | [TechCrunch Dec 2025](https://techcrunch.com/2025/12/10/google-launches-sub-5-ai-plus-plan-in-india-to-compete-with-chatgpt-go) |
| Google AI Ultra (India) | INR 6,500 | [aiinsider](https://aiinsider.in/ai-updates/google-io-2026-announcements/) (unverified) |
| Motion Pro AI | $19 ($12.73 annual) | [alfred_ summary](https://get-alfred.ai/blog/motion-pricing) |
| Reclaim Starter | $12 ($10 annual) | [alfred_ summary](https://get-alfred.ai/blog/sunsama-vs-motion) |
| Sunsama | $25 ($20 annual) | [Ellie comparison](https://ellieplanner.com/comparisons/sunsama-vs-motion) |
| Saner.AI | $12 / $20 monthly; $8 / $16 annual | [eesel](https://www.eesel.ai/blog/saner-ai-pricing) |
| Tiimo Pro | $7.99 ($79.99/yr) | [Lifestack](https://lifestack.ai/blog/tiimo-pricing) |
| Rosebud | ~$12.99 ($107.99/yr); free plan retiring Sep 30 2026 | search summary of [rosebud.app](https://www.rosebud.app/) (unverified) |
| Replika Pro | $19.99 ($69.99/yr), new ~$120 Max tier | [eesel](https://www.eesel.ai/blog/replika-ai-pricing) (unverified) |
| Character.ai c.ai+ | $9.99 ($94.99/yr); $2.99 lite tier reported Sep 2026 | [aicompanionpick](https://www.aicompanionpick.com/character-ai-cost-pricing-guide) (unverified) |
| Tolan | $4.99/week, ~$10/month, ~$70/year | [GeekWire / 36kr coverage](https://eu.36kr.com/en/p/3378446113298949) (unverified) |
| Kin | ~$20/month premium, $189/year | [App Store listing summary](https://apps.apple.com/us/app/kin-personal-ai-advisors/id6473448146) (unverified) |
| Lindy | $29.99 / $99.99 / $199.99 per user, credit-based | [lindy.ai/pricing](https://www.lindy.ai/pricing) |

- Reading of the table: consumer "life" apps cluster at $8-13/month, prosumer AI schedulers at $12-25, agentic work assistants at $30+, and the only consumer apps above $20 are companions with heavy emotional attachment or credit-metered agent tools.

### 3.2 Model-by-model assessment

- Freemium subscription: default choice, but RevenueCat shows hard paywalls convert about 5x better, so use a short free trial after an "aha" onboarding plus a small, genuinely useful free tier for word of mouth ([RevenueCat](https://www.revenuecat.com/state-of-subscription-apps-2026-productivity/)).
- Tolan-style early paywall: Tolan paywalled 2-3 weeks after launch because inference was expensive and it gave clean retention data ([ARR Club](https://www.arr.club/tolan/tolan-arr-hit-12m)); copy this.
- Usage-based / credits: right for expensive actions (real-time voice minutes, long agent runs), wrong as the main consumer model because meters create anxiety, which is poison for an ADHD audience.
- BYOK: useful only for a technical niche; that niche is already served for free by open-source agents such as OpenClaw, which reached 68,000 GitHub stars within weeks ([a16z Mar 2026](https://a16z.com/100-gen-ai-apps-6/)); offer BYOK later on desktop as a trust feature, not a business.
- Lifetime deals: avoid, since each user carries ongoing inference cost; a limited "founding member" annual plan at a discount gives the same cash and community effect.
- B2B2C (universities, employers, ADHD coaches, clinics): strong year-2 channel; in Nepal and India, colleges and education consultancies can pay for career-guidance cohorts where consumers will not.
- Local-first paid app: good for trust positioning and margins (on-device small models for classification and retrieval), but the core reasoning still needs cloud models in 2026, so market "your memory lives with you and is exportable", not "nothing leaves your device".
- Coach marketplace (human coach plus Sakha): an attractive premium tier later ($50-150/month with human ADHD coaches reviewing weekly summaries), because human accountability is what AI alone lacks (my recommendation).

## 4. The big-tech threat and what is actually defensible

### 4.1 What the incumbents shipped by September 2026

- Apple: WWDC (June 8, 2026) introduced a Gemini-powered Siri with personal context across mail, messages, photos and calendar, on-screen awareness and in-app actions, shipping in iOS 27 in September 2026 ([Quartz](https://qz.com/apple-siri-ai-google-gemini-wwdc-2026-060826), [RedShark](https://www.redsharknews.com/apple-wwdc-2026-siri-gemini-ios-27)).
- Reports say iOS 27 Extensions let users choose a third-party AI model as default assistant ([RedShark](https://www.redsharknews.com/apple-wwdc-2026-siri-gemini-ios-27)) (unverified detail); if true, it is a distribution opening worth tracking.
- Google: Gemini Spark, a background 24/7 personal agent across Gmail, Docs, Calendar and Tasks with planned MCP support, launched as a US beta for AI Ultra at I/O 2026 ([aiinsider](https://aiinsider.in/ai-updates/google-io-2026-announcements/)) (secondary source).
- OpenAI: ChatGPT Pulse, the proactive morning brief, launched September 25, 2025 and was sunset on June 17, 2026 in favor of scheduled tasks ([TechCrunch, Sep 2025](https://techcrunch.com/2025/09/25/openai-launches-chatgpt-pulse-to-proactively-write-you-morning-briefs), [McKelvey summary of release notes](https://justinmckelvey.com/blog/chatgpt-pulse)).
- a16z judged that none of ChatGPT's new experiences (Pulse, Group Chats, Tasks, Study Mode) had broken through on usage or retention ([a16z Dec 2025](https://a16z.com/state-of-consumer-ai-2025-product-hits-misses-and-whats-next/)).
- Startups are heavily funded here too: Instinct raised $350M total at a $2.5B valuation for an agent that runs errands over text and calls, amid privacy complaints about "overly generous permissions" ([TechCrunch, Aug 26 2026](https://techcrunch.com/2026/08/26/viral-ai-startup-instinct-has-raised-350-million-at-a-2-5-billion-valuation/)).
- Others include Pally (SMS assistant, $5.2M seed with YC), Littlebird (screen-aware assistant, ~$10-11M), Today AI (China, $10M angel) and Hark (hardware, $700M Series A) ([36kr, 2026](https://eu.36kr.com/en/p/3958891568495753)) (secondary).
- Meta changed WhatsApp Business API terms to ban general-purpose AI assistants from January 15, 2026, so "Sakha on WhatsApp" is not an option ([TechCrunch, Oct 18 2025](https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform/)).

### 4.2 What is NOT a moat (be honest)

- Memory by itself: ChatGPT, Claude and Gemini all have memory, and Siri now reads personal context on-device.
- Model access or clever prompting: every competitor rents the same frontier models.
- Number of connectors: MCP commoditizes integrations, and Google and Apple own the data the connectors reach.
- A morning brief: OpenAI shipped and retired one.
- "Digital clone" branding: it sounds creepy to mainstream users and invites the Instinct-style privacy backlash.
- Voice UI and a wake word: iOS does not let third-party apps listen in the background for a custom wake word (verify in the voice/tech report), and Siri owns the hardware button.
- Local-first alone: users say they want privacy but rarely pay for it unless it is paired with a job they need done.

### 4.3 What can be defensible (in order of strength)

1. Outcome methodology plus outcome data: a coaching loop (plan, commit, check in, reflect, adjust) tuned on thousands of users' follow-through data becomes a proprietary playbook that a general assistant does not optimize for.
2. Trust as a product feature: a visible, editable, exportable "what Sakha knows about me" file, explicit data boundaries, no ads, and no training on user data; this is exactly where Instinct and Meta are weak.
3. Cross-ecosystem neutrality: a young professional with an Android phone, a Windows laptop, Google Calendar and Notion is not fully served by Siri or by Gemini alone.
4. Community and brand in a niche: an ADHD-friendly brand with creator relationships and coach partners compounds, and big tech will not speak that language.
5. Local language and local context for South Asia: Nepali/Hindi voice, local exam systems, study-abroad pipelines, local job markets; defensible because incumbents will not prioritize it, but the market is small, so it is a second moat, not the first.
6. Institutional distribution (colleges, education consultancies, employers, ADHD coaches) that incumbents do not bother to sell to.
- Switching cost from accumulated context is real but weak, because honest portability (which pa-sakha should offer) reduces lock-in; the moat has to be that Sakha uses the context better, not that it holds it hostage.

## 5. Why consumer AI assistants fail, and design responses

| Failure mode | Evidence | Design response for pa-sakha |
|---|---|---|
| Novelty cliff after week 1-2 | AI apps churn 30% faster than non-AI apps ([TechCrunch/RevenueCat](https://techcrunch.com/2026/03/10/ai-powered-apps-struggle-with-long-term-retention-new-report-shows)) | Tie every session to a user-owned commitment (today's 3 priorities), not to AI novelty |
| Blank-prompt problem | Most users do not know what to ask a general assistant (common product observation, unverified) | Sakha opens each ritual with a concrete question; brain-dump is the only input the user must learn |
| Proactivity that feels like spam | Pulse retired; a16z says new proactive features did not break through ([a16z](https://a16z.com/state-of-consumer-ai-2025-product-hits-misses-and-whats-next/)) | Max 2-3 scheduled touchpoints a day, user-chosen times, every nudge references something the user said; measure notification opt-out rate weekly |
| Content feed instead of help | Pulse was largely a personalized content brief | No news or content feed in the MVP; briefs are about the user's own day, commitments and people |
| Trust and creepiness | Instinct permission backlash ([TechCrunch](https://techcrunch.com/2026/08/26/viral-ai-startup-instinct-has-raised-350-million-at-a-2-5-billion-valuation/)); Meta AI trust incident ([a16z](https://a16z.com/state-of-consumer-ai-2025-product-hits-misses-and-whats-next/)) | Progressive permissions only when a feature needs them; no scraping of Instagram, YouTube or Chrome history in v1 |
| Unreliable actions | a16z found ChatGPT's agent "slow and buggy" ([a16z](https://a16z.com/state-of-consumer-ai-2025-product-hits-misses-and-whats-next/)) | Start with read and draft actions; writes (calendar, messages) require one-tap approval |
| Inference cost forces bad limits | Tolan paywalled early because of cost ([ARR Club](https://www.arr.club/tolan/tolan-arr-hit-12m)) | Route 80%+ of calls to cheap models, cap real-time voice to a paid tier |
| No proof of value | Users cancel when they cannot see a result | Weekly "you did what you said" report: commitments kept, streak of check-ins, a trend line the user can screenshot |
| Shame spirals (ADHD specific) | Streak-loss guilt drives uninstalls in ADHD tools (unverified, common community complaint) | Forgiving streaks (weekly target, "restart" not "fail"), no red badges |

### 5.1 The habit loop to build

- Trigger: morning notification at the user's chosen time, and a home-screen widget or lock-screen action for capture.
- Action: a 60-second voice brain-dump or a tap to accept Sakha's proposed top 3.
- Reward: an immediately clearer day (a short, realistic plan that fits the calendar) and a feeling of being understood (Sakha references yesterday's context).
- Investment: each evening check-in adds to memory, which makes tomorrow's plan better, which is the only honest form of the "gets closer to you over time" promise.
- Weekly: a Sunday review that shows outcomes and asks one reflective question; this is the moment for career and life-goal guidance.

## 6. Go-to-market

### 6.1 Sequence

1. Concierge phase (weeks 0-4): 20-30 users, founder plus an LLM behind a Telegram bot or simple app, running the morning and evening rituals by hand, to learn language, timing and what people actually dump.
2. Private beta (months 2-3): 100-300 users from ADHD communities and Nepali early-career networks, paywall on from day one of the public beta.
3. Public launch (month 4): waitlist conversion, Product Hunt, creator videos.
4. South Asia launch (months 8-9): local pricing, Nepali/Hindi voice input, college pilots.

### 6.2 Channels ranked for this beachhead

- Short-form video creators (TikTok, Instagram Reels, YouTube Shorts): Tolan's growth came from TikTok and Instagram virality ([ARR Club](https://www.arr.club/tolan/tolan-arr-hit-12m)); the format "I let an AI be my personal manager for 30 days" suits paid UGC and ADHD creators.
- ADHD communities and coaches: participate honestly in subreddits and Discords, and give ADHD coaches a free coach dashboard plus 20-30% affiliate revenue.
- Build in public: the founder story (a personal manager for everyone, built from Kathmandu) works on X, LinkedIn and YouTube and doubles as fundraising signal.
- Waitlist with referral priority: cheap and it seeds the Product Hunt launch.
- Product Hunt: one strong launch day for credibility and early adopters, not a sustained channel.
- SEO: evergreen pages ("how to plan your day with ADHD", "weekly review template", "body doubling app") and later Nepali-language career content.
- Nepal: Facebook is the dominant platform (14.8M users) with Instagram far behind (4.35M) ([DataReportal](https://datareportal.com/reports/digital-2026-nepal)), so use Facebook groups, college clubs and student ambassadors at Kathmandu campuses, plus education consultancies for study-abroad students.
- India: student ambassadors and campus tie-ups only after pricing and payments are ready; do not compete for general attention against free ChatGPT Go.
- Paid acquisition: postpone until trial-to-paid and 30-day paid retention are known; US AI-app ad spend is already $1.3B in Jan-May 2026 ([Sensor Tower](https://sensortower.com/press/sensor-tower-state-of-ai-2026-report-global-time-spent-on-generative-ai-apps-projected-to-more-than-double-year-over-year)), so paid CAC will be high.

### 6.3 North-star metric and KPIs

- North star: Weekly Ritual Users (WRU), the number of users who complete at least 3 Sakha rituals (morning plan, evening check-in or weekly review) in a week.
- Why: it measures the habit the business depends on, and it correlates with both retention and memory quality.
- Activation: user receives a first plan within 24 hours of signup and completes at least 2 evening check-ins in the first 3 days.
- Retention: D1, D7, D30 of activated users; M1, M3, M12 paid retention.
- Outcome: share of planned priorities marked done, and a weekly 1-5 "I felt in control of my week" score.
- Product-market fit: Sean Ellis survey, target 40%+ "very disappointed".
- Proactivity health: notification opt-out rate and snooze rate per touchpoint.
- Memory quality: user corrections per week in "what Sakha knows", and "Sakha remembered something useful" thumbs-up rate.
- Monetization: trial start rate, trial-to-paid (benchmark 8.5% for AI apps), refund rate (benchmark 4.2%), ARPPU by region.
- Unit economics: inference COGS per active user per month, gross margin by tier, free-user cost as a share of revenue.
- Growth: organic share of signups, referral rate, CAC by channel, payback months.

## 7. Fundraising landscape and options for a Nepal-based founder

- AI took about 80% of the roughly $300B invested in startups in Q1 2026, and median AI seed rounds grew to about $4M ([eqvista](https://eqvista.com/ai-startup-fundraising-trends/), [secondtalent](https://www.secondtalent.com/resources/ai-startup-funding-investment/)) (unverified, secondary).
- Personal assistants are a hot category (Instinct, Pally, Littlebird, Today AI), which helps narrative but means investors will ask "why you, from Nepal, against $350M competitors" ([36kr](https://eu.36kr.com/en/p/3958891568495753)).
- The honest answer investors accept is traction in a wedge: retention curves, paid conversion and a clear expansion path, not architecture.
- YC: still $500k per company ($125k for 7% plus $375k uncapped MFN SAFE), with batches heavy in AI agents and a Fall 2026 batch in progress ([roundfunded](https://www.roundfunded.com/en/blogs/yc-standard-deal-equity-explained-2026), [Dealroom](https://dealroom.co/news/155967-ordo-labs-raises-500k-seed-joins-y-combinators-fall-2026-batch/)) (secondary); remote founders from South Asia are accepted, but consumer apps need visible user growth.
- Peak XV Surge: seed-stage program for India and Southeast Asia with checks from $500k up to about $3M ([Peak XV announcement](https://www.peakxv.com/announcement/surge-extends-seed-funding-range-up-to-3-million)); a Nepal founder likely needs an India or US entity and some India market thesis.
- Antler India: a roughly $75M (INR 600 crore) pre-seed fund with day-zero investing, including solo founders ([Antler press release](https://www.antler.co/press-releases/antler-india-approaches-final-close-of-maiden-inr-600-crores-usd-75-million-pre-seed-fund)).
- Entrepreneur First runs a Bangalore program for pre-team founders (not verified in this research).
- Nepal-side: the 2025 economic reforms act allowed outward investment by IT companies earning foreign income for the first time ([Pioneer Law](https://pioneerlaw.com/resource/legal-pathway-for-nepali-companies-to-invest-abroad-through-technology-transfer/), [US State Dept 2025 ICS](https://www.state.gov/reports/2025-investment-climate-statements/nepal)).
- Local funding is small: about $258M all-time VC/PE across about 205 funded Nepali startups, with local rounds in the tens to low hundreds of thousands of dollars ([CatalX](https://catalxtech.com/blog/nepal-startup-ecosystem-2026)) (unverified).
- Government startup loans (reported NPR 2.5M collateral-free at 3%) and a reported 2026 Industrial Enterprises Act amendment with 5% corporate tax for startups exist on paper, but disbursement details were not published as of September 2026 ([Nepal Database](https://www.nepaldatabase.com/nepal-startup-funding-in-2026-whats-verified-whats-pending-and-where-founders-should-look)) (unverified, treat as optional upside).
- Practical path (my recommendation): bootstrap the concierge and MVP phases on cloud and model-provider startup credits, get a lawyer to structure a US C-corp (Delaware) with a Nepal subsidiary under the new IT outward-investment rules before taking foreign money, then apply to YC and Surge with 3 months of retention data.
- Do not raise on the vision deck alone; at $4M median AI seeds, a pre-traction Nepal founder will get worse terms than one with a retention curve.

## 8. Critique of the Antigravity draft's business claims

### 8.1 Unit economics ($0.44 / $2.50 / $7.52 COGS, $15-20 price, 80%+ margin)

- Current API list prices (fetched 2026-09-25, verify before modeling): Claude Haiku 4.5 at $1/$5 per million input/output tokens, Sonnet 5 at $2/$10, Opus 5.5 at $4/$20 ([claude.com/pricing](https://claude.com/pricing)).
- Gemini Flash-Lite class at about $0.30/$2.50, a newer Flash at $0.75/$3.75, and a Pro preview at $2/$12; Gemini Live audio at about $0.005/min in and $0.018/min out ([Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)).
- Worked estimate for an engaged text user (my assumptions): 30 model calls/day (rituals, captures, tool loops, memory extraction), 6k input and 400 output tokens each, gives about 5.4M input and 0.36M output tokens per month.
- On a Flash-Lite class model that is about $2.50/month before caching and about $1.50 with prompt caching.
- On a Sonnet-class model the same usage is about $14/month before caching and roughly $6-8 with caching.
- Nightly memory consolidation adds about $0.40/month on a cheap model or $2-2.50 on a Sonnet-class model per user (30k input, 2k output per night).
- Real-time voice at 10 minutes/day is roughly $4-5/month in audio alone on Gemini Live pricing, before context tokens (my estimate).
- Revenue side: $9.99 minus 15% store fee (small business programs) minus VAT/GST in many regions nets roughly $7-8.50; INR 299 nets roughly $2.40-2.60 after 18% GST and store fees.
- Free users cost money too: at a 10:1 free-to-paid ratio and $0.30/month per free user, each payer carries $3 of free-tier cost.
- Verdict: the draft's $0.44 casual-user COGS is plausible only with cheap models, heavy caching and low activity; the $7.52 power-user figure is optimistic if voice and background agents are included.
- 80%+ gross margin at $15-20 is achievable for light users but is not a safe blended assumption; plan on 55-70% blended, protected by model routing (80%+ of calls to the cheap tier), voice minutes capped to Pro, and yearly model price declines.
- $15-20/month is above the $8-13 band of comparable consumer life apps and equal to ChatGPT Plus and Claude Pro, which do far more; it only works for a Pro tier with voice and agent actions.
- South Asia at $15-20 is not viable; RevenueCat shows IN/SEA median monthly prices around $3.75 ([RevenueCat](https://www.revenuecat.com/state-of-subscription-apps-2026-productivity/)).

### 8.2 The 16-week, 4-phase roadmap

- The plan builds storage, orchestration, MCP, a desktop HUD, sub-500ms voice, personalization, mobile and zero-knowledge sync in 16 weeks, with five data stores (SQLCipher, sqlite-vec, KuzuDB, LanceDB, DuckDB) plus Redis.
- For a small team this is not achievable at production quality, and more importantly it builds infrastructure before anyone has shown that users come back on day 30.
- Every phase is technology-ordered; none has a user-facing success criterion.
- The strongest evidence in this report (Pulse retirement, RevenueCat AI churn) says the risk is retention, not architecture.
- Replace it with an outcome-ordered plan (section 9.4): concierge test, single-surface MVP, paywall, then expand surfaces only after the core loop retains.

### 8.3 Other business-relevant flags

- Competitor post-mortems in the draft are plausible but should be verified by the competitor report; the ones confirmed here are Pulse's retirement and Instinct's rise.
- "Hello Sakha" always-on wake word on mobile conflicts with iOS background-audio rules and battery life (verify in the voice report); use Action Button, Siri/App Intents shortcuts, widgets and lock-screen controls instead.
- Onboarding that asks for Instagram follows, YouTube history and Chrome history in the first week will kill conversion and trust; make these later, opt-in "teach Sakha more" steps with visible benefit.
- Crisis detection and hotline routing (Nepal 1166) is necessary but positions the product near mental-health care; keep the product framed as a manager and coach, with clear escalation, not as therapy.

## 9. Recommendations

### 9.1 Positioning statement

For ambitious young adults who struggle to turn intentions into action, Sakha is a personal manager in your pocket that plans your day with you, remembers what matters to you, and checks in like a trusted friend, so you actually follow through.
Unlike ChatGPT, Gemini or Siri, which wait for you to ask and optimize for answers, Sakha runs a daily ritual built on your own goals and shows you every week that you are getting more done.
Your memory stays yours: readable, editable and exportable, never sold and never used for ads.
Tagline candidates: "Everyone deserves a personal manager." and "The friend who helps you follow through."

### 9.2 Beachhead segment

- Primary: English-speaking adults roughly 20-32 with ADHD or ADHD-like executive-function struggles, students and early-career professionals first, reached through ADHD creators, coaches and communities.
- Research lab: Nepali early-career people and final-year students in Kathmandu, used for in-person interviews, concierge tests and Nepali/English voice testing.
- Expansion order: all "overwhelmed" young professionals, then South Asia students with a career-guidance module sold partly through colleges and consultancies, then busy parents and families.
- Explicitly not first: knowledge workers inside enterprises, general "digital clone" users, and companion/romance seekers.

### 9.3 Pricing plan

Global (USD):

| Tier | Price | Includes |
|---|---|---|
| Free | $0 | Morning plan and evening check-in (text), 20 captures/day, 14-day memory window, no connectors |
| Plus | $9.99/month or $79.99/year, 7-day trial | Unlimited captures and voice notes, full long-term memory, Google Calendar and task connectors, weekly review, desktop capture app when ready |
| Pro | $19.99/month or $159.99/year | Everything in Plus, real-time voice conversation (about 300 minutes/month), proactive agent actions with approval, priority models |
| Coach+ (year 2) | $59-99/month | Pro plus a human ADHD or career coach reviewing weekly summaries |

South Asia:

| Market | Plus | Pro | Payment |
|---|---|---|---|
| India | INR 299/month or INR 2,499/year; student INR 199 | INR 799/month | Google Play billing with UPI, web checkout with UPI AutoPay |
| Nepal | NPR 449/month, NPR 1,199/quarter, NPR 3,999/year; student NPR 299 | NPR 1,199/month | Google Play (eSewa/Khalti where supported), direct eSewa/Khalti prepaid passes on web |

- Founding-member offer at public launch: 40% off the first year for the first 1,000 annual subscribers, instead of a lifetime deal.
- Keep South Asia tiers text-first and cheap-model-first so they stay margin-positive, and gate real-time voice behind Pro.
- Revisit prices after 90 days of trial-to-paid and M1 retention data per region.

### 9.4 MVP scope that proves value in 30 days of use

Must have:
- One mobile app (cross-platform) with push notifications, a home-screen widget and quick capture.
- Voice-note and text brain-dump that Sakha turns into tasks, commitments, people and notes.
- Morning plan at a user-chosen time: 3 priorities that fit the calendar, with a one-tap accept.
- Evening check-in in under 2 minutes: what got done, what moves, one line of reflection.
- Sunday weekly review with a visible outcome report and one goal question.
- Memory v1: a structured profile plus episodic log, shown to the user as an editable "What Sakha knows about me" page with export.
- Google Calendar read access and built-in tasks (one external task connector at most).
- Onboarding in under 5 minutes with 6-8 questions, delivering the first plan within 24 hours.
- Paywall, analytics for all KPIs in section 6.3, crisis-language detection with escalation.

Explicitly out of MVP:
- Desktop floating HUD, wake word, real-time duplex voice, knowledge graph database, zero-knowledge sync, social-media and browsing-history ingestion, autonomous write actions, multi-persona avatars, own model training.

30-day success criteria (go / no-go for expansion):
- 25%+ of activated users still completing rituals on day 30.
- Retained users complete at least 4 rituals per week on average.
- 40%+ "very disappointed" in a Sean Ellis survey of users active 2+ weeks.
- Trial-to-paid at or above 8.5%, refund rate under 5%.
- Notification opt-out under 10% per month.
- Blended inference COGS under $2 per paying user per month.

### 9.5 Twelve-month milestones (October 2026 to September 2027)

| Month | Milestone | Proof |
|---|---|---|
| 1 (Oct 2026) | 30 interviews (15 ADHD community, 15 Nepal early-career); concierge test with 20 users | Written insight doc, 3-week concierge retention |
| 2-3 (Nov-Dec 2026) | MVP built and in private beta with 100-300 users; waitlist live | D30 at least 20% of activated users |
| 4 (Jan 2027) | Public launch, paywall on, Product Hunt, first 10 creator videos | 1,000+ signups, trial-to-paid measured |
| 6 (Mar 2027) | 5,000 MAU, 300+ payers, about $3k MRR | D30 25%+, M1 paid retention 70%+; apply to YC and Surge |
| 8-9 (May-Jun 2027) | Desktop capture app, Pro real-time voice, South Asia pricing, first Nepal college pilot | Gross margin 60%+, first B2B2C contract |
| 12 (Sep 2027) | 20-30k MAU, 1,500-2,500 payers, $15-25k MRR | Seed-ready retention curves and cohort LTV |

## 10. Risks (explicit)

- Big-tech bundling: Siri personal context (iOS 27) and Gemini Spark are free or bundled, and a general "plan my day" will feel "good enough" to many users.
- Well-funded startups (Instinct at $2.5B) can outspend pa-sakha on acquisition and talent.
- Retention: AI apps churn about 30% faster than non-AI apps; if day-30 is under 15%, no amount of memory architecture will save the business.
- Health-adjacent claims: any wording that implies treatment of ADHD or depression creates regulatory and app-store risk.
- Privacy backlash: sensitive personal and health-like data demands strong security from day one; one leak ends a trust-positioned brand.
- Unit economics: voice and agents can make power users margin-negative without caps and routing.
- South Asia monetization: low willingness to pay and big-tech promotions can keep regional ARPU near $2.
- Founder operations: Nepal's USD 500/year dollar-card cap, foreign-exchange paperwork and outward-investment rules make paying API bills and raising foreign capital slower until a foreign entity exists.
- Platform dependency: WhatsApp already bans general-purpose AI bots; iOS restricts background listening; app-store fees take 15-30%.
- Scope creep: the founder's vision covers 15+ jobs; trying to do them all in year one is the most likely failure mode.
