"""Regression controls against the original bounded recent witness."""
import os
from pathlib import Path
import unittest

from audit_lifecycle_edges import audit

FIXTURE=os.getenv('BSC_TEST_WITNESSES')

@unittest.skipUnless(FIXTURE,'requires original Dec 17 witness')
class EdgesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v=audit(Path(FIXTURE))
    def test_exact_denominator(self):
        self.assertEqual((self.v['blocks'],self.v['receipts'],self.v['watched_logs']),(12,762,52))
        self.assertEqual(sum(self.v['named_events'].values()),52)
        self.assertEqual(self.v['named_events']['UNKNOWN'],13)
    def test_curve_transactions_not_tokens(self):
        self.assertEqual((self.v['named_events']['TokenBought'],self.v['named_events']['TokenSold']),(4,3))
        self.assertEqual(self.v['distinct_curve_trade_tokens'],6)
    def test_pair_does_not_imply_reserves_or_migration(self):
        self.assertEqual(len(self.v['token_birth_audit']),2)
        for row in self.v['token_birth_audit']:
            self.assertTrue(row['pair_before_birth_in_tx'])
            self.assertEqual(row['pair_by_factory'][:2],row['birth'][:2])
            self.assertEqual(row['same_tx_reserve_updates'],[])
            self.assertEqual(row['explicit_transition'],[])
    def test_atomic_buy_never_counted_as_followable(self):
        for row in self.v['token_birth_audit']:
            trade,=row['same_tx_trades']
            self.assertEqual(trade[:2],row['birth'][:2])
            self.assertGreater(trade[2],row['birth'][2])
            self.assertGreater(row['receipt_observed_utc'],row['birth_block_utc'])
            self.assertEqual(row['later_curve_trades_after_observation'],[])

if __name__=='__main__':unittest.main()
