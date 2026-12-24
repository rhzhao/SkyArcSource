"""Reproduce the exact two interpolation brackets of each display percentile.
Usage: python3 -IB tail_locations.py timing output
Only diagnostic. This never edits the measured percentiles or selects flights.
"""
import csv, json, argparse, hashlib
from pathlib import Path
from decimal import Decimal
from collections import Counter,defaultdict

HZ=100000000
def require(ok,msg):
    if not ok: raise ValueError(msg)
def tick(text):
    v=Decimal(text)*HZ
    require(v.is_finite() and v==int(v),'invalid tick')
    return int(v)
def read(p):
    with p.open(encoding='utf-8',newline='') as f: return list(csv.DictReader(f))
def write(p,rows):
    require(rows,'empty table')
    with p.open('x',encoding='utf-8',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        wr.writeheader()
        wr.writerows(rows)
def window(t):
    for low,high,key in ((0,1,'opening'),(1,6.18,'approach'),(6.18,7.18,'port'),(7.37,8.60,'oldtown'),(8.6,9.6,'dome'),(14.30,15.30,'lake'),(16.30,17.30,'east'),(17.80,18.80,'roof')):
        if int(round(low*HZ))<=t<int(round(high*HZ)): return key
    return 'other'
def analyze(root,run):
    runid=run['run']
    folder=root/run['frames_path']
    require(folder==root/'frames'/runid and folder.resolve().parent==(root/'frames').resolve(),'path')
    f,n=[read(folder/name) for name in ('flight.csv','nora.csv')]
    require(len(f)==len(n)==int(run['frames']),'row count')
    rows=[]
    for i,(a,b) in enumerate(zip(f,n),1):
        t=tick(a['t'])
        require(a['t']==b['t'] and int(b['serial'])==i,'join')
        if t<0:continue
        p,g,e,s=[tick(u) for u in (a['present_s'],a['gpu_start_s'],a['gpu_end_s'],b['submit_s'])]
        require(0<s<=g<e<=p,'clock')
        rows.append(dict(t=t,s=s,g=g,e=e,p=p,serial=i,uploads=int(b['uploads']),bytes=int(b['charged_bytes']),
                         footprint=int(b['footprint_bytes']),planar=b['planar'],encode=a['encode_ms'],wait=a['drawable_ms'],
                         cpu=a['cpu_ms'],in_flight=int(b['in_flight']),thermal=a['thermal']))
    require(len(rows)==int(run['all_frames']),'formal count')
    pairs=sorted((r['p']-rows[i-1]['p'],i) for i,r in enumerate(rows) if i)
    require(pairs[0][0]>0,'display order')
    head={k:run[k] for k in 'build block p q stage order slot candidate letter arm run valid_flight block_issues drift heat_run power_run'.split()}
    brackets=[];summaries=[]
    for pct in [95,99,100]:
        j,w=divmod((len(pairs)-1)*pct,100)
        mix=[(j,100-w)]+([(j+1,w)] if w else [])
        top=sum(pairs[idx][0]*weight for idx,weight in mix)
        metric='all_longest_ms' if pct==100 else f'all_p{pct}_ms'
        require(abs(top/1e7-float(run[metric]))<=5.1e-6,'percentile disagreement')
        high=[i for gap,i in pairs if gap*100>=top]
        count=Counter(window(rows[i]['t']) for i in high)
        summaries.append(dict(**head,pct=pct,measured_ms=run[metric],intervals=len(pairs),at_or_above=len(high),
            opening=count['opening'],approach=count['approach'],port=count['port'],oldtown=count['oldtown'],dome=count['dome'],
            lake=count['lake'],east=count['east'],roof=count['roof'],other=count['other'],
            with_upload=sum(rows[i]['uploads']>0 for i in high),
            either_endpoint_upload=sum(rows[i-1]['uploads']+rows[i]['uploads']>0 for i in high),
            within_one_row=sum(any(r['uploads'] for r in rows[i-1:i+2]) for i in high),
            serials='|'.join(str(rows[i]['serial']) for i in high)))
        for idx,weight in mix:
            gap,i=pairs[idx];a=rows[i-1];b=rows[i]
            wait=b['g']-a['e']; work=b['e']-b['g']; delay=(b['p']-b['e'])-(a['p']-a['e'])
            require(wait+work+delay==gap,'frame decomposition')
            brackets.append(dict(**head,pct=pct,measured_ms=run[metric],intervals=len(pairs),rank_one_based=idx+1,
                descending_rank=len(pairs)-idx,weight_percent=weight,interval_ms=gap/1e5,serial=b['serial'],
                start_s=a['t']/HZ,end_s=b['t']/HZ,start_region=window(a['t']),end_region=window(b['t']),
                prev_end_to_gpu_start_ms=wait/1e5,gpu_ms=work/1e5,display_delay_change_ms=delay/1e5,
                gpu_end_to_present_ms=(b['p']-b['e'])/1e5,submit_to_gpu_ms=(b['g']-b['s'])/1e5,
                cpu_ms=b['cpu'],encode_ms=b['encode'],drawable_ms=b['wait'],previous_uploads=a['uploads'],
                uploads=b['uploads'],charged_bytes=b['bytes'],next_uploads=rows[i+1]['uploads'] if i+1<len(rows) else '',
                in_flight=b['in_flight'],footprint=b['footprint'],thermal=b['thermal'],planar=b['planar']))
    return brackets,summaries
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('timing',type=Path)
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    flights=read(args.timing/'runs.csv');br=[];ss=[]
    require(len({v['run'] for v in flights})==len(flights),'duplicate take')
    for run in flights:
        b,s=analyze(args.timing,run)
        br.extend(b);ss.extend(s)
    args.output.mkdir(parents=True,exist_ok=False)
    write(args.output/'brackets.csv',br)
    write(args.output/'positions.csv',ss)
    print('Verified',len(ss),'percentiles from',len(flights),'flights and',len(br),'bracket rows.')
if __name__=='__main__':main()
