"""Model registry, router, metering and budgets (ADR 0004, docs/research/10)."""

import os

# Pydantic AI prints a promotional banner on first use; keep server logs clean.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
