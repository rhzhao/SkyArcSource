import re,collections,sys,subprocess
def fns(p):
    cur=None;out={}
    for l in open(p):
        m=re.match(r'define .*?@("?[\w.$]+"?)\(',l)
        if m: cur=m.group(1);out[cur]=[l];continue
        if cur: out[cur].append(l)
        if l.startswith('}'): cur=None
    return out
def reach(A,f):
    seen={};st=[f]
    while st:
        x=st.pop()
        if x in seen or x not in A: continue
        seen[x]=''.join(A[x])
        for m in re.findall(r'call .*?@("?[\w.$]+"?)\(',seen[x]): st.append(m)
    return seen
dem=lambda n: subprocess.run(['c++filt',n],capture_output=True,text=True).stdout.strip().split('(')[0]
if __name__=='__main__':
  for p in sys.argv[1:]:
    A=fns(f'air/{p}.ll')
    for f in ['facade_fs','terrain_fs','land_fs','facade_clip_fs','sea_fs','tree_fs']:
        R=reach(A,f); t=''.join(R.values()); own=''.join(A[f])
        print(p,f,'funcs',len(R),'lines',t.count('\n'),'volatile',t.count('volatile'),'alloca',t.count('alloca'),'own lines',own.count('\n'),'own br',len(re.findall(r'br i1',own)),'sample',t.count('call %struct._texture_2d')+t.count('air.sample_texture_2d.v4f32('),'width q',len(re.findall('air.get_width',t)))
  print()
  A=fns('air/F.ll')
  own=''.join(A['facade_fs']); print(own[:200]); print([l for l in A['facade_fs'] if 'f1_landscape' in l][:1][0][:500] if any('f1_landscape' in l for l in A['facade_fs']) else 'inlined')
