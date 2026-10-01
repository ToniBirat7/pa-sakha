"""Statistics for small eval sets (report 14 section 5.2, ADR 0027).

A case's value is a ratio of counts (right answers over questions, correct items over stored
items), averaged over its trials. Two runs are compared on the cases both ran, and the
interval comes from resampling whole clusters (a persona, a language style), because answers
about one persona are not independent.
"""

import math
import random
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

type Counts = tuple[float, float]  # numerator, denominator


@dataclass(frozen=True)
class Interval:
    point: float
    low: float
    high: float


def ratio(counts: list[Counts]) -> float:
    numerator = sum(n for n, _ in counts)
    denominator = sum(d for _, d in counts)
    return numerator / denominator if denominator else 0.0


def wilson(successes: float, n: float, z: float = 1.96) -> Interval:
    """The Wilson score interval for a rate of `successes` in `n`, 95% by default: what one
    run can say about the rate it measured. With every case right it still leaves room below
    (68 of 68 is 0.95 to 1.00), which a plain plus-or-minus would not."""
    if n <= 0:
        return Interval(0.0, 0.0, 1.0)
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return Interval(p, max(0.0, centre - half), min(1.0, centre + half))


def pass_hat_k(passes: int, trials: int, k: int) -> float:
    """tau-bench's unbiased estimate that k fresh trials of a case all pass, from `passes` of
    `trials`: C(passes, k) / C(trials, k)."""
    if not 0 < k <= trials:
        raise ValueError(f"k must be between 1 and {trials}")
    return math.comb(passes, k) / math.comb(trials, k)


def paired_bootstrap(
    before: Mapping[str, Counts],
    after: Mapping[str, Counts],
    cluster_of: Mapping[str, str],
    *,
    resamples: int = 2000,
    level: float = 0.95,
    seed: int = 0,
) -> Interval:
    """The change in the metric (after minus before) on the cases both runs have, with a
    percentile interval from resampling clusters with replacement. Seeded, so a rerun of the
    gate on the same files gives the same verdict."""
    shared = sorted(set(before) & set(after))
    if not shared:
        raise ValueError("the runs share no cases")
    clusters: dict[str, list[str]] = defaultdict(list)
    for case in shared:
        clusters[cluster_of.get(case, case)].append(case)
    groups = list(clusters.values())

    def delta(cases: list[str]) -> float:
        return ratio([after[c] for c in cases]) - ratio([before[c] for c in cases])

    rng = random.Random(seed)
    deltas = sorted(
        delta([c for g in rng.choices(groups, k=len(groups)) for c in g]) for _ in range(resamples)
    )
    tail = (1 - level) / 2
    low = deltas[int(tail * (resamples - 1))]
    high = deltas[math.ceil((1 - tail) * (resamples - 1))]
    return Interval(delta(shared), low, high)
