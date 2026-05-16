#!/usr/bin/env python3
"""
Fetch latest FX quotes from Trading Economics for selected pairs.
Source: https://tradingeconomics.com/currencies

Usage:
  ./scripts/fetch_currencies.py              # refresh every 60s (Ctrl+C to stop)
  ./scripts/fetch_currencies.py --once       # single fetch, then exit
  ./scripts/fetch_currencies.py --interval 30
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone

URL = "https://tradingeconomics.com/currencies"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
DEFAULT_SYMBOLS = ("DXY", "USDJPY", "USDINR", "USDPKR")
ROW_RE = re.compile(
    r'<tr\s+data-symbol="(?P<symbol>[A-Z0-9]+):CUR"[^>]*>(?P<body>.*?)</tr>',
    re.IGNORECASE | re.DOTALL,
)
CELL_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL | re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class Quote:
    symbol: str
    price: str
    day_chg: str
    day_pct: str
    weekly: str
    monthly: str
    ytd: str
    yoy: str
    date: str


def strip_html(fragment: str) -> str:
    text = TAG_RE.sub("", fragment)
    return re.sub(r"\s+", " ", text).strip()


def fetch_html(timeout: float = 30.0) -> str:
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def parse_quotes(html: str, symbols: tuple[str, ...]) -> dict[str, Quote]:
    wanted = {s.upper() for s in symbols}
    found: dict[str, Quote] = {}

    for match in ROW_RE.finditer(html):
        symbol = match.group("symbol").upper()
        if symbol not in wanted or symbol in found:
            continue

        cells = [strip_html(c) for c in CELL_RE.findall(match.group("body"))]
        # Layout: [empty], symbol, price, day, day%, weekly, monthly, ytd, yoy, date
        if len(cells) < 10:
            continue

        found[symbol] = Quote(
            symbol=cells[1] or symbol,
            price=cells[2],
            day_chg=cells[3],
            day_pct=cells[4],
            weekly=cells[5],
            monthly=cells[6],
            ytd=cells[7],
            yoy=cells[8],
            date=cells[9],
        )

    return found


def render(quotes: dict[str, Quote], symbols: tuple[str, ...], fetched_at: datetime) -> str:
    lines = [
        f"Trading Economics — {URL}",
        f"Fetched (UTC): {fetched_at.strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]

    header = (
        f"{'Pair':<8} {'Price':>12} {'Day':>10} {'Day%':>8} "
        f"{'Week%':>8} {'Month%':>8} {'YTD%':>8} {'YoY%':>8} {'Date':>8}"
    )
    lines.append(header)
    lines.append("-" * len(header))

    missing = []
    for symbol in symbols:
        q = quotes.get(symbol.upper())
        if q is None:
            missing.append(symbol)
            continue
        lines.append(
            f"{q.symbol:<8} {q.price:>12} {q.day_chg:>10} {q.day_pct:>8} "
            f"{q.weekly:>8} {q.monthly:>8} {q.ytd:>8} {q.yoy:>8} {q.date:>8}"
        )

    if missing:
        lines.append("")
        lines.append("Not found on page: " + ", ".join(missing))

    return "\n".join(lines)


def run_once(symbols: tuple[str, ...]) -> int:
    try:
        html = fetch_html()
    except urllib.error.URLError as exc:
        print(f"Error fetching data: {exc}", file=sys.stderr)
        return 1

    quotes = parse_quotes(html, symbols)
    print(render(quotes, symbols, datetime.now(timezone.utc)))
    return 0 if all(s.upper() in quotes for s in symbols) else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch currency quotes from Trading Economics."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Fetch once and exit (default: refresh loop).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=60.0,
        metavar="SECONDS",
        help="Refresh interval in seconds (default: 60).",
    )
    parser.add_argument(
        "symbols",
        nargs="*",
        default=list(DEFAULT_SYMBOLS),
        help=f"Currency pairs to show (default: {' '.join(DEFAULT_SYMBOLS)}).",
    )
    args = parser.parse_args()
    symbols = tuple(s.upper() for s in args.symbols)

    if args.once:
        return run_once(symbols)

    print("Press Ctrl+C to stop.\n", flush=True)
    try:
        while True:
            code = run_once(symbols)
            if code != 0:
                print("(partial data — will retry)\n", flush=True)
            else:
                print(flush=True)
            time.sleep(max(5.0, args.interval))
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
