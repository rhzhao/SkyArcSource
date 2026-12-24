"""Exact comparisons. Unobserved fields remain undefined, including C branch state."""
from read6 import *
SLICES={'local':(1,4),'dx':(4,7),'dy':(7,10),'normal':(10,13),'footprint':(13,14),'paintW':(14,15)}
FIELDS=['surface','derivative',*SLICES,'observed','mainZ','main','both','main_only','trace_only']
def words(r):return tuple(int(r[k],16)for k in WORDS)
def color(r):return ints(r,'B G R A')
def ashex(a):return ' '.join(f'{q:08x}'for q in a)
def field_cmp(a,b,ca,cb,za,zb,kind_a,kind_b):
    assert len(a)==len(b)==15
    comparable=kind_a==kind_b=='N'
    d={'surface':int((a[0]&0x7fffffff)!=(b[0]&0x7fffffff))}
    d['derivative']=int(a[0]>>31!=b[0]>>31)if comparable else None
    for k,(x,y)in SLICES.items():d[k]=int(a[x:y]!=b[x:y])if comparable else None
    d['observed']=int(any(v==1 for v in d.values()))
    d['mainZ']=int(za!=zb);d['main']=int(ca!=cb)
    d['both']=d['observed']*d['main']
    d['main_only']=int(d['main']and not d['observed'])
    d['trace_only']=int(d['observed']and not d['main'])
    return d
def compare_rows(left,right):
    return field_cmp(words(left),words(right),color(left),color(right),int(left['z_bits']),int(right['z_bits']),left['run'][-1],right['run'][-1])
def emit_delta(group,qa,qb):
    a=words(qa);b=words(qb);ca=color(qa);cb=color(qb)
    valid=qa['run'][-1]==qb['run'][-1]=='N'
    flags=compare_rows(qa,qb)
    changes=[k for k in FIELDS[:8]if flags[k]]
    mask=sum(1<<i for i in range(15)if (a[i]!=b[i]if valid else(i==0 and flags['surface'])))
    rgb=tuple(cb[j]-ca[j]for j in (2,1,0,3));q=xy(qa)
    tip=(group,*q,qa['rep'],qb['rep'],qa['group'],qb['group'],qa['first'],qb['first'],mask,'+'.join(changes),*rgb,int(qb['z_bits'])-int(qa['z_bits']))
    return (*tip,*[flags[k]for k in FIELDS]),flags
def input_table():
    rows0=rows('samples.csv')
    obs={(r['run'],int(r['rep']),xy(r)):r for r in rows0}
    assert len(obs)==len(rows0)==3096
    return obs
def sign_rows(group,a,b):
    q=xy(a);p=words(a);r=words(b)
    for j in range(15):
        if j==0:
            typ='surface_branch'if a['run'][-1]==b['run'][-1]=='N'else'surface'
            a0,b0=(p[j],r[j])if typ=='surface_branch'else(p[j]&0x7fffffff,r[j]&0x7fffffff)
            if a0==b0:continue
            yield (group,*q,a['rep'],b['rep'],typ,j,f'{a0:08x}',f'{b0:08x}',a0,b0,b0-a0,'')
        else:
            if a['run'][-1]!=b['run'][-1]or a['run'][-1]!='N'or p[j]==r[j]:continue
            yield (group,*q,a['rep'],b['rep'],WORDS[j],j,f'{p[j]:08x}',f'{r[j]:08x}',uf(p[j]),uf(r[j]),uf(r[j])-uf(p[j]),posorder(r[j])-posorder(p[j]))
def analyze():
    guard();obs=input_table()
    cells,_,pos,sets=load_geometry()
    coverage={'all':set(pos),**sets}
    coverage['outside_W37']=set(pos)-sets['W37']
    results=[];rows_pair=[];diff=[];groups=[];unions=[];raw_events=[];matching=[]
    kinds=[]
    for run in RUNS:
        kinds.extend((run,run,a,b,f'{a+1}v{b+1}')for a,b in PAIRS)
    for left,right in itertools.combinations(RUNS,2):
        kinds.extend((left,right,t,t,'matching_'+str(t+1))for t in FOUR)
    # Four-frame union, comparisons to the fourth only, and the preceding three frames.
    byproc=defaultdict(lambda:defaultdict(dict));keys=[];moving=[]
    for left,right,t0,t1,cid in kinds:
        group=left if left==right else left+'__'+right
        byproc[group][cid]={}
        for q in sortedq(pos):
            l=obs[left,t0,q];r=obs[right,t1,q]
            event,flags=emit_delta(group,l,r)
            rows_pair.append(event)
            byproc[group][cid][q]=flags
            if flags['main']or flags['observed']or flags['mainZ']:
                diff.extend(sign_rows(group,l,r))
                raw_events.append((*event,bytes(color(l)).hex(),bytes(color(r)).hex(),ashex(words(l)),ashex(words(r))))
    for group,record in byproc.items():
        cross='__'in group
        summary={'all_matching':list(record)}if cross else{'all':list(record),'through_3':[k for k in record if k[-1]!='4'],'to_4':[k for k in record if k[-1]=='4']}
        for name,ids in [(k,[k])for k in record]+list(summary.items()):
            per={}
            for q in sortedq(pos):
                per[q]={}
                for field in FIELDS:
                    vals=[record[k][q][field]for k in ids]
                    assert (all(v is None for v in vals)or all(v is not None for v in vals))
                    per[q][field]=None if vals[0]is None else max(vals)
                if name in summary:
                    r0=obs[group.split('__')[0],0,q]
                    unions.append((group,name,*q,r0['group'],r0['first'],*[int(q in v)for v in sets.values()],*[per[q][k]for k in FIELDS]))
            groups0={'all':set(pos)}
            for kind in GROUPS:groups0[kind]={q for q,r in pos.items()if r[2]==kind}
            for f in FIRST[::2]:groups0[str(f)]={q for q,r in pos.items()if r[1]==f}
            for label,qs in {**groups0,**coverage}.items():
                totals=[]
                for field in FIELDS:
                    zz=[per[q][field]for q in qs];totals.append(None if zz[0]is None else sum(zz))
                groups.append((group,name,label,len(qs),*totals))
    # Matched field sets count only within a pair. A just-color pair stays such even
    # when another pair at the same coordinate also has a trace change.
    header='comparison x y left_rep right_rep group_left group_right first_left first_right word_mask trace_names dR dG dB dA dz_bits '+' '.join(FIELDS)
    put('pairs.csv',header,rows_pair)
    put('changes.csv',header+' bgra_left bgra_right lhs_words rhs_words',raw_events)
    put('signed.csv','comparison x y left_rep right_rep word index left_hex right_hex lhs rhs delta delta_ordered_ulp',diff)
    put('union.csv','comparison series x y group first i02 W8 W37 '+' '.join(FIELDS),unions)
    put('counts.csv','comparison series scope size '+' '.join(FIELDS),groups)
    print('raw comparisons',len(rows_pair),'changed records',len(raw_events),'changed words',len(diff))
    for r in groups:
        if r[1]=='all'and r[2]=='all':print(*r)
if __name__=='__main__':analyze()
