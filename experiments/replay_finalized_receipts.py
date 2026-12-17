"""Reverify only complete captured cycles without calling a network provider."""
import json
from pathlib import Path
import sys

from capture_finalized_receipts import CYCLES, FIELDS, WIDTH
from verify_receipts_root import verify

def replay(directory, watched):
    def packet(label):
        evidence=json.loads((directory/f'{label}.json').read_text())
        if 'error' in evidence or evidence['rpc']['id']!=label:
            raise ValueError(f'Invalid evidence: {label}')
        return evidence['rpc']['result']
    a,b=(packet('anchor-'+label) for label in ('official','independent'))
    if any(a[k]!=b[k] for k in FIELDS):
        raise ValueError('Independent anchor mismatch')
    cursor,parent=int(a['number'],16),a['hash']
    for cycle in range(CYCLES):
        path=directory/f'verdict-{cycle}.json'
        if not path.exists():
            if any((directory/f'verdict-{later}.json').exists() for later in range(cycle+1,CYCLES)):
                raise ValueError('Noncontiguous verdict files')
            break
        recorded=json.loads(path.read_text())
        tag='initial' if not cycle else f'finalized-{cycle}'
        heads=[packet(tag+'-'+label) for label in ('official','independent')]
        ceiling=min(int(h['number'],16) for h in heads)
        through=min(cursor+WIDTH,ceiling)
        if recorded['anchor']!=cursor or recorded['through']!=through or through<=cursor:
            raise ValueError('Capture range mismatches finalized observations')
        packets=[]
        for n in range(cursor+1,through+1):
            row=dict(header=packet(f'{n}-official'),independent_header=packet(f'{n}-independent'),
                     receipts=packet(f'{n}-receipts'))
            if any(int(h['number'],16)==n and h['hash']!=row['header']['hash'] for h in heads):
                raise ValueError('Captured header conflicts with finalized head')
            packets.append(row)
        result=verify(packets,cursor,parent,watched)
        cursor,parent=through,packets[-1]['header']['hash']
        if recorded['end_hash']!=parent or any(recorded[k]!=v for k,v in result.items()):
            raise ValueError('Replayed verdict mismatches capture')
        yield result

if __name__=='__main__':
    watched=set(json.loads(Path(sys.argv[2]).read_text())['contracts'].values())
    for result in replay(Path(sys.argv[1]),watched):
        print(json.dumps(result))
