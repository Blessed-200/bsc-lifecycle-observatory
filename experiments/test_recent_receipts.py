"""Offline controls with one known valid captured run, no network calls."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from bsc_lifecycle.receipt_audit import ReceiptAuditError
from replay_finalized_receipts import replay

WITNESSES = os.environ.get('BSC_TEST_WITNESSES')
CONTRACTS = os.environ.get('BSC_TEST_CONTRACTS')

@unittest.skipUnless(WITNESSES and CONTRACTS,'requires local captured witnesses and contract list')
class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        for path in Path(WITNESSES).glob('*.json'):
            (self.directory/path.name).symlink_to(path.resolve())
        self.watched=set(json.loads(Path(CONTRACTS).read_text())['contracts'].values())
        self.verdict=json.loads((self.directory/'verdict-0.json').read_text())
        self.n=self.verdict['anchor']+1

    def mutate(self, name, f):
        path=self.directory/f'{name}.json'
        data=json.loads(path.read_text())
        path.unlink()
        f(data)
        path.write_text(json.dumps(data))

    def check(self):
        return list(replay(self.directory,self.watched))

    def test_exact_public_positive_control(self):
        results=self.check()
        self.assertGreater(sum(r['watched_logs'] for r in results),0)
        self.assertEqual(results[0]['blocks'],self.verdict['blocks'])

    def test_receipt_omission(self):
        self.mutate(f'{self.n}-receipts',lambda x:x['rpc']['result'].pop())
        with self.assertRaises(ReceiptAuditError): self.check()

    def test_independent_header_tampering(self):
        self.mutate(f'{self.n}-independent',lambda x:x['rpc']['result'].update(timestamp='0x0'))
        with self.assertRaises(ReceiptAuditError): self.check()

    def test_finalized_head_mismatch(self):
        heads=('initial-official','initial-independent')
        slower=min(heads,key=lambda name:int(json.loads((self.directory/f'{name}.json').read_text())['rpc']['result']['number'],16))
        self.mutate(slower,lambda x:x['rpc']['result'].update(hash='0x'+'aa'*32))
        with self.assertRaisesRegex(ValueError,'conflicts with finalized head'): self.check()

    def test_partial_next_cycle_does_not_advance_verdict(self):
        for p in self.directory.glob('verdict-*.json'):
            if p.name!='verdict-0.json':p.unlink()
        self.assertEqual(len(self.check()),1)

if __name__=='__main__':
    unittest.main()
