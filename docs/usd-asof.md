# Offline USD valuation by observation time

The cash replay needs integer USD cents. This helper values a nonnegative asset amount only at a direct USD quote from the explicitly selected source. It is not a price feed or an execution estimate.

```sh
python experiments/usd_asof.py valuation.json
python -m unittest discover -s experiments -p 'test_*.py'
```

Synthetic input (`valuation.json`):

```json
{
  "request": {
    "amount_atomic": 1, "asset": "bsc:token-id", "atomic_per_asset": 10,
    "source": "tape", "asof_ms": 100, "max_age_ms": 10, "rounding": "up"
  },
  "quotes": [
    {"asset": "bsc:token-id", "currency": "USD", "atomic_per_asset": 10,
     "source": "tape", "market_ms": 90, "received_ms": 95,
     "cents_num": 101, "cents_den": 1}
  ]
}
```

This values one atomic unit at 11 cents with upward rounding. Use UTC milliseconds and preserve when the quote was actually received: a historical import is not live receipt. Both timestamps must precede the cutoff. The maximum age applies to the market clock. The latest eligible market time is checked for conflicting prices and unit scales before conversion. Price is a rational number of cents per whole asset; no floating point, inverse, cross, or presumed dollar peg.

Freeze pair, unit, source, age limit and rounding before replay. Round cash required up and cash received down, recording the input evidence and returned quote beside the ledger. Execution, slippage, and fees are separate inputs. This helper validates supplied data shape and timing, not provider authenticity, market coverage, fillability, or profitability.
