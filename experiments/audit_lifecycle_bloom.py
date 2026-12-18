"""Offline, root-verified audit of narrow address+topic bloom filters."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from eth_hash.auto import keccak

from bsc_lifecycle.receipt_audit import ReceiptAuditError, _field
from verify_receipts_root import verify

SCOPES={
    'births': ('TokenCreate','TokenCreated','FlapTaxVaultTokenCreated','FlapDirectLaunched'),
    'transitions': ('TradeStop','LiquidityAdded','LaunchedToDEX','FlapTokenGraduated',
                    'FlapTokenCLPoolCreated','PairCreated','PoolCreated'),
}

def mask(value, size):
    digest=keccak(bytes.fromhex(_field(value,'bloom element',size)[2:]))
    return sum(1<<i for i in {int.from_bytes(digest[j:j+2],'big')&2047 for j in (0,2,4)})

def pairs(config, names):
    out={}
    for event in config['events']:
        if event['name'] in names:
            for src in event['sources']:
                out[(config['contracts'][src].lower(),event['topic'].lower())]=event['name']
    if set(out.values())!=set(names):
        raise ValueError('Incomplete contract/topic mapping')
    return out

def audit(rows, anchor, parent, config):
    addresses=set(config['contracts'].values())
    for row in rows:
        a,b=row['header'],row['independent_header']
        if _field(a['logsBloom'],'primary bloom',256)!=_field(b['logsBloom'],'secondary bloom',256):
            raise ReceiptAuditError('Independent bloom mismatch')
    checked=verify(rows,anchor,parent,addresses)
    scopes={k:pairs(config,v) for k,v in SCOPES.items()}
    counts={k:Counter(candidates=0,false_positive_blocks=0,events=0) for k in scopes}
    masksets={k:[mask(a,20)|mask(t,32) for a,t in p] for k,p in scopes.items()}
    identities={k:[] for k in scopes}
    address_masks=[mask(x,20) for x in sorted(addresses)]
    all_addresses=union_candidates=0
    for row in rows:
        a=row['header']
        bloom=int(a['logsBloom'],16)
        observed={k:[] for k in scopes}
        for receipt in row['receipts']:
            for log in receipt['logs']:
                if not log['topics']: continue
                pair=(log['address'].lower(),log['topics'][0].lower())
                for k in scopes:
                    if pair in scopes[k]:
                        observed[k].append([log['blockHash'],log['transactionHash'],log['logIndex'],*pair])
        all_addresses+=any(bloom&m==m for m in address_masks)
        union_candidates+=any(bloom&m==m for masks in masksets.values() for m in masks)
        for k,masks in masksets.items():
            possible=any(bloom&m==m for m in masks)
            logs=observed[k]
            if logs and not possible:
                raise ReceiptAuditError(f'False negative for {k} at {a["number"]}')
            counts[k].update(candidates=int(possible),false_positive_blocks=int(possible and not logs),events=len(logs))
            identities[k].extend(logs)
    return dict(**checked,address_candidates=all_addresses,union_candidates=union_candidates,
                scopes={k:dict(**v,receipt_calls_avoided=checked['blocks']-v['candidates'],
                               identity_sha256=sha256(json.dumps(identities[k],separators=(',',':')).encode()).hexdigest())
                        for k,v in counts.items()})

def load_recent(directory):
    def packet(name):return json.loads((directory/f'{name}.json').read_text())['rpc']['result']
    anchor=packet('anchor-official')
    other=packet('anchor-independent')
    if any(anchor[k]!=other[k] for k in ('number','hash','logsBloom','parentHash','receiptsRoot')):
        raise ReceiptAuditError('Anchor disagreement')
    verdicts=[json.loads(p.read_text()) for p in sorted(directory.glob('verdict-*.json'))]
    low=int(anchor['number'],16)
    if not verdicts or verdicts[0]['anchor']!=low or any(a['through']!=b['anchor'] for a,b in zip(verdicts,verdicts[1:])):
        raise ReceiptAuditError('Noncontiguous verdicts')
    rows=[dict(header=packet(f'{n}-official'),independent_header=packet(f'{n}-independent'),
               receipts=packet(f'{n}-receipts')) for n in range(low+1,verdicts[-1]['through']+1)]
    return rows,low,anchor['hash']

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('witnesses',type=Path)
    p.add_argument('config',type=Path)
    p.add_argument('--historic-anchor',type=int)
    p.add_argument('--historic-anchor-hash')
    p.add_argument('--historic-through',type=int)
    a=p.parse_args()
    if a.historic_anchor:
        if not a.historic_anchor_hash or not a.historic_through or a.historic_through<=a.historic_anchor:
            p.error('historic mode requires complete nonempty range and anchor hash')
        data=([json.loads((a.witnesses/f'{n}.json').read_text()) for n in range(a.historic_anchor+1,a.historic_through+1)],
              a.historic_anchor,a.historic_anchor_hash)
    else:data=load_recent(a.witnesses)
    print(json.dumps(audit(*data,json.loads(a.config.read_text())),sort_keys=True))

if __name__=='__main__':main()
