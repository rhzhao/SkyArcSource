"""Compare helpers inside A landscape or its split equivalent. Do not expand arbitrary call graphs."""
from body_air import *
def groups(batch,out):
    pins={a['target']:a for a in json.loads((batch/'compile.json').read_text()) if a['profile']=='default'}
    rows=[]
    summary=[]
    for season in ('daylight','clear_dusk'):
        for arm in ('A','FS','F'):
            label=arm+'.'+season
            p=batch/'default'/(label+'.ll')
            need(hashfile(p)==pins[label]['ll'],'source')
            m=Module(p)
            names=['landscape'] if arm=='A' else ['f1_landscape','f1_forward']
            counts=Counter()
            for name in names:
                caller=m.one(name)
                host=m.defs[caller]
                counts['sample_local']+=m.stats[caller]['sample_tex2d']
                counts['ops']+=m.stats[caller]['ops']
                counts['br_i1']+=m.stats[caller]['branches_i1']
                for helper in ('tonemap','noise','noise3_'):
                    n=m.one(helper)
                    body=m.defs[n]
                    need(body[-1][1]=='ret' and all(t[1] not in ('br','switch','phi','ret') for t in body[:-1]),'non-straight-line helper')
                    if helper!='tonemap':need(m.stats[n]['sample_tex2d']==1,'sample count')
                    nops=len(body)-1
                    needle=canonical(body[:-1])
                    found=[]
                    for i,t in enumerate(host):
                        if t[1]!=body[0][1] or i+nops>len(host):continue
                        slab=host[i:i+nops]
                        if slab[-1][0]-slab[0][0]+1==nops and canonical(slab)==needle:
                            found.append((t[0],slab[-1][0]))
                    direct=[j for j,op,target,s in host if target==n]
                    counts[helper+'_calls']+=len(direct)
                    counts[helper+'_copies']+=len(found)
                    rows.append(dict(arm=arm,season=season,caller=name,helper=helper,ops_per_copy=nops,
                        direct_calls=len(direct),direct_lines='|'.join(map(str,direct)),copies=len(found),
                        copy_lines='|'.join(f'{a}-{b}' for a,b in found)))
            counts['sample_local_plus_two_noise_helpers']=counts['sample_local']+counts['noise_calls']+counts['noise3__calls']
            counts['tonemap_calls_plus_copies']=counts['tonemap_calls']+counts['tonemap_copies']
            summary.append(dict(arm=arm,season=season,**counts))
    out.mkdir()
    writecsv(out/'motifs.csv',rows)
    writecsv(out/'groups.csv',summary)
if __name__=='__main__':
    batch=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'batch')).resolve()
    out=(ROOT/(sys.argv[2] if len(sys.argv)>2 else 'groups')).resolve()
    need(batch.parent==ROOT and out.parent==ROOT and not out.exists(),'fresh local output')
    groups(batch,out)
