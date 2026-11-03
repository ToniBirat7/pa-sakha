"""The simulated users, by name (S17 grows toward 12): three scripted by the assistant, and four
written from the persona sheets the founder approved (A-57)."""

from pa_sakha_evals.dogfood.anjali import ANJALI
from pa_sakha_evals.dogfood.dolma import DOLMA
from pa_sakha_evals.dogfood.maya import MAYA
from pa_sakha_evals.dogfood.prabin import PRABIN
from pa_sakha_evals.dogfood.sarita import SARITA
from pa_sakha_evals.dogfood.script import AARAV, Persona
from pa_sakha_evals.dogfood.sunita import SUNITA

PERSONAS: dict[str, Persona] = {
    p.name: p for p in (AARAV, SUNITA, MAYA, PRABIN, ANJALI, DOLMA, SARITA)
}
