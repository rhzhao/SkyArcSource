"""Find contiguous straight-line AIR helper copies after alpha-renaming SSA identifiers only."""
from inspect_air import *
def canonical(stmts):
    named={}
    def sym(m):return '%'+str(named.setdefault(m[0],len(named)))
    return re.sub(r'%\d+',sym,'\n'.join(s[-1] for s in stmts))
def find(m,helper):
    body=m.defs[m.one(helper)]
    need(body[-1][1]=='ret' and all(t[1] not in ('br','switch','phi','ret') for t in body[:-1]),helper)
    desired=canonical(body[:-1])
    n=len(body)-1
    forward=m.defs[m.one('f1_forward')]
    found=[]
    for i,x in enumerate(forward):
        if i+n>len(forward) or x[1]!=body[0][1]:continue
        view=forward[i:i+n]
        if view[-1][0]-view[0][0]+1==n and canonical(view)==desired:
            found.append((x[0],view[-1][0]))
    actual=[t[0] for t in forward if short(t[2])==helper]
    return dict(helper=helper,ops_excluding_ret=n,canonical_sha256=sha(desired),calls=len(actual),
       first_calls='|'.join(map(str,actual)),matched_contiguous=len(found),ranges='|'.join(f'{a}-{b}' for a,b in found))
def verify(batch,out):
    pins={a['target']:a for a in json.loads((batch/'compile.json').read_text()) if a['profile']=='default'}
    records=[]
    trace=[]
    for season in ('daylight','clear_dusk'):
        a,b,c=[(batch/'input'/(arm+'.'+season+'.metal')).read_text() for arm in ('A','FS','F')]
        block=b[b.index('struct F1Surface {'):b.index('metal::float4 landscape(')]
        need(b.replace(block,'').replace('// duo219 F1 split\n','').replace(' = f1_landscape(',' = landscape(')==a,'unaccounted source change')
        for arm in ('FS','F'):
            label=arm+'.'+season
            p=batch/'default'/(label+'.ll')
            need(hashfile(p)==pins[label]['ll'],'invalid IR')
            m=Module(p)
            f=m.one('f1_forward')
            for helper in ('tonemap','noise'):
                row=find(m,helper)
                records.append(dict(arm=arm,season=season,**row))
            # Direct calls in f1_forward. Textures inside fog, painting and other callees intentionally excluded.
            sam=m.stats[f]['sample_tex2d']
            noise_calls=m.calls[f].count(m.one('noise'))
            need(m.stats[m.one('noise')]['sample_tex2d']==1,'noise body')
            trace.append(dict(arm=arm,season=season,local_samples=sam,direct_noise_calls=noise_calls,sum=sam+noise_calls))
    out.mkdir()
    writecsv(out/'motifs.csv',records)
    writecsv(out/'noise.csv',trace)
    print('A normalized FS source matches both seasons')
if __name__=='__main__':
    batch=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'batch')).resolve()
    out=(ROOT/(sys.argv[2] if len(sys.argv)>2 else 'bodies')).resolve()
    need(batch.parent==ROOT and out.parent==ROOT and not out.exists(),'fresh local output')
    verify(batch,out)
