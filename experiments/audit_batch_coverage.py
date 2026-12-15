"""Census of journal coverage in one digest-pinned batch; no historical or live proof."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tarfile
import tempfile

from bsc_lifecycle.archive import inspect_archive

HEX = re.compile(r"0x[0-9a-fA-F]{64}")


def partition(start, end, ranges):
    """Partition inclusive cursor range into claimed zero, nonempty, mixed and unknown."""
    if end < start:
        return {}
    edges = defaultdict(Counter)
    edges[start]
    edges[end + 1]
    for a, b, kind in ranges:
        a, b = max(start, a), min(end, b)
        if a <= b:
            edges[a][kind] += 1
            edges[b + 1][kind] -= 1
    result, active = Counter(), Counter()
    prev = start
    for pos, changes in sorted(edges.items()):
        k = [name for name, count in active.items() if count > 0]
        tag = 'claimed_overlap_mixed' if len(k) > 1 else k[0] if k else 'unknown_in_this_archive'
        if pos > prev:
            result[tag] += pos - prev
        active.update(changes)
        prev = pos
    return dict(result)


def run(archive, expected_hash):
    with archive.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    if digest != expected_hash:
        raise ValueError("Archive digest mismatch")
    with tempfile.TemporaryDirectory() as d:
        dbfile = Path(d, 'audit.sqlite')
        manifest = inspect_archive(archive, dbfile)
        with sqlite3.connect(f'file:{dbfile}?mode=ro&immutable=1', uri=True) as db:
            streams = {n:(a,b,k,h) for n,a,b,k,h in db.execute(
                'SELECT name,start_block,cursor,kind,hash FROM streams')}
            entities = dict(db.execute('SELECT kind,count(*) FROM entities GROUP BY kind'))
            groups = dict(db.execute('SELECT stream,count(*) FROM entities GROUP BY stream'))
    ranges = defaultdict(list); count = Counter()
    with tarfile.open(archive, 'r:gz') as files:
        for name in manifest['files']:
            if not name.startswith('raw-') or not name.endswith('.jsonl'):
                continue
            rows = files.extractfile(name)
            for raw in rows:
                row = json.loads(raw)
                if row.get('kind') != 'coverage':
                    continue
                count['journal_claims'] += 1
                s = row.get('stream'); a = row.get('from_block'); b = row.get('to_block')
                n = row.get('unique_logs'); h = row.get('boundary_hash')
                if s not in streams or any(type(v) is not int for v in (a, b, n)) or a > b or n < 0 or not isinstance(h,str) or not HEX.fullmatch(h):
                    count['bad_claims'] += 1
                    continue
                start, cursor, _, cursor_hash = streams[s]
                if b > cursor or a < start or (b == cursor and h != cursor_hash):
                    count['uncommitted_or_boundary_mismatch'] += 1
                    continue
                tag='claimed_empty' if n == 0 else 'claimed_nonempty_range'
                ranges[s].append((a,b,tag))
                count[tag+'_records'] += 1
    kinds=defaultdict(Counter); protocol=None
    for s,(a,b,kind,_) in streams.items():
        z=partition(a,b,ranges[s])
        k=kinds[kind]
        k.update(z)
        k['streams']+=1
        k['entities']+=groups.get(s,0)
        k['streams_with_claims']+=bool(ranges[s])
        if s=='protocols':
            protocol={'start':a,'cursor':b,'partition':z,
                      'earliest_claimed':min((r[0] for r in ranges[s]),default=None),
                      'latest_claimed':max((r[1] for r in ranges[s]),default=None)}
    return {'batch_sha256':digest,'journal':count,'protocol':protocol,
            'by_stream_kind':kinds,'entity_records':entities,
            'parent_cursor':((manifest.get('parent') or {}).get('status') or {}).get('protocol_cursor'),
            'live_or_completeness_certified':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    p.add_argument('--expected-sha256',required=True)
    a=p.parse_args()
    print(json.dumps(run(a.archive,a.expected_sha256),indent=2))


if __name__=='__main__':
    main()
