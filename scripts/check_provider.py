"""Read-only live contract check; never loads .env, Telegram or production DB."""

import argparse
import asyncio
import sys
from datetime import UTC, datetime

import httpx

from kur_bot.presentation import quote_details
from kur_bot.rates import (
    API_URL,
    MARKET_API_URL,
    RateService,
    parse_market_response,
    parse_response,
)


async def main(provider: str = "biquote") -> int:
    async with httpx.AsyncClient(timeout=20) as client:
        if provider == "biquote":
            response = await client.get(
                MARKET_API_URL, params=[("symbols", "USDTRY"), ("symbols", "EURTRY")]
            )
            parser = parse_market_response
        else:
            response = await client.get(
                API_URL, params={"base": "EUR", "quotes": "USD,TRY", "providers": "ecb"}
            )
            parser = parse_response
        response.raise_for_status()
        now = datetime.now(UTC)
        snapshot = parser(response.json(), now)
        print(f"Provider contract OK: {provider}; USD/TRY, EUR/TRY")
        print(quote_details(snapshot))
        stale = RateService(None, None, 60, 36, provider=provider).stale(snapshot, now)
        print(f"Alarm eligibility: {'BLOCKED (stale/closed)' if stale else 'FRESH'}")
        return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--provider", choices=("biquote", "ecb"), default="biquote")
    try:
        raise SystemExit(asyncio.run(main(args.parse_args().provider)))
    except Exception as exc:
        print(f"Provider check failed: {type(exc).__name__}", file=sys.stderr)
        raise SystemExit(1) from None
