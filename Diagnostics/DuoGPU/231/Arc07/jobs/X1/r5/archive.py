"""Authenticate raw captures, including arrays deduplicated later by digest."""
from base import *
def load(group,sn,reps):
    kind=group[-1]
    root=M/group
    seq=[(s,r) for s in sn for r in range(reps)]
    data=defaultdict(dict)
    records=[]
    pages,cities,terrain=fixed(group)
    assert pages==fixed()[0]
    def order(table):return [(int(r['serial']),int(r['rep'])) for r in table]
    for name in ('observed','routes','witness'):
        rows=csvrows(root/(name+'.csv'))
        assert order(rows)==seq
        for j,r in enumerate(rows):
            if name=='observed':
                assert (r['role'],r['library'],r['origin'],r['sha'],r['rt'],r['planar'])==('read','2','F',FMSL,'true','true')
                if int(r['rep']):assert r['uploads']==r['charged']=='0'
            if name=='routes':
                assert (r['role'],r['mode'],r['library'],r['shader'],r['pages'],r['active_draws'],r['switches'])==('read','F','2',FMSL,'22','0','0')
            if name=='witness':
                assert (r['kind'],r['source'],r['fragment'],int(r['applied']))==(kind,FMSL if kind=='F' else MSL,'facade_fs' if kind=='F' else 'w_facade_'+kind,0 if kind=='F' else j+1)
    rows=csvrows(root/'draws.csv')
    commands={q:[] for q in seq}
    for r in rows:
        order_id=int(r['serial']),int(r['rep'])
        p,a,b,w,alt=(int(r[k]) for k in ('page','first_index','end_index','index_bytes','alternate'))
        assert not alt and 1<=p<=22 and a%3==b%3==0 and 0<=a<b<=pages[p]['triangles']*3<3*(1<<19)
        assert w==pages[p]['width']
        orders=commands[order_id]
        if orders:assert (orders[-1][0],orders[-1][2])<=(p,a)
        orders.append((p,a,b,w))
    for s,r in seq:
        assert commands[s,0]==commands[s,r]
    fields=SAVED+ZDATA+(AUX if kind!='F' else ())
    for row in csvrows(root/'inputs.csv'):
        k=(int(row['serial']),int(row['rep']))
        tag=row['tag']
        assert row['stored']=='1' and k in commands and tag in fields and tag not in data[k]
        data[k][tag]=int(row['rowbytes'])*int(row['rows']),row['sha']
    for s,r in seq:
        assert set(data[s,r])==set(fields)
        for tag in fields+IMAGE:
            p=fpath(group,s,r,tag)
            if tag in IMAGE:
                n=(768*541 if tag=='planar' else P)*4
                pin=None
            else:
                n,pin=data[s,r][tag]
            if tag in AUX:assert n==P*NWORD[tag]*4
            if tag in ZDATA:assert n==(P if tag=='mainZ' else 768*541)*4
            if not p.is_file() or p.stat().st_size!=n:raise ValueError(p.name)
            with p.open('rb') as f:
                h=hashlib.sha256()
                for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
            dg=h.hexdigest()
            if pin:assert dg==pin,(group,p.name)
            records.append(dict(group=group,serial=s,rep=r,tag=tag,bytes=n,sha=dg))
    print('archived',group,len(records),'rows',sum(r['bytes'] for r in records),'bytes',flush=True)
    return records,commands
def main(name):
    groups,sns,reps=check_batch(name)
    allr=[]
    bycommand={}
    fixedhash=[]
    for g in groups:
        data,cmd=load(g,sns,reps)
        allr.extend(data)
        for p,c in cmd.items():assert bycommand.setdefault(p,c)==c
        fixedhash.append(sha(read(M/g/'fixed.txt')))
    assert len(set(fixedhash))==1
    signatures=defaultdict(set)
    for r in allr:signatures[r['serial'],r['tag']].add(r['sha'])
    counts=Counter((tag,len(sigs)) for (s,tag),sigs in signatures.items())
    publish(name+'-archive.csv',allr)
    summary=dict(total_bytes=sum(r['bytes'] for r in allr),files=len(allr),groups=list(groups),reps=reps,
                 identical_command_rows=len(bycommand),fixed_sha=fixedhash[0],
                 hashes_by_serial={k:{str(n):counts[k,n] for j,n in counts if j==k} for k in sorted({k for k,n in counts})})
    finish(name+'-archive.json',summary)
if __name__=='__main__':main(batch_arg())
