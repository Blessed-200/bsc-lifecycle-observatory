"""Isolated research ledger: reserve USD cash chronologically; never executes orders."""
from dataclasses import dataclass
from collections import Counter
import argparse
import heapq
from pathlib import Path
import json

@dataclass(frozen=True)
class Intent:
    id: str
    signal_observed_ms: int
    entry_ms: int
    entry_cents: int
    cash_reserved_for_fees_cents: int
    outcome_observed_ms: int | None
    terminal_cash_cents: int | None
    fees_paid_cents: int | None
    status: str

def replay(intents, asof_ms, initial_cents=10_000):
    if type(initial_cents) is not int or initial_cents<=0 or type(asof_ms) is not int or asof_ms<0:
        raise ValueError('invalid cash or cutoff')
    orders=sorted(intents,key=lambda x:(x.entry_ms,x.id))
    if len({x.id for x in orders})!=len(orders) or any(not x.id for x in orders):
        raise ValueError('duplicate or missing intent id')
    cash=initial_cents
    peak_open=locked=0
    processed=Counter()
    pending=[]
    releases=[]
    realized=0
    def close_before(t,inclusive=False):
        nonlocal cash,locked,realized
        while releases and (releases[0][0]<t or inclusive and releases[0][0]==t):
            _,_,row=heapq.heappop(releases)
            committed=row.entry_cents+row.cash_reserved_for_fees_cents
            returned=row.terminal_cash_cents+row.cash_reserved_for_fees_cents-row.fees_paid_cents
            cash+=returned
            locked-=committed
            realized+=returned-committed
            processed[row.status]+=1
    for x in orders:
        if x.entry_ms>asof_ms:break
        if any(type(a) is not int or a<0 for a in (x.signal_observed_ms,x.entry_ms,x.entry_cents,
                                                   x.cash_reserved_for_fees_cents)) or not x.entry_cents:
            raise ValueError('invalid intent amount or time')
        if x.signal_observed_ms>=x.entry_ms:
            processed['signal_not_known_before_entry']+=1
            continue
        close_before(x.entry_ms)  # never fund simultaneous entries from an ambiguously ordered closure
        needed=x.entry_cents+x.cash_reserved_for_fees_cents
        if needed>cash:
            processed['insufficient_available_cash']+=1
            continue
        cash-=needed
        locked+=needed
        peak_open=max(peak_open,locked)
        processed['accepted_paper_intent']+=1
        # Nothing beyond the fixed cutoff can settle or alter a decision.
        if x.outcome_observed_ms is None or x.outcome_observed_ms>asof_ms:
            pending.append(x.id)
            continue
        if type(x.outcome_observed_ms) is not int or x.outcome_observed_ms<x.entry_ms:
            raise ValueError('outcome predates entry or observation time is invalid')
        if x.status not in ('settled','buy_reverted','sell_reverted'):
            raise ValueError('unrecognized realized outcome')
        if type(x.fees_paid_cents) is not int or not 0<=x.fees_paid_cents<=x.cash_reserved_for_fees_cents:
            raise ValueError('fees exceed reserved cash')
        if type(x.terminal_cash_cents) is not int or x.terminal_cash_cents<0:
            raise ValueError('invalid terminal cash')
        if x.status=='buy_reverted' and x.terminal_cash_cents!=x.entry_cents:
            raise ValueError('reverted buy must return unspent principal')
        if x.status=='sell_reverted' and x.terminal_cash_cents!=0:
            raise ValueError('reverted sell has no recoverable cash in this stress convention')
        heapq.heappush(releases,(x.outcome_observed_ms,x.id,x))
    close_before(asof_ms,True)
    if cash+locked!=initial_cents+realized:
        raise AssertionError('cash conservation failure')
    return dict(currency='USD',initial_cash_cents=initial_cents,available_cash_cents=cash,
                unresolved_reserved_cents=locked,peak_reserved_cents=peak_open,unresolved_intents=pending,
                realized_pnl_cents=realized,net_pnl_cents=None if pending else realized,
                counts=dict(processed),execution_enabled=False,strategic_advantage_validated=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scenario',type=Path)
    a=p.parse_args()
    v=json.loads(a.scenario.read_text())
    if v.get('currency')!='USD' or not v.get('valuation_basis'):
        p.error('requires explicit USD valuation provenance; mixed or unconverted currencies rejected')
    result=replay([Intent(**x) for x in v['intents']],v['asof_ms'])
    print(json.dumps(result|{'valuation_basis':v['valuation_basis']},indent=2))

if __name__=='__main__':
    main()
