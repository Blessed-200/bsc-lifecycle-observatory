"""Offline as-of USD cents valuation; direct quote only, no network."""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class Quote:
    asset: str
    currency: str
    atomic_per_asset: int
    source: str
    market_ms: int
    received_ms: int
    cents_num: int
    cents_den: int

    def __post_init__(self):
        if (not isinstance(self.asset, str) or not self.asset.strip()
                or not isinstance(self.source, str) or not self.source.strip()
                or self.currency != "USD"):
            raise ValueError("requires an explicit asset/source and direct USD quote")
        vals = (self.atomic_per_asset, self.market_ms, self.received_ms,
                self.cents_num, self.cents_den)
        if (any(type(v) is not int for v in vals)
                or not 0 <= self.market_ms <= self.received_ms
                or min(self.atomic_per_asset, self.cents_num, self.cents_den) <= 0):
            raise ValueError("invalid quote clock, scale or rational price")


def value(quotes, *, amount_atomic, asset, atomic_per_asset, source, asof_ms,
          max_age_ms, rounding):
    """Use the latest market quote publicly observed strictly before the cutoff."""
    ints = amount_atomic, atomic_per_asset, asof_ms, max_age_ms
    if (any(type(v) is not int for v in ints) or min(ints) < 0
            or atomic_per_asset == 0 or max_age_ms == 0
            or not isinstance(asset, str) or not asset.strip()
            or not isinstance(source, str) or not source.strip()
            or rounding not in ("up", "down")):
        raise ValueError("invalid requested valuation")
    eligible = [q for q in quotes if q.asset == asset and q.source == source
                and q.market_ms < asof_ms and q.received_ms < asof_ms]
    if not eligible:
        raise ValueError("no eligible as-of quote")
    latest = max(q.market_ms for q in eligible)
    if asof_ms - latest > max_age_ms:
        raise ValueError("stale market quote")
    rows = [q for q in eligible if q.market_ms == latest]
    q = min(rows, key=lambda x: (x.received_ms, x.cents_num, x.cents_den))
    if any(r.atomic_per_asset != atomic_per_asset
           or r.cents_num*q.cents_den != q.cents_num*r.cents_den for r in rows):
        raise ValueError("ambiguous latest quote or wrong atomic unit")
    num, den = amount_atomic*q.cents_num, atomic_per_asset*q.cents_den
    whole, rest = divmod(num, den)
    return {"currency": "USD", "amount_atomic": amount_atomic,
            "asof_ms": asof_ms, "max_age_ms": max_age_ms, "rounding": rounding,
            "cents": whole + int(rounding == "up" and rest != 0), "quote": asdict(q)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON with request and quotes")
    args = parser.parse_args()
    try:
        document = json.loads(args.input.read_text())
        quotes = [Quote(**row) for row in document["quotes"]]
        print(json.dumps(value(quotes, **document["request"]), sort_keys=True))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
