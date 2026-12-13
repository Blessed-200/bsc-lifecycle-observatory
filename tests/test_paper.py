from dataclasses import replace

import pytest

from bsc_lifecycle.paper import Opportunity, compare


def example() -> Opportunity:
    return Opportunity("token", "quote", 1000, 1001, 1900, 1900, 50, 1905, 3707, 1000, 1150, 15, "settled")


def test_chronology_requires_observation_before_decision() -> None:
    row = example()
    assert row.pnl() == 135
    assert replace(row, funding_received_at=1901).pnl() is None
    assert replace(row, flow_received_at=1901).pnl() is None
    assert replace(row, entry_at=1899).pnl() is None
    assert replace(row, exit_at=3704).pnl() is None


def test_execution_failures_and_unknown_are_not_profit() -> None:
    row = example()
    assert replace(row, state="sell_reverted", exit_cash=None).pnl() == -1015
    assert replace(row, state="buy_reverted", exit_cash=None, exit_at=None).pnl() == -15
    assert replace(row, state="unknown").pnl() is None


def test_comparison_keeps_unknown_and_does_not_mix_quote_currencies() -> None:
    row = example()
    report = compare(
        [
            row,
            replace(row, token="other", net_buy=-1),
            replace(row, token="late", quote="bnb", flow_received_at=1901),
        ]
    )
    assert report["execution_enabled"] is False
    assert report["days"] == [
        {
            "day_utc": "1970-01-01",
            "quote": "bnb",
            "all_eligible": {
                "attempts": 1,
                "pending_or_unverifiable": 1,
                "trapped": 0,
                "net_quote_units": None,
                "roi": None,
            },
            "positive_flow": {
                "attempts": 1,
                "pending_or_unverifiable": 1,
                "trapped": 0,
                "net_quote_units": None,
                "roi": None,
            },
        },
        {
            "day_utc": "1970-01-01",
            "quote": "quote",
            "all_eligible": {
                "attempts": 2,
                "pending_or_unverifiable": 0,
                "trapped": 0,
                "net_quote_units": 270,
                "roi": 270 / 2030,
            },
            "positive_flow": {
                "attempts": 1,
                "pending_or_unverifiable": 0,
                "trapped": 0,
                "net_quote_units": 135,
                "roi": 135 / 1015,
            },
        },
    ]


def test_duplicate_token_rejected() -> None:
    row = example()
    with pytest.raises(ValueError, match="duplicate token"):
        compare([row, replace(row, token=row.token.upper())])
