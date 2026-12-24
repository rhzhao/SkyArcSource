#!/usr/bin/env python3
"""Independent precomputed 120 Hz projection, no device or application launch.
Predict full and half facade counts from nora.csv only. Never choose a pose
from an observed counter. Caller can verify all frozen 231 runs read-only."""
import argparse,csv,hashlib,io,json,math,sys,zlib
from pathlib import Path
from collections import defaultdict
from functools import lru_cache
A=Path(__file__).resolve().parent
D=A.parent.parent
OLD=D.parents[1]/'228/F406/jobs/D1'
COLS='face_tiles face_tris face_draws half_face_tiles half_face_tris half_face_draws'.split()
ARMS=('', 'f','facade-color','half-blocks','wall-constant','facade-no-rt','no-planar','color-half')
F='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def pinned(p,h):
    raw=p.read_bytes()
    require(sha(raw)==h,'pin mismatch '+str(p))
    return raw
def decode(raw):
    d=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    require(d.fieldnames and len(d.fieldnames)==len(set(d.fieldnames)),'invalid header')
    rec=list(d)
    require(rec and all(None not in r and None not in r.values() for r in rec),'empty or partial CSV')
    return rec
def prep():
    global TILES,TICKS
    src=pinned(OLD/'tiles.csv','105a13d8c6d7cd3d569ebbb281abba852d717ec7de36eaac543f31fc01fba894')
    TILES=[tuple(int(r[k]) for k in ('page','tile','first_index','end_index')) for r in decode(src)]
    table=pinned(A/'ticks231.csv','6a941ccaa5ab67bfdb1b48a458062aa1f19dbf4fba9964404ba3f16b9e43ed3a')
    TICKS=[(int(r['tick']),tuple(float(r[k]) for k in ['x','y','z','cx','cy','cz']),
               int.from_bytes(bytes.fromhex(r['mask455_le']),'little')) for r in decode(table)]
    require(len(TILES)==455 and len(TICKS)==2761 and all(k==j and 0<=m<1<<455 for j,(k,xyz,m) in enumerate(TICKS)),'bad lookup')
    counts.cache_clear()
@lru_cache(maxsize=2761)
def counts(tick):
    mask=TICKS[tick][2]
    seq=[x for j,x in enumerate(TILES) if mask & (1<<j)]
    kept=[x for x in seq if (x[1]^(x[1]>>3))&1==0]
    def tally(ts):
        draws=[];tris=0
        for p,j,a,b in ts:
            if draws and draws[-1][0]==p and draws[-1][2]==a: draws[-1]=(p,draws[-1][1],b)
            else: draws.append((p,a,b))
            tris+=(b-a)//3
        return tuple(draws),(len(ts),tris,len(draws))
    full,fc=tally(seq); _,hc=tally(kept)
    return full,fc+hc
def errors(vals,ref): return max(abs(x-y) for x,y in zip(vals,ref))
def identify(row):
    # Nominal t is serialized to 5 decimals, world XYZ to 3. Tick enumeration
    # allows 0.5 tick + 5e-6*120 + 0.0003 (f32 addition and product).
    # Repeated ticks are valid. Never derive a tick from a serial number.
    nominal=(float(row['t'])+2)*120
    camera=tuple(float(row[k]) for k in ('cx','cy','cz'))
    require(-.00091<=nominal<=2760.00091 and all(map(math.isfinite,camera)),'time or camera')
    j=round(nominal)
    choices=[k for k in range(max(0,j-1),min(2761,j+2)) if abs(k-nominal)<=.50091]
    matches=[k for k in choices if errors(camera,TICKS[k][1][3:])<=.000501]
    require(len(matches)==1,'ambiguous or mismatched camera at serial '+row['serial'])
    return matches[0],len(choices),int(matches[0]!=j),errors(camera,TICKS[matches[0]][1][3:])
def predict(nora):
    out=[];prev_t=-2.1;prev_k=-1
    for j,r in enumerate(nora,1):
        require(r['serial']==str(j) and r['aircraft']=='Arc07','wrong serial or aircraft at '+str(j))
        k,nc,corrected,e=identify(r)
        require(float(r['t'])>=prev_t and k>=prev_k,'pose order at '+str(j))
        prev_t=float(r['t']);prev_k=k
        out.append(dict(serial=j,t=r['t'],tick=k,time_candidates=nc,xyz_disambiguated=corrected,
                 max_camera_delta_m=round(e,9),**dict(zip(COLS,counts(k)[1]))))
    return out
def compare(pred,recorded):
    require(len(pred)==len(recorded),'counter row count')
    discrepancies=[]
    for i,(a,b) in enumerate(zip(pred,recorded),1):
        require(b['serial']==str(i),'counter order at '+str(i))
        for label in COLS:
            if str(a[label])!=b[label]: discrepancies.append([i,label,a[label],b[label]])
    return discrepancies
def archive():
    old=list(csv.reader(io.StringIO(pinned(OLD/'poses.csv','8ac7cf29fd759f6cf54bebe88b0d020850c915fb63f83e065119b9f99621fdad').decode())))
    test=[dict(serial=r[0],t=r[1],cx=r[6],cy=r[7],cz=r[8],aircraft='Arc07') for r in old]
    actual=defaultdict(list)
    for r in decode(pinned(OLD/'parent.csv','487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b')):
        actual[int(r['serial'])].append(tuple(int(r[k]) for k in ('page','first_index','end_index')))
    trial=predict(test)
    require(len(trial)==690,'archive length')
    for row in trial:
        j=row['serial']; k=row['tick']
        require(k==4*(j-1) and counts(k)[0]==tuple(actual[j]),'archived ranges '+str(j))
    require(sum(r['face_draws'] for r in trial)==25747,'archive draws')
    return trial
def jsonread(p): return json.loads(p.read_bytes())
def verify(folder,allow_excluded=False):
    folder=Path(folder)
    if folder.name=='data': folder=folder.parent
    spec=jsonread(folder/'spec.json')
    require((spec.get('build'),spec.get('arm'),spec.get('period'),spec.get('kind'))==(231,'F',0,'nora'),'expected 231 F daylight nora')
    code=ARMS.index(spec.get('ablate'))
    require(code>0,'no ablation selector')
    valid=(folder/'record.json').is_file()
    rejected=(folder/'exception.json').is_file()
    require(valid!=rejected,'no unique end record, still pending or conflicting')
    require(valid or allow_excluded,'excluded run, diagnostic requires --include-excluded')
    cert=jsonread(folder/('record.json' if valid else 'exception.json'))
    proofs=cert['hashes' if valid else 'files']
    def payload(key):
        return pinned(folder/key,proofs[key])
    payload('spec.json')
    # PREDICTION BARRIER. No route218 fields or flight counters are accessible
    # in identify(), predict() or counts(). All predictions are complete here.
    raw=payload('data/nora.csv')
    nora=decode(raw)
    predictions=predict(nora)
    pred_sha=sha(json.dumps(predictions,sort_keys=True,separators=(',',':')).encode())
    # Only after prediction do we open the recorded counter CSV.
    data={'nora.csv':raw,'flight.csv':payload('data/flight.csv'),'route218.csv':payload('data/route218.csv')}
    meta=json.loads(payload('data/nora219.json'))
    require(all(f'{zlib.crc32(buf):08x}'==meta['files_crc32'][name] for name,buf in data.items()),'CRC mismatch')
    fl=decode(data['flight.csv']);rt=decode(data['route218.csv'])
    require(meta['run']==spec['label'] and str(meta['build'])=='231' and meta['quality']==1 and meta['period']==0 and meta['mode']=='nora','run identity')
    require(not meta['interrupted'] and len(fl)==len(rt)==len(nora)==meta['rows'] and len(fl)>100,'run length')
    src=json.loads(pinned(D/'snapshots/b231/spec.json','9599b35c02e715ce6876007472a91097417c10bb3689e2bbaf222a2e79d2cfa8'))
    diag=src['diag'][{2:'FK',4:'FTW',5:'FRQ',7:'FK'}[code]] if code in (2,4,5,7) else ''
    require(meta['diag231']==dict(selected=code,sha256=diag,error=''),'unexpected 231 arm')
    if valid:
        require(cert['rows']==len(nora) and cert['sha']==F and cert['build']==231,'record mismatch')
    max_origin=0
    for i,(n,f,r,g) in enumerate(zip(nora,fl,rt,predictions),1):
        require(n['id']==f['id'] and f['t']==n['t'] and n['shot']=='0','pose or photo '+str(i))
        origin=tuple(float(f[k]) for k in ('x','y','z'))
        require(all(map(math.isfinite,origin)),'nonfinite position')
        delta=errors(origin,TICKS[g['tick']][1][:3])
        require(delta<=.000501,'wrong origin at '+str(i))
        max_origin=max(max_origin,delta)
        require([f[k] for k in 'period weather quality rt fx w h out_w out_h status interrupted'.split()]==
                '0 0 1 1 1 1536 1081 2853 2007 4 0'.split(),'render settings at '+str(i))
        require(r['library_sha256']==F and r['used231']==str(code) and r['library']=='2'
             and r['arm']==r['actual']==r['requested']==r['library_origin']=='F'
             and r['resources']==meta['lab']['resources'],'library or selector at '+str(i))
    bad=compare(predictions,rt)
    return dict(run=folder.name,arm=ARMS[code],record='sealed' if valid else 'EXCLUDED',reason=cert.get('reason',''),
           archive_parent_sequences=690,frames=len(rt),checks=len(rt)*6,discrepancies=len(bad),first_deltas=bad[:12],
           max_origin_delta_m=round(max_origin,9),max_camera_delta_m=max(p['max_camera_delta_m'] for p in predictions),
           ambiguous_time_rows=sum(p['time_candidates']>1 for p in predictions),
           corrected_serials=[p['serial'] for p in predictions if p['xyz_disambiguated']],
           prediction_sha256=pred_sha,nora_sha256=sha(raw),route_sha256=sha(data['route218.csv']))
def selftest(trial):
    def must_reject(fn):
        try: fn()
        except (ValueError,KeyError): return
        raise ValueError('missed negative control')
    rec=[{k:str(v) for k,v in q.items()} for q in trial]
    require(not compare(trial,rec),'positive check')
    for field in COLS:
        mutant=[dict(r) for r in rec]
        mutant[3][field]=str(trial[3][field]+1)
        require(len(compare(trial,mutant))==1,'counter '+field)
    must_reject(lambda:compare(trial,rec[1:]))
    must_reject(lambda:compare(trial,list(reversed(rec))))
    point=dict(serial='1',t='19.77083',aircraft='Arc07',**{k:f'{v:.3f}' for k,v in zip(('cx','cy','cz'),TICKS[2613][1][3:])})
    require(identify(point)[:3]==(2613,2,1),'half-tick disambiguation')
    for key,v in [('cx','0'),('cz','nan'),('t','19.6'),('serial','2'),('aircraft','invalid')]:
        must_reject(lambda:predict([{**point,key:v}]))
    print(json.dumps(dict(archive_parent_sequences=690,archive_draws=25747,negative_controls=13,half_tick_disambiguation='pass')))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',nargs='*',type=Path,help='sealed .../runs/<run> or .../<run>/data')
    parser.add_argument('--predict',type=Path,metavar='NORA_CSV',help='predict only from input nora.csv, CSV to stdout')
    parser.add_argument('--all231',action='store_true',help='all Build 231 runs with nonempty ablation selector, excluding rejected attempts unless explicitly requested')
    parser.add_argument('--include-excluded',action='store_true',help='also show structural results for excluded attempts, clearly flagged')
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args();prep();trial=archive()
    if args.predict:
        require(not(args.runs or args.all231 or args.self_test),'predict mode only')
        records=predict(decode(args.predict.read_bytes()))
        out=csv.DictWriter(sys.stdout,fieldnames=list(records[0]),lineterminator='\n')
        out.writeheader();out.writerows(records);return 0
    if args.self_test:
        selftest(trial)
        if not (args.runs or args.all231): return 0
    folders=list(args.runs)
    if args.all231:
        require(not folders,'use either --all231 or explicit runs')
        for specpath in sorted((D/'runs').glob('*/spec.json')):
            spec=jsonread(specpath)
            if spec.get('build')!=231 or not spec.get('ablate'): continue
            directory=specpath.parent
            if (directory/'exception.json').exists() and not args.include_excluded:
                print(json.dumps(dict(run=directory.name,record='EXCLUDED',skipped=True)));continue
            folders.append(directory)
    require(folders,'no matching runs')
    failed=False
    for folder in folders:
        try:
            result=verify(folder,args.include_excluded)
            failed|=bool(result['discrepancies'])
        except Exception as exc:
            result=dict(run=str(folder),error=str(exc));failed=True
        print(json.dumps(result,ensure_ascii=False),flush=True)
    return 1 if failed else 0
if __name__=='__main__': raise SystemExit(main())
