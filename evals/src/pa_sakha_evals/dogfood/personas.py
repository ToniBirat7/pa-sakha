"""The simulated users, by name (S17 grows toward 12, four written by the founder)."""

from pa_sakha_evals.dogfood.maya import MAYA
from pa_sakha_evals.dogfood.script import AARAV, Persona
from pa_sakha_evals.dogfood.sunita import SUNITA

PERSONAS: dict[str, Persona] = {p.name: p for p in (AARAV, SUNITA, MAYA)}
