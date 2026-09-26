# Brief for Nepal counsel: company structure, foreign exchange and privacy (draft v0)

> For a Kathmandu corporate and foreign-exchange lawyer (#1).
> Prepared by the founder's team from public sources on 2026-09-26; every fact below needs the lawyer's confirmation.
> Sources and confidence: [12 sections 2-3](../research/12-legal-drafting-facts.md).

## 1. The business in five lines

- Sakha is a consumer AI personal assistant (planner, organizer, accountability coach) sold as a subscription through app stores and a web app.
- The founder is a Nepali citizen resident in Kathmandu; there is no company yet and no outside investment yet.
- First users are adults (18+) in Nepal and India, then the US and UK.
- Servers are on Amazon Web Services in Mumbai; AI replies come from US providers (OpenAI, Anthropic, Google) paid in US dollars.
- Plan: a 3-week pilot with 20 to 30 volunteers soon, a paid beta in about 6 months, then foreign seed funding (for example Y Combinator or Peak XV Surge), which usually expects a Delaware or Singapore parent company.

## 2. What we understand today (please confirm or correct)

1. The Act Restricting Investment Abroad 2021 BS, s.3, bars any investment abroad without a Gazette exemption, so the founder personally holding shares in a Delaware company is likely an offence even for nominal founder stock.
2. The 2025 amendment added s.10A to the Foreign Exchange (Regulation) Act 2019 BS and s.7A to FITTA, and an NRB bylaw of about June 2025 lets a registered IT industry invest abroad, but only after 3 consecutive fiscal years of IT export earnings, capped at the lowest of paid-up capital, 50% of average foreign earnings, or USD 1M.
3. A foreign parent owning a Nepal company is normally subject to the NPR 20M FITTA minimum, but a 2023 notice exempts listed IT categories, and IT has an automatic approval route.
4. Dollar cards are capped at USD 500 a year for individuals and USD 3,000 to 5,000 for IT firms; our yearly vendor bills will exceed that.
5. The Individual Privacy Act 2075 needs consent to collect personal data (s.12(2)) and to pass health, family, employment or financial details to anyone else (s.12(4)); it has no rule on transfers abroad; offences carry up to 3 years, NPR 30,000, or both (s.29).

## 3. Questions

Company structure
1. Does founder stock in a Delaware C-corp, issued for no or nominal cash, count as "investment abroad" under the 2021 BS Act? What is the realistic enforcement risk, and are there reported cases?
2. Can a newly registered Nepal IT company use the s.10A route before it has 3 years of export earnings? If not, what structure is lawful during those first 3 years?
3. For our facts, which is better and why: (a) a Nepal Pvt Ltd that sells directly to users in Nepal and abroad, or (b) a foreign parent with a Nepal subsidiary using the IT exemption from the FITTA minimum?
4. If a foreign parent is formed later, can the founder, as a Nepal resident, legally hold its shares, or must they be held by a non-resident? Can options or shares be granted to the founder under s.10A(2) as an employee of the Nepal subsidiary?
5. What registrations does the Nepal company need to count as an "IT industry" (Industrial Enterprises Act 2076, Department of IT, MoCIT)?

Money in and out
6. How is subscription revenue collected from foreign users (app store payouts, a merchant of record such as Paddle) brought into Nepal, and how is it taxed (the reported 5% rate on IT exports, VAT on digital services to Nepali users)?
7. Which NRB circular sets the card and payment limits for IT companies paying foreign vendors (AWS, AI providers), and is there a route for recurring payments above USD 5,000 a year?

Privacy and platform law
8. Section 23(1) of the Privacy Act says only "the official authorized under law or the person permitted by such official" may collect or process personal information. Does a private company need any authorization, or is consent under s.12 enough? Does the pilot fit the "study, research" route in s.23(2)?
9. Is click-through consent enough for s.12(4), or does sending health or family details to a US AI provider need a separate, explicit consent per purpose?
10. Do the Data Center and Cloud Service Directives 2025, the Electronic Transactions Act 2063, or any NRB rule restrict storing Nepali users' data in AWS Mumbai or processing it through US providers?
11. Who is criminally liable under s.29 if a foreign vendor mishandles data we sent it: the company, its directors, or the founder personally?
12. Does a consumer AI app need registration under the social media or online platform rules used in September 2025, or any grievance officer in Nepal? What should we build now for the new AI, cybersecurity and IT drafts approved in principle in June 2026?
13. Are click-through terms of service, including limitation of liability and any arbitration clause, enforceable against Nepali consumers under the National Civil Code 2074 and the Consumer Protection Act?

## 4. What we need back

- A written recommendation on the entity path (questions 1 to 5), which we will record as an architecture decision.
- Answers to questions 6 to 13, or a referral for them.
- A fee estimate, since the founder currently pays vendors through a USD 500 a year card (#10).

A separate brief for an Indian data protection lawyer and a US AI-product lawyer is tracked in #1; their questions are in [07 section 11](../research/07-privacy-legal-safety.md).
