"""Offline only. Requires I2's complete recorded run and the VO proof seal."""
import argparse
import csv
import hashlib
import json
import runpy
import struct
from contextlib import ExitStack
from pathlib import Path

I2 = Path(__file__).resolve().parents[3] / '01/R1/I2/duo-nora.py'
GROUP = 8190
COUNT = 690
ROWS = 'serial,slot,page,tile,parent,end,first,count,plane,samples'
GROUPS = 'serial,period,w,h,library,group,first,len,head,tail'
VB = 'generation,serial,view,table,slot,solid,hide,reason,level,near,far,bias,proposed,instances,first,base_vertex,base_instance,direct,indirect,d_head,d_tail,i_head,i_tail'


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def f32(x):
    return struct.unpack('<f', struct.pack('<f', float(x)))[0]


def take(reader, loc):
    row = next(reader, None)
    require(row is not None, f'missing {loc}')
    return row


def scan(route, rows, groups, vb, period, quality):
    require(len(route) == COUNT and period in (0,1) and quality in (1,2), 'route length/quality')
    dims = (1536,1081,2+period) if quality==1 else (2853,2007,1)
    generation, last, total, shots, real, winners = None, 0, 0, 0, 0, 0
    hidden, vb_winners, vb_window = 0, 0, 0
    for serial, r in enumerate(route, 1):
        n, expected, tris, cut = (int(r[k]) for k in ('batches','candidates','tris','candidate_tris'))
        require(int(r['serial']) == serial and r['arm']=='VO' and n>=0, f'wrong frame {serial}')
        window = 6.18 <= (serial-61)/30 < 7.18
        for g in range(max(1,(n+GROUP-1)//GROUP)):
            start = g*GROUP
            require(tuple(map(int,take(groups,f'group {serial}/{g}'))) ==
                    (serial,period,*dims,g,start,min(n-start,GROUP),1,2), f'controls/group {serial}/{g}')
        old, ticket = None, None
        count = rejected = saved = 0
        for i in range(n):
            loc = f'{serial}/{i}'
            frame, slot, page, tile, parent, end, first, length, plane, samples = map(int, take(rows,loc))
            require((frame,slot)==(serial,i) and 0<=page and 0<=tile and 0<=parent<=first
                    and length>0 and length%3==first%3==0 and first+length<=end<=0xffffffff
                    and 0<=plane<=4 and 0<=samples<=dims[0]*dims[1]*(length//3), 'range '+loc)
            if old and old[:2]==(page,tile):
                require(old[2:]==(parent,end,first),'hole/overlap '+loc)
            else:
                require(first==parent and (not old or (old[:2]<(page,tile) and old[4]==old[3]
                         and (page!=old[0] or parent>=old[3]))), 'parent order '+loc)
            old = (page,tile,parent,end,first+length)
            count += length//3
            if plane:
                require(samples==0, 'V-A winner '+loc)
                rejected += 1
                saved += length//3
            winners += samples>0
            if vb is None:
                continue
            b = take(vb,'VB '+loc)
            gen, frame, view, table, index, solid, hide, reason, level = map(int,b[:9])
            if i==0:
                if generation is None:
                    generation=gen
                require(gen==generation and 0<gen<view<table<2**32 and view>last, 'stale VB '+loc)
                ticket=(gen,view,table)
                last=table
            require(ticket==(gen,view,table) and (frame,index)==(serial,i) and solid in (0,1)
                    and hide==int(reason==1) and 1<=reason<=6, 'VB row '+loc)
            near,far,bias = map(f32,b[9:12])
            if reason in (2,3,4):
                require(level==0 and near==far==bias==0, 'VB exempt '+loc)
            else:
                require(solid and 1<=level<=13 and 0<near<1 and 0<=far<=1
                        and bias==f32(max(far/32768,1e-9))
                        and reason==(5 if far==0 else 1 if far>f32(near+bias) else 6), 'VB depth '+loc)
            require(tuple(map(int,b[12:17]))==(0 if hide else length,1,first,0,0), 'VB args '+loc)
            a,d,h1,t1,h2,t2=map(int,b[17:])
            require((h1,t1,h2,t2)==(1,2,1,2) and 0<=a==d<=samples and (not hide or a==0),
                    'VB witnesses '+loc)
            hidden+=hide
            vb_winners+=a>0
            vb_window+=hide*window
        require((not old or old[3]==old[4]) and (count,rejected,saved)==(tris,expected,cut),
                f'incomplete V1 frame {serial}')
        total+=n
        shots+=rejected
        real+=rejected*window
    for reader in (groups,rows,vb):
        if reader is not None:
            require(next(reader,None) is None, 'extra proof records')
    require(shots and real and winners, 'insufficient V-A coverage or missing geometry control')
    if vb is not None:
        require(hidden and vb_window and vb_winners,'insufficient V-B coverage or missing geometry control')
    return dict(frames=COUNT,slots=total,va_candidates=shots,va_port=real,va_visible=winners,
                vb_candidates=hidden if vb is not None else None,vb_port=vb_window if vb is not None else None,
                vb_visible=vb_winners if vb is not None else None)


def digest(file):
    sha=hashlib.sha256()
    with file.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):
            sha.update(chunk)
    return sha.hexdigest()


def verify(run, vb=False):
    data=run/'data'
    require(not (data/'v3.invalid').exists(),'probe invalidated')
    # No launch. Reuse I2’s exact route, frozen shader, timing callbacks and status checks.
    runpy.run_path(str(I2))['validate'](run, mode='nora-stages',arm='VO')
    meta=json.loads((run/'run.json').read_text())
    receipt=json.loads((run/'complete.json').read_text())
    expected={'v3.rows.csv','v3.groups.csv','v3.seal'}
    if vb:
        expected.add('v3.vb.csv')
    require({p.name for p in data.glob('v3.*')}==expected,'missing or extraneous proof file')
    for name in expected:
        require(digest(data/name)==receipt['hashes']['data/'+name],'proof receipt mismatch '+name)
    require((data/'v3.seal').read_text()==f'{"VB" if vb else "VO"},{COUNT},{meta["run"]}\n','wrong seal')
    with ExitStack() as stack:
        def read(file, header):
            reader=csv.reader(stack.enter_context((data/file).open(newline='')),strict=True)
            require(next(reader,None)==header.split(','),'wrong columns '+file)
            return reader
        route=list(csv.DictReader(stack.enter_context((data/'route218.csv').open(newline=''))))
        return scan(route,read('v3.rows.csv',ROWS),read('v3.groups.csv',GROUPS),
                    read('v3.vb.csv',VB) if vb else None,meta['period'],meta['quality'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--vb',action='store_true')
    args=parser.parse_args()
    print(json.dumps(verify(args.run,args.vb),sort_keys=True))
