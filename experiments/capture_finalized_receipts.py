"""Bounded finalized-prefix capture; no RPC writes or production state."""
import concurrent.futures as cf
import json
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen

OFFICIAL='https://bsc-dataseed.bnbchain.org'
INDEPENDENT='https://bsc-rpc.publicnode.com'
BLOCK='eth_getBlockByNumber'
RECEIPTS='eth_getBlockReceipts'
FIELDS=('number','hash','parentHash','timestamp','transactions','receiptsRoot')
WIDTH=4
CYCLES=3

def request(out, label, host, method, params):
    start=time.time()
    t0=time.monotonic()
    witness=dict(host=host,method=method,params=params,started=start)
    try:
        body=json.dumps(dict(jsonrpc='2.0',id=label,method=method,params=params)).encode()
        req=Request(host,body,{'Content-Type':'application/json'})
        with urlopen(req,timeout=15) as response:
            raw=response.read(12*1024*1024+1)
        if len(raw)>12*1024*1024:raise ValueError('response above byte cap')
        witness.update(bytes=len(raw))
        packet=json.loads(raw)
        witness['rpc']=packet
        if packet.get('id')!=label or packet.get('result') is None or 'error' in packet:
            raise ValueError(f'invalid RPC {label}: {packet.get("error")}')
        return packet['result']
    except Exception as exc:
        witness['error']=str(exc)
        raise
    finally:
        witness.update(received=time.time(), elapsed=time.monotonic()-t0)
        (out/f'{label}.json').write_text(json.dumps(witness,separators=(',',':')))

def capture(out, verify, watched):
    with cf.ThreadPoolExecutor(2) as pool:
        def headers(label, ref):
            f=pool.submit(request,out,label+'-official',OFFICIAL,BLOCK,[ref,False])
            b=request(out,label+'-independent',INDEPENDENT,BLOCK,[ref,False])
            return f.result(),b
        heads=headers('initial','finalized')
        anchor=min(int(h['number'],16) for h in heads)-WIDTH
        a,b=headers('anchor',hex(anchor))
        if tuple(a[k] for k in FIELDS)!=tuple(b[k] for k in FIELDS):
            raise ValueError('independent anchor mismatch')
        cursor, parent = anchor,a['hash']
        for cycle in range(CYCLES):
            h=headers(f'finalized-{cycle}','finalized') if cycle else heads
            ceiling=min(int(x['number'],16) for x in h)
            rows=[]
            lower=cursor
            for n in range(lower+1,min(lower+WIDTH,ceiling)+1):
                future=pool.submit(request,out,f'{n}-independent',INDEPENDENT,BLOCK,[hex(n),False])
                p=request(out,f'{n}-official',OFFICIAL,BLOCK,[hex(n),False])
                receipts=request(out,f'{n}-receipts',OFFICIAL,RECEIPTS,[hex(n)])
                if any(int(x['number'],16)==n and x['hash']!=p['hash'] for x in h):
                    raise ValueError('Captured header conflicts with finalized head')
                rows.append(dict(header=p,independent_header=future.result(),receipts=receipts))
            if not rows: break
            v=verify(rows,lower,parent,watched)
            cursor+=len(rows)
            parent=rows[-1]['header']['hash']
            timings=[]
            for n, row in zip(range(lower+1,cursor+1),rows):
                witnesses=[json.loads((out/f'{n}-{label}.json').read_text()) for label in ('official','independent','receipts')]
                timings.append(dict(block=n,block_utc=int(row['header']['timestamp'],16),
                                    last_response=max(w['received'] for w in witnesses),
                                    bytes=sum(w['bytes'] for w in witnesses)))
            summary=dict(cycle=cycle,anchor=lower,through=cursor,finalized_ceiling=ceiling,
                         end_hash=parent,verified_utc=time.time(),timings=timings,**v)
            (out/f'verdict-{cycle}.json').write_text(json.dumps(summary,indent=2)+'\n')
            print(json.dumps(summary),flush=True)
    return cursor

if __name__=='__main__':
    from verify_receipts_root import verify
    output=Path(sys.argv[1])
    output.mkdir(exist_ok=False)
    watched=set(json.loads(Path(sys.argv[2]).read_text())['contracts'].values())
    capture(output,verify,watched)
