# 22. Life areas and the extraction schema (delta on reports 13 and 18)

Checked 2026-10-01.
Scope: which list of life areas a fact should carry, whether asking the extraction call for that label costs the rest of the extraction, where else the label could be made, how to measure it, and what is known about romanised Nepali and Hindi.
A delta on [report 13](13-memory-architecture-2026.md) (memory, domains), [report 18](18-asking-and-honesty.md) sections 4.4 and 7.7 (the coverage map), [report 17](17-context-sources-2026.md) section 8, [ADR 0024](../adr/0024-life-model-and-goal-hierarchy.md) and [ADR 0029](../adr/0029-context-sources-and-coverage-map.md); what they say is not repeated.
Every external fact was read on the linked page on 2026-10-01 through a fetch tool that returns the page as text, unless it is marked "(search summary)", which means I saw it only in a search result and not on the page.
"(observed)" marks something read in this repository on 2026-10-01 in the working tree on top of commit 942a821, "(my reading)" a conclusion of mine, "(my calculation)" arithmetic of mine, and "(my recommendation)" advice.
No eval, test or model call was run for this report, and no key or `.env` was read.

## Short answer

1. Every established taxonomy has health, work, money and learning, and nearly every one has two things the seven-value list lacks: ties to other people, and faith or community (section 1.2).
2. My recommendation is nine values: work, learning, health, money, home, relationships, community, interests, other; "People" stays a structural line, "home" is the place and the household, "relationships" is the person's own ties and duties (section 1.4).
3. No source shows that one enum field harms a nine-field extraction; format constraints measurably hurt reasoning tasks and models near their limit, and help or do not move classification (section 2.1).
4. The 0.901 against 0.923 to 0.948 cannot be told from noise: with about 122 items a 95% interval on 0.901 runs from 0.84 to 0.94 and holds all four earlier values (my calculation, section 2.4).
5. The 82.5% is weaker evidence than it looks: the gold facts use three predicates, 33 of 46 are about someone else, and the map only counts facts about the person (observed, section 0).
6. Three schema details have evidence against them: the evidence field (`quote`) comes after the label, the definitions sit only in the field description, and a default of "other" hides a skipped field (section 2.2).
7. Keep the label in the extraction call if a paired test shows no cost, make it nullable, add a deterministic floor for health and money, and let nightly consolidation fill and re-check; if the paired test shows a cost, a second small call right after extraction, not a nightly-only label (my recommendation, section 3).
8. A useful measurement needs about 30 to 40 hand-labelled facts per area in each script, two labellers on a shared sample, a confusion matrix and Wilson intervals (section 4).
9. Romanised Nepali is the worst case measured: the largest native to romanised drop of six languages in a 2025 classification study, up to 24 points (section 5).

## 0. What the repo does today (observed)

- `Area` is work, learning, health, money, home, interests, other (`pa_sakha_core.memory.gate`).
- `FactOut.area` has a default of "other", so the field is not required in the schema, and its definitions exist only in the field description; `INSTRUCTIONS` does not mention areas (`pa_sakha_core.dump.schema`).
- In `FactOut` the order is person, predicate, value, kind, many, sensitivity, area, confidence, quote: the label comes before the words it rests on.
- The extraction agent uses Pydantic AI's default output mode, which sends the schema as the parameters of an output tool ([Pydantic AI output](https://pydantic.dev/docs/ai/core-concepts/output/)).
- Extraction runs on the `fast` tier; on the free registry that chain starts with Gemini 3.1 Flash-Lite (`llm/models.free.toml`).
- The coverage map counts an area only for facts whose subject is the person; facts about anyone else feed the "People" line and their area is never read (`pa_sakha_core.coverage`).
- The dumps eval takes the gold area from the predicate: "lives in" is home, "works at" is work, "birthday" is other (`AREA_OF` in `membench/dump_eval.py`).
- The fixture has 46 gold facts: 21 "lives in", 13 "works at", 12 "birthday"; 33 of the 46 are about someone other than the user (my count of `evals/fixtures/sakhamembench-dumps-v2.jsonl`).
- So `dumps.fact_area` today tests three of seven values, never tests learning, health, money or interests, and is measured mostly on facts the map does not use (my reading).
- 82.5% is what 33 of 40 gives (my calculation); a Wilson 95% interval on 33 of 40 is 68% to 91%.
- `safety.is_sensitive` already recognises health and personal money in English, romanised and Devanagari terms and forces high sensitivity whatever the model said.

## 1. Taxonomy

### 1.1 What the established lists contain

| Source | Kind of evidence | Areas | Link |
|---|---|---|---|
| Wheel of Life | Coaching practice, credited to Paul J. Meyer in the 1960s; no validation study found | Eight in the common form: family and friends, significant other, career, finances, health, home environment, fun and leisure, personal growth; "the categories can be changed and the wording adapted for each client" | [The Coaching Tools Company](https://www.thecoachingtoolscompany.com/wheel-of-life-complete-guide-everything-you-need-to-know/) |
| Meyer's original | Same | Six: family and home, financial and career, mental and educational, physical and health, social and cultural, spiritual and ethical (search summary) | same page, not verified there |
| WHOQOL-BREF | Psychometric, built from WHOQOL-100 data; domain scores correlate 0.89 or above with the long form | Four: physical health, psychological, social relationships, environment | [WHOQOL Group 1998](https://pubmed.ncbi.nlm.nih.gov/9626712/) |
| WHOQOL-100 | Developed "with fifteen international field centres, simultaneously" to work across cultures | Six: physical, psychological, independence, social, environmental, spiritual; 25 facets of four items | [WHO](https://www.who.int/tools/whoqol), [a 2024 WHOQOL-100 study](https://pmc.ncbi.nlm.nih.gov/articles/PMC11446438/) |
| OECD Better Life Index | Statistical office framework, 2011 | Eleven: housing, income, jobs, community, education, environment, civic engagement, health, life satisfaction, safety, work-life balance | [Wikipedia](https://en.wikipedia.org/wiki/OECD_Better_Life_Index); the OECD page refused an automated read |
| Cummins 1996 | Review of the life satisfaction literature, cited about 970 times ([OpenAlex](https://api.openalex.org/works/doi:10.1007/BF00292050)) | Seven: material well-being, health, productivity, intimacy, safety, community, emotional well-being (search summary) | [Social Indicators Research](https://link.springer.com/article/10.1007/BF00292050), abstract behind a login, not verified |
| PERMA | Well-being theory | Five elements, not areas: positive emotion, engagement, relationships, meaning, accomplishment | [Penn Positive Psychology Center](https://ppc.sas.upenn.edu/learn-more/perma-theory-well-being-and-perma-workshops) |
| ICATUS 2016 | UN classification of everything people do in a day: 9 major divisions, 56 divisions, 165 groups | Employment; production of goods for own use; unpaid domestic services for household and family; unpaid caregiving for household and family; unpaid volunteer and other unpaid work; learning; socializing and communication, community participation and religious practice; culture, leisure, mass media and sports; self-care and maintenance | [UN Statistics Division](https://unstats.un.org/unsd/demographic-social/time-use/icatus-2016/tableview/), [classification detail](https://unstats.un.org/unsd/classifications/Family/Detail/2083) |
| PARA | Productivity method | No fixed list: an area is one of the "important parts of your work and life that require ongoing attention"; personal examples are health, finances, kids, writing, car, home | [Forte Labs](https://fortelabs.com/blog/para/) |
| Getting Things Done | Productivity method | No fixed list: "four to seven major areas of responsibility"; the page gives no examples, the book's are parent, spouse, health, community service, home management, financial management, creative expression (search summary) | [GTD, the six horizons](https://gettingthingsdone.com/2011/01/the-6-horizons-of-focus/) |
| Griply | App that ships areas | Nine on the free plan: "you can rename them, give them visions, and add goals to them, but you cannot add a tenth or remove one of the nine"; the nine are work and career, sport and health, money and finance, personal development, fun and relaxation, education and learning, family and friends, love and relationships, spirituality (names from a search summary) | [Griply help](https://griply.app/help/features/life-areas) |
| Day One, Notion | Apps | No fixed areas: journals and tags, or pages, that the person makes (search summary) | not verified on a vendor page |

PERMA is the odd one out: it lists what makes a life go well, not where facts belong, so it is not a candidate (my reading).
ICATUS is the strongest list for our purpose because it was built to sort what people do, across countries, and it gives unpaid care, household work and religious practice their own headings (my reading).

### 1.2 What assistants and memory products use

| Product | Categories for what it knows about a person | Link |
|---|---|---|
| Mem0 | Fifteen defaults: personal_details, family, professional_details, sports, travel, food, music, health, technology, hobbies, fashion, entertainment, milestones, user_preferences, misc; custom categories are a name plus a description | [Mem0 custom categories](https://docs.mem0.ai/platform/features/custom-categories) |
| Zep | Nine entity types, not life areas: User, Assistant, Preference, Location, Event, Object, Topic, Organization, Document; nodes are classified as one of these "or leaves them unclassified" | [Zep entity types](https://help.getzep.com/entity-types) |
| Vertex AI Memory Bank | Topics by kind of information, not by part of life: personal info, preferences, key conversation details, explicit instructions; a custom topic is a label, a description and examples (search summary) | [Memory Bank](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/agent-engine/memory-bank/generate-memories), the page did not render for me |
| Letta | Two default blocks: `human` ("key details about the person you are conversing with") and `persona` | [Letta memory blocks](https://docs.letta.com/guides/core-concepts/memory/memory-blocks) |
| Claude | "Claude saves memory as a set of individual topics as you chat"; it names role, projects and professional context, the people and places in work and life, and communication preferences; no fixed areas | [Claude support](https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context) |
| ChatGPT | No categories shown to the person; a study of 2,050 memory entries from 80 users found 28% hold personal data, 7% special-category data (health the most common, in 61% of those), and 96% were written by the system unasked | [arXiv 2602.01450](https://arxiv.org/abs/2602.01450); OpenAI's own help page refused an automated read |
| Gemini | Three sources, no areas: past chats, connected Google apps, and saved preferences | [Gemini help](https://support.google.com/gemini/answer/15637730) |

Only Mem0 ships a list that resembles life areas, and it has family, food, travel and milestones where we have none (my reading).
Two design facts from Mem0 bear on sections 2 and 3: a category is given to the classifier as a name with a description, and "Categorization runs asynchronously, a moment after the memory itself is written", so the vendor with the closest feature does not label in the extraction step.
Report 18 section 4.4 found no product that shows a person what it has not been told; nothing here changes that.

### 1.3 What they agree on, and what seven values miss

Agreement (my reading of the two tables).

- Health, work, money and learning or growth are in every list that names areas.
- Leisure or interests is in every list except the WHOQOL domains, where it is a facet of environment.
- Home or surroundings is in the Wheel of Life, WHOQOL, OECD (housing) and ICATUS (domestic services).
- Ties to other people are in every one: family and friends plus a partner (Wheel of Life), social relationships (WHOQOL), intimacy (Cummins), community (OECD), caregiving and socializing (ICATUS), relationships (PERMA), family (Mem0).
- Faith, community or civic life is in most: spiritual (WHOQOL-100, Meyer, Griply), community (Cummins, OECD), civic engagement (OECD), community participation and religious practice (ICATUS).

Against that, the seven values have no place for two things.

- The person's own ties and duties: a partner, a marriage being arranged, looking after a parent, money sent home each month.
  The "People" line counts who was mentioned, which is a different question from what the person told Sakha about their own relationships (observed in `coverage.py`).
- Faith, festivals and community: a daily puja, a fast, Dashain and Tihar plans, a guthi or a samaj, a club, volunteering.

Why this matters for these users.

- 81.19% of Nepal's population was recorded as Hindu, 8.2% Buddhist and 5.09% Muslim in the 2021 census ([OnlineKhabar reporting the National Statistics Office](https://english.onlinekhabar.com/national-population-census-religion.html)); festivals set the calendar that a plan has to fit.
- 23.4% of households had a member living abroad in the 2021 census, and 76.8% of households received remittances in the 2022/23 living standards survey (both search summaries, not verified on the National Statistics Office pages, whose site did not load).
- Women did about 85% of daily unpaid care work in Nepal by one UN Women account (search summary of [UN Women](https://asiapacific.unwomen.org/en/stories/op-ed/2023/11/who-cares), not verified on the page).
- For a student living with family, a salaried worker supporting parents or a shop owner whose shop is the family's, "family duties" is where much of the week goes, and today such a fact lands in "other" or is forced into home or money (my reading).

One more gap is not about the list: `home` is described as "where and with whom someone lives, the household", which makes "I live with my parents" a home fact and leaves the model to decide whether "I take Aama to the hospital every month" is home, health or other.

### 1.4 A recommended list (my recommendation)

Nine values, one label per fact, about the person only.

| Value | Title on the map | What goes in | What does not |
|---|---|---|---|
| work | Work | Job, employer, the shop or business, clients, working hours | Study (learning); the person's own pay and debts (money) |
| learning | Learning | Study, exams, courses, skills, applications | A training the employer requires (work) |
| health | Health | Body, mind, sleep, food as it bears on health, medicines | Someone else's health (see below) |
| money | Money | The person's own income, rent amount, loans, savings, what they owe or are owed | The shop's stock and sales (work) |
| home | Home | The place and the running of it: where the person lives, who shares the dwelling, landlord, chores, repairs | The ties between the people in it (relationships) |
| relationships | Family and relationships | The person's own ties and duties: partner, marriage, children, care of a parent, a duty to send money home, a friendship that matters | Facts about what another person is like (not labelled, they are the People line) |
| community | Faith, festivals and community | Religious practice, fasts, festivals, guthi, samaj, clubs, volunteering, civic duties | A hobby done alone (interests) |
| interests | Interests | Likes, hobbies, what they watch, read, play or follow | |
| other | About you | A fact about the person that fits none: name, age, birthday, language | |

What the three confusable names mean.

- People is not a label: it is the structural line the map already has, counting the entities the person told Sakha about, and it answers "who is in this person's life".
- Home is a place and a household as a unit: an address, who lives there, what it takes to run.
- Relationships is the person's side of a tie: what they owe, give, plan or feel bound to do for someone.
- Tie-break, in order: health or money when a body or an amount is the point of the sentence, then relationships when a duty to a named person is the point, then the rest.
  "I send 15,000 home every month" is money; "I look after Buwa on weekends" is relationships; "I live with my parents in Bhaktapur" is home.

Rules that go with the list.

- A fact about someone else carries no area (null), because the map never reads it (observed) and a label there is a guess the eval then scores.
  If a later feature needs it, the label should say whose life it is about, which is a second field and a separate decision.
- Community facts are counted and never named on the map, like health and money: religion is special-category data in the sense the ChatGPT memory study used ([arXiv 2602.01450](https://arxiv.org/abs/2602.01450)), and that study quotes OpenAI's policy as not storing "race, religion, health information" unless asked.
- The list is versioned in code so that a nightly pass can relabel when it changes; a taxonomy that cannot be relabelled cannot be corrected.
- Routines and goals stay structural lines, as built; report 18 section 7.7 listed them as areas, and ADR 0029's "as built" note already moved them.

Nine against seven is not a schema risk by any limit found: OpenAI allows 1,000 enum values in a schema ([OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)), and Google names "enums with many values" as one source of an over-complex schema without giving a number ([Vertex AI structured output](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/control-generated-output)).
The risk of two more values is confusion between neighbours (home against relationships, community against interests), which is a measurement question (section 4).

## 2. Does a classification field hurt the rest of the extraction

### 2.1 Structured output and accuracy

- "Let Me Speak Freely?" found "a significant decline in LLMs reasoning abilities under format restrictions" ([Tam et al., arXiv 2408.02442](https://arxiv.org/abs/2408.02442)).
  The same paper found the opposite for classification: "JSON-mode performs much better than text due to the restriction on answer space", and it concludes that constraints "can hinder reasoning abilities while enhancing classification task accuracy" ([full text](https://arxiv.org/html/2408.02442v3)).
- The reply from the makers of Outlines re-ran the three reasoning tasks with the same prompt in both arms and got structured ahead each time: GSM8K 0.77 to 0.78, last letter 0.73 to 0.77, shuffled objects 0.41 to 0.44, on Llama-3-8B ([Say What You Mean](https://blog.dottxt.ai/say-what-you-mean.html)).
- "The Format Tax" (2026) locates the cost in the prompt, not the decoder: "format-requesting instructions alone cause most of the accuracy loss", and "most recent closed-weight models show little to no format tax" ([arXiv 2604.03616](https://arxiv.org/abs/2604.03616)).
- "Capacity, Not Format" (2026) says the cost depends on headroom: Sonnet lost nothing on MATH-Hard, GPT-4o-mini lost 28.0 points even with a budget that removed truncation, and the penalty "scales with schema complexity" ([arXiv 2606.09410](https://arxiv.org/abs/2606.09410)).
- Constrained decoding in small open models (0.6B to 4B) takes schema validity from 78.6 to 92.9% up to 100% and leaves a content gap that does not close: "Schema conformance is necessary but not sufficient for semantic correctness" ([arXiv 2609.23742](https://arxiv.org/abs/2609.23742)).
- The same split shows on 21 larger models: near-perfect schema compliance, and a best exact value accuracy of 83.0% on text ([arXiv 2604.25359](https://arxiv.org/abs/2604.25359)).

My reading: the measured harm is to multi-step reasoning inside the format and to models near their limit; picking one of seven labels is the kind of task the constraint helps.
None of these papers tested a Gemini Flash-Lite class model on an extraction schema, so this is direction, not a number for us.

### 2.2 Field order, where definitions go, defaults

Field order.

- In Tam et al., "100% of GPT 3.5 Turbo JSON-mode responses placed the 'answer' key before the 'reason' key, resulting in zero-shot direct answering", and the paper names "the order of keys in structured outputs" as a factor ([full text](https://arxiv.org/html/2408.02442v3)).
- A 2026 study of a single-field classification found that "adding a required intermediate reasoning field before the label field improved schema-only accuracy by 15-24 points when headroom existed", for Claude and GPT models ([arXiv 2608.08254](https://arxiv.org/abs/2608.08254)).
- Instructor's benchmark on 200 GSM8K questions: adding a reasoning field raised accuracy by 60%, and renaming one field from `final_choice` to `answer` took a model from 4.5% to 95% ([Instructor](https://python.useinstructor.com/blog/2024/09/26/bad-schemas-could-break-your-llm-structured-outputs/)).
- Key wording alone moves accuracy under constrained decoding, "with both positive and negative effects across models" ([arXiv 2604.14862](https://arxiv.org/abs/2604.14862)).
- OpenAI: "outputs will be produced in the same order as the ordering of keys in the schema" ([OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)).
- Google: "The API now keeps the same key order as the schema, supported for Gemini 2.5 models" ([Google blog](https://blog.google/innovation-and-ai/technology/developers-tools/gemini-api-structured-outputs/)); the Vertex page adds that outside the Python SDK "properties are generated alphabetically with the required properties grouped first followed by optional properties", and that a `propertyOrdering` field fixes the order ([Vertex AI structured output](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/control-generated-output)).
- These statements are about native structured output; I found no statement of the order in which either vendor writes the arguments of a function call, which is the mode this repo uses (not confirmed).

For `FactOut` (my reading): `quote` is the evidence and it is last, after area, sensitivity and confidence, so three judgments are written before the words they are judged from.
Moving `quote` to the first position in every entry is the reasoning-first pattern at no extra tokens, since the quote is already produced.
An optional field (`area`, with its default) may also be grouped after the required ones on Gemini, which would put it after `quote` by accident and move if the default is removed; that is one more reason to fix the order on purpose.

Where the definitions go.

- The same 2026 study moved identical label definitions between the system prompt, the user prompt and the schema description: schema placement "did not consistently outperform prompt-based placement", and for GPT-4.1 and GPT-5.4 without reasoning it was 11 to 13 points worse than the system prompt ([arXiv 2608.08254](https://arxiv.org/abs/2608.08254)).
- When the two disagreed the schema could win: Claude Haiku 4.5 fell from 52.5% to 7%; its advice is "maintaining a single source of truth".
- Google's advice points the other way: specify the schema only in the schema object, since "doing both can reduce performance", and if the prompt must discuss it, "follow the exact same order of fields" ([Vertex AI structured output](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/control-generated-output)).
- Gemini's guide lists "Clear descriptions: Use the description field to guide the model" and "`enum`: Lists a specific set of possible strings for classification tasks" ([Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output), page dated 2026-09-23).

No Gemini model was in the placement study, so which place is better for our first model is not known; the definitions being in one place only, as they are now, is what both sources agree on.

Defaults and optional fields.

- OpenAI's strict mode has no optional fields: "all fields or function parameters must be specified as required", and an optional value is emulated "by using a union type with null" ([OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)).
- Google: "By default, fields are optional, meaning the model can populate the fields or skip them", and "objects with lots of optional properties" are one cause of a schema being rejected as too complex ([Vertex AI structured output](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/control-generated-output)).
- Models are poor at choosing the escape value: with "None of the above" as the right answer, 28 models lost 30 to 50% on MMLU, "regardless of scale" ([arXiv 2503.01550](https://arxiv.org/abs/2503.01550)).
- Option order matters when a model is unsure between its top choices: reordering options moved accuracy by 13 to 75% across benchmarks ([arXiv 2308.11483](https://arxiv.org/abs/2308.11483)).

For `area` (my reading): the default makes a skipped field and a chosen "other" the same stored value, so the eval cannot tell forgetting from judging, and "other" is the value models are worst at choosing.
Twelve of the 46 gold facts are birthdays whose gold area is "other" (observed), so the escape value is a quarter of the test.
A required, nullable field keeps the two apart: null is "not labelled", "other" is a decision.

### 2.3 Number of fields and tasks in one call

- Breadth does break extraction, at a scale far from ours: frontier models reach "0% valid output on a 369-field financial reporting schema" ([ExtractBench, arXiv 2602.12247](https://arxiv.org/abs/2602.12247)).
- Pruning a large schema to the relevant part raised micro-F1 by up to 8.8% ([SchemaRAG, arXiv 2607.00008](https://arxiv.org/abs/2607.00008)).
- Instruction count degrades adherence gradually, with a "bias towards earlier instructions"; the best models hold 68% at 500 instructions ([IFScale, arXiv 2507.11538](https://arxiv.org/abs/2507.11538)).
- Several problems in one prompt are handled "as well as handling them separately" when they come from one source, with stated exceptions ([arXiv 2406.10786](https://arxiv.org/abs/2406.10786)).
- Combining six tasks in one prompt is model-dependent: one small model lost 3.7%, another 38.8% (search summary of [Di Maio and Gozzi, Electronics 2025](https://www.mdpi.com/2079-9292/14/21/4349), not verified on the page).
- Added instructions can flip the order in which a model reasons and concludes, taking a prompt from 100% to 0 to 30% ([arXiv 2603.13351](https://arxiv.org/abs/2603.13351)).

My reading: going from eight to nine fields per fact is far inside the range where these studies see no cliff, but "model-dependent" is the honest summary, and the extraction prompt is already long.
No source measures the exact case of one more enum on a small model, so the answer for this schema has to come from our own paired test.

### 2.4 Is 0.901 a real drop (my calculation)

- The fixture has 122 gold items; if about that many were stored, a Wilson 95% interval on 0.901 is 0.836 to 0.943, on 0.923 it is 0.866 to 0.961, and on 0.948 it is 0.897 to 0.977.
- Each interval contains the other values, and the half-width of a difference between two such single trials is about 0.07.
- Telling 0.93 from 0.90 with 80% power from two unpaired runs needs about 1,350 items in each (two-proportion formula), eleven times the fixture.
- Items inside one dump are not independent, which widens the true interval further: clustered standard errors "can be over 3X larger than naive standard errors" ([Miller, arXiv 2411.00640](https://arxiv.org/abs/2411.00640)).
- The four earlier trials were also run at other commits with other prompts (observed in the progress log), so they are not a control.

So the trial neither shows a cost nor rules one out.
The test that can: the same commit and the same pinned model, the field on and off, five trials each, compared per dump as paired differences, which is what Miller recommends over comparing two summary numbers ([arXiv 2411.00640](https://arxiv.org/abs/2411.00640)); [report 21](21-evals-under-rate-limits.md) covers running such trials on rate-limited keys.

## 3. Alternatives to labelling in the same call

Prices below use the registry's Gemini 3.1 Flash-Lite entry, USD 0.25 and 1.50 per million tokens, checked 2026-09-26 (observed in `llm/models.toml`).
A label call of about 250 input and 5 output tokens costs about USD 0.00007, so cost does not decide any of this (my calculation).

| Where | Cost | What goes wrong | Evidence |
|---|---|---|---|
| In the extraction call (as built) | No extra call | Any cost falls on the item extraction, the thing with a 0.90 bar; the label is made by the smallest model with the longest prompt | Section 2 |
| A second small call right after extraction | One more call per dump on the `decider` tier, a few hundred tokens; a second place to be rate limited | Two calls can disagree with each other; one more failure to handle; on free keys it spends a request from the daily count | "Decouple reasoning from formatting" recovers most lost accuracy ([arXiv 2604.03616](https://arxiv.org/abs/2604.03616)); Mem0 categorises "a moment after the memory itself is written" ([Mem0](https://docs.mem0.ai/platform/features/custom-categories)) |
| Keywords and rules at write time | None | Covers only what has word lists; misses paraphrase and new spellings in romanised text | `safety.is_sensitive` already does this for health and money in three scripts (observed) |
| Embedding classifier at write time | A local model in the API process, or an embeddings call | Unmeasured on Nepali and romanised text (report 13 lists this as open); needs labelled examples per class; ADR 0021 forbids storing the vector | Few-shot embedding classifiers work with a handful of examples per class in English and "in multilingual settings by simply switching" the encoder ([SetFit, arXiv 2209.11055](https://arxiv.org/abs/2209.11055)); embedding models give "the best trade-off between accuracy and latency" in zero-shot English benchmarks ([BTZSC, arXiv 2603.11991](https://arxiv.org/abs/2603.11991)); across 8 languages there are "wide performance disparities" ([arXiv 2502.11830](https://arxiv.org/abs/2502.11830)) |
| At nightly consolidation | One batched call per user per night; half price on Google's batch route, "target turnaround time is 24 hours" ([Gemini Batch API](https://ai.google.dev/gemini-api/docs/batch-api)) | Until night the map says "You have not told me about your work" about a fact told that afternoon, which is a false statement from the feature whose job is honesty, and the planner would ask again | Offline "sleep-time" work cuts the compute needed at answer time about 5 times on two benchmarks ([arXiv 2504.13171](https://arxiv.org/abs/2504.13171)) |
| Lazily, when the map is read | A model call on a read path | The map and the `what_sakha_sees` tool wait on a model; a read can fail or be rate limited; two reads can label differently unless the result is stored, at which point it is the nightly design with worse timing | None found |

My recommendation, in order.

1. Run the paired test of section 2.4 before changing where the label is made.
2. If the field shows no cost: keep it in the call, required and nullable instead of defaulted, asked only for facts about the person, with `quote` moved to the front of each entry.
3. Add a deterministic floor at write time: a fact that `is_sensitive` calls health or personal money gets that area whatever the model said, the same rule sensitivity already follows.
   Those are the two lines with a privacy consequence on the map, so they should not rest on a model.
4. Let nightly consolidation label what is null (facts stored before the field, facts the model skipped) and relabel when the taxonomy version changes.
   This pass is needed whatever is decided above, because the list will change at least once.
5. If the field does show a cost: take it out of `FactOut` and make one small typed call on the `decider` tier in the same workflow step, straight after extraction, so the map is right within seconds.
   Not nightly-only, for the reason in the table.
6. Not lazily on read, and not embeddings until someone has measured them on romanised Nepali.

A null area shows under "About you" until it is labelled, which is what the map already does for old facts (observed), so no line ever claims an area is empty when a fact is waiting.

## 4. Evaluating the label with few examples

What to report.

- A confusion matrix per trial, and recall and precision per area; one accuracy figure hides which neighbours are confused (my recommendation).
- Intervals by the Wilson method: the standard Wald interval's coverage is "chaotic", and for small n the Wilson or Jeffreys interval is recommended ([Brown, Cai and DasGupta 2001](https://projecteuclid.org/journals/statistical-science/volume-16/issue-2/Interval-Estimation-for-a-Binomial-Proportion/10.1214/ss/1009213286.full)).
- Standard errors clustered by dump and by persona, the count of clusters next to the count of facts, and paired differences when two versions are compared ([Miller, arXiv 2411.00640](https://arxiv.org/abs/2411.00640)).
- Model against gold as accuracy and Cohen's kappa; kappa alone misleads when one class dominates, because "a high value of p0 can be drastically lowered by a substantial imbalance in the table's marginal totals" ([Feinstein and Cicchetti 1990](https://pubmed.ncbi.nlm.nih.gov/2348207/)).

How good the gold has to be.

- Two people label a shared sample independently before any model is scored; if they do not agree the list is unclear, not the model (my recommendation).
- "Any kappa below 0.60 indicates inadequate agreement among the raters", 0.80 to 0.90 is strong ([McHugh 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3900052/)).
- Krippendorff's convention is to rely on data at alpha 0.80 or above and draw only tentative conclusions between 0.667 and 0.80 (search summary, not verified in his text).
- Sample sizes for kappa are tabulated in [Sim and Wright 2005](https://pubmed.ncbi.nlm.nih.gov/15733050/); unequal class frequencies about double the sample needed ([Bujang and Baharum 2017](https://riviste.unimi.it/index.php/ebph/article/view/17614)).
- A kappa can be computed on very few items, but "the CI for such studies is likely to be quite wide resulting in 'no agreement' being within the CI" ([McHugh 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3900052/)).
- A label derived from the predicate, as `AREA_OF` does now, is not gold for this purpose: it assumes the answer the taxonomy is supposed to define (my reading).

What size gives a useful interval (my calculation, Wilson 95%).

| Labelled facts | If 85% are right | If 90% are right |
|---|---|---|
| 40 (today) | about 68% to 91% at 82.5% | |
| 50 | 72% to 92% | 79% to 96% |
| 100 | 77% to 91% | 83% to 95% |
| 200 | 79% to 89% | 85% to 93% |
| 400 | 81% to 88% | 87% to 93% |

Per area the numbers are harsher: 30 facts at 90% right gives 74% to 97%, 50 gives 79% to 96%.

My recommendation.

- 30 to 40 hand-labelled facts about the person per area, spread over the four styles the fixture already has (English, romanised Nepali mix, Devanagari, romanised Hindi mix): about 270 to 360 facts for nine areas.
- At least a third written to sit on a boundary (home against relationships, money against work for a shop owner, community against interests, health against relationships for a parent's illness), because that is where the list is decided.
- A held-out quarter that no prompt wording is tuned on, as the decider's held-out set does (observed in `evals/README.md`).
- A bar per area, not one overall: health and money carry the privacy rule, so their recall matters most, and the deterministic floor should be scored with the model and without.
- Three trials at least, reported as the share of facts labelled the same in all three as well as the mean; a label that changes between runs is noise the map would show the person.

## 5. Romanised Nepali and Hindi

- The closest study is a three-class classification of real WhatsApp health messages in five Indian languages and Nepali: "Nepali consistently shows the largest native-romanized drops across models, often exceeding 15 points and reaching as high as 24 points" ([Script Gap, arXiv 2512.10780](https://arxiv.org/abs/2512.10780), [full text](https://arxiv.org/html/2512.10780)).
- In that study the top models (GPT-4o, Claude Sonnet 4.5, Qwen3-80B, DeepSeek V3, Llama-4) lose 1 to 8 points of weighted F1 from native to romanised script on average, "and this gap widens considerably for smaller models".
- With content held identical across scripts the gap is 5.4 points on average, so it comes from the script and not from what romanised writers say.
- Turning romanised text back into native script first brings weighted F1 "within 1-1.5 point" of the native baseline for the two models tested.
- Some loss is not comprehension: when both versions were understood, romanised was still 70.9% against 74.8% native.
- On romanised code-mixed instructions in Hindi, Bengali, Gujarati and Tamil, 19 models "consistently underperform", more as mixing rises; Gemini 3.5 Flash went from 61.4 on English to 56.2, 54.8 and 54.1 at 25%, 50% and 75% mixing ([Indi-RomCoM, arXiv 2606.30790](https://arxiv.org/abs/2606.30790), [full text](https://arxiv.org/html/2606.30790v1)).
- The same paper finds that "reasoning tasks suffer less degradation than detection tasks" because "the generated explanations offer necessary context", which is one more argument for evidence before label.
- Open 7B to 8B models cannot write romanised Nepali at all without fine-tuning ([arXiv 2604.14171](https://arxiv.org/abs/2604.14171)); this is about generation, not classification.
- A survey of 327 code-switching studies concludes most models "still struggle with mixed-language inputs" ([arXiv 2510.07037](https://arxiv.org/abs/2510.07037)).

What I did not find: any study of topic or life-area classification on romanised Nepali, any result for a Gemini Flash-Lite class model on Nepali in either script, or any public labelled set we could borrow.
Report 15 already recorded that five of the decider's seven remaining misses were romanised Nepali or Hindi (observed), which fits the direction above.

For Sakha (my recommendation).

- Report `dumps.fact_area` by style, as the decider eval does by language, and expect the romanised Nepali column to be the lowest.
- Put the quote before the label (section 2.2); it is the cheapest form of the "explanation first" effect the Indic study saw.
- Do not add a romanised to Devanagari step for this label alone: the study's gain came with a strong model doing the conversion, and it is a second model call with its own errors.
- Keyword floors must keep their romanised spellings current (`bimari`, `aushadhi`, `paisa`, `rin`, `talab` and their variants), since spelling is not standard.

## 6. What I could not confirm

- Cummins 1996: the seven domain names and the method come from a search summary; the abstract is behind a login.
- Meyer's original six areas of the Wheel of Life, and any validation study of the wheel.
- The OECD list from the OECD's own page, and OpenAI's own description of ChatGPT memory (both refused an automated read).
- Memory Bank's topic names and Griply's nine area names (search summaries; the pages did not show them).
- Di Maio and Gozzi's figures, Krippendorff's thresholds, the census share of households with a member abroad, the remittance share, the UN Women care figure (search summaries).
- Whether Gemini or OpenAI write function-call arguments in schema order, which is the mode Pydantic AI uses here by default.
- Whether the 82.5% trial stored 40 right facts; I inferred it from the percentage.
- Any measurement of schema placement, field order or enum descriptions on a Gemini Flash-Lite model.
- Every quoted sentence came through a fetch tool that turns a page into text; a quote that a decision rests on is worth one look by eye.

## Sources (all accessed 2026-10-01)

Taxonomies:

- WHOQOL: https://www.who.int/tools/whoqol
- WHOQOL-BREF development: https://pubmed.ncbi.nlm.nih.gov/9626712/
- WHOQOL-100 structure as described in a 2024 study: https://pmc.ncbi.nlm.nih.gov/articles/PMC11446438/
- OECD Better Life Index: https://en.wikipedia.org/wiki/OECD_Better_Life_Index
- Cummins 1996: https://link.springer.com/article/10.1007/BF00292050
- PERMA: https://ppc.sas.upenn.edu/learn-more/perma-theory-well-being-and-perma-workshops
- ICATUS 2016: https://unstats.un.org/unsd/demographic-social/time-use/icatus-2016/tableview/
- Wheel of Life: https://www.thecoachingtoolscompany.com/wheel-of-life-complete-guide-everything-you-need-to-know/
- PARA: https://fortelabs.com/blog/para/
- GTD horizons: https://gettingthingsdone.com/2011/01/the-6-horizons-of-focus/
- Griply life areas: https://griply.app/help/features/life-areas
- Nepal census 2021, religion: https://english.onlinekhabar.com/national-population-census-religion.html

Memory products:

- Mem0 categories: https://docs.mem0.ai/platform/features/custom-categories
- Zep entity types: https://help.getzep.com/entity-types
- Letta memory blocks: https://docs.letta.com/guides/core-concepts/memory/memory-blocks
- Claude memory: https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context
- Gemini personalization: https://support.google.com/gemini/answer/15637730
- The Algorithmic Self-Portrait (ChatGPT memory): https://arxiv.org/abs/2602.01450

Structured output:

- Let Me Speak Freely?: https://arxiv.org/abs/2408.02442
- Say What You Mean: https://blog.dottxt.ai/say-what-you-mean.html
- The Format Tax: https://arxiv.org/abs/2604.03616
- Capacity, Not Format: https://arxiv.org/abs/2606.09410
- Constrained decoding in small models: https://arxiv.org/abs/2609.23742
- The Structured Output Benchmark: https://arxiv.org/abs/2604.25359
- Schema descriptions as a second prompt: https://arxiv.org/abs/2608.08254
- Schema-key wording: https://arxiv.org/abs/2604.14862
- Instructor, bad schemas: https://python.useinstructor.com/blog/2024/09/26/bad-schemas-could-break-your-llm-structured-outputs/
- ExtractBench: https://arxiv.org/abs/2602.12247
- SchemaRAG: https://arxiv.org/abs/2607.00008
- IFScale: https://arxiv.org/abs/2507.11538
- Multiple problems at once: https://arxiv.org/abs/2406.10786
- Prompt complexity dilutes structured reasoning: https://arxiv.org/abs/2603.13351
- None of the Above: https://arxiv.org/abs/2503.01550
- Order of options: https://arxiv.org/abs/2308.11483
- OpenAI structured outputs: https://developers.openai.com/api/docs/guides/structured-outputs
- Gemini structured output: https://ai.google.dev/gemini-api/docs/structured-output
- Vertex AI structured output: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/control-generated-output
- Google on key order: https://blog.google/innovation-and-ai/technology/developers-tools/gemini-api-structured-outputs/
- Pydantic AI output modes: https://pydantic.dev/docs/ai/core-concepts/output/

Alternatives:

- SetFit: https://arxiv.org/abs/2209.11055
- BTZSC: https://arxiv.org/abs/2603.11991
- Text Classification in the LLM Era: https://arxiv.org/abs/2502.11830
- Sleep-time Compute: https://arxiv.org/abs/2504.13171
- Gemini Batch API: https://ai.google.dev/gemini-api/docs/batch-api

Evaluation:

- Adding Error Bars to Evals: https://arxiv.org/abs/2411.00640
- Interval Estimation for a Binomial Proportion: https://projecteuclid.org/journals/statistical-science/volume-16/issue-2/Interval-Estimation-for-a-Binomial-Proportion/10.1214/ss/1009213286.full
- Interrater reliability, the kappa statistic: https://pmc.ncbi.nlm.nih.gov/articles/PMC3900052/
- High agreement but low kappa: https://pubmed.ncbi.nlm.nih.gov/2348207/
- The kappa statistic in reliability studies: https://pubmed.ncbi.nlm.nih.gov/15733050/
- Minimum sample size for kappa: https://riviste.unimi.it/index.php/ebph/article/view/17614

Romanised and code-mixed text:

- Script Gap: https://arxiv.org/abs/2512.10780
- Indi-RomCoM: https://arxiv.org/abs/2606.30790
- Romanized Nepali in 8B models: https://arxiv.org/abs/2604.14171
- Survey of code-switched NLP: https://arxiv.org/abs/2510.07037
