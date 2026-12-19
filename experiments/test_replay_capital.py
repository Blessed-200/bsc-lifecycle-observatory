from dataclasses import replace
import unittest

from replay_capital import Intent, replay

def order(id='a',signal=1,entry=2,spent=6000,fee_reserve=100,close=5,proceeds=6600,fees=75,state='settled'):
    return Intent(id,signal,entry,spent,fee_reserve,close,proceeds,fees,state)

class CapitalTests(unittest.TestCase):
    def test_overlap_and_reinvestment(self):
        z=replay([order(),order('b',entry=3),order('c',entry=6,close=7)],asof_ms=8)
        self.assertEqual(z['counts']['insufficient_available_cash'],1)
        self.assertEqual(z['counts']['accepted_paper_intent'],2)
        self.assertEqual(z['available_cash_cents'],11050)
    def test_same_tick_cannot_reinvest(self):
        z=replay([order(),order('b',entry=5,close=10)],asof_ms=10)
        self.assertEqual(z['counts']['insufficient_available_cash'],1)
    def test_pending_is_locked_even_when_later_outcome_supplied(self):
        a=order(close=12)
        z=replay([a,order('b',entry=4)],asof_ms=10)
        self.assertEqual(z,replay([replace(a,outcome_observed_ms=None),order('b',entry=4)],asof_ms=10))
        self.assertEqual(z['unresolved_reserved_cents'],6100)
        self.assertIsNone(z['net_pnl_cents'])
    def test_buy_fail_returns_principal_charges_gas(self):
        z=replay([order(proceeds=6000,state='buy_reverted')],asof_ms=5)
        self.assertEqual(z['net_pnl_cents'],-75)
    def test_failed_sale_is_zero_recovery_stress(self):
        z=replay([order(proceeds=0,state='sell_reverted')],asof_ms=5)
        self.assertEqual(z['net_pnl_cents'],-6075)
    def test_no_signal_lookahead(self):
        z=replay([order(signal=3)],asof_ms=5)
        self.assertEqual(z['available_cash_cents'],10_000)
        self.assertEqual(z['counts']['signal_not_known_before_entry'],1)
    def test_invalid_expense(self):
        with self.assertRaises(ValueError):
            replay([order(fees=101)],asof_ms=5)
    def test_duplicate_is_rejected(self):
        with self.assertRaises(ValueError):
            replay([order(),order()],asof_ms=5)

if __name__=='__main__':
    unittest.main()
