"""Small table extraction for self-contained report. Keep every pair and all failures."""
from prepare import *
from collections import Counter
def take(path,alias,key=None):
 return rows(copy(D/path,E/(alias+'.csv'),key))
def check():
 a=take('analysis/lab4a/r3/summary.csv','constant-controls')
 b=take('analysis/lab4a/gl3/summary.csv','helper-controls')
 c=take('analysis/lab4a/r3/signed.csv','constant-points')
 groups=collections.Counter()
 for p in c:
  if p['left'].endswith('-f')and p['right'].endswith('-fc')and p['left'].split('-')[0]==p['right'].split('-')[0]:
   groups[tuple(int(p[k])for k in ('serial','x','y','dR','dG','dB','dA'))]+=1
 assert len(groups)==8 and set(groups.values())=={4}
 assert Counter(p[0]for p in groups)=={211:6,325:1,565:1}
 def counts(j,k,expected):
  q,=filt(j,a='F',b=k,scope='paired')
  assert tuple(int(q[z])for z in ('n','different','px','peak'))==expected
 counts(a,'COPY',(20,0,0,0));counts(a,'TRUE',(20,0,0,0));counts(a,'FC',(20,12,32,2))
 counts(b,'HLP',(30,0,0,0));counts(b,'COPY',(30,1,1,1))
 q=take('analysis/inputs01/summary.csv','fixed-groups','ed369fadd979d55a85b903cc072924c914af2bfd51995429846a87c4676f0e63')
 px=take('analysis/inputs01/points.csv','fixed-points','3dedd1502dfff9babd1bf69ac8d2e1c289c4d0130d54c3a88d05d67586e640c6')
 assert not any(int(e[k]or'0') for k in ('diff_inputs','mainZ','planarZ','planar')for e in q)
 assert sum(int(r[t])for r in q for t in ('main','post'))==len(px)==310
 focus=filt(px,kind='same-scene',left='i02_2',right='i02_3')
 tally=Counter((z['serial'],z['tag'])for z in focus)
 assert tally=={('322','main'):1,('322','post'):6,('558','main'):6,('558','post'):16}
 xx=take('analysis/xmotion2/pairs.csv','x2-motion')
 for ref in ('F1','F2','F3'):
  assert len(filt(xx,group='xmotion01',a=ref,b='D'))+len(filt(xx,group='xmotion01',b=ref,a='D'))==3*123
 assert not any(int(q['px'])for q in xx if q['a'].startswith('F')and q['b'].startswith('F'))
 bad=filt(xx,group='xmotion01',a='F1',b='D')
 assert {(q['layer'],q['serial'],int(q['px']),int(q['peak']))for q in bad if q['px']!='0'}=={('main','550',7,5),('post','550',25,9)}
 t=take('analysis/x550v1/pairs.csv','x2-replay')
 assert {i: [sum(1 for q in t if q['group']==i and q['serial']=='550' and 'N' not in (q['a'],q['b'])), sum(int(q['px'])for q in t if q['group']==i and q['serial']=='550' and 'N' not in (q['a'],q['b']))]for i in ('x550a','x550b','x550c')}==dict.fromkeys(['x550a','x550b','x550c'],[30,0])
 t=take('jobs/A1/new_summary.csv','routing')
 assert all(q['proved_draws']=='0'and q['extra_draws']=='0'for q in t if q['level']=='L0')
 chosen=[q for q in t if q['window']in ('old','east')and q['level']=='L0']
 for r in chosen:
  assert all(r[k]==z[w]for z in rows(read(E/'windows.csv')) if z['name']==r['run'] and z['window']==('town'if r['window']=='old'else'east')for k,w in (('frames','frames'),('parents','face_draws'),('triangles','face_tris')))
 return dict(fc=sorted(groups.keys()),cross=short(focus,'serial tag x y dR dG dB dA'),routing=short(chosen,'run window arm frames parents triangles hint_draws hint_triangles hint_pct proved_draws'))
if __name__=='__main__':
 rep=check();print('Confirmed known differences:',len(rep['fc']),len(rep['cross']),len(rep['routing']))
 output(E/'offline.json',json.dumps(rep,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode())
 output(E/'offline-source.sha256',''.join(f'{v}  {k}\n'for k,v in sorted(seen.items())).encode())

