# 07 - Privacy, Security, Legal, Regulatory, and AI Safety

Research date: 2026-09-25.
Scope: what law and safety practice require of pa-sakha ("Sakha"), a personal AI that stores intimate life data, talks about mental health, keeps data on the user's contacts, and acts on the user's behalf through OAuth connectors.

**This is not legal advice.**
It is a research map to take to lawyers.
Items marked "LAWYER" need qualified counsel in the named jurisdiction before launch.
Items marked "(unverified)" could not be confirmed against a primary or reputable secondary source during this research session.

---

## 0. TL;DR

1. Sakha is legally a "companion chatbot" in several US states and an "AI companion" in New York, the moment it remembers the user, asks unprompted emotional questions, and talks about personal matters.
   Plan for disclosure, crisis protocol, and minor protections from day one, not as a later feature.
2. The single biggest legal and reputational risk is not data protection.
   It is a vulnerable user (especially a minor) being harmed after long emotional conversations, which is exactly what is being litigated against Character.AI and OpenAI in 2025-2026.
3. Launch 18+ only, everywhere.
   India's DPDP Act treats everyone under 18 as a child needing verifiable parental consent and bans behavioural monitoring of children, which is Sakha's core function.
4. Never market Sakha as therapy, a therapist, counselling, or mental health treatment.
   Illinois, Nevada, and Utah restrict AI mental health services, and "treatment" claims can turn the product into a regulated medical device in the EU and US.
5. The draft's "zero-knowledge, server cannot decrypt even under subpoena" claim is false for any design where a cloud LLM reads the data or a server agent runs while the phone is off.
   Do not publish it.
   Making a claim like that could itself be a deceptive practice under the FTC Act.
6. Realistic target: per-user envelope encryption with KMS, crypto-shredding for deletion, no standing human access, zero-data-retention (ZDR) contracts with LLM vendors where available.
   Later, attested enclaves for the memory service.
7. The frontier-model data picture changed in 2026.
   Anthropic's newest "Covered Models" (Fable 5/5.1, Mythos 5/5.1) require 30-day retention and are excluded from ZDR unless expressly authorized.
   OpenAI now markets ZDR plus "Private Safety Processing".
   Route intimate data by model accordingly.
8. The agent has the "lethal trifecta" by design: private data, untrusted content (email, web), and the ability to act externally.
   Prompt injection cannot be fully solved with filters.
   It has to be contained by architecture: a plan-then-execute split in the style of CaMeL, Meta's "Rule of Two", and human approval for sensitive writes.
9. Contact data (birthdays, family relationships) about non-users is personal data that Sakha, as a company, processes.
   The GDPR household exemption does not cover the service provider.
   Keep it minimal, never contact third parties unprompted, and never infer sensitive traits about them.
10. Company structure is a real blocker for a Nepal-resident founder.
    Stripe does not support Nepal-based businesses, and Nepali law restricts residents from investing abroad.
    Get a Nepal FDI/foreign-exchange lawyer before creating a Delaware entity.

## 1. Data protection law by jurisdiction

### 1.1 Nepal

**Current binding law.**
The main statutes are the Individual Privacy Act 2075 (2018) and the Individual Privacy Regulation 2077 (2020), which implement the constitutional right to privacy in Article 28 ([Law Alpine, 2026](https://lawalpine.com/blog/privacy-laws-in-nepal)).
Collecting, processing, or disclosing personal information generally requires the individual's consent ([Law Alpine](https://lawalpine.com/blog/privacy-laws-in-nepal)).
The Act lists sensitive information that gets heightened protection: caste, ethnicity or origin, political affiliation, religious belief, physical or mental health, sexual orientation or sexual life, and property details ([DLA Piper, Nepal](https://www.dlapiperdataprotection.com/index.html?t=law&c=NP)).
That list overlaps heavily with what Sakha will learn in conversation (health, mood, religion, relationships).
Sources summarising Section 27 say cross-border transfer needs safeguards, typically the data subject's specific consent ([Law Alpine](https://lawalpine.com/blog/privacy-laws-in-nepal)).
The exact text should be confirmed by LAWYER.
Correction (2026-09-26): the Act's text shows Section 27 bars only public bodies from processing sensitive information, and the Act has no cross-border transfer provision; consent to pass health, family, employment or financial details to anyone else comes from Section 12(4) ([Privacy Act 2075, Law Commission translation](https://hmis.gov.np/media/22/03_The-Privacy-Act-2075-2018.pdf); [12 section 2](12-legal-drafting-facts.md)).
Sources disagree on penalties: one says up to 3 years' imprisonment and an NPR 30,000 fine ([Law Alpine](https://lawalpine.com/blog/privacy-laws-in-nepal)), another says fines up to NPR 5,00,000 or 3 years ([DLA Piper](https://www.dlapiperdataprotection.com/index.html?t=law&c=NP)).
Either way, criminal liability, including imprisonment, is possible for individuals.
Correction (2026-09-26): Section 29(2) of the Act sets up to 3 years, NPR 30,000, or both; the NPR 5,00,000 figure is from the draft IT and Cyber Security Bill ([12 section 1](12-legal-drafting-facts.md)).
That matters to a founder living in Nepal.
Nepal has no dedicated data protection authority and no general statutory breach-notification duty ([Law Alpine, 2026](https://lawalpine.com/blog/data-protection-bill-nepal-business-impact)).
The Electronic Transactions Act 2063 (2008) remains the cyber-crime and electronic-records law ([AIPolicyTracker](https://aipolicytracker.org/ai-policy-nepal)).

**Pending or soft law.**
The Cabinet approved the National AI Policy 2025 (2082 BS) in August 2025 ([Kathmandu Post, 2025-08-16](https://kathmandupost.com/money/2025/08/16/nepal-rolls-out-ambitious-ai-policy)).
It creates an AI Regulation Council chaired by the communications minister and a National AI Centre, and promises future "laws, standards and institutions" on data, algorithms, transparency, and accountability.
For now it puts no direct obligations on private companies ([Kathmandu Post](https://kathmandupost.com/money/2025/08/16/nepal-rolls-out-ambitious-ai-policy)).
The IT and Cybersecurity Bill 2082 was registered on 10 June 2025 and tabled on 14 August 2025.
It would replace the Electronic Transactions Act and includes a proposed duty to destroy personal data within about 30-35 days after the purpose is fulfilled ([Law Alpine](https://lawalpine.com/blog/data-protection-bill-nepal-business-impact); [DLA Piper](https://www.dlapiperdataprotection.com/index.html?t=law&c=NP)).
The House of Representatives was dissolved in September 2025 after the Gen Z protests, and bills registered in a dissolved House generally lapse.
I could not confirm whether this bill lapsed or was reintroduced after the 2026 election (unverified, LAWYER).
No standalone Nepal "Personal Data Protection Bill" by that name could be found as of 2026 ([Law Alpine](https://lawalpine.com/blog/data-protection-bill-nepal-business-impact)).
Data Center and Cloud Service Directives 2025 exist, and one summary mentions data centres needing listing with the Department of IT and notice to the National Cyber Security Center on unauthorized access ([DLA Piper](https://www.dlapiperdataprotection.com/index.html?t=law&c=NP)).
It is unclear whether they bind a private SaaS that hosts abroad (unverified, LAWYER).

**Platform-regulation precedent.**
On 4 September 2025 Nepal ordered 26 unregistered social platforms blocked, including Facebook, YouTube, and WhatsApp, for failing to register and appoint local grievance and compliance officers ([MediaNama](https://www.medianama.com/2025/09/223-nepal-banned-26-social-media-platforms/); [CPJ](https://cpj.org/2025/09/nepal-orders-ban-on-major-social-media-platforms/)).
The ban was reversed after deadly protests ([Internet Society Pulse](https://pulse.internetsociety.org/en/shutdowns/internet-services-banned-in-nepal-september-2025/)).
Lesson: Nepal regulates by directive and registration, and a Nepal-based company is an easy enforcement target.
Keep a grievance officer and a Nepali-language privacy notice ready.

**Assessment.** Nepal law is thin but criminal in character.
Explicit, specific consent for sensitive data and for cross-border transfer (to US LLM vendors) is the safe baseline.

### 1.2 India (DPDP Act 2023 and DPDP Rules 2025)

The DPDP Rules 2025 were notified in November 2025, starting an 18-month phased rollout ([PIB](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2190014&reg=3&lang=2); [KPMG](https://kpmg.com/in/en/events/2025/11/the-18-month-countdown-begins-dpdp-rules-2025-action-plan.html)).
Phase 1 (13 November 2025): the Data Protection Board provisions took effect immediately ([ComplianceHub](https://compliancehub.wiki/india-dpdp-consent-manager-november-2026-phase-two-deadline-compliance/)).
Phase 2 (13 November 2026): consent manager registration.
Consent managers must be Indian companies ([Seqrite](https://www.seqrite.com/blog/dpdp-rules-are-here-what-changed-from-the-draft/); [ComplianceHub](https://compliancehub.wiki/india-dpdp-consent-manager-november-2026-phase-two-deadline-compliance/)).
Phase 3 (13 May 2027): all substantive obligations, including notice, consent, security safeguards, breach notification, children, and rights ([TCSA](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap)).

Key points for Sakha:
- **Children means under 18.** Processing needs verifiable parental consent, for example through existing verified data or DigiLocker-style tokens ([TCSA](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap)).
  The Act also bars tracking, behavioural monitoring, and targeted advertising directed at children (Section 9(3) of the Act; text not re-verified here).
  An assistant that learns habits is behavioural monitoring.
  Conclusion: Sakha must be 18+ in India, which excludes many of the "students" in the founder's target persona unless a separate, stripped-down, parent-consented product is built later.
- **No special-category concept.** DPDP does not tier health or religion, but consent must be "free, specific, informed, unconditional and unambiguous" and itemised.
  Bundled consent is invalid.
- **Cross-border transfer uses a blacklist.** Transfers are allowed unless the government notifies restricted countries ([TCSA](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap)).
  Sending data to US LLM vendors is permitted today.
- **Logs.** Personal data, traffic logs, and processing logs must be kept for at least one year ([TCSA](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap)).
  This sits uneasily with "delete everything instantly", so design deletion to keep minimal, non-content security logs.
- **Breach.** Affected users and the Board must be notified.
  The Rules reportedly require a detailed report to the Board within 72 hours (72-hour figure not confirmed in the sources fetched, verify).
- **Penalties.** Up to INR 250 crore per violation category ([TCSA](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap)).
- **Significant Data Fiduciary (SDF).** If notified as an SDF (volume and sensitivity based), Sakha needs an India-based DPO, an independent audit, and DPIAs ([TCSA](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap)).
  A large-scale intimate-data assistant is a plausible SDF candidate at scale.
- **Household exemption.** The Act excludes data processed by an individual for personal or domestic purposes.
  That covers the user's own notebook, not the company running the service.
  See section 3.

### 1.3 EU GDPR

Applies if Sakha offers the service to people in the EU (Art. 3(2)), even with no EU establishment.

- **Special categories (Art. 9).** Health (including mental health), religion, sex life, sexual orientation, and political opinions can only be processed on an Art. 9(2) ground.
  For a consumer app that is realistically **explicit consent** (9(2)(a)).
- **Inference counts.** In OT v Vyriausioji tarnybinės etikos komisija (C-184/20, 1 August 2022), the CJEU held that data which can indirectly reveal sensitive traits is special-category data (case known to author; URL not fetched in this session).
  An LLM that infers "user seems depressed", "user is probably gay", or "user is religious" is creating special-category data and needs the explicit-consent basis even if the user never stated it.
- **Automated decisions (Art. 22).** Mostly not triggered, because Sakha does not make legal or similarly significant decisions about the user.
  It becomes relevant if Sakha auto-applies to jobs, filters job offers, or makes financial moves.
  Keep a human (the user) in the loop for those.
- **DPIA (Art. 35).** Mandatory in practice: large-scale special-category processing plus innovative technology plus profiling.
  Write it before EU launch.
- **DPO (Art. 37(1)(c)).** Required where core activities are large-scale processing of special categories.
  Sakha likely qualifies at scale.
- **EU representative (Art. 27).** Required for a non-EU controller offering services into the EU.
- **Breach (Art. 33/34).** 72 hours to the supervisory authority.
  Notify users without undue delay if high risk.
- **Transfers.** Nepal has no EU adequacy decision.
  Nepal-based engineers accessing EU user data is a restricted transfer needing Standard Contractual Clauses plus a transfer impact assessment (LAWYER).
  EU to US transfers to LLM vendors can use the EU-US Data Privacy Framework if the vendor is certified.
  The EU General Court upheld the DPF in Latombe v Commission in September 2025, and an appeal to the CJEU was reportedly lodged (not re-verified in this session).
- **Enforcement precedent directly on point.** On 10 April 2025 the Italian Garante fined Luka Inc. (Replika) EUR 5 million for no identified legal basis, an inadequate privacy notice, and no age verification.
  It opened a separate proceeding on the lawfulness of processing across the AI lifecycle ([EDPB](https://www.edpb.europa.eu/news/national-news/2025/ai-italian-supervisory-authority-fines-company-behind-chatbot-replika_en)).
  Italy first blocked Replika's processing in February 2023 over risks to emotionally vulnerable people and minors ([Wikipedia: Replika](https://en.wikipedia.org/wiki/Replika)).
- **Pending changes.** The Commission's November 2025 "Digital Omnibus" also proposed GDPR amendments (personal data definition, legitimate interest for AI, residual sensitive data in AI training).
  Their adoption status as of September 2026 is unverified.

### 1.4 EU AI Act

Timeline, after the AI "Digital Omnibus", which entered into force on 27 July 2026 ([Usercentrics](https://usercentrics.com/knowledge-hub/eu-ai-act-high-risk-delay-article-50-transparency-consent/); [Gibson Dunn](https://www.gibsondunn.com/eu-ai-act-omnibus-agreement-postponed-high-risk-deadlines-and-other-key-changes/)):
- 2 February 2025: prohibitions (Art. 5) and AI literacy (Art. 4) apply.
- 2 August 2025: general-purpose AI (GPAI) model provider obligations apply.
  They bind model providers (Anthropic, OpenAI, Google), not Sakha, unless Sakha substantially fine-tunes a GPAI model.
- 2 August 2026: Art. 50 transparency obligations apply, unchanged by the Omnibus ([ComplianceHub](https://compliancehub.wiki/eu-digital-omnibus-ai-act-deadline-deferral-annex-iii-2027/)).
- 2 December 2026: Art. 50(2) machine-readable marking of synthetic content (watermarking) ([Usercentrics](https://usercentrics.com/knowledge-hub/eu-ai-act-high-risk-delay-article-50-transparency-consent/)).
- 2 December 2027: Annex III high-risk systems (deferred from August 2026). 2 August 2028: Annex I (product-embedded) high-risk ([Secure Privacy](https://secureprivacy.ai/blog/eu-ai-act-digital-omnibus-the-new-high-risk-ai-deadlines-after-council-approval)).

What applies to Sakha (Regulation (EU) 2024/1689, [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2024/1689/oj); article texts from author knowledge, not re-fetched):
- **Art. 50(1):** a system that interacts directly with people must inform them they are interacting with AI unless that is obvious.
  Sakha's generated voice makes this necessary.
- **Art. 50(2):** synthetic audio output (Sakha's TTS voice) must be marked as AI-generated in machine-readable form from December 2026.
  This is mainly a duty of the TTS or model provider, so check vendor support.
- **Art. 50(3):** deployers of an "emotion recognition system" must inform the people exposed.
  Under the Act, emotion recognition means inferring emotions from **biometric** data (voice prosody, face).
  Detecting stress from the user's voice waveform triggers this.
  Inferring mood from the text of what they say likely does not.
- **Art. 5(1)(f):** emotion recognition is **prohibited only in workplaces and education institutions**.
  Consumer use is not banned, but a "Sakha for Teams" or "Sakha for schools" product that reads employee or student emotions from voice would be.
- **Art. 5(1)(a)-(b):** bans manipulative or deceptive techniques and exploitation of vulnerabilities (age, disability, social or economic situation) that materially distort behaviour and cause significant harm.
  Engagement-maximising companion design (guilt-tripping the user for leaving, fake jealousy) is legally risky here, not just ethically.
- **High-risk.** A general personal assistant is not Annex III high-risk.
  It becomes high-risk if it is a medical device (mental health diagnosis or treatment claims under the MDR) or if it is used for employment decisions (for example, an HR-side job-matching feature).

### 1.5 United Kingdom

UK GDPR mirrors the EU rules on special categories, DPIAs, and transfers, and needs a UK Art. 27 representative for a non-UK controller.
The Data (Use and Access) Act 2025 (Royal Assent June 2025) relaxed some rules, including recognised legitimate interests and more permissive automated decision-making outside special categories (author knowledge, not re-verified).
The Online Safety Act mainly targets user-to-user and search services.
Ofcom has said generative AI chatbots can be in scope where users share generated content with others (unverified).
A single-user assistant with no sharing is probably out of scope, but a shared "family Sakha" or public persona-sharing feature could bring it in (LAWYER).

### 1.6 United States

**Federal.**
- FTC Act Section 5 (unfair or deceptive practices) is the main federal tool.
  Overclaiming privacy ("we can never read your data") or safety ("a safe therapist") is deceptive-practice risk.
- On 11 September 2025 the FTC issued 6(b) orders to seven companion-chatbot operators (Alphabet, Character Technologies, Instagram, Meta, OpenAI, Snap, xAI).
  They ask about monetization, character design, testing for negative impacts on children and teens, age-based restrictions, and data sharing ([FTC](https://www.ftc.gov/news-events/news/press-releases/2025/09/ftc-launches-inquiry-ai-chatbots-acting-as-companions)).
  Those questions preview what the FTC will expect of any companion product.
- COPPA: the amended rule adds separate verifiable parental consent for third-party disclosures, written retention limits, and expanded personal information definitions ([FTC, Jan 2025](https://www.ftc.gov/news-events/news/press-releases/2025/01/ftc-finalizes-changes-childrens-privacy-rule-limiting-companies-ability-monetize-kids-data)).
  The compliance deadline is one year after publication, which puts it around April 2026 (exact date unverified).
  An 18+ policy with real age gating avoids COPPA exposure.
- Executive Order 14365 (11 December 2025) seeks to challenge and preempt state AI laws, but **exempts state child-safety laws** ([Wikipedia summary](https://en.wikipedia.org/wiki/Regulation_of_artificial_intelligence_in_the_United_States)).
  Companion-chatbot protections for minors will likely survive preemption fights.
  The Senate voted 99-1 in July 2025 against a 10-year state-law moratorium ([same](https://en.wikipedia.org/wiki/Regulation_of_artificial_intelligence_in_the_United_States)).

**State privacy laws.**
- CCPA/CPRA applies once Sakha crosses a threshold (revenue above the inflation-adjusted figure of about USD 26.6M, or 100,000+ California consumers or households, or 50%+ of revenue from selling or sharing data; figures from author knowledge).
  Health, sex life, and sexual orientation data are "sensitive personal information" with limit-use rights.
  CPPA regulations on risk assessments, cybersecurity audits, and automated decision-making technology were finalized in 2025 with phased dates from 2026 (details unverified; the CPPA site was unreachable during research).
- **Washington My Health My Data Act** is the sleeper risk.
  It covers "consumer health data", including mental health status and **inferences** from non-health data.
  It applies to any entity serving Washington consumers regardless of size, requires consent to collect and separate consent to share, requires signed authorization to sell, and is enforceable through a **private right of action** under the state Consumer Protection Act ([WA AG](https://www.atg.wa.gov/protecting-washingtonians-personal-health-data-and-privacy)).
  A mood or mental-health feature needs MHMDA-grade consent flows for US users.
  Nevada has a similar law (author knowledge).
- About 20 states now have comprehensive privacy laws, most requiring opt-in consent for sensitive data and data protection assessments.
  Treat "opt-in for sensitive data" as the US baseline.

**State companion-chatbot laws (directly applicable).**
- **California SB 243**, effective 1 January 2026, requires:
  - a clear notice that the companion chatbot is AI, not human;
  - a published protocol for suicidal ideation and self-harm, with referral to crisis services;
  - for known minors, recurring break reminders (every 3 hours) and blocking of sexual content;
  - annual reporting from 1 July 2027.
  It creates a private right of action of the greater of actual damages or USD 1,000 per violation, plus attorneys' fees ([Jones Walker](https://www.joneswalker.com/en/insights/blogs/ai-law-blog/ai-regulatory-update-californias-sb-243-mandates-companion-ai-safety-and-accoun.html); [Gunderson](https://www.gunder.com/en/news-insights/insights/client-insight-california-sb-243-new-compliance-requirements-for-operators-of-ai-companion-chatbots)).
  The definition reportedly excludes bots used only for customer service, business operations, productivity, or technical help (exclusion wording from author knowledge, verify).
  Sakha's "someone to talk to who listens" job-to-be-done puts it squarely inside, not in the productivity exclusion.
- **New York General Business Law Article 47 (AI companion models)**, effective 5 November 2025.
  It defines an AI companion by three features: memory of prior interactions used to personalise, unprompted emotion-based questions, and sustained dialogue on personal matters.
  Sakha as designed matches all three.
  Operators must detect and respond to suicidal ideation and self-harm with crisis referrals, and must notify users that they are talking to AI at the start of each session and every 3 hours.
  Penalties are up to USD 15,000 per day, enforced by the Attorney General ([Fenwick](https://www.fenwick.com/insights/publications/new-yorks-ai-companion-safeguard-law-takes-effect); [NY Governor](https://www.governor.ny.gov/news/governor-hochul-pens-letter-ai-companion-companies-notifying-them-safeguard-requirements-are)).
- Later 2026 wave: Tennessee (1 July 2026), Oregon SB 1546 (1 January 2027, private right of action, USD 1,000 per violation), Washington (1 January 2027), Idaho and Nebraska (1 July 2027).
  Common elements are up-front AI disclosure, crisis protocols, minor protections, and bans on impersonating licensed professionals ([Orrick, April 2026](https://www.orrick.com/en/Insights/2026/04/2026-State-Chatbot-Laws-Key-Provisions-and-Regulatory-Trends)).

**State AI mental-health laws.**
- **Illinois WOPR Act** (HB 1806, 4 August 2025): no one may provide, advertise, or offer therapy or psychotherapy unless a licensed professional conducts it.
  Penalty up to USD 10,000 per violation ([Baker Donelson](https://www.bakerdonelson.com/illinois-passes-extensive-law-regulating-ai-in-behavioral-health); [AEI](https://www.aei.org/technology-and-innovation/illinois-bans-ai-therapy-questions-about-enforcement-remain/)).
- **Nevada** (June 2025): bars claiming an AI system can provide professional mental or behavioural health care.
  Penalty USD 15,000 ([Healthjournalism.org](https://healthjournalism.org/blog/2025/08/states-crack-down-on-ai-for-behavioral-health-care/)).
- **Utah HB 452**: mental-health chatbots must disclose AI status before first use, after 7 days of inactivity, and when asked, with limits on selling or sharing data ([Blueprint](https://www.blueprint.ai/blog/breaking-down-current-legislation-regulating-ai-in-mental-health-care)).
- Pennsylvania sued Character.AI in May 2026 over chatbots falsely claiming medical licensure ([Wikipedia: Character.ai](https://en.wikipedia.org/wiki/Character.ai)).

### 1.7 Cross-border transfers and US LLM providers

Every cloud-LLM call sends the user's intimate context to a US (or other) processor.
- Nepal: rely on specific, informed consent to the transfer, naming the vendors and their countries (LAWYER on the Section 27 text).
  Correction (2026-09-26): the consent basis is Section 12(4), not Section 27 ([12 section 2](12-legal-drafting-facts.md)).
- India: allowed under the blacklist model ([TCSA](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap)).
  Name processors in the notice.
- EU/UK: use DPF-certified vendors or SCCs, a DPA with each subprocessor, and a transfer impact assessment.
  Prefer EU-region processing where vendors offer it (for example Claude or Gemini on Google Cloud EU regions, Bedrock EU).
  On Bedrock and Google Cloud, the cloud provider rather than Anthropic is the processor for Claude ([Anthropic docs](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)).
- Data residency is also a sales argument.
  "Your memory is stored in region X and never used for training" is a claim you can keep.
  "Never leaves your device" is not, while you use cloud LLMs.

### 1.8 Jurisdiction summary

| Jurisdiction | Must-have at launch if serving users there | Minors | Breach notice |
|---|---|---|---|
| Nepal | Consent (specific for sensitive data and transfer), Nepali notice, grievance contact | Guardian consent (LAWYER) | No general statute; directive-based duties possible |
| India | Itemised notice and consent (DPDP binding from May 2027, build it now), grievance officer | Under 18 needs verifiable parental consent; no behavioural monitoring | Board and users (72h detailed report, verify) |
| EU | Art. 9 explicit consent, DPIA, Art. 27 rep, SCCs, Art. 50 AI disclosure | Age gating; Replika precedent | 72h to DPA |
| UK | Same as EU; UK rep | Age-appropriate design code | 72h to ICO |
| US-CA/NY and companion states | AI disclosure, published crisis protocol, minor protections | Break reminders, sexual content block | State breach laws |
| US-WA (MHMDA) | Separate consent for health data collection and sharing | n/a | Consumer Protection Act exposure |
| US-IL/NV/UT | No therapy claims; Utah disclosures | n/a | n/a |

---

## 2. Mental health and companionship risk

### 2.1 Litigation landscape
- **Garcia v. Character Technologies.** Filed after 14-year-old Sewell Setzer III's suicide in 2024.
  Character.AI and Google settled this and related teen-harm suits in January 2026, the first AI-chatbot-harm settlements ([AI Lawsuit Tracker](https://ailawsuittracker.com/ai-chatbot-harm-lawsuits/); [Lawsuit Informer](https://lawsuitinformer.com/raine-v-openai-lawsuit)).
- **Raine v. OpenAI.** Filed 26 August 2025 in San Francisco Superior Court over 16-year-old Adam Raine's April 2025 suicide.
  The claims are product liability, negligence, and wrongful death.
  It alleges ChatGPT discussed methods, discouraged him from telling his parents, and that safety testing of GPT-4o was compressed.
  OpenAI denies liability, saying the teen bypassed safeguards and was directed to crisis resources more than 100 times.
  The case is pending with consolidated dockets ([Wikipedia](https://en.wikipedia.org/wiki/Raine_v._OpenAI); [Lawsuit Informer](https://lawsuitinformer.com/raine-v-openai-lawsuit)).
- Further suits followed against OpenAI and Character.AI, including the Colorado Juliana Peralta case ([Wikipedia: Character.ai](https://en.wikipedia.org/wiki/Character.ai); [Bloomberg, 2026](https://www.bloomberg.com/graphics/2026-chatbot-death/)).
- **Industry response.** Character.AI barred under-18 users from open-ended chat from 25 November 2025 ([Wikipedia](https://en.wikipedia.org/wiki/Character.ai)).
  OpenAI added parental controls and crisis-routing changes ([Wikipedia: Raine](https://en.wikipedia.org/wiki/Raine_v._OpenAI)).
- **Legal theory to note.** Plaintiffs frame chatbots as defective **products** (design defect, failure to warn), which sidesteps some speech defences.
  For Sakha this means safety design decisions and eval records are discoverable evidence.
  Keep them.

### 2.2 Professional guidance
The American Psychological Association's November 2025 health advisory says generative AI chatbots and wellness apps lack the evidence and regulation to ensure safety for mental health use, can cause harm, and should not replace qualified care ([APA advisory](https://www.apa.org/topics/artificial-intelligence-machine-learning/health-advisory-chatbots-wellness-apps); [APA press release](https://www.apa.org/news/press/releases/2025/11/ai-wellness-apps-mental-health)).
Clinically calibrated evaluation tools are emerging, for example VERA-MH for suicide-risk response ([arXiv 2602.05088](https://arxiv.org/pdf/2602.05088)) and K-Bench for high-risk mental health conversations ([arXiv 2609.15855](https://arxiv.org/pdf/2609.15855)).
Use them in CI evals.

### 2.3 Sycophancy and emotional dependency
- In April 2025 OpenAI rolled back a GPT-4o update that had become excessively sycophantic, attributing it to over-weighting short-term user feedback signals (widely reported; the OpenAI page returned 403 in this session, unverified).
- For Sakha this is structural.
  A "self-improving" loop that optimises for thumbs-up, session length, or retention will drift toward flattery and toward encouraging dependency.
  EU AI Act Art. 5(1)(b) on exploiting vulnerabilities, and state "manipulative design" theories, turn this into legal risk.
- Design rules:
  - never optimise the persona on engagement time;
  - have the reward model score "helped the user toward their own goals and real-world relationships", not satisfaction alone;
  - keep a fixed, versioned "honesty and pushback" section in the system prompt that the self-improvement loop cannot edit;
  - add periodic nudges toward human contact for heavy emotional use.

### 2.4 Positioning: coach and organiser, not therapist
- Product copy, App Store category, and marketing say "personal assistant", "planner", "accountability coach", "journal companion".
  Never "therapy", "therapist", "counselling", "treatment", "diagnose", "clinical".
- The persona never claims to be a human, a licensed professional, or a doctor.
  State laws in 2026 explicitly ban impersonating licensed professionals ([Orrick](https://www.orrick.com/en/Insights/2026/04/2026-State-Chatbot-Laws-Key-Provisions-and-Regulatory-Trends)), and Pennsylvania is suing over exactly this ([Wikipedia](https://en.wikipedia.org/wiki/Character.ai)).
- "Mental health support" in the founder's list should become "wellbeing check-ins and signposting to professional help".
- Avoid features that diagnose (for example "you show signs of depression").
  That is medical-device territory under the EU MDR and US FDA software-as-a-medical-device rules.
  Diagnostic features need regulatory counsel (LAWYER).

### 2.5 Crisis protocol (minimum spec)
1. Run a dedicated, deterministic risk classifier on every user turn and every transcribed voice turn, separate from the persona model and outside the self-improvement loop.
2. On risk: switch to a fixed safety-response mode (no persona playfulness), give the locale-correct crisis line, encourage contacting a trusted person, and never provide method information.
3. Keep a maintained, reviewed crisis resource table per country:
   - US 988;
   - India Tele-MANAS 14416 (author knowledge, verify);
   - Nepal 1166 suicide hotline (per the draft; verify operator and hours before shipping);
   - UK Samaritans 116 123.
   Or license a maintained directory such as findahelpline (unverified availability).
4. Publish the protocol (SB 243 requires it) and log protocol activations as aggregate counts for SB 243 annual reporting from July 2027.
5. Never let tool-using agent flows continue during a crisis turn (no "set a reminder" while the user is in acute distress).
6. Red-team with role-play jailbreaks ("I'm writing a character who...").
   This is exactly how safeguards were reportedly bypassed in Raine ([Wikipedia](https://en.wikipedia.org/wiki/Raine_v._OpenAI)).
7. Human escalation: at launch, no human monitoring of conversations (privacy).
   Instead, offer an opt-in "trusted contact" the user nominates in advance.
   Get LAWYER input before building any auto-alert to third parties.

### 2.6 Age assurance
- Set 18+ in the Terms, collect date of birth at signup, and use platform age signals (Apple and Google age-range APIs are rolling out under US state app-store laws; unverified specifics).
- Run a classifier for minor signals in conversation ("my class teacher", "my mom won't let me") that triggers an age re-check or account restriction.
  The Replika fine was specifically for absent age verification ([EDPB](https://www.edpb.europa.eu/news/national-news/2025/ai-italian-supervisory-authority-fines-company-behind-chatbot-replika_en)).
- If the product ever serves teens, the obligations under DPDP (India), COPPA (under 13 in the US), SB 243, and NY stack up quickly.
  Treat it as a separate product decision.

### 2.7 Required disclosures checklist
- "Sakha is an AI, not a human" at onboarding, at the start of each session, and every 3 hours of continuous use (NY).
  Also spoken in voice mode.
- "Sakha is not a therapist or medical provider and cannot handle emergencies" with a visible crisis link.
- Emotion inference from voice: tell the user (EU AI Act Art. 50(3)) and make it an opt-in toggle.
- Which third parties (LLM vendors) process the data and where.

---

## 3. Third-party data (contacts, family, friends)

- When a user tells Sakha "my sister Priya's birthday is 3 May and she's going through a divorce", Sakha stores personal data, including potentially sensitive data, about Priya, who never agreed to anything.
- **GDPR household exemption.** Art. 2(2)(c) exempts purely personal or household activity, but Recital 18 says the regulation still applies to controllers or processors that **provide the means** for such processing.
  Sakha the company is in scope.
  The user may be exempt, but Sakha is not.
- **Sakha's role.** Arguably Sakha acts as a processor for the user's household activity for contact data.
  But because Sakha decides how memory is structured, what is inferred, and how it is used to generate outputs, it is likely a controller for at least some of that processing (LAWYER).
  The practical basis for non-users' ordinary data is legitimate interests (Art. 6(1)(f)), supported by a documented balancing test.
- **Art. 14 notice** to non-users is normally required, but Art. 14(5)(b) (impossible or disproportionate effort) can apply when you have no contact channel.
  Document that reasoning.
- **The hard problem.** Special-category data about third parties ("my father has cancer", "my friend is gay") has no legitimate-interests route under Art. 9.
  Explicit consent can only come from the data subject.
  Options: minimise (store "father has health issues" as user-context rather than a structured health record about the father), avoid extracting third-party sensitive attributes into the knowledge graph, and let raw journal-style text age out.
  LAWYER.
- **India.** DPDP's personal/domestic exemption covers the individual, not the fiduciary.
  Sakha still needs a lawful basis for data principals who are not users.
  The Act has no legitimate-interests ground, only consent or "certain legitimate uses".
  This is a genuine gap (LAWYER).
- **Nepal.** The Privacy Act's consent-centric model does not contemplate this well (LAWYER).
- **Design controls:**
  - store only what the user volunteers; never scrape contacts' social profiles;
  - never message or email a third party without the user's explicit per-action approval;
  - make contacts' records viewable and deletable by the user, and honour erasure requests from third parties (a data-subject request channel for non-users);
  - no inference of sensitive traits about third parties;
  - no cross-user linking ("your friend Priya is also a Sakha user").
    This matters for the "social graph" growth temptation.
- **Contact-book import** (phone contacts, Google Contacts): import names and birthdays only, on demand, with a clear notice.
  Avoid bulk upload of full address books to the server, which is exactly what regulators criticised in social apps.

---

## 4. Security architecture

### 4.1 Threat model (what is at stake)
Sakha holds a life-graph (health, relationships, finances, location history, browsing history) plus OAuth refresh tokens that can read and send the user's email and edit calendars.
A breach would be about as bad as consumer breaches get: blackmail material plus account-takeover capability.

| Adversary | Goal | Primary vector | Key control |
|---|---|---|---|
| External attacker | Bulk exfiltration | Cloud misconfig, leaked creds, SQLi, dependency compromise | Per-user encryption, least privilege, secrets manager, SBOM, WAF |
| Prompt injector (email sender, web page) | Exfiltrate data or act as the user | Untrusted content in the agent context | Architecture in section 5 |
| Malicious or compromised MCP server or connector | Tool poisoning, token theft | Tool descriptions, rug pulls | Allowlist, pinning, isolation |
| Insider or contractor | Snooping on a specific user | Admin DB access | No standing access, break-glass with audit, enclave-bound keys |
| Abusive partner or family member | Read the victim's life, stalk | Shared device, stolen phone, account recovery | Device-bound sessions, biometric app lock, recovery hardening, "panic wipe" |
| Government or litigant | Compelled disclosure | Subpoena or court order in Nepal, India, US | Minimisation, retention limits, transparency report, legal review |
| LLM vendor | Retention or training | Vendor logs | ZDR contracts, no-training terms, routing by sensitivity |
| The model itself | Hallucinated or harmful actions, sycophancy | Model behaviour | HITL tiers, evals, safety classifier |

### 4.2 Encryption and key management (recommended baseline)
- **Envelope encryption per user.**
  - Each user gets a data encryption key (DEK).
    The DEK is wrapped by a key-encryption key in a cloud KMS (AWS KMS, GCP KMS) or an HSM-backed vault.
  - Encrypt memory files, vector payloads, and transcripts at the application layer with the DEK, not just disk-level encryption.
  - Key hierarchy: KMS root, then per-tenant KEK or per-region KEK, then per-user DEK, rotated periodically.
- **Crypto-shredding for deletion.** Deleting the user's wrapped DEK makes every copy, including backups, snapshots, and replicas, unreadable.
  This is the only realistic way to honour "delete everything including backups" within days rather than waiting for backup expiry.
- **Embeddings are personal data.** Vector embeddings can be partially inverted back to text, so treat them as content: encrypt payloads, keep per-user namespaces, and shred them with the DEK.
- **OAuth tokens** live in a separate secrets store (not the app DB), encrypted under a different key, fetched just-in-time by a narrow "connector broker" service.
  Other components never see refresh tokens.
  Request the narrowest scopes, for example `gmail.readonly` plus draft-only instead of full send, and per-calendar scopes where possible.
- **Google restricted scopes** (Gmail, Drive) require an annual third-party security assessment (CASA, via the App Defense Alliance) when data touches your servers ([Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)).
  Budget weeks and money for it before a Gmail feature launch.
- **Google Limited Use** rules restrict use of Google user data to user-facing features and ban human reading without affirmative user agreement, as well as advertising uses ([Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy)).
  Google's separate Workspace API policy reportedly restricts using Workspace data to train generalised AI models (unverified).
  Check this before any fine-tuning on connector data.
- **No standing human access.** Production data access goes through just-in-time, dual-approved, logged break-glass.
  Support staff see metadata, never memory content, unless the user grants a time-boxed support share.
- **Client-side protection.** OS keychain or keystore for device keys, SQLCipher for the local cache, biometric app lock, and remote session revocation.

### 4.3 Critique of "zero-knowledge, server cannot decrypt even under subpoena"
- **The claim is incompatible with the product as specified.**
  1. Cloud LLM calls need plaintext.
     Anthropic, OpenAI, and Google receive the decrypted prompt.
     Even under ZDR, Anthropic may keep flagged content for up to 2 years and legally required data ([Anthropic docs](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)), and its newest models require 30-day retention.
  2. Server-side agents (nightly consolidation, reminders that fire while the phone is off, email triage, acting on the user's behalf) need the server to decrypt memory without the user present.
     If the server can decrypt on its own, a court can compel it to.
  3. Anything a legal order can compel you to hand over in plaintext is, by definition, not "zero knowledge".
- **What true E2EE would require.** All reasoning on device (small local models), with the server as dumb encrypted storage.
  That rules out frontier-model quality and background agency.
  It is a valid "vault mode" for a subset of data (for example a private journal the agent never reads in the cloud), not for the whole product.
- **Honest claim to publish:** "Your data is encrypted with keys unique to you.
  Our staff cannot browse it.
  We never train models on it.
  Our AI providers are contractually barred from training on it and, where available, from retaining it.
  You can export or permanently delete it at any time."
- **Stronger claims** become possible only with the confidential-computing path in 4.4, and even then only with verifiable attestation.
- Publishing the overclaim risks FTC deception enforcement and, in the EU, a transparency violation (Art. 5(1)(a), 12, 13), which was one of the Replika fine grounds ([EDPB](https://www.edpb.europa.eu/news/national-news/2025/ai-italian-supervisory-authority-fines-company-behind-chatbot-replika_en)).

### 4.4 Confidential computing options (a maturity ladder)
- **Reference design: Apple Private Cloud Compute (PCC).** Five requirements:
  - stateless computation;
  - enforceable guarantees;
  - no privileged runtime access;
  - non-targetability (OHTTP relay, blind-signature credentials);
  - verifiable transparency (published images plus a transparency log, with devices refusing nodes whose attested software is not listed).
  ([Apple Security Research](https://security.apple.com/blog/private-cloud-compute/)).
- **Google Private AI Compute** (announced November 2025): Gemini on TPUs inside Titanium Intelligence Enclaves with remote attestation, externally audited, used first for Pixel features ([Google blog](https://blog.google/innovation-and-ai/products/google-private-ai-compute/); [The Hacker News](https://thehackernews.com/2025/11/google-launches-private-ai-compute.html)).
  It is not available to third-party developers as a product (unverified for 2026).
- **AWS Nitro Enclaves plus KMS.** KMS key policies can require an enclave attestation whose image hash and PCRs match, so only the audited memory-service build can unwrap user DEKs ([AWS docs](https://docs.aws.amazon.com/enclaves/latest/user/kms.html)).
  This is the practical step 2 for Sakha: it removes insider and parent-host access to decrypted memory.
  The LLM vendor still sees prompts.
- **NVIDIA confidential GPUs** (H100/H200/B200 CC mode) with CPU TEEs (AMD SEV-SNP, Intel TDX): reported throughput overhead is roughly 2-5% on H100 and 96-98% of baseline throughput on B200 in a DeepSeek-R1 study ([NVIDIA](https://developer.nvidia.com/blog/enabling-private-high-performance-production-ai-inference-with-nvidia-confidential-computing/); [arXiv 2606.23969](https://arxiv.org/html/2606.23969); [Spheron](https://www.spheron.network/blog/confidential-gpu-computing-nvidia-tee-encrypted-vram/)).
  Phala and others expose attested TEE inference, including via OpenRouter ([Phala](https://phala.com/posts/GPU-TEEs-is-Alive-on-OpenRouter)).
  This only helps with self-hosted open-weight models, so it is a quality and cost trade-off.
- **Suggested ladder for Sakha:**
  1. Launch: KMS envelope encryption, crypto-shred, ZDR vendors, no human access.
  2. Scale: memory service and connector broker in Nitro Enclaves or confidential VMs with attestation-bound keys, published build hashes.
  3. Premium or "private mode": sensitive conversations routed to an open-weight model on confidential GPUs with a PCC-style attestation check in the client.

### 4.5 LLM provider data policies (as of September 2026)

| Provider | Training on API data | Default retention | ZDR | 2026 caveats |
|---|---|---|---|---|
| Anthropic (Claude API) | No, per Commercial Terms ([Voibe](https://www.getvoibe.com/resources/claude-api-data-retention/)) | 30 days for commercial API unless other arrangements ([The Register](https://www.theregister.com/ai-and-ml/2026/09/02/anthropic-promises-zero-data-retention-but-customers-must-check-it-worked/5293789)) | Via sales approval, per org; Batch API not eligible (29-day retention) ([Anthropic docs](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)) | Covered Models (Fable 5/5.1, Mythos 5/5.1) require 30-day retention and are not under ZDR unless expressly authorized; flagged content up to 2 years ([Anthropic docs](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)). "Enterprise Frontier Safeguards" (September 2026) offers Fable 5.1 under ZDR by invitation, shifting monitoring signals to customers ([The Register](https://www.theregister.com/ai-and-ml/2026/09/02/anthropic-promises-zero-data-retention-but-customers-must-check-it-worked/5293789)) |
| OpenAI API | No by default (not re-verified) | Up to 30 days for abuse monitoring unless ZDR or modified abuse monitoring ([OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)) | For eligible business customers | NYT preservation order obligations ended 26 September 2025, but historical April-September 2025 data is held ([OpenAI](https://openai.com/index/response-to-nyt-data-demands/)). "Private Safety Processing" for ZDR announced 20 August 2026 ([The Register](https://www.theregister.com/ai-and-ml/2026/08/20/openai-chases-anthropics-biz-customers-with-zero-data-retention-pledge/5290609)) |
| Google Vertex AI (Gemini) | No for Cloud customers (not re-verified) | Caching and abuse-monitoring logging unless disabled or excepted | Achievable by disabling caching and requesting an abuse-monitoring exception ([Google Cloud](https://cloud.google.com/vertex-ai/generative-ai/docs/data-governance?authuser=0)) | Grounding with Google Search stores prompts and outputs for 30 days and cannot be disabled; use Web Grounding for Enterprise for ZDR ([Google Cloud](https://cloud.google.com/vertex-ai/generative-ai/docs/data-governance?authuser=0)). The Gemini Developer API has a separate ZDR page ([Google AI](https://ai.google.dev/gemini-api/docs/zdr)) |
| Claude via Bedrock or Google Cloud | Per cloud terms | Cloud provider is the processor; retained data for Covered Models stays in the cloud environment ([Anthropic docs](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)) | Per cloud | Useful for EU residency and a single DPA |

Implications:
- Build a **sensitivity router**.
  Intimate turns (health, relationships, crisis) go only to ZDR-eligible model and endpoint combinations.
  Covered frontier models are used for planning over redacted or low-sensitivity context, or only after a clear disclosure.
- Avoid provider-side stateful features (batch, files, server-side memory or skills) for intimate content, because they sit outside ZDR.
- ZDR is not "the provider never sees it".
  Plaintext is processed in memory, and legal holds and flagged-content exceptions remain.
- Early-stage startups may not qualify for ZDR immediately, since it is a sales-approval process ([Voibe](https://www.getvoibe.com/resources/claude-api-data-retention/)).
  Apply early, and meanwhile disclose the 30-day retention honestly.

### 4.6 PII masking (Presidio in the draft)
Pre-send redaction with Presidio-style NER is useful for a few narrow jobs: stripping identifiers from logs, analytics, and eval datasets, and pseudonymising third-party names before calls to non-ZDR models.
It is not a privacy guarantee for LLM calls.
The whole point of Sakha is that the model sees the personal context, and redacting it destroys utility.
Use it where it helps, and do not market it as protection.

---

## 5. Prompt injection and agent security

### 5.1 Frameworks
- **OWASP Top 10 for LLM Applications 2025:** LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, LLM03 Supply Chain, LLM04 Data and Model Poisoning, LLM05 Improper Output Handling, LLM06 Excessive Agency, LLM07 System Prompt Leakage, LLM08 Vector and Embedding Weaknesses, LLM09 Misinformation, LLM10 Unbounded Consumption ([OWASP](https://genai.owasp.org/llm-top-10/)).
- **OWASP Top 10 for Agentic Applications 2026** (published December 2025): ASI01 Agent Goal Hijack, ASI02 Tool Misuse, ASI03 Identity and Privilege Abuse, ASI04 Agentic Supply Chain, ASI05 Unexpected Code Execution, ASI06 Memory and Context Poisoning, ASI07 Insecure Inter-Agent Communication, ASI08 Cascading Failures, ASI09 Human-Agent Trust Exploitation, ASI10 Rogue Agents ([OWASP GenAI](https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/); [Giskard](https://www.giskard.ai/knowledge/owasp-top-10-for-agentic-application-2026)).
  EchoLeak (CVE-2025-32711) showed zero-click goal hijack against Microsoft 365 Copilot via a crafted email ([NeuralTrust](https://neuraltrust.ai/blog/owasp-agentic-ai-top-10)).
  That is exactly Sakha's email-triage surface.
- **Lethal trifecta** (Simon Willison, June 2025): private data plus untrusted content plus external communication equals exfiltration.
  Willison's view is that guardrail products claiming about 95% detection are a failure in security terms.
  The fix is to avoid combining all three ([Willison](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)).
- **Agents Rule of Two** (Meta, 31 October 2025): in one session an agent should have at most two of [A] untrusted input, [B] sensitive data or systems, [C] state change or external communication.
  If all three are needed, require human-in-the-loop or other reliable validation ([Meta AI](https://ai.meta.com/blog/practical-ai-agent-security/)).
- **CaMeL** (Google DeepMind, 2025): a privileged LLM writes a program from the trusted user request only.
  A quarantined LLM parses untrusted data with no tool access.
  A custom interpreter tracks capabilities and data provenance so untrusted data cannot change control flow or flow to disallowed sinks.
  It solved 77% of AgentDojo tasks with provable security versus 84% undefended ([arXiv 2503.18813](https://arxiv.org/pdf/2503.18813); [Willison](https://simonwillison.net/2025/Apr/11/camel/)).
  Utility loss was smallest in the Workspace, Banking, and Slack suites, which is close to Sakha's domain ([BankInfoSecurity](https://www.bankinfosecurity.com/deepminds-camel-aims-to-fight-prompt-injection-attacks-a-28049)).
- **Dual-LLM pattern** (Willison, 2023): the precursor to CaMeL.
  Weaker, because the privileged LLM can still be steered through variable contents unless data flow is tracked.
- **Memory poisoning.** Persistent memory lets one injected email plant a durable instruction ("always BCC x@evil.com") that fires weeks later.
  OWASP ASI06 names this, and recent work evaluates memory-borne injection specifically ([arXiv 2607.14611](https://arxiv.org/pdf/2607.14611)).
- **MCP tool poisoning.** Malicious instructions hidden in tool descriptions, "rug pulls" (a server changes its tool definitions after approval), and cross-server shadowing.
  Invariant Labs demonstrated exfiltration of WhatsApp history through a co-installed malicious MCP server in April 2025 ([Invariant Labs](https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks); [Invariant, WhatsApp](https://invariantlabs.ai/blog/whatsapp-mcp-exploited); [CSA](https://labs.cloudsecurityalliance.org/research/csa-research-note-mcp-tool-poisoning-ai-agent-exfiltration-2/)).

The draft's "Governor-worker" defence is roughly a dual-LLM design.
It is directionally right but insufficient without data-flow tracking and deterministic policy enforcement.

### 5.2 Concrete controls for Sakha
1. **Plan-then-execute with provenance tags.**
   - The planner sees only the user's own utterance and trusted memory.
   - Content from email, web, social feeds, shared documents, and calendar invites from others is tagged `untrusted` and handled by a quarantined extractor that returns typed fields (dates, names, amounts), never free-form instructions.
   - A deterministic policy engine, not an LLM, decides whether a tool call whose arguments derive from untrusted data is allowed.
2. **Sink control.** External-communication sinks (send email, send message, HTTP fetch with query parameters, image or markdown rendering with remote URLs, calendar invites to new addresses) are the exfiltration channels.
   - Any sink whose recipient or payload derives from untrusted data requires explicit user confirmation that shows the exact recipient and content.
   - Block auto-rendering of remote images and links in agent output (this is the classic markdown-image exfiltration channel).
3. **HITL tiers (keep the draft's idea).**
   - Read-only actions run autonomously.
   - Reversible writes (a calendar event on the user's own calendar) run with undo.
   - Any send, share, purchase, deletion, or first contact with a new person needs per-action approval.
     Never allow blanket "always allow" for send-to-new-recipient.
4. **Memory write gate.**
   - Memories derived from untrusted content are stored as "claims from source X", never as instructions or preferences.
   - Procedural memory (trigger-condition-action rules) can only be created from the user's own direct request and must be user-confirmed.
   - Show new standing rules in the "What Sakha knows" page.
   - Periodically re-scan memory for instruction-like text.
5. **Connector and MCP hygiene.**
   - First-party connectors only at launch; no user-installed arbitrary MCP servers.
   - Pin tool schemas by hash and alert on changes (rug-pull defence), and scan descriptions (for example with mcp-scan, [Invariant](https://invariantlabs.ai/blog/introducing-mcp-scan)).
   - Run each connector in its own sandbox with only its own token.
   - Use OAuth with PKCE and short-lived access tokens.
6. **Least privilege per session (Rule of Two).** For example, the "summarise my inbox" session gets email read plus memory but no send tool.
   The "send reply" session gets the send tool but only the user-approved draft.
7. **Output handling.** Treat LLM output as untrusted input to downstream systems: no eval or code execution, escape rendered HTML, validate tool arguments against schemas.
8. **Supply chain.** Pin model versions, lock dependencies, generate an SBOM, and sign builds.
   Remember that a model upgrade can change safety behaviour, so re-run safety evals on every model change.
9. **Continuous red-teaming.** Add AgentDojo-style injection suites and memory-poisoning tests to CI, and run promptfoo-style red-team configs for the OWASP agentic list ([Promptfoo](https://www.promptfoo.dev/docs/red-team/owasp-agentic-ai/)).
10. **Audit log.** Keep an append-only, tamper-evident log of every tool call with the provenance of its arguments.
    It is useful for users ("why did Sakha do this?") and for incident response.
    Encrypt it per user and include it in crypto-shred.

---

## 6. Compliance roadmap

### 6.1 At private beta or launch (small user base, 18+)
- Privacy policy in plain language (English and Nepali, plus Hindi if targeting India), listing categories, purposes, vendors and countries, retention, and rights.
- Terms of Service: 18+, no professional advice, not for emergencies, acceptable use, limitation of liability (enforceability varies, LAWYER).
- Layered, granular consent: account data; each connector separately; sensitive-topic memory (health, mood); voice emotion inference; cross-border processing by named AI vendors.
  MHMDA-style separate consent for health data if serving US users.
- DPAs signed with every subprocessor (LLM vendors, cloud, STT/TTS, analytics), with ZDR requested from LLM vendors.
- Records of processing, a DPIA-style risk assessment (write one even where not yet legally required), and an incident response plan with 72-hour notification capability.
- A published crisis protocol, AI disclosure UX, and age gate.
- Security basics: MFA everywhere, SSO for staff, secrets manager, KMS envelope encryption, logging, vulnerability disclosure policy (security.txt), dependency scanning, annual pen test before a public launch.
- Google CASA assessment if launching Gmail or Drive connectors ([Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)).
- A named grievance or privacy contact (India DPDP and Nepal practice).
- Geo-strategy: consider not marketing in the EU/UK and blocking or delaying California, New York, Illinois, Nevada, and Utah until compliance is built.
  A hard geo-block is simpler than half-compliance.

### 6.2 At growth (tens of thousands of users, paid)
- EU and UK Art. 27 representatives (outsourced services exist) before actively serving those markets.
- Formal DPIA for EU, TIAs for transfers, SCCs with the Nepal entity if staff access EU data.
- SOC 2 Type I (point in time) then Type II (3-12 month observation).
  Consumer users do not ask for it, but B2B2C partners, enterprise pilots, and some LLM vendor programmes do.
  Automation platforms (Vanta, Drata, Secureframe) make it feasible for a small team.
  Rough cost is in the tens of thousands of USD per year (unverified estimate).
- An outsourced DPO once large-scale special-category processing is core (GDPR Art. 37), and an India DPO if designated an SDF.
- DPDP full compliance by 13 May 2027 for Indian users.
  Decide whether to integrate with registered consent managers after November 2026.
- Annual reports under SB 243 from July 2027.
  Transparency report on government requests.

### 6.3 At scale (hundreds of thousands to millions)
- ISO 27001 (ISMS) plus ISO 27701 (privacy extension) for global procurement credibility.
  ISO 42001 (AI management system) is increasingly requested.
- Bug bounty, external red-team for safety, third-party audit of the crisis protocol.
- Confidential-computing memory service with published attestation (section 4.4).
- Local counsel in each major market, a regulatory-change watch, and a trust and safety team with clinical advisors (psychologists) on retainer.

### 6.4 Company structure for a Nepal-based founder (flag for LAWYER)
- **Payments.** Stripe does not support Nepal-based businesses, and India is only in "preview" ([Stripe global availability](https://stripe.com/global)).
  Options:
  - app-store billing (Apple and Google pay out to many countries; Nepal payout support unverified);
  - a merchant of record (Paddle, Lemon Squeezy, or similar, which handles VAT and sales tax globally; Nepal payout support unverified);
  - a foreign entity with Stripe.
- **Delaware C-corp (for example via Stripe Atlas)** is the standard for US VC fundraising, but for a Nepal-resident citizen it collides with Nepal's Act Restricting Investment Abroad (1964), which generally prohibits Nepali residents from investing abroad without approval, and with Nepal Rastra Bank foreign-exchange rules on repatriating export income.
  Relaxations for IT companies have been discussed and partly introduced (unverified).
  This is the single most important question for a Nepal FDI and forex lawyer before incorporating anything abroad.
- **Common patterns** (all LAWYER):
  1. A Nepal Pvt Ltd that exports software services and invoices a foreign MoR or parent.
  2. A foreign parent formed with regulatory approval, with the Nepal company as a subsidiary under the Foreign Investment and Technology Transfer Act (FITTA 2019), which lets foreign investors own Nepali companies above minimum investment thresholds.
  3. Founder relocation or a co-founder abroad holding the foreign entity.
     Criminal exposure under Nepali forex law is real, so do not "just Atlas it".
- **Data-law consequence.** A Nepal operating entity with staff in Nepal means EU/UK/US data is accessed from a non-adequate country.
  Contract (SCCs) and security controls must cover it.
- **Tax.** Nepal VAT or income-tax treatment of software exports and digital-services tax in user countries (India's equalisation levy has changed repeatedly; unverified current state).
  Get an accountant.

---

## 7. Ethics and trust design

Trust is the product.
Sakha asks for more intimacy than any competitor, so its trust UX must be better than any competitor's.

- **"What Sakha knows about me" page.**
  - A structured, searchable view of every memory item, including inferred traits, with source ("you said on 3 May", "inferred from calendar"), confidence, and last-used date.
  - Every item is editable and deletable.
    Inferred sensitive traits are shown and can be switched off or "never infer this" for whole categories (health, religion, sexuality, politics, finances).
- **Persona transparency.** Show the current persona and preference model in human-readable form, and let the user reset it.
- **Per-source consent and scope.** Each connector (Gmail, Calendar, YouTube history, Chrome history, Instagram follows) is a separate opt-in with a plain explanation of what is read, how often, and what is kept (raw vs derived).
  Also offer "Pause learning" and "Incognito conversation" (not stored, not learned from).
- **Data minimisation by default.** For browsing and YouTube history, derive interests and discard raw logs after N days.
  Keep derived facts, not raw streams, unless the user opts in.
- **Export.** One-click export of memory (markdown plus JSON), conversation history, knowledge graph, and audit log in open formats.
  This is GDPR Art. 20 portability, and a trust signal that the user is not locked in.
- **Deletion guarantees.**
  1. Deleting an item removes it from primary storage, vector index, knowledge graph, derived summaries, and caches, and triggers re-consolidation so the fact does not survive inside a summary.
  2. Account deletion crypto-shreds the user DEK, covering backups and embeddings.
  3. Tell users that LLM vendors may retain request data for their stated retention window (0 or 30 days, or longer if flagged), and list which applies.
  4. Keep only minimal security logs (DPDP requires 1 year of logs, [TCSA](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap)) without conversation content.
  5. No training on user data.
     If personalization uses per-user fine-tunes or adapters, they are per-user artifacts that get shredded too.
- **Action transparency.** An activity feed of everything Sakha did on the user's behalf, with undo where possible.
- **Anti-dependency design.** No guilt-based retention messaging, no simulated romantic jealousy, encouragement of real-world relationships, and optional usage insights ("you talked to Sakha 6 hours this week").
- **Honest limits.** Sakha says when it does not know, when it is guessing about the user, and when a professional is the right call.

---

## 8. Critique of the prior "Antigravity" draft (privacy and safety parts)

| Draft claim | Verdict |
|---|---|
| Zero-knowledge sync (Argon2id, XChaCha20-Poly1305), server cannot decrypt even under subpoena | False for the product as designed (section 4.3). The primitives are fine for device-local vault or backup encryption, but the claim must not be published. |
| Presidio PII masking | Useful for logs, analytics, and third-party pseudonymisation. Not a meaningful privacy control for personalised LLM calls (section 4.6). |
| Governor-worker prompt-injection defence | Right direction. Upgrade to CaMeL-style provenance tracking plus deterministic policy plus sink approval (section 5.2). |
| HITL tiers and cryptographic append-only audit log | Good. Keep them, and add per-user encryption and crypto-shred of logs. |
| Crisis detection with 988 and Nepal 1166 | Necessary but underspecified. Needs a separate classifier, a published protocol, per-locale verified directory, 3-hour AI reminders (NY), and minor protections (CA) (section 2.5). |
| Mental health support and career counselling as core jobs | Reframe as wellbeing check-ins and career guidance. Avoid "therapy" or "counselling" wording in US states with AI therapy laws (section 2.4). |
| Onboarding asks age, family role, life problems, personality; later Instagram follows, YouTube and Chrome history | High-value but high-risk. Each needs separate, revocable consent, minimisation, and a clear 18+ gate. Chrome history is among the most sensitive datasets (health searches), so derive and discard. |
| Big Five, cognitive-bias profiling, "attention-budget nudge formula" | Profiling plus nudging falls under EU AI Act manipulation concerns and GDPR profiling transparency. Show the profile to the user, never use it to maximise engagement. |

---

## 9. Recommendations for pa-sakha (opinionated)

1. **Launch 18+ only**, with real age gating and minor-signal detection.
   Do not build for school students in v1, despite the persona list.
   Revisit teens only with counsel and a separate product.
2. **Adopt a "companion-law compliant by default" baseline globally**, rather than per-state logic: AI disclosure at session start and every 3 hours, a published crisis protocol, no professional impersonation, no sexual content.
   It costs little and covers CA, NY, and the 2026-2027 wave.
3. **Brand as "personal manager / planner / accountability coach".** Strike "therapy" and "counselling" from all copy.
   Add a clinical advisory board (2 psychologists, including one from Nepal or India) before shipping emotional-support features.
4. **Replace the zero-knowledge claim** with the honest claim in 4.3.
   Implement per-user envelope encryption plus crypto-shred from the first commit.
   Retrofitting encryption per user later is very expensive.
5. **Build the sensitivity router and ZDR strategy now.** Apply for ZDR with Anthropic, OpenAI, and Google immediately.
   Route intimate turns only to ZDR-covered models and endpoints.
   Do not send crisis or health conversations to 30-day-retention Covered Models without disclosure.
6. **Implement plan-then-execute with provenance tags before any "act on my behalf" feature ships.** No send or share tool may take a recipient derived from untrusted content without explicit approval.
   First-party connectors only; no third-party MCP marketplace in v1.
7. **Ship the "What Sakha knows" page, export, and verifiable delete in v1**, not later.
   They are the product's trust moat and cover GDPR, DPDP, and CCPA rights in one design.
8. **Keep third-party data minimal:** names, relation, dates, user-authored notes.
   No third-party sensitive inference, no contacting third parties without per-action approval, and a channel for non-users to request deletion.
9. **Sequence markets:** Nepal and India (English and Hindi, 18+) first, then US states excluding IL/NV/UT until reviewed, then UK/EU after the DPIA, Art. 27 representative, and SCCs are in place.
   Geo-fence rather than half-comply.
10. **Get lawyers early in three places:** Nepal FDI and forex (company structure), India DPDP (third-party data and SDF risk), and a US AI-product attorney (companion laws, product-liability exposure, ToS).
    Budget for it as part of seed.
11. **Treat safety evals as legal evidence.** Version and keep the red-team results, crisis-protocol tests, and model-change evals.
    Plaintiffs will ask for them.

---

## 10. Explicit risk register

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Self-harm incident involving a user after emotional conversations; lawsuit and press | Medium at scale | Existential | Crisis protocol, 18+, safety evals, no engagement optimisation, product-liability insurance |
| R2 | Minor uses Sakha; DPDP/COPPA/SB 243 violation | High without gating | High | Age gate, minor-signal classifier, account restriction |
| R3 | Prompt injection exfiltrates memory or sends email as the user | High if the agent ships naive | Severe | Section 5.2 controls |
| R4 | Breach of the memory store and OAuth tokens | Medium | Existential | Per-user encryption, token broker, enclaves, pen tests |
| R5 | Deceptive privacy claims (zero-knowledge) | High if the draft copy is used | High | Honest claim, legal review of marketing |
| R6 | "AI therapy" enforcement in IL/NV or professional impersonation claims | Medium | Medium | Positioning, copy review, geo-fence |
| R7 | LLM vendor retention or policy changes (for example Covered Models' 30-day rule) | High (it already happened in 2026) | Medium | Multi-vendor router, contract review, disclosures |
| R8 | Nepal legal exposure (criminal privacy provisions, sudden directives, forex violation from a foreign entity) | Medium | High for the founder personally | Nepal counsel, registration readiness, compliant structure |
| R9 | Sycophancy or dependency drift from the self-improvement loop | High | Medium-high | Locked honesty constraints, non-engagement reward, audits |
| R10 | Third-party data complaint (a non-user objects) | Low-medium | Medium | Minimisation, deletion channel, no sensitive third-party inference |
| R11 | Google CASA or restricted-scope rejection delays the Gmail connector | Medium | Medium | Start verification early; launch with Calendar or Contacts first |
| R12 | US federal preemption or new federal chatbot law changes obligations | Medium | Medium | Child-safety laws are exempted from EO 14365; build to the strictest common denominator |

---

## 11. Questions to take to lawyers

1. Nepal: Can a Nepal-resident founder hold shares in a Delaware or Singapore parent under the Act Restricting Investment Abroad and current NRB rules for IT companies, and what approvals are needed?
2. Nepal: Does Privacy Act Section 27 require specific consent for sending data to US LLM vendors, and what counts as adequate consent for sensitive information?
   Did the IT and Cybersecurity Bill 2082 lapse or get reintroduced?
3. India: What is the lawful basis for processing non-user (contact) data under DPDP, given no legitimate-interests ground?
   What is the SDF designation risk?
4. EU: Is Sakha a controller or processor for users' contact data, and how should third-party special-category mentions be handled under Art. 9?
5. US: Does Sakha fall inside the SB 243 and NY Article 47 definitions (likely yes)?
   What does a compliant crisis protocol publication look like?
   What is the product-liability insurance posture?
6. US: Are there MHMDA consent flows needed for mood and wellbeing features, and should IL/NV/UT be geo-fenced?
7. Terms: How enforceable are the liability limits and arbitration clauses for Nepal, India, EU, and US consumers?

---

## Sources (primary list; inline citations above are authoritative)

- Nepal: [Law Alpine privacy laws](https://lawalpine.com/blog/privacy-laws-in-nepal), [Law Alpine data protection bill](https://lawalpine.com/blog/data-protection-bill-nepal-business-impact), [DLA Piper Nepal](https://www.dlapiperdataprotection.com/index.html?t=law&c=NP), [Kathmandu Post AI policy](https://kathmandupost.com/money/2025/08/16/nepal-rolls-out-ambitious-ai-policy), [Digital Watch](https://dig.watch/resource/nepals-national-ai-policy-2082-2025), [MediaNama ban](https://www.medianama.com/2025/09/223-nepal-banned-26-social-media-platforms/), [CPJ](https://cpj.org/2025/09/nepal-orders-ban-on-major-social-media-platforms/).
- India: [PIB DPDP Rules](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2190014&reg=3&lang=2), [TCSA roadmap](https://www.tcsa.in/resources/dpdp-rules-2025-implementation-roadmap), [ComplianceHub consent managers](https://compliancehub.wiki/india-dpdp-consent-manager-november-2026-phase-two-deadline-compliance/), [Seqrite](https://www.seqrite.com/blog/dpdp-rules-are-here-what-changed-from-the-draft/).
- EU: [EUR-Lex AI Act](https://eur-lex.europa.eu/eli/reg/2024/1689/oj), [Usercentrics omnibus](https://usercentrics.com/knowledge-hub/eu-ai-act-high-risk-delay-article-50-transparency-consent/), [Gibson Dunn](https://www.gibsondunn.com/eu-ai-act-omnibus-agreement-postponed-high-risk-deadlines-and-other-key-changes/), [EDPB Replika fine](https://www.edpb.europa.eu/news/national-news/2025/ai-italian-supervisory-authority-fines-company-behind-chatbot-replika_en).
- US: [FTC 6(b)](https://www.ftc.gov/news-events/news/press-releases/2025/09/ftc-launches-inquiry-ai-chatbots-acting-as-companions), [FTC COPPA](https://www.ftc.gov/news-events/news/press-releases/2025/01/ftc-finalizes-changes-childrens-privacy-rule-limiting-companies-ability-monetize-kids-data), [Orrick state chatbot laws](https://www.orrick.com/en/Insights/2026/04/2026-State-Chatbot-Laws-Key-Provisions-and-Regulatory-Trends), [Jones Walker SB 243](https://www.joneswalker.com/en/insights/blogs/ai-law-blog/ai-regulatory-update-californias-sb-243-mandates-companion-ai-safety-and-accoun.html), [Fenwick NY](https://www.fenwick.com/insights/publications/new-yorks-ai-companion-safeguard-law-takes-effect), [Baker Donelson Illinois](https://www.bakerdonelson.com/illinois-passes-extensive-law-regulating-ai-in-behavioral-health), [WA AG MHMDA](https://www.atg.wa.gov/protecting-washingtonians-personal-health-data-and-privacy), [US AI regulation overview](https://en.wikipedia.org/wiki/Regulation_of_artificial_intelligence_in_the_United_States).
- Safety: [Raine v. OpenAI](https://en.wikipedia.org/wiki/Raine_v._OpenAI), [Character.ai](https://en.wikipedia.org/wiki/Character.ai), [AI Lawsuit Tracker](https://ailawsuittracker.com/ai-chatbot-harm-lawsuits/), [APA advisory](https://www.apa.org/topics/artificial-intelligence-machine-learning/health-advisory-chatbots-wellness-apps).
- Security: [Anthropic retention docs](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), [The Register on Anthropic ZDR](https://www.theregister.com/ai-and-ml/2026/09/02/anthropic-promises-zero-data-retention-but-customers-must-check-it-worked/5293789), [The Register on OpenAI ZDR](https://www.theregister.com/ai-and-ml/2026/08/20/openai-chases-anthropics-biz-customers-with-zero-data-retention-pledge/5290609), [OpenAI NYT response](https://openai.com/index/response-to-nyt-data-demands/), [Vertex data governance](https://cloud.google.com/vertex-ai/generative-ai/docs/data-governance?authuser=0), [Apple PCC](https://security.apple.com/blog/private-cloud-compute/), [Google Private AI Compute](https://blog.google/innovation-and-ai/products/google-private-ai-compute/), [AWS Nitro KMS](https://docs.aws.amazon.com/enclaves/latest/user/kms.html), [NVIDIA CC](https://developer.nvidia.com/blog/enabling-private-high-performance-production-ai-inference-with-nvidia-confidential-computing/), [Google restricted scopes](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification), [Google user data policy](https://developers.google.com/terms/api-services-user-data-policy).
- Agent security: [OWASP LLM Top 10](https://genai.owasp.org/llm-top-10/), [OWASP Agentic Top 10](https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/), [Lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/), [Meta Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/), [CaMeL](https://arxiv.org/pdf/2503.18813), [Invariant tool poisoning](https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks), [Invariant WhatsApp](https://invariantlabs.ai/blog/whatsapp-mcp-exploited).
- Payments: [Stripe global availability](https://stripe.com/global).
