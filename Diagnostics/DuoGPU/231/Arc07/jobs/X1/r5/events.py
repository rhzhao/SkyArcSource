"""Find every intra-arm output change. No arm subtraction; all signs use later minus earlier."""
from base import *
from itertools import combinations
class Capture:
    def __init__(self,name):
        self.name=name
        self.groups,self.serials,self.reps=check_batch(name)
        data=asjson(R/(name+'-archive.json'))
        file=name+'-archive.csv'
        assert data['artifacts'][file]['sha256']==sha(read(R/file))
        records=csvrows(R/file)
        self.files={(r['group'],int(r['serial']),int(r['rep']),r['tag']):r['sha'] for r in records}
        assert len(records)==len(self.files)
        self.cmd=defaultdict(list)
        for r in csvrows(M/self.groups[0]/'draws.csv'):
            if r['rep']=='0':
                self.cmd[int(r['serial'])].append(tuple(int(r[k]) for k in ['page','first_index','end_index','index_bytes']))
        assert all(len({self.files[g,sn,r,tag] for g in self.groups for r in range(self.reps)})==1
                   for sn in self.serials for tag in SAVED+ZDATA+('planar',))
    def raw(self,g,s,r,tag):
        data=read(fpath(g,s,r,tag),self.files[g,s,r,tag])
        vals=np.frombuffer(data,'<u4')
        return vals.reshape(P,-1) if tag in AUX else vals
    def series(self,g,s,tag):
        return [self.files[g,s,r,tag] for r in range(self.reps)]
def variants(a):
    return int(len(set(a))>1)
def raw_at(cap,g,s,indices):
    out={}
    if not len(indices):return out
    keys=('main','mainZ')+(AUX if g[-1]!='F' else ())
    for tag in keys:
        cache={}
        for r,h in enumerate(cap.series(g,s,tag)):
            if h not in cache:cache[h]=cap.raw(g,s,r,tag)[indices].copy()
            out[r,tag]=cache[h]
    return out
def make_record(g,s,r,i,data,slot):
    x,y=xyz(i)
    row=dict(group=g,serial=s,x=x,y=y,rep=r,bgra=data[r,'main'][slot].tobytes().hex(),mainZ=hx(data[r,'mainZ'][slot]))
    rec=[hx(w) for t in AUX for w in data[r,t][slot]] if g[-1]!='F' else ['']*15
    row.update(zip(FIELDS,rec))
    if g[-1]!='F':
        k=int(rec[0],16)
        pg,t=search_key(k)
        row.update(page=pg if k else '',tri0=t if k else '',mat=(k>>24)&MAT if k else '',
                   x1_key=hx(vkey(pg,t)) if k else '',glass=int(k>>31) if g[-1]=='W' else '')
    else:row.update(page='',tri0='',mat='',x1_key='',glass='')
    return row
def changes(cap,g,s,tag):
    vals=cap.series(g,s,tag)
    pix=set()
    if len(set(vals))==1:return pix
    a=cap.raw(g,s,0,tag)
    for h in sorted(set(vals)-{vals[0]}):
        b=cap.raw(g,s,vals.index(h),tag)
        idx=np.flatnonzero((a!=b).any(1) if tag in AUX else a!=b)
        pix.update(map(int,idx))
    return pix
def summarize(cap,g,s):
    hits=changes(cap,g,s,'main')
    fields=set()
    if g[-1]!='F':
        for tag in AUX:fields.update(changes(cap,g,s,tag))
    post=changes(cap,g,s,'post')
    ids=sorted(fields|hits)
    info=raw_at(cap,g,s,ids)
    rows=[];differences=[];pairs=[]
    channels=['B','G','R','A']
    for slot,i in enumerate(ids):
        samples=[make_record(g,s,r,i,info,slot) for r in range(cap.reps)]
        rows.extend(samples)
        x,y=xyz(i)
        flags={k:variants(a[k] for a in samples) for k in ['bgra','mainZ']+FIELDS}
        assert flags['bgra']==int(i in hits)
        assert int(any(flags[k] for k in FIELDS))==int(i in fields)
        raw=samples[0]
        item=dict(group=g,serial=s,x=x,y=y,mat=raw['mat'],primary_key=raw['key'],main_changed=flags['bgra'],
                  witness_changed=int(i in fields),earliest_recorded='',
                  varied=' '.join(k for k in FIELDS if flags[k]),diff_main_pairs=0,diff_aux_pairs=0)
        for lab,keys in [('key',['key']),('exposure',['exposure']),('start',FIELDS[2:5]),('direction',FIELDS[5:8]),
                         ('bound',['bound']),('first',['first','first_depth']),('ordered',['ordered','ordered_depth']),('relief',['terrain','terrain_d'])]:
            if any(flags[k] for k in keys):
                item['earliest_recorded']=lab;break
        for a,b in combinations(samples,2):
            bits=sum(1<<j for j,k in enumerate(FIELDS) if a[k]!=b[k])
            cols=int(a['bgra']!=b['bgra'])
            if not bits and not cols:continue
            item['diff_main_pairs']+=cols
            item['diff_aux_pairs']+=int(bool(bits))
            row=dict(group=g,serial=s,x=x,y=y,a=a['rep'],b=b['rep'],field_bits=f'{bits:04x}',color_changed=cols,
                     bgra_a=a['bgra'],bgra_b=b['bgra'])
            row.update(('d'+k,z-y0) for k,y0,z in zip(channels,bytes.fromhex(a['bgra']),bytes.fromhex(b['bgra'])))
            pairs.append(row)
        differences.append(item)
    after=[]
    if post:
        b=sorted(post)
        views=[cap.raw(g,s,r,'post')[b] for r in range(cap.reps)]
        for j,i in enumerate(b):
            x,y=xyz(i)
            after.append(dict(group=g,serial=s,x=x,y=y,bgra=' '.join(v[j].tobytes().hex() for v in views)))
    summary=dict(group=g,serial=s,main=len(hits),aux=len(fields),both=len(fields&hits),post=len(post),
        any_pos=len(ids),main_pairs=sum(d['diff_main_pairs'] for d in differences),aux_pairs=sum(d['diff_aux_pairs'] for d in differences))
    return summary,rows,differences,pairs,after
def main(name):
    cap=Capture(name)
    assert cap.reps==4
    totals=[]
    summary={}
    rec=[];evt=[];pairs=[];post=[]
    for g in cap.groups:
        results=Counter()
        for s in cap.serials:
            counts,a,b,c,d=summarize(cap,g,s)
            rec.extend(a);evt.extend(b);pairs.extend(c);post.extend(d)
            totals.append(counts)
            results.update({k:v for k,v in counts.items() if k not in ('serial','group')})
        summary[g]=dict(results)
    for data,label in ((rec,'records'),(evt,'events'),(totals,'counts'),(pairs,'pairs'),(post,'post')):
        if data:publish(name+'-'+label+'.csv',data)
    print(summary)
    finish(name+'-events.json',summary)
if __name__=='__main__':main(batch_arg())
