"""Check both route streams directly, then challenge v3 on copies as if those streams were reissued."""
from pathlib import Path
from collections import Counter
import csv,json,sys,shutil,tempfile,hashlib
R=Path(__file__).resolve().parent;D=R.parents[1];J=D/'jobs';A=R/'frozen/A3'
sys.path.insert(0,str(A))
import material_semantics_checker as route
import wall_counterexamples as wall
assert __debug__
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
dest=Path(tempfile.mkdtemp(prefix='bindings-',dir=R/'tmp'))
work=dest/'jobs'
locked={Path(s.split('  ',1)[1]) for s in (A/'inputs.sha256').read_text().splitlines()}
for p in sorted(locked|set((J/'C1/tmp').glob('*.metal'))):
    if not p.is_relative_to(J):continue
    target=work/p.relative_to(J)
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(p,target)
    assert sha(target)==sha(p)
route.JOBS_DIR=wall.JOBS_DIR=work
ref=wall.build_27_cases(wall.build_fixed_noise_tex()[0])
def analyze():return route.analyze_d1_and_lock_a1_b2(dest)
def wallcheck():return wall.audit_downstream_first_drafts(ref)
analyze();wallcheck()
parent=rows(route.D1_DIR/'parent.csv')
pages={int(r['page']):r for r in rows(work/'A1/pages.csv')}
assert int(pages[19]['n31'])==96 and all(int(pages[i]['n31'])==0 for i in pages if i!=19)
keys=['serial','page','first_index','end_index']
records={'baselines':{},'reissued_checks':{}}
def challenge(p,name,mutation,fn):
    old=p.read_bytes();mod=mutation(old)
    assert old!=mod
    p.write_bytes(mod)
    try:
        fn();result={'rejected':False}
    except AssertionError as e:result={'rejected':True,'reason':str(e)}
    finally:p.write_bytes(old)
    records['reissued_checks'][name]=result
for job in ('A1','B2/ability'):
    p=work/job/'routes.csv'
    assert J/job/'routes.csv' in locked
    allrows=rows(p);l0=[r for r in allrows if r['level']=='L0']
    assert len(l0)==len(parent)==25769
    counts=Counter(); hints=Counter()
    for a,b in zip(l0,parent):
        assert [a[k] for k in keys]==[b[k] for k in keys]
        s=int(a['serial']);n=int(a['page']);lo=int(a['first_index']);hi=int(a['end_index'])
        assert counts[s]==int(a['parent'])
        assert lo%3==hi%3==0 and 0<=lo<hi<=int(pages[n]['triangles'])*3 and (hi-lo)==int(a['triangles'])*3
        assert a['route']=='F'
        assert a['hint'] in ({'F',pages[n]['hint']} if job=='A1' else {'F' if int(pages[n]['n31']) else 'N01'})
        hints[a['hint']]+=1;counts[s]+=1
    records['baselines'][job]={'levels':dict(Counter(r['level'] for r in allrows)),'sha256':sha(p),'total':len(allrows),'L0':len(l0),'non_F':0,'bad_parent_or_interval':0,'hint':dict(hints)}
    old=b'L0,1,46,19,1453986,1492560,F,F,12858'
    assert p.read_bytes().count(old+b'\n')==1
    for name,new in [('route',old.replace(b'F,F,',b'F,N01,')),('range',old.replace(b'1453986',b'1453989')),('parent',old.replace(b',46,',b',45,')),('triangles',old.replace(b'12858',b'12857'))]:
        challenge(p,job+'_'+name,lambda b:b.replace(old+b'\n',new+b'\n'),analyze)
    challenge(p,job+'_omit',lambda b:b.replace(old+b'\n',b''),analyze)
    challenge(p,job+'_duplicate',lambda b:b.replace(old+b'\n',(old+b'\n')*2),analyze)
    for name in ('route','range','omit','duplicate'):assert records['reissued_checks'][job+'_'+name]['rejected']
challenge(work/'A1/summary31.csv','A1_header_only',lambda b:b.splitlines()[0]+b'\n',analyze)
challenge(work/'A1/p1_table.csv','A1_p1_duplicate',lambda b:b.replace(b.splitlines()[2],b.splitlines()[1]),wallcheck)
for lib in ['daylight','clear_dusk']:
    def inject(b):
        before=b'@@ -5053,7 +5055,7 @@'
        return b.replace(before,b'@@ -3177 +3179 @@\n-    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);\n+    float _e290 = noise(q_18 * 12.0, noise_tex, repeat_samp);\n'+before)
    challenge(work/('B2/ability/n01-'+lib+'.diff'),'B2_extra_hunk_'+lib,inject,wallcheck)
for k in ('A1_header_only','A1_p1_duplicate','B2_extra_hunk_daylight','B2_extra_hunk_clear_dusk'):assert records['reissued_checks'][k]['rejected']
print(json.dumps(records,indent=2))
