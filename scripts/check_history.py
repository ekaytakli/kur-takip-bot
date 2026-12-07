"""Read-only free history check and optional local PNG previews; no token or database."""

import argparse
import asyncio
import sys
from pathlib import Path

import httpx

from kur_bot.history import HistoryService, change_text, chart_png


async def main(render_dir: Path | None = None) -> None:
    async with httpx.AsyncClient(timeout=25) as client:
        service = HistoryService(client)
        for currency in ("USD", "EUR"):
            history = await service.get(currency)
            print(change_text(history))
            print(
                f"Validated daily closes: {len(history.closes)}; "
                f"{history.closes[0].day} .. {history.closes[-1].day}"
            )
            for days in (7, 30):
                png = await asyncio.to_thread(chart_png, history, days)
                if render_dir:
                    render_dir.mkdir(parents=True, exist_ok=True)
                    (render_dir / f"{currency.lower()}-try-{days}.png").write_bytes(png)
                print(f"{currency}/TRY {days}d PNG OK ({len(png)} bytes)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-dir", type=Path)
    try:
        asyncio.run(main(parser.parse_args().render_dir))
    except Exception as exc:
        print(f"History check failed: {type(exc).__name__}", file=sys.stderr)
        raise SystemExit(1) from None
