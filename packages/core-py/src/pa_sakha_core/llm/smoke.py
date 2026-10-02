"""Ping every endpoint used by a tier: python -m pa_sakha_core.llm.smoke

Needs the provider API keys in the environment. Exits non-zero if any tier has no working
endpoint. Spends a few tokens per endpoint and records nothing in the ledger.

`--provider NAME` pings that provider's endpoints instead, in a chain or not, and always exits
zero: which of a catalog's models answer this hour (NVIDIA's preview models often do not,
report 27), before a bake-off is pointed at one.
"""

import argparse
import asyncio
import sys
import time

from pydantic_ai import Agent
from pydantic_ai.usage import UsageLimits

from pa_sakha_core.llm.registry import cost, load_registry
from pa_sakha_core.llm.router import provider_builder
from pa_sakha_core.settings import Settings


async def main(provider: str | None = None) -> int:
    settings = Settings()
    registry = load_registry(settings.model_registry)
    build = provider_builder(settings)
    working: set[str] = set()
    if provider:
        used = {name for name, e in registry.endpoints.items() if e.provider == provider}
    else:
        used = {name for config in registry.tiers.values() for name in config.chain}
    for name in sorted(used):
        endpoint = registry.endpoints[name]
        started = time.perf_counter()
        try:
            result = await Agent(build(endpoint)).run(
                "Reply with the single word: ok", usage_limits=UsageLimits(request_limit=1)
            )
        except Exception as exc:  # report every failure, keep going
            waited = time.perf_counter() - started
            print(f"FAIL {name:14} {endpoint.model:28} {waited:5.2f}s {type(exc).__name__}: {exc}")
            continue
        usage = result.usage
        print(
            f"ok   {name:14} {endpoint.model:28} {time.perf_counter() - started:5.2f}s "
            f"in={usage.input_tokens} out={usage.output_tokens} "
            f"usd={cost(endpoint.price, usage):.6f} zdr={endpoint.zdr} "
            f"price_checked={endpoint.checked.isoformat()}"
        )
        working.add(name)
    if provider:
        return 0
    dead = [(t, c.chain) for t, c in registry.tiers.items() if not working.intersection(c.chain)]
    for tier, chain in dead:
        print(f"TIER DOWN {tier}: no working endpoint in {chain}")
    return 1 if dead else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", help="ping this provider's endpoints, in a chain or not")
    sys.exit(asyncio.run(main(parser.parse_args().provider)))
