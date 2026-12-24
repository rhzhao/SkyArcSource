"""R6 offline terrain-plan evidence only. Never a frame, image or acceptance verdict."""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re

GEOMETRY = 'a35cba405ea09aedb8d8289af2c1ffd0b04e135e96a33b9afd56aa9230a0d886'
TILES, SLOTS, BUDGET = 2304, 168, 112 * 1024**2
FILES = ('plans.jsonl', 'journal.jsonl', 'active.jsonl')
BASE = dict(scope='terrain_plan_only', acceptance=False, actual_use=None, pixels=None,
            physical_residency=None, terrain_covered=None, stable_interval=None)


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def exact(obj, fields):
    need(type(obj) is dict and set(obj) == set(fields.split()), 'unknown or missing fields: '+fields)


def integer(n, lo=0, hi=2**64-1):
    need(type(n) is int and lo <= n <= hi, 'invalid integer')
    return n


def digest(token):
    need(type(token) is str and re.fullmatch('[0-9a-f]{64}', token) and token != '0'*64,
         'unknown source')
    return token


def tile(i):
    return integer(i, 0, TILES-1)


def bits(ids):
    value = 0
    for raw in ids:
        bit = 1 << tile(raw)
        need(not value & bit, 'duplicate tile')
        value |= bit
    return value


def ids(mask):
    out = []
    while mask:
        bit = mask & -mask
        out.append(bit.bit_length()-1)
        mask ^= bit
    return out


def selection(plan):
    # Replay geometry.rs::plan on the producer's ordered pre-plan candidates.
    # Count every survey ID, including those outside the LOD scan's selection.
    exact(plan, 'run scene generation view ranked outside_lod keep complete')
    digest(plan['view'])
    need(plan['complete'] is True, 'truncated selection')
    for key in ('ranked','outside_lod','keep'):
        need(type(plan[key]) is list, 'wrong plan list')
    ordered = {}
    for row in plan['ranked']:
        exact(row,'tile source cost')
        i = tile(row['tile'])
        need(i not in ordered, 'duplicate candidate')
        ordered[i] = digest(row['source']), integer(row['cost'])
    outside = bits(plan['outside_lod'])
    candidates = bits(ordered)
    need(outside & candidates == 0 and outside | candidates == (1 << TILES)-1,
         'incomplete survey or overlapping decisions')
    left = BUDGET
    wanted = {}
    excluded = dict(empty=[], budget=[], slots=[])
    for i, (source, charge) in ordered.items():
        if not charge:
            excluded['empty'].append(i)
        elif charge > left:
            excluded['budget'].append(i)
        else:
            left -= charge
            if len(wanted) < SLOTS:
                wanted[i] = source, charge
            else:
                excluded['slots'].append(i)
    need([tile(i) for i in plan['keep']] == list(wanted), 'keep differs from frozen plan')
    return wanted, excluded


def decode(text):
    def unique(pairs):
        obj = dict(pairs)
        need(len(obj) == len(pairs), 'duplicate field')
        return obj
    return json.loads(text, object_pairs_hook=unique, parse_constant=lambda _: need(False,'nonfinite'))


def read_set(root, pin):
    # The pin must come from the independent collector, never from this directory.
    need(root.is_dir() and not root.is_symlink(), 'no source directory')
    need({p.name for p in root.iterdir()} == {*FILES,'manifest.json'}, 'wrong source set')
    def read(name, expected):
        p = root/name
        need(p.is_file() and not p.is_symlink(), 'invalid source file')
        data = p.read_bytes()
        need(sha256(data).hexdigest() == digest(expected), 'source mismatch: '+name)
        return data.decode('utf-8')
    meta = decode(read('manifest.json',pin))
    exact(meta,'protocol origin run build scope scene geometry sources')
    need(meta['protocol']=='terrain-plan-r6' and meta['origin'] in ('capture','cpu-fixture')
         and meta['scope'] in ('map','home','flight-A') and meta['geometry']==GEOMETRY,
         'unknown provenance or LOD')
    integer(meta['build'],1)
    integer(meta['scene'],1)
    need(type(meta['run']) is str and re.fullmatch('[A-Za-z0-9-]{1,48}',meta['run']), 'invalid run')
    exact(meta['sources'],' '.join(FILES))
    streams=[]
    for name in FILES:
        source=meta['sources'][name]
        exact(source,'sha256 rows')
        raw=read(name,source['sha256'])
        need(raw.endswith('\n'), 'truncated source')
        lines=raw[:-1].split('\n')
        need(len(lines)==integer(source['rows'],1), 'missing source rows')
        rows=[decode(line) for line in lines]
        for row in rows:
            need(type(row) is dict and row.get('run')==meta['run']
                 and integer(row['scene'],1)==meta['scene'], 'mixed scene/run')
        streams.append(rows)
    return meta, *streams


def snapshot(row, plan, wanted, installed, pending, excluded, changed):
    exact(row,'run scene generation view phase at active pending jobs stopped errors limit overflow resident_bytes')
    need(row['phase'] in ('quiet','handoff','end') and row['view']==plan['view']
         and integer(row['generation'],1)==plan['generation'], 'wrong boundary view or generation')
    need(not pending and row['pending'] is False and integer(row['jobs'])==0 and
         row['stopped'] is False and row['overflow'] is False and integer(row['errors'])==0
         and integer(row['limit'])==BUDGET, 'pending, stopped, overflow, failed or downgraded')
    active = {}
    serials = set()
    need(type(row['active']) is list and len(row['active'])<=SLOTS, 'bad active table')
    for item in row['active']:
        exact(item, 'tile source cost serial')
        i = tile(item['tile'])
        sid = integer(item['serial'],1)
        need(i not in active and sid not in serials, 'reused tile or serial')
        active[i]=digest(item['source']),integer(item['cost'],1),sid
        serials.add(sid)
    total=sum(v[1] for v in active.values())
    need(integer(row['resident_bytes'])==total<=BUDGET,'resident charge mismatch')
    w,r,a=bits(wanted),bits(installed),bits(active)
    differences=dict(missing=ids(w & ~a), extra=ids(a & ~w),
        plan_minus_installed=ids(w & ~r), installed_minus_plan=ids(r & ~w),
        missing_in_journal=ids(a & ~r), missing_in_active=ids(r & ~a),
        journal_conflict=[i for i in ids(a & r) if active[i]!=installed[i]],
        source_conflict=[i for i in ids(w & a) if wanted[i][0]!=active[i][0]],
        cost_conflict=[i for i in ids(w & a) if wanted[i][1]!=active[i][1]])
    return dict(phase=row['phase'],at=row['at'],generation=row['generation'],view=row['view'],
                wanted=len(wanted),installed=len(installed),active=len(active),bytes=total,
                changed_since_prior=changed,excluded=excluded,difference=differences,
                matches=not any(differences.values()))


def replay(meta, plans, journal, boundaries):
    pending,installed,wanted={},{},{}
    checkpoints=[]
    generation=request_id=serial=0
    changed=False
    for seq,e in enumerate(journal,1):
        common='run scene seq generation op '
        need(integer(e['seq'],1)==seq,'truncated or reordered journal')
        op=e['op']
        g=integer(e['generation'],1)
        if op=='plan':
            exact(e,common)
            need(g==generation+1 and g<=len(plans),'missing plan revision')
            generation=g
            plan=plans[g-1]
            need(integer(plan['generation'],1)==generation,'out-of-order selection')
            wanted,excluded=selection(plan)
            changed=True
            continue
        need(generation and g==generation,'stale attempt or missing plan')
        if op=='checkpoint':
            exact(e,common)
            need(len(checkpoints)<len(boundaries),'missing independent active table')
            row=boundaries[len(checkpoints)]
            need(integer(row['at'],1)==seq and (row['phase']=='end')==(seq==len(journal)),
                 'wrong boundary sequence')
            checkpoints.append(snapshot(row,plan,wanted,installed,pending,excluded,
                                        changed if checkpoints else None))
            changed=False
            continue
        need(op in ('request','install','evict','discard'),'unknown or failed stream event')
        i=tile(e['tile'])
        changed=True
        if op=='evict':
            exact(e,common+'tile serial')
            need(i in installed and integer(e['serial'],1)==installed[i][2], 'unmatched eviction')
            del installed[i]
            continue
        request=integer(e['request'],1)
        source=digest(e['source'])
        if op=='request':
            exact(e,common+'tile source request')
            need(request==request_id+1 and i not in pending and i not in installed
                 and i in wanted and source==wanted[i][0], 'unbound or duplicated request')
            request_id=request
            pending[i]=(request,source,generation)
        elif op=='discard':
            exact(e,common+'tile source request')
            need(i in pending and pending[i][:2]==(request,source),'unmatched discard')
            del pending[i]
        else:
            exact(e,common+'tile source request serial cost ok')
            charge=integer(e['cost'],1)
            need(e['ok'] is True and pending.get(i)==(request,source,generation)
                 and wanted.get(i)==(source,charge) and i not in installed, 'stale or failed install')
            need(integer(e['serial'],1)==serial+1, 'reused or missing installation serial')
            serial+=1
            del pending[i]
            installed[i]=(source,charge,serial)
            need(len(installed)<=SLOTS and sum(v[1] for v in installed.values())<=BUDGET,
                 'installation outside budget')
    need(generation==len(plans) and len(checkpoints)==len(boundaries) and checkpoints
         and checkpoints[-1]['phase']=='end','incomplete capture')
    matches=all(b['matches'] for b in checkpoints)
    stable=(matches and all(not b['changed_since_prior'] for b in checkpoints[1:])
            if len(checkpoints)>1 else None)
    result=dict(BASE,run=meta['run'],build=meta['build'],scene=meta['scene'],mode=meta['scope'],
                origin=meta['origin'],checkpoints=checkpoints,verdict='fixture_only')
    if meta['origin']=='capture':
        result.update(terrain_covered=matches,stable_interval=stable,
                      verdict='plan_match' if matches else 'plan_mismatch')
    return result


def inspect(root, pin):
    try:
        return dict(replay(*read_set(root,pin)),manifest_sha256=pin)
    except (OSError,ValueError,TypeError,KeyError,RecursionError) as error:
        return dict(BASE,verdict='unproven',reason=str(error))


def legacy(path):
    # Historical aggregates do not describe all W IDs or the independent active set.
    data=path.read_bytes()
    rows=csv.DictReader(io.StringIO(data.decode('utf-8')),strict=True)
    fields=set(rows.fieldnames or ())
    reasons=sorted({'wanted_ids','active_ids','source_version','installation_serial',
                    'plan_generation','independent_active_scan'}-fields)
    last = None
    count = 0
    # Keep the source values as strings. Equal counts are never a set proof.
    for count, row in enumerate(rows,1):
        if row.get('event')=='stream' and row.get('scope')=='map':
            last={key:row.get(key) for key in
                  ('run','seq','wanted','active','pending','stopped','resident_bytes')}
    return dict(BASE,verdict='unproven',sha256=sha256(data).hexdigest(),
                folder=path.parent.parent.name,rows=count,last_aggregate_raw=last,
                reason='aggregate_only_without_pinned_journal',missing_fields=reasons)


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--offline',type=Path)
    mode.add_argument('--legacy-stream',type=Path,nargs='+')
    p.add_argument('--manifest-sha256')
    args=p.parse_args()
    if args.offline:
        result=inspect(args.offline,args.manifest_sha256)
        ok=result['verdict']=='plan_match'
    else:
        if args.manifest_sha256:
            p.error('legacy aggregates cannot be certified')
        result=[]
        for path in args.legacy_stream:
            try:
                result.append(legacy(path))
            except (OSError,ValueError,csv.Error) as error:
                result.append(dict(BASE,verdict='unproven',reason=str(error)))
        ok=False
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
    return 0 if ok else 2


if __name__=='__main__':
    raise SystemExit(main())
