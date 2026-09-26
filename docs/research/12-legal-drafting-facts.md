# 12 - Facts behind the policy drafts: Nepal and India law, vendor retention, Telegram, crisis lines

Research date: 2026-09-26.
Scope: verify every external fact the drafts in [docs/legal/](../legal/README.md) rely on, before counsel review (#21, #1).
**This is not legal advice.**
Confidence: P means the primary text was read, S means a secondary source, U means unverified or conflicting.

## 1. What changed from earlier reports

1. **Nepal Privacy Act section 27 is not a cross-border transfer rule.**
   Section 27(1) says "A public body shall not process, or cause to be processed, any sensitive personal information"; 27(2) lists the sensitive categories ([Privacy Act 2075, Law Commission translation](https://hmis.gov.np/media/22/03_The-Privacy-Act-2075-2018.pdf), P).
   The Act has no provision on transferring data abroad; the words "abroad", "foreign" and "outside Nepal" do not occur in it (P).
   [07 section 1.1](07-privacy-legal-safety.md) repeated a secondary summary that called section 27 a transfer rule; it is corrected in place.
2. **The Nepal penalty is NPR 30,000, not NPR 500,000.**
   Section 29(2): imprisonment up to three years, a fine up to thirty thousand rupees, or both (P).
   The NPR 500,000 figure belongs to the draft IT and Cyber Security Bill ([DLA Piper Nepal](https://www.dlapiperdataprotection.com/index.html?t=law&c=NP), S).
3. **Gemini API paid tier keeps prompts and responses for 55 days**, not 30 ([Gemini API usage policies](https://ai.google.dev/gemini-api/docs/usage-policies), P); the model registry now records 55 and [10 section 3.1](10-model-registry.md) is corrected.
4. **Telegram forbids building datasets from bot data**, which conflicts with collecting pilot transcripts for evals (section 5).

## 2. Nepal: Individual Privacy Act 2075 (2018) and Regulation 2077 (2020)

Primary texts: [Act, English](https://hmis.gov.np/media/22/03_The-Privacy-Act-2075-2018.pdf) (mirror of the [Law Commission page](https://lawcommission.gov.np/content/12261/12261-the-privacy-act-2075/)); [Regulation, Nepali, amended to Chaitra 2081](https://www.moljpa.gov.np/public/uploads/5ca14158-ccd5-4542-bb0b-4254f4a8971e.pdf).

| Provision | What it says | Effect on Sakha | Conf |
|---|---|---|---|
| s.12(2) | Consent is required "while collecting personal or family data of any person" | Consent at sign-up and in the pilot | P |
| s.12(3) | Data collected by a body corporate is used "only for the purpose for which such data have been collected" | Purposes listed in the notice; no secondary use | P |
| s.12(4) | No one may, without consent, "provide ... to anyone else" details of health examination, property and income, employment, family matters, biometrics, signature, political affiliation, business or transactions | Sending such content to AI model providers needs consent; this, not s.27, is the basis for the separate transfer consent | P |
| s.23(1) | "No one except the official authorized under law or the person permitted by such official shall collect, store, protect, analyze, process or publish the personal information of any person" | Open question for counsel: does a private SaaS need authorization, or does consent suffice? | P |
| s.23(2)-(4) | Information may be collected with consent "for the purpose of conducting any study, research or collection of public opinion", after fully informing the person of time, content, nature and objective of collection | The pilot fits this route; the pilot notice states these items | P |
| s.27 | Public bodies may not process sensitive information; lists caste or ethnicity, political affiliation, religion, physical or mental health, sexual orientation or life, property | Applies to public bodies; the list is still the right definition of "sensitive" for our consent design | P |
| s.29-31 | Offences include breaches of s.12(4) and s.23; up to 3 years, NPR 30,000, or both; complaint to the District Court within three months; compensation | Criminal exposure for the individual founder | P |
| Regulation r.10-11 | No collection without consent; notice of use before collection; use limited to the stated purpose | Same as above | P (Nepali text) |
| Retention and user rights | No retention period; the correction right (s.28, r.12-14) binds public bodies only | Our deletion and access rights go beyond Nepal law | P |

Pending law: the IT and Cyber Security Bill 2082 lapsed when the House was dissolved in September 2025 ([Khabarhub](https://english.khabarhub.com/2026/23/540521/), S); in June 2026 the ministry approved new AI, cybersecurity and IT drafts in principle, not yet tabled ([Kathmandu Post, 2026-06-16](https://kathmandupost.com/national/2026/06/16/parliament-likely-to-face-business-crunch-after-budget-talks-as-bills-dry-up), S).
The Data Center and Cloud Service Directives 2025 encourage in-country storage ([DLA Piper Nepal](https://www.dlapiperdataprotection.com/index.html?t=law&c=NP), S); whether they bind a private SaaS hosting abroad is a counsel question.

## 3. Nepal: outward investment and foreign exchange (for the counsel brief)

| Rule | What it says | Conf |
|---|---|---|
| Act Restricting Investment Abroad 2021 BS (1964), s.3 | "No one shall make any kind of investment abroad" unless exempted by Gazette notice; "investment" includes foreign securities; penalty up to the amount invested and six months ([text](https://www.nepalarchives.com/content/act-restricting-investment-abroad-20211964/)) | S |
| Foreign Exchange (Regulation) Act 2019 BS, s.10A (2025 amendment) | Permits outward investment by IT industries, exempted industries and under FITTA s.7A, on NRB conditions ([nepallaws](https://nepallaws.com/Laws/foreign-exchange-regulation-act-2019/section-10a-regulation-of-investment-abroad/)) | S |
| FITTA s.7A (amended 2025-03-31) | Technology-transfer exports and foreign branches; foreign earnings may be invested abroad with NRB approval ([Pioneer Law](https://pioneerlaw.com/resource/legal-pathway-for-nepali-companies-to-invest-abroad-through-technology-transfer/)) | S |
| NRB bylaw amendment (about 2025-06-18) | IT industry registered under the Industrial Enterprises Act 2076 with IT export earnings for 3 consecutive fiscal years; cap is the lowest of paid-up capital, 50% of 3-year average foreign earnings, or USD 1M; IT businesses only; decision in 15 working days ([Infinity](https://infinitynp.com/insights/abroad-investment-nepal-it-companies-fera-nrb), [Law Bhandari](https://lawbhandari.com/publication/nepal-opens-door-for-investment-in-abroad)) | S |
| In practice | Three companies approved to invest USD 2.5M abroad in December 2025 ([New Business Age](https://www.newbusinessage.com/news/46645/three-companies-receive-approval-to-take-capital-abroad/)) | S |
| FITTA minimum for a foreign parent | NPR 20M since 2022-10-14; a 2023-10-02 notice exempts listed IT categories (software, data processing, cloud and hosting, BPO) ([Law Gandhi](https://www.lawgandhi.com/foreign-investment-in-nepal-negative-list-minimum-threshold/), [US State Dept 2025 ICS](https://www.state.gov/reports/2025-investment-climate-statements/nepal)) | S |
| Individual resident holding foreign shares | No route under s.10A for an individual resident; founder shares in a Delaware company likely breach the 2021 BS Act ([OGBB](https://ogbb.law/blogs/investment-abroad-by-a-nepali-entity-and-a-person/)); no reported prosecution found | S, U |
| Dollar cards | Individuals USD 500 a year; IT firms USD 3,000, up to 5,000 against export earnings; an April 2026 directive amendment reportedly adds more; circular numbers not found ([Common Law](https://commonlaw.com.np/publications/ecom-card-virtual-dollar-card-nepal)) | U |

## 4. India: DPDP Act 2023 and Rules 2025

Primary texts: [DPDP Rules 2025, G.S.R. 846(E), 13 November 2025](https://www.meity.gov.in/documents/act-and-policies/digital-personal-data-protection-rules-2025-gDOxUjMtQWa); [DPDP Act 2023](https://www.indiacode.nic.in/bitstream/123456789/22037/1/a2023-22.pdf).

| Provision | What it says | Conf |
|---|---|---|
| Rule 1 | Rules 1, 2, 17-21 in force on publication; Rule 4 (consent managers) one year later (2026-11-13); Rules 3, 5-16, 22, 23 eighteen months later (2027-05-13) | P |
| Rule 3(a) | Notice "presented and be understandable independently of any other information" | P |
| Rule 3(b) | Clear and plain language; at least an itemised description of the personal data and the specified purposes | P |
| Rule 3(c) | The communication link to withdraw consent "with the ease of doing so being comparable to that with which such consent was given", to exercise rights, and to complain to the Board | P |
| Rule 14(3) | Grievances answered within "a reasonable period not exceeding ninety days", published on the website or app | P |
| Act s.2(f), s.9 | A child is under 18; verifiable parental consent; no "tracking or behavioural monitoring of children" | P |
| Timeline change | MeitY proposed in January 2026 to shorten the timeline for Significant Data Fiduciaries; no amending notification found by 2026-09-23 ([dpdprules.org](https://dpdprules.org/timeline)) | S |

## 5. Vendors

| Vendor | Fact | Source | Conf |
|---|---|---|---|
| OpenAI API | Abuse-monitoring logs kept "for up to 30 days, unless longer retention is required by law"; no training unless opted in; ZDR by approval, for eligible endpoints | [your data](https://developers.openai.com/api/docs/guides/your-data) | P |
| Anthropic API | Inputs and outputs deleted within 30 days; flagged content up to 2 years; no training without express permission; ZDR by arrangement, excluding Files, Batch, code execution, MCP connector and skills; Fable 5.x and Mythos 5.x require 30-day retention | [privacy center](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data), [API retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) | P |
| Google Gemini API (paid) | Not used to improve products; prompts, context and responses kept 55 days for abuse detection; free tier is used for improvement and human review | [terms](https://ai.google.dev/gemini-api/terms), [usage policies](https://ai.google.dev/gemini-api/docs/usage-policies) | P |
| Telegram | Bot chats are cloud chats, not end-to-end encrypted; bots receive every message plus name, username and photos | [privacy policy 3.3.2, 6.3](https://telegram.org/privacy) | P |
| Telegram bot terms | s.4: an accessible privacy policy; s.4.2: delete on request and delete all Bot Platform data when the bot stops; s.4.3: "Always prohibited uses include any form of data collection aimed at creating large datasets, machine learning models and AI products"; s.4.4(a): encrypted at rest, separate from its key | [bot developer terms](https://telegram.org/tos/bot-developers) | P |
| Pydantic Logfire | EU region is GCP europe-west4 (Netherlands); retention 30 days on Personal and Team; custom DPAs listed only for Enterprise | [data regions](https://pydantic.dev/docs/logfire/manage/data-regions/), [pricing](https://pydantic.dev/pricing) | P; DPA availability on lower plans S (ask sales) |
| WorkOS | DPA built into the subscription terms, with SCCs and the UK Addendum for transfers to the US; data hosted in the US; 14-day objection window for new subprocessors | [DPA](https://workos.com/legal/data-processing-addendum) | P; US-only hosting S |
| AWS | ap-south-1 is Asia Pacific (Mumbai) | [regions](https://docs.aws.amazon.com/global-infrastructure/latest/regions/aws-regions.html) | P |

## 6. Crisis lines

| Country | Line | Operator | Hours, cost, languages | Source | Conf |
|---|---|---|---|---|---|
| Nepal | 1166 National Suicide Prevention Helpline | Ministry of Health and Population, Mental Hospital Lagankhel, staffed by TPO Nepal | 24/7; free on Nepal Telecom and Ncell; Nepali and English | [WHO Nepal, 2022](https://www.who.int/nepal/news/detail/09-12-2022-Nepal-National-Suicide-Prevention-Helpline-Service-helping-save-lives), [Ncell](https://www.ncell.com.np/en/about/media-room/press-release/national-suicide-prevention-helpline-1166-accessible-from-ncell-network) | P for 2022; still active in 2026 is S |
| Nepal | 1660-010-2005 | TPO Nepal | 9:00-17:00 daily; free on Nepal Telecom | [TPO Nepal](https://www.tponepal.org/contact-us/) | P |
| Nepal | 100 police, 102 ambulance | Government | 24/7 | [emergencynumbers.org](https://emergencynumbers.org/country/NP/) | S |
| India | Tele-MANAS 14416 or 1-800-891-4416 | Ministry of Health and Family Welfare | 24/7, toll-free, 20+ languages | [PIB](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2177389), [Tele-MANAS](https://telemanas.mohfw.gov.in/) | P via search snippets (sites unreachable) |
| India | 112 | Emergency Response Support System | 24/7, voice, SMS and app | [112.gov.in](https://112.gov.in/) | P via search snippets |
| US | 988, call or text; chat at 988lifeline.org | 988 Lifeline (SAMHSA) | 24/7, free; English and Spanish plus interpretation | [988lifeline.org](https://988lifeline.org/) | P |
| US | 911 | Local emergency services | 24/7 | Common knowledge | S |
| UK | Samaritans 116 123 | Samaritans | 24/7, free | [Samaritans](https://www.samaritans.org/how-we-can-help/contact-samaritan/) | P |
| UK | Text SHOUT to 85258 | Mental Health Innovations | 24/7, free | [Shout](https://giveusashout.org/get-help/) | P |
| UK (England) | NHS 111, option 2 | NHS England | 24/7, routes to the local crisis team | [NHS England](https://www.england.nhs.uk/2024/08/nhs-111-offering-crisis-mental-health-support-for-the-first-time/) | P via search snippets |
| UK | 999 | Emergency services | 24/7 | [Shout](https://giveusashout.org/get-help/) | S |
| Any | Find A Helpline | ThroughLine Ltd, the directory IASP points to | 175+ countries | [findahelpline.com](https://findahelpline.com), [IASP](https://www.iasp.info/crisis-centres-helplines/) | P |

Not listed: India's KIRAN line (1800-599-0019) was merged into Tele-MANAS ([Digital Health News](https://www.digitalhealthnews.com/govt-integrates-kiran-mental-health-helpline-with-telemanas), S); Nepal 112 is claimed only by secondary sites.
Find A Helpline's [terms](https://findahelpline.com/terms) forbid embedding it in an app, scraping it or commercial use without a licence; a plain outbound link is probably fine, and an in-product integration needs a ThroughLine licence.

Before launch, call each number from the country it serves and record the date; a wrong crisis number is a safety failure, not a typo.
