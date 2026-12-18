"""Replay the fixed authenticated recent witness; perform no RPC calls."""
import json
import os
from pathlib import Path
import unittest

from bsc_lifecycle.receipt_audit import ReceiptAuditError
from audit_lifecycle_bloom import audit, load_recent, mask

@unittest.skipUnless(os.getenv('BSC_TEST_WITNESSES') and os.getenv('BSC_TEST_CONTRACTS'),
                     'requires local recent capture and contract list')
class AuditTests(unittest.TestCase):
    def setUp(self):
        self.data=load_recent(Path(os.environ['BSC_TEST_WITNESSES']))
        self.config=json.loads(Path(os.environ['BSC_TEST_CONTRACTS']).read_text())

    def run_audit(self):
        return audit(*self.data,self.config)

    def test_exact_fixture(self):
        s=self.run_audit()
        self.assertEqual((s['blocks'],s['receipts'],s['union_candidates']),(12,762,4))
        self.assertEqual([s['scopes'][x]['events'] for x in ('births','transitions')],[2,2])

    def test_one_header_bloom_forged(self):
        self.data[0][0]['header']['logsBloom']='0x'+'00'*256
        with self.assertRaisesRegex(ReceiptAuditError,'Independent bloom mismatch'): self.run_audit()

    def test_both_header_blooms_forged(self):
        for h in ('header','independent_header'):
            self.data[0][0][h]['logsBloom']='0x'+'00'*256
        with self.assertRaisesRegex(ReceiptAuditError,'Block logs bloom mismatch'): self.run_audit()

    def test_bad_membership_size_rejected(self):
        with self.assertRaises(ReceiptAuditError): mask('0x'+'ab'*20,32)

if __name__=='__main__':unittest.main()
