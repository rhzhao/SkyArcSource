"""Offline only. Requires I2's complete recorded run and the VO proof seal."""
import argparse
import csv
import hashlib
import json
import os
import re
import runpy
import struct
from types import SimpleNamespace
from contextlib import ExitStack
from pathlib import Path

HERE=Path(__file__).resolve().parent
FROZEN=runpy.run_path(str(HERE/'inventory.py'))['FROZEN']


def i2_path(path=None):
    given=path or os.getenv("V3_I2")
    if given:
        p=Path(given).expanduser()
        p=p/'duo-nora.py' if p.is_dir() else p
        if not p.is_file():
            raise ValueError('invalid I2 validator path')
        return p.resolve()
    return HOST['pinned']('duo-nora.py')


HOST=runpy.run_path(str(HERE/'host_hooks.py'))
I2_SHA=HOST['PINS']['duo-nora.py']
GROUP = 8189
CONTROLS="serial,lane,group,first,len,head,indexed,tail"
COUNT = 690
ROWS = 'serial,slot,page,tile,parent,end,first,count,plane,samples,generation'
FRAMES='serial,pages,parents,draws,uploads,parent_hash,a_hash'
V1='serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid'
PAGES = 'serial,page,generation,parents,indices,width,main_width,selected,draws'
GROUPS = 'serial,period,w,h,library,group,first,len,head,tail'
VB = 'generation,serial,view,table,slot,solid,hide,reason,level,near,far,bias,proposed,instances,first,base_vertex,base_instance,direct,indirect,d_head,d_tail,i_head,i_tail,bound_slot,byte_offset,full_count,full_instances,full_first,full_base,full_instance,proposal_executed'


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def f32(x):
    return struct.unpack('<f', struct.pack('<f', float(x)))[0]


def take(reader, loc):
    row = next(reader, None)
    require(row is not None, f'missing {loc}')
    return row


MERGE='serial,group,head,tail,ordinal,lo,hi,page,tile,generation,first,end,samples'


def check_controls(reader,serial,lane,n,group):
    row=take(reader,f'control {serial}/{lane}/{group}')
    require(len(row)==8 and row[1]==lane and list(map(int,row[:1]+row[2:]))==
        [serial,group,group*GROUP,min(n-group*GROUP,GROUP),1,1,2],f'bad indexed control {serial}/{lane}/{group}')


def check_merge(reader, serial, spans, positive, controls):
    n=len(spans)+len(positive)
    for g in range(max(1,(n+GROUP-1)//GROUP)):
        check_controls(controls,serial,"VM",n,g)
    spans=[s+[0] for s in spans]+positive
    # Explicit control record even when the independently rebuilt list is empty.
    for i,span in enumerate(spans or [[0]*8]):
        loc=f'merge {serial}/{i}'
        row=list(map(int,take(reader,loc)))
        require(row==[serial,i//GROUP,1,2,i,*span],loc)


def scan(route, rows, groups, vb, period, quality, flight, pages, frames, v1, *, controls, plan=None, merged=None):
    require(len(route) == len(flight) == COUNT and period in (0,1) and quality in (1,2), 'route length/quality')
    uploaded=identity=None
    draw_total=0
    empty=[]
    generation, last, total, shots, real, winners = None, 0, 0, 0, 0, 0
    hidden, vb_winners, vb_window = 0, 0, 0
    va_positive = vb_positive = vm_positive = 0
    if merged is not None:
        require(vb is None,'merged witness and V-B are separate builds')
    for serial, r in enumerate(route, 1):
        n, expected, tris, cut = (int(r[k]) for k in ('batches','candidates','tris','candidate_tris'))
        require(int(r['serial']) == serial and r['arm']=='VO' and 0<=n<=sum(ix//3 for _,ix in FROZEN), f'wrong frame {serial}')
        f=flight[serial-1]
        dims=int(f['w']),int(f['h']),int(r['library'])
        require(2<=dims[0]<=8192 and 0<dims[1]<=8192 and dims[2] in (1,2,3)
                and int(f['period'])==period and int(f['quality'])==quality, f'bad frame metadata {serial}')
        snapshot=[]
        counts=[]
        for p,(ntiles,nindex) in enumerate(FROZEN,1):
            info=take(pages,f'page {serial}/{p}')
            frame,page,gen,tiles,indices,width,main,selected,draws=map(int,info)
            require((frame,page,tiles,indices)==(serial,p,ntiles,nindex)
                    and 0<gen<2**64 and width==4 and main==(2 if p==3 else 4)
                    and 0<=draws<=selected<=tiles and bool(draws)==bool(selected),
                    f'wrong upload {serial}/{p}')
            snapshot.append(gen)
            counts.append([selected,draws])
            draw_total+=draws
        if uploaded is None:
            uploaded=snapshot
        require(len(set(snapshot))==len(snapshot) and snapshot==uploaded, f'old or reused generation {serial}')
        led=take(frames,f'A {serial}')
        require(len(led)==7 and all(re.fullmatch('[0-9a-f]{16}',x) for x in led[4:]),f'invalid A digest {serial}')
        frame,np,parents,draws=map(int,led[:4])
        require(frame==serial and np==len(FROZEN)+1 and parents>=sum(x[0] for x in counts)
                and sum(x[1] for x in counts)<=draws<=parents,f'incomplete A ledger {serial}')
        if identity is None:
            identity=led[4]
        require(identity==led[4],f'upload identity changed {serial}')
        submitted=take(v1,f'V1 {serial}')
        require(len(submitted)==15 and submitted[1]=='VO' and tuple(map(int,submitted[:1]+submitted[2:10]))==
                (serial,np,len(FROZEN),parents,draws,n,expected,tris,cut) and
                submitted[10:]==led[4:]+[led[-1],'1'],f'V1 A sequence mismatch {serial}')
        if n==0:
            require(not any(x[0] for x in counts) and tris==expected==cut==0, f'unexplained empty frame {serial}')
            empty.append(serial)
        window = 6.18 <= (serial-61)/30 < 7.18
        for g in range(max(1,(n+GROUP-1)//GROUP)):
            start = g*GROUP
            require(tuple(map(int,take(groups,f'group {serial}/{g}'))) ==
                    (serial,period,*dims,g,start,min(n-start,GROUP),1,2), f'controls/group {serial}/{g}')
            check_controls(controls,serial,"VA",n,g)
        if vb is not None and n:
            for g in range((n+GROUP-1)//GROUP):
                for lane in ("VB-D","VB-I"):
                    check_controls(controls,serial,lane,n,g)
        spans=[]
        positive=[]
        old, ticket = None, None
        kept=suffix=False
        count = rejected = saved = 0
        for i in range(n):
            loc = f'{serial}/{i}'
            frame, slot, page, tile, parent, end, first, length, plane, samples, upload = map(int, take(rows,loc))
            require((frame,slot)==(serial,i) and 1<=page<=len(FROZEN) and 0<=tile<FROZEN[page-1][0]
                    and end<=FROZEN[page-1][1] and upload==snapshot[page-1] and 0<=parent<=first
                    and length>0 and length%3==first%3==0 and first+length<=end<=0xffffffff
                    and 0<=plane<=4 and (page!=3 or plane==0) and 0<=samples<=dims[0]*dims[1]*(length//3), 'range '+loc)
            if old and old[:2]==(page,tile):
                require(old[2:]==(parent,end,first),'hole/overlap '+loc)
            else:
                counts[page-1][0]-=1
                require(first==parent and (not old or (old[:2]<(page,tile) and old[4]==old[3]
                         and (page!=old[0] or parent>=old[3]))), 'parent order '+loc)
            if not old or (page,first)!=(old[0],old[4]):
                counts[page-1][1]-=1
                kept=suffix=False
            if plane:
                suffix|=kept
            else:
                require(not suffix,'interior skip '+loc)
                kept=True
            old = (page,tile,parent,end,first+length)
            if plane and (plan is not None or merged is not None):
                # The parent ledger above already forbids overlaps, holes within
                # a parent, and reordered inputs. Match an original A run.
                if spans and spans[-1][1:3]==[i,page] and spans[-1][4]==upload and spans[-1][-1]==first:
                    spans[-1][1]=i+1
                    spans[-1][-1]=first+length
                else:
                    spans.append([i,i+1,page,tile,upload,first,first+length])
            if merged is not None and window and not plane:
                positive.append([i,i+1,page,tile,upload,first,first+length,samples])
            count += length//3
            if plane:
                require(samples==0, 'V-A winner '+loc)
                rejected += 1
                saved += length//3
            winners += samples>0
            if window and samples: va_positive+=1
            if vb is None:
                continue
            b = take(vb,'VB '+loc)
            gen, frame, view, table, index, target, hide, reason, level = map(int,b[:9])
            if i==0:
                if generation is None:
                    generation=gen
                require(gen==generation and 0<gen<view<table<2**32 and view>last, 'stale VB '+loc)
                ticket=(gen,view,table)
                last=table
            require(ticket==(gen,view,table) and (frame,index)==(serial,i) and target in (0,1)
                    and hide==int(reason==1) and 1<=reason<=6, 'VB row '+loc)
            if page==3:
                require((target,hide,reason,level)==(0,0,2,0),'VB short page '+loc)
            near,far,bias = map(f32,b[9:12])
            if reason in (2,3,4):
                require(level==0 and near==far==bias==0, 'VB exempt '+loc)
            else:
                require(target and 1<=level<=13 and 0<near<1 and 0<=far<=1
                        and bias==f32(max(far/32768,1e-9))
                        and reason==(5 if far==0 else 1 if far>f32(near+bias) else 6), 'VB depth '+loc)
            require(tuple(map(int,b[12:17]))==(0 if hide else length,1,first,0,0), 'VB args '+loc)
            require(len(b)==31 and tuple(map(int,b[23:]))==(i,i*20,length,1,first,0,0,0),
                    'VB binding or unissued proposal '+loc)
            a,d,h1,t1,h2,t2=map(int,b[17:23])
            require((h1,t1,h2,t2)==(1,2,1,2) and 0<=a==d<=samples and (not hide or a==0),
                    'VB witnesses '+loc)
            hidden+=hide
            vb_winners+=a>0
            if window and a: vb_positive+=1
            vb_window+=hide*window
        require(all(x==[0,0] for x in counts),f'missing parent or wrong A draws {serial}')
        require((not old or old[3]==old[4]) and (count,rejected,saved)==(tris,expected,cut),
                f'incomplete V1 frame {serial}')
        if plan is not None:
            plan(serial,n,rejected,spans)
        if merged is not None:
            size=min(len(positive),16)
            positive=[positive[(2*j+1)*len(positive)//(2*size)] for j in range(size)]
            check_merge(merged,serial,spans,positive,controls)
            vm_positive+=sum(x[-1]>0 for x in positive)
        total+=n
        shots+=rejected
        real+=rejected*window
    for reader in (groups,rows,vb,pages,frames,v1,merged,controls):
        if reader is not None:
            require(next(reader,None) is None, 'extra proof records')
    require(shots and real and winners and va_positive, 'insufficient V-A coverage or missing geometry control')
    if vb is not None:
        require(hidden and vb_window and vb_winners and vb_positive,'insufficient V-B coverage or missing geometry control')
    if merged is not None:
        require(vm_positive>0,'missing VM port geometry')
    return dict(v_allowed=False, image_equivalence_proven=False, vb_static_full_only=vb is not None,
                vb_proposal_executed=False, vm_visible=vm_positive if merged is not None else None,
                frames=COUNT,slots=total,independent_empty_frames=empty,compact_a_draws=draw_total,va_candidates=shots,va_port=real,va_visible=winners,
                vb_candidates=hidden if vb is not None else None,vb_port=vb_window if vb is not None else None,
                vb_visible=vb_winners if vb is not None else None)


def digest(file):
    sha=hashlib.sha256()
    with file.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):
            sha.update(chunk)
    return sha.hexdigest()


def verify(run, vb=False, i2=None, *, plan=None, merge=False, c03):
    HOST["revision"](c03)
    run=Path(run).absolute()
    data=run/'data'
    require(run.resolve(strict=True)==run and data.is_dir() and not data.is_symlink(),'linked run')
    require(not (data/'v3.invalid').exists(),'probe invalidated')
    require(all(p.is_file() and not p.is_symlink() and not p.name.endswith('.part')
                for p in data.iterdir()),'partial or linked data')
    small=[run/k for k in ('run.json','complete.json','launch.log')]
    small.extend(data/k for k in ('nora219.json','flight.csv','route218.csv','nora.csv',
                                 'v1.frames.csv','v3.frames.csv','v3.seal'))
    require(all(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=4194304 for p in small),
            'missing, linked or oversized record')
    require(all(p.read_bytes().endswith(b'\n') for p in small if p.suffix=='.csv'),'partial row')
    validator=i2_path(i2)
    require(digest(validator)==I2_SHA,'unfrozen I2 validator')
    guard=HOST['guard']()
    strict=guard['ledger_json']
    meta=strict((run/'run.json').read_bytes())
    receipt=strict((run/'complete.json').read_bytes())
    require({n for n in receipt['hashes'] if n.startswith('data/')}=={'data/'+p.name for p in data.iterdir()},
            'receipt and collected files disagree')
    require(meta['build']>=221 and not meta.get('recovery'),'need fresh callback-aware I2')
    console=run/'launch.log'
    require(receipt['hashes'].get('launch.log')==digest(console),'unsealed console')
    # An archived log proves sequence, not elapsed time. Never infer a deadline pass.
    raw=console.read_bytes()
    require(raw.endswith(b'\n'),'missing successful V219 closure')
    opts=SimpleNamespace(mode='nora-stages',arm='VO',v3_proof=True,v3_hiz=vb,v3_merge=merge,v3_c03_revision=c03)
    seal,_=guard['ledger_receipt'](raw,opts,meta['run'],0)
    require(seal is not None,'missing successful V219 closure or Duo219 public close')
    lab=strict((data/'nora219.json').read_bytes())['lab']
    require(type(lab.get('seal_version')) is int and lab['seal_version']==2,'wrong seal_version')
    require(lab['requested']==lab['actual']=='VO' and lab['partial']=='' and lab['seal']==seal,
            'partial VO or terminal seal drift')
    # Pure validation on recorded files only. The diagnostic gate adds stricter callbacks.
    runpy.run_path(str(validator))['validate'](run, mode='nora-stages',arm='VO')
    with (data/'nora.csv').open(newline='') as stream:
        callbacks=list(csv.DictReader(stream))
    require(len(callbacks)==COUNT and all(r['serial']==str(i) for i,r in enumerate(callbacks,1)),
            'malformed callback ledger')
    missing=[i for i,r in enumerate(callbacks,1) if r['present_seen']!='1']
    require(COUNT not in missing,'missing final presentation callback 690')
    require(not missing,f'missing presentation callback at {missing}')
    expected={'v3.controls.csv','v3.frames.csv','v3.pages.csv','v3.rows.csv','v3.groups.csv','v3.seal'}
    if vb:
        expected.add('v3.vb.csv')
    if merge:
        require(not vb, 'cannot combine V-B and merge')
        expected.add('v3.merge.csv')
    require({p.name for p in data.glob('v3.*')}==expected,'missing or extraneous proof file')
    for name in expected|{'v1.frames.csv'}:
        require(not (data/name).is_symlink() and digest(data/name)==receipt['hashes'].get('data/'+name),'proof receipt mismatch '+name)
    require((data/'v3.seal').read_text()==f'{"VB" if vb else "VM" if merge else "VO"},{COUNT},{meta["run"]}\n','wrong seal')
    state=guard['ledger_state'](raw)
    guard['ledger_files'](data,opts,meta['run'],seal,state)
    with ExitStack() as stack:
        def read(file, header):
            reader=csv.reader(stack.enter_context((data/file).open(newline='')),strict=True)
            require(next(reader,None)==header.split(','),'wrong columns '+file)
            return reader
        route=list(csv.DictReader(stack.enter_context((data/'route218.csv').open(newline=''))))
        flight=list(csv.DictReader(stack.enter_context((data/'flight.csv').open(newline=''))))
        require(len(route)==len(flight)==COUNT and all(r['requested']==r['actual']=='VO' and r['library_origin']=='A' for r in route),
                'route drift')
        require(all(c['displayed']==str(int(float(f['present_s'])>0)) and float(f['present_s'])>=0
                for c,f in zip(callbacks,flight)), 'wrong presentation status')
        result=scan(route,read('v3.rows.csv',ROWS),read('v3.groups.csv',GROUPS),
                    read('v3.vb.csv',VB) if vb else None,meta['period'],meta['quality'],flight,read('v3.pages.csv',PAGES),
                    read('v3.frames.csv',FRAMES),read('v1.frames.csv',V1),controls=read('v3.controls.csv',CONTROLS),plan=plan,merged=read('v3.merge.csv',MERGE) if merge else None)
        return dict(result,terminal_schema=state['schema'],c03_revision=6 if 'unexpected' in state else 5,
                    component_lengths_and_crc_checked=True,deadline_proven_by_archived_log=False,exit_proven_by_archived_log=False,artifact_binding_proven=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--vb',action='store_true')
    mode.add_argument('--merge',action='store_true')
    parser.add_argument('--i2',type=Path,help='Path to matching frozen R7 duo-nora.py or its directory')
    parser.add_argument('--c03',type=int,choices=(5,6),required=True,help='Require exact public terminal fields for this revision')
    args=parser.parse_args()
    print(json.dumps(verify(args.run,args.vb,args.i2,merge=args.merge,c03=args.c03),sort_keys=True))
