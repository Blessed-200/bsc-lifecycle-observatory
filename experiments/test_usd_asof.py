import dataclasses
import unittest

from usd_asof import Quote, value


class Valuation(unittest.TestCase):
    q = Quote("bsc:token-id", "USD", 10, "tape", 90, 95, 101, 1)

    def v(self, qs=None, **kw):
        args = dict(amount_atomic=1, asset=self.q.asset, atomic_per_asset=10,
                    source="tape", asof_ms=100, max_age_ms=10, rounding="down")
        return value([self.q] if qs is None else qs, **(args | kw))

    def test_integer_rounding(self):
        self.assertEqual(self.v()["cents"], 10)
        self.assertEqual(self.v(rounding="up")["cents"], 11)
        self.assertEqual(self.v(amount_atomic=10**80)["cents"], 101*10**79)

    def test_late_or_equal_receipt_and_market(self):
        future = dataclasses.replace(self.q, market_ms=99, received_ms=100, cents_num=500)
        exact = dataclasses.replace(self.q, market_ms=100, received_ms=100, cents_num=600)
        self.assertEqual(self.v([future, self.q, exact])["cents"], 10)
        with self.assertRaises(ValueError):
            self.v([exact, future])

    def test_fail_closed(self):
        for qs, kw in [(None, {"max_age_ms": 9}), (None, {"asset": "USDC"}),
                       (None, {"source": "other"}), (None, {"atomic_per_asset": 100}),
                       (None, {"amount_atomic": True}),
                       ([self.q, dataclasses.replace(self.q, cents_num=103)], {})]:
            with self.assertRaises(ValueError):
                self.v(qs, **kw)

    def test_choose_latest_market_not_latest_receipt(self):
        older = dataclasses.replace(self.q, market_ms=89, received_ms=99, cents_num=500)
        same = dataclasses.replace(self.q, cents_num=202, cents_den=2)
        self.assertEqual(self.v([older, same, self.q])["cents"], 10)

    def test_validate_quote(self):
        for kw in [{"received_ms": 89}, {"currency": "USDT"}, {"cents_den": 0},
                   {"market_ms": True}, {"source": " "}]:
            with self.assertRaises(ValueError):
                dataclasses.replace(self.q, **kw)


if __name__ == "__main__":
    unittest.main()
