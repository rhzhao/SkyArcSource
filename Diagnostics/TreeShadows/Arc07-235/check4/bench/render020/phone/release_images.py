"""Offline provenance and registered pixel checks for 190 -> 191 -> 192, in original shot order."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

IDS = [f'{i:02}' for i in range(1,57)]
POSE = 'id period city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h'.split()
FIXED = 'status interrupted mist_test full_mirror streaming quality rt fx w h out_w out_h'.split()
EXPECT = '4 0 0 0 0 1 1 1 1536 1081 2853 2007'.split()


def need(ok, item):
    if not ok:
        raise ValueError(item)


def poses(folder, build, slot=None, variant=None):
    data = folder / 'data'
    meta = json.loads((folder / 'run.json').read_text())
    need(meta['build']==build and meta['mode']=='photos', folder)
    lab = slot is not None
    need(lab == (build==191), build)
    if lab:
        need(meta['arms'][slot]==variant, (folder,slot,variant))
    else:
        need(meta['ids']==IDS and sorted(p.stem for p in data.glob('*.png'))==IDS, folder)
    with (data/'flight.csv').open() as f:
        raw = list(csv.DictReader(f))
    listing = {}
    for r in raw:
        sid = r['id']
        if lab:
            if int(r['slot'])!=slot or int(r['pose'])!=0:
                continue
            need(r['variant']==variant, (sid,variant))
        need(sid not in listing and sid in IDS and int(r['period'])==(int(sid)-1)//14, sid)
        need([r[k] for k in FIXED]==EXPECT, (folder,sid,'settings or pending load'))
        path = data/(f'{sid}-{slot:02}-{variant}-00.png' if lab else sid+'.png')
        need(path.is_file(),path)
        listing[sid] = (path,r)
    need(list(listing)==meta['ids'],folder)
    return listing


def load(one):
    p,r = one
    with Image.open(p) as im:
        need(im.size==(int(r['out_w']),int(r['out_h'])),p)
        im.load()
        return np.asarray(im.convert('RGB'),dtype=np.int16)


def check_pair(a,b,i,label):
    p,r = a
    q,s = b
    need(all(r[k]==s[k] for k in POSE), (i,p,q,'pose or quality'))
    first = load(a)
    last = load(b)
    d = np.abs(last-first).max(axis=2)
    y,x = (int(v) for v in np.unravel_index(d.argmax(),d.shape))
    changed = int(np.count_nonzero(d))
    def dark(rgb):
        section=rgb[2*rgb.shape[0]//3:].astype(np.float32)
        luma = section[:,:,0]*.2126 + section[:,:,1]*.7152 + section[:,:,2]*.0722
        return round(float((luma<=10).mean())*100,4)
    return dict(id=i,period=r['period'],scene=s['scene'],time=s['t'],height=s['y'],comparison=label,
                earlier=str(p),later=str(q),heat1=r['thermal'],heat2=s['thermal'],
                earlier_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                later_sha256=hashlib.sha256(q.read_bytes()).hexdigest(),
                changed=changed,gt8=int((d>8).sum()),gt32=int((d>32).sum()),
                peak=int(d[y,x]),x=x if changed else '',y=y if changed else '',
                dark_bottom_pct1=dark(first),dark_bottom_pct2=dark(last))


def write(path, rows):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run(args):
    ref = poses(args.reference,190)
    other = poses(args.repeat,190)
    lab = [(tag, poses(args.lab/root,191,slot,tag)) for root,slot,tag in
           [('picsDay',2,'D'),('after14',1,'A'),('night14',2,'N')]]
    if args.current:
        current=poses(args.current,192)
    if args.again:
        need(args.current,'must supply first release run')
        again=poses(args.again,192)
    rows=[]
    for i in IDS:
        rows.append(check_pair(ref[i],other[i],i,'190-repeat'))
        if args.current:
            rows.append(check_pair(ref[i],current[i],i,'190-to-192'))
        if args.again:
            rows.append(check_pair(current[i],again[i],i,'192-repeat'))
        for tag,group in lab:
            if i in group:
                rows.append(check_pair(ref[i],group[i],i,'190-to-191'+tag))
                if args.current:
                    rows.append(check_pair(group[i],current[i],i,'191'+tag+'-to-192'))
    summary=[]
    for label,period in sorted({(r['comparison'],r['period']) for r in rows}):
        block=[r for r in rows if (r['comparison'],r['period'])==(label,period)]
        p=max(block,key=lambda r:r['peak'])
        summary.append(dict(comparison=label,period=period,count=len(block),
            equal=sum(r['changed']==0 for r in block),changed=sum(r['changed'] for r in block),
            gt8=sum(r['gt8'] for r in block),gt32=sum(r['gt32'] for r in block),
            peak=p['peak'],worst_id=p['id'] if p['peak'] else ''))
    args.out.mkdir(exist_ok=False,parents=True)
    write(args.out/'shots.csv',rows)
    write(args.out/'summary.csv',summary)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('reference','repeat','lab','out'):
        ap.add_argument(name,type=Path)
    for name in ('current','again'):
        ap.add_argument('--'+name,type=Path)
    run(ap.parse_args())
