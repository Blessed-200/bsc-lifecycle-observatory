"""Read-only audit of birth, curve trades and explicit pool evidence."""
from collections import Counter
import json
from pathlib import Path
import sys
from statistics import median

from audit_lifecycle_bloom import load_recent
from bsc_lifecycle.codec import CONTRACTS, decode
from bsc_lifecycle.receipt_audit import ReceiptAuditError
from verify_receipts_root import verify

BIRTH=('TokenCreate','TokenCreated','FlapTaxVaultTokenCreated')
TRADE=('TokenBought','TokenSold','TokenPurchase','TokenSale')
MOVE=('TradeStop','LiquidityAdded','LaunchedToDEX','FlapTokenGraduated','FlapTokenCLPoolCreated')
EMITTERS={v:k for k,v in CONTRACTS.items()}

def ident(log):
    return (log['blockHash'],log['transactionHash'],int(log['logIndex'],16))

def audit(directory):
    rows,anchor,parent=load_recent(directory)
    root=verify(rows,anchor,parent,set(EMITTERS))
    counts=Counter()
    trades=[]
    births=[]
    pairs=[]
    transitions=[]
    receipt_events={}
    observed={}
    block_time={}
    for r in rows:
        h=r['header']; n=int(h['number'],16)
        block_time[n]=int(h['timestamp'],16)
        observed[n]=max(json.loads((directory/f'{n}-{label}.json').read_text())['received']
                        for label in ('official','independent','receipts'))
        for receipt in r['receipts']:
            key=(h['hash'],receipt['transactionHash'])
            receipt_events[key]=receipt['logs']
            for log in receipt['logs']:
                src=EMITTERS.get(log['address'].lower())
                if src is None:continue
                event=decode(log,src)
                name=event['event']
                counts[name]+=1
                z=(n,ident(log),event)
                if name in TRADE:trades.append(z)
                if name in BIRTH:births.append(z)
                if name in MOVE:transitions.append(z)
                if name=='PairCreated':pairs.append(z)
    if sum(counts.values())!=root['watched_logs']:
        raise ReceiptAuditError('Decoder denominator not reconciled')
    results=[]
    for n,bid,birth in births:
        token=birth['token']
        same_pair=[(i,p) for _,i,p in pairs if i[:2]==bid[:2] and token in (p['token0'],p['token1'])]
        # Certify association, not liquidity, using only exact same-transaction factory logs.
        pair_id,pair=same_pair[0] if len(same_pair)==1 else (None,None)
        pool=pair['pair'] if pair else None
        scope=[l for l in receipt_events[bid[:2]] if l['address'].lower()==pool] if pool else []
        reserve_updates=[]
        for log in scope:
            x=decode(log,'pool_v2')
            if x['event']=='Sync':
                reserve_updates.append((ident(log),[int(x['reserve0']),int(x['reserve1'])]))
        same_launch=[i for _,i,e in trades if e['token']==token and i[:2]==bid[:2] and i[2]>bid[2]]
        later=[(m,i,e['event']) for m,i,e in trades if e['token']==token and m>n]
        results.append(dict(birth=bid,token=token,pair_by_factory=pair_id,pool=pool,
            pair_before_birth_in_tx=bool(pair_id and pair_id[2]<bid[2]),
            same_tx_trades=same_launch,later_block_curve_trades=later,
            later_curve_trades_after_observation=[x for x in later if block_time[x[0]]>observed[n]],
            explicit_transition=[i for _,i,e in transitions if e.get('token')==token],
            same_tx_reserve_updates=reserve_updates,receipt_observed_utc=observed[n],
            birth_block_utc=block_time[n]))
    lags=[observed[n]-block_time[n] for n,_,_ in births]
    return dict(**root,named_events=dict(counts),distinct_curve_trade_transactions=len({i[:2] for _,i,_ in trades}),
                distinct_curve_trade_tokens=len({e['token'] for _,_,e in trades}),
                birth_lag_seconds={'min':min(lags),'median':median(lags),'max':max(lags)} if lags else None,
                token_birth_audit=results)

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
