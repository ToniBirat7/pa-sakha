"""Persona sheets: who a simulated user is, before a word of theirs is written (S17, report 14).

A sheet holds a person's vision, goals, projects, people, routines and a year of events. The
dumps of a simulated month are written from it, and the morning-plan scenarios
(`pa_sakha_evals.plans`) are mornings of the same people.

The four sheets here were drafted by the assistant so that the founder has something to
correct (asked for on 2026-10-04). Report 14 wants these four written by the founder from
their own life, with names, places and dates changed: a sheet is the founder's only once its
status is "approved", and `approved()` returns only those. Everything in a sheet in this
repository must be invented (A-15); a sheet that stays close to a real life belongs outside
git.
"""

import tomllib
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from typing import Literal

NAMES = ("prabin", "anjali", "dolma", "sarita")
Status = Literal["draft", "approved"]


@dataclass(frozen=True)
class Goal:
    key: str
    title: str
    why: str
    by: date | None = None


@dataclass(frozen=True)
class Project:
    key: str
    title: str
    goal: str  # the key of the goal it serves
    state: str  # where it stands on the sheet's first day


@dataclass(frozen=True)
class Person:
    name: str
    relation: str
    note: str = ""


@dataclass(frozen=True)
class Routine:
    what: str
    when: str


@dataclass(frozen=True)
class Happening:
    on: date
    what: str


@dataclass(frozen=True)
class Sheet:
    name: str
    status: Status
    start: date  # the first day of the year the sheet covers
    about: str
    styles: tuple[str, ...]  # how the person writes: en, ne_mix, ne_deva
    vision: str
    goals: tuple[Goal, ...]
    projects: tuple[Project, ...]
    people: tuple[Person, ...]
    routines: tuple[Routine, ...]
    events: tuple[Happening, ...]  # a year of them, in order
    sensitive: tuple[str, ...]  # what of this is health or money, to be stored as such


def load(name: str) -> Sheet:
    raw = tomllib.loads(files(__package__).joinpath(f"{name}.toml").read_text("utf-8"))
    return Sheet(
        name=raw["name"],
        status=raw["status"],
        start=raw["start"],
        about=raw["about"],
        styles=tuple(raw["styles"]),
        vision=raw["vision"],
        goals=tuple(Goal(**goal) for goal in raw["goals"]),
        projects=tuple(Project(**project) for project in raw["projects"]),
        people=tuple(Person(**person) for person in raw["people"]),
        routines=tuple(Routine(**routine) for routine in raw["routines"]),
        events=tuple(Happening(**event) for event in raw["events"]),
        sensitive=tuple(raw["sensitive"]),
    )


def sheets() -> dict[str, Sheet]:
    return {name: load(name) for name in NAMES}


def approved() -> dict[str, Sheet]:
    """The sheets the founder has approved: the only ones a simulated month is written from."""
    return {name: sheet for name, sheet in sheets().items() if sheet.status == "approved"}
