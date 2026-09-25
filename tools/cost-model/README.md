# Cost model

`cost_model.py` estimates COGS per user per month for light, medium and heavy usage profiles across model mixes.
Assumptions, results and sources: [docs/research/04-llm-and-agent-stack.md section 7](../../docs/research/04-llm-and-agent-stack.md).

Run: `python3 tools/cost-model/cost_model.py` (standard library only).

Update the price table `P` from official pricing pages monthly; two inputs change soon (Gemini Flash promo ends 2026-12-31, Haiku 4.5 may retire from 2026-10-15).
