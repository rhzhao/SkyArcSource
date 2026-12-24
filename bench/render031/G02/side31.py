"""Build read-only diagnostics with NO hybrid/early-exit entry. Only winners dispatch.
A second full city query is mandatory for every marked ray. Validate individual
claims, even inside rejected groups. No decisions or writes in the main render."""
import os,sys
from pathlib import Path
k=Path(os.environ['K']);d=Path(os.environ['D']);f=d/'kernels'/'desk1'
s=(d/'kernels/v3/bounds.metal').read_text()
cur=(k/'G02/proof.metal').read_text()
assert s.endswith(cur)
s=s[:s.index('kernel void hybrid(')].replace('kernel void check(BND_ARGS)','kernel void auditclass(BND_ARGS)')
assert s.count('proof?')==1
s=s.replace('proof?uint2(o.w,0xffffffffu):query_city','query_city')
s=s.replace('bool false_skip=bool(proof) &&','bool false_skip=bool(free_lanes[lane]) &&')
s=s.replace('count_add(acc,16,uint(false_skip));','''count_add(acc,16,uint(false_skip || (bool(proof)&& !free_lanes[lane]) ||
       got.y!=ref.y || got.x!=ref.x || table[0]!=BND_MAGIC || table[1]!=1u || table[15]!=BND_VERSION));
    if(lane==0u)count_add(acc,11,uint(tags[0]!=0u && proof==0u));
    count_add(acc,1,uint(proof!=0u));
    count_add(acc,2,uint((r.w&256u)!=0u));
    count_add(acc,3,uint((r.w&512u)!=0u));
    count_add(acc,4,uint((r.w&1024u)!=0u));
    count_add(acc,5,uint((r.w&2048u)!=0u));
    count_add(acc,6,uint((r.w&4096u)!=0u));
    uint won=(r.w>>16)&7u;
    if(won>=1 && won<=4)count_add(acc,6+won,1);
    else count_add(acc,16,1);''')
q=(k/'Q03/probe.metal').read_text()
s+=q[q.index('inline uint q03_use('):q.index('inline uint q03_key(')]
s+=(k/'G02/phase31.metal').read_text()
assert 'kernel void hybrid' not in s and 'proof?' not in s and 'bool(free_lanes[lane])' in s
f.mkdir(exist_ok=True)
out=f/'all.metal'
if out.is_file():assert out.read_text()==s
else:out.write_text(s)
