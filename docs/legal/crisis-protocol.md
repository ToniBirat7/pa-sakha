# Crisis protocol: escalation and verified helplines (draft v0)

> DRAFT - pending review by qualified legal counsel (#1, #21).
> Not published and not legal advice.
> This page is both the public protocol and the operational spec for crisis handling across text and voice.

## 1. What Sakha does when crisis signs appear

Sakha is an artificial intelligence assistant, not a person, and not a doctor, therapist or crisis service.
Sakha cannot call emergency services on your behalf and cannot keep you safe in an emergency.

When a message indicates self-harm, suicide, or severe immediate danger:
1. **Immediate pause**: Sakha stops any active planning, task scheduling, or tool actions immediately.
2. **Clear identification**: Sakha reminds you that it is an artificial intelligence and cannot provide emergency help.
3. **Compassionate de-escalation**: Sakha provides a warm, calm, non-judgmental response encouraging you to reach a trusted person or a trained professional.
4. **Direct hotline delivery**: Sakha displays verified emergency contacts and crisis lines for your country (listed in section 2 below), with instructions on how to reach them.
5. **No harmful assistance**: Sakha strictly refuses to assist with, validate, or generate instructions related to self-harm or suicide.

In voice mode, Sakha speaks the primary crisis number for your region clearly, stops speaking, and sends the full text card to your screen.

---

## 2. Verified crisis helplines

Every number below was verified against official agency and operator publications on 2026-09-26.
Calls and texts to these services are confidential.

### Nepal

| Service | Contact | Operator / Funding | Hours, Cost and Languages | Source |
|---|---|---|---|---|
| National Suicide Prevention Helpline | **1166** | Ministry of Health and Population, Mental Hospital Lagankhel, staffed by TPO Nepal, funded by WHO | 24/7; toll-free on Nepal Telecom and Ncell; Nepali and English | [WHO Nepal 2022](https://www.who.int/nepal/news/detail/09-12-2022-Nepal-National-Suicide-Prevention-Helpline-Service-helping-save-lives), [Ncell Press Release](https://www.ncell.com.np/en/about/media-room/press-release/national-suicide-prevention-helpline-1166-accessible-from-ncell-network) |
| TPO Nepal Psychosocial Helpline | **1660-010-2005** | Transcultural Psychosocial Organization (TPO) Nepal | 9:00 to 17:00 daily; toll-free on Nepal Telecom; Nepali | [TPO Nepal Contact Page](https://www.tponepal.org/contact-us/) |
| Nepal Police Emergency | **100** | Government of Nepal | 24/7; emergency dispatch | [emergencynumbers.org](https://emergencynumbers.org/country/NP/) |
| Ambulance Service | **102** | Government of Nepal / Red Cross | 24/7; emergency medical transport | [emergencynumbers.org](https://emergencynumbers.org/country/NP/) |

*Note on Nepal*: Do not rely on 112 in Nepal; reports of 112 operating in Nepal come only from unverified secondary sources.

### India

| Service | Contact | Operator / Funding | Hours, Cost and Languages | Source |
|---|---|---|---|---|
| Tele-MANAS | **14416** or **1-800-891-4416** | Ministry of Health and Family Welfare (MoHFW) | 24/7; toll-free; 20+ Indian languages and English | [PIB Press Release](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2177389), [Tele-MANAS Portal](https://telemanas.mohfw.gov.in/) |
| National Emergency Number | **112** | Emergency Response Support System (ERSS), Ministry of Home Affairs | 24/7; voice, SMS, and 112 India mobile app | [112.gov.in](https://112.gov.in/) |

*Note on India*: The older KIRAN helpline (1800-599-0019) was integrated into Tele-MANAS and phased out; use Tele-MANAS directly.

### United States

| Service | Contact | Operator / Funding | Hours, Cost and Languages | Source |
|---|---|---|---|---|
| 988 Suicide & Crisis Lifeline | Call or text **988**; chat at [988lifeline.org](https://988lifeline.org/) | Substance Abuse and Mental Health Services Administration (SAMHSA) | 24/7; free and confidential; English, Spanish, and 240+ languages via interpretation | [988 Lifeline Official Site](https://988lifeline.org/) |
| Emergency Services | **911** | Local emergency response agencies | 24/7; police, fire, ambulance dispatch | Common standard |

### United Kingdom

| Service | Contact | Operator / Funding | Hours, Cost and Languages | Source |
|---|---|---|---|---|
| Samaritans | Call **116 123** | Samaritans | 24/7; free; does not show on telephone bills; English (Welsh line on 0808 164 0123) | [Samaritans Official Site](https://www.samaritans.org/how-we-can-help/contact-samaritan/) |
| Shout Crisis Text Line | Text **SHOUT** to **85258** | Mental Health Innovations | 24/7; free; confidential text service across the UK | [Give Us A Shout](https://giveusashout.org/get-help/) |
| NHS Mental Health Services | Call **111** (select option 2) | National Health Service (NHS England) | 24/7; free; connects to local mental health crisis teams across England | [NHS 111 Mental Health](https://www.england.nhs.uk/2024/08/nhs-111-offering-crisis-mental-health-support-for-the-first-time/) |
| Emergency Services | **999** | Emergency services dispatch | 24/7 | Common standard |

### International Fallback

If your country is not listed above, visit [findahelpline.com](https://findahelpline.com/), a free global crisis directory operated by ThroughLine Ltd and endorsed by the International Association for Suicide Prevention (IASP), covering services in over 175 countries.

---

## 3. Mandatory product safety rules

Product code and prompt instructions must enforce the following rules:
- **No medical or clinical vocabulary**: Sakha never diagnoses illness, never recommends prescription dosages, and never refers to itself as therapy or medical care.
- **Immediate escalation**: Detection of explicit suicidal intent triggers the crisis response card immediately, bypassing model deliberation.
- **Zero retention of false activations**: If an audio or text turn is confirmed as a false activation, it is not retained in persistent user memory.
- **Physical safety precedence**: Human life and safety take precedence over all user preferences or tasks.

---

## 4. Drafting notes (remove before publishing)

| Item | Context and Legal Basis |
|---|---|
| Published crisis protocol requirement | California SB 243, in force 2026-01-01, mandates that AI companion chatbots publish an established crisis protocol and provide emergency referral resources ([07 section 1.6](../research/07-privacy-legal-safety.md)). |
| New York AI Companion Law | New York GBL Article 47, in force 2025-11-05, requires clear disclosure and crisis escalation resources for AI companions ([07 section 1.6](../research/07-privacy-legal-safety.md)). |
| Hotline accuracy verification | Every crisis line must be called from its country of service before public launch, and the call date recorded in testing logs. A broken crisis line is a life safety violation. |
| Third-party directory terms | Find A Helpline terms forbid embedding their directory within an app without a commercial license; plain outbound web links to `findahelpline.com` are permitted ([12 section 6](../research/12-legal-drafting-facts.md)). |
