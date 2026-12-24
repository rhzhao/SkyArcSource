from pathlib import Path
import json,csv,hashlib,base64,os,gzip,subprocess,re
R,D,L,H,O,T,W,B=[Path(os.environ[k]) for k in ['R','D','L','H','O','T','W','B']]
def js(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
def b64(x):return base64.b64encode(x).decode()
d=json.load(open('db.json'));d.update(json.load(open('photos.json')))
teams={};role=set()
for line in Path('teams.txt').read_text().strip().splitlines():
 f=line.split('|')
 if len(f)>4:
  assert len(f)==11,f
  g,name,verdict,pic,pair,summary,intro,*steps=f
  teams[g]=dict(g=g,name=name,verdict=verdict,pic=int(pic),pair=int(pair),summary=summary,intro=intro,steps=steps,roles=[])
 else:
  assert len(f)==4,f
  teams[g]['roles'].append(f);role.add(f[0])
assert role==set(x['owner'] for x in d['jobs']) and len(role)==61
d['teams']=list(teams.values())
d['impact']=list(csv.DictReader((R/'impact.csv').open()))
for r in d['impact']:
 if r['evidence']:assert Path(r['evidence']).exists(),r['evidence']
d['pairs'][1]['txt']='221 常规 F 保留光照公式，只拆函数并提前分类。这里 A 与 F 原图逐字节相同。另拍的五段连续画面共 300 对也匹配。单独复拍的黄昏入场 30 帧里，4 帧缺相同上传记录。'
doc={Path(r['evidence']) for r in d['impact'] if r['evidence'].endswith('.md')}
for x in d['iterations']:
 for k in ['N_path','J_path','decision','replies']:
  for s in x[k].split('|'):
   if s:doc.add(D/s)
for x in d['final']:
 for s in x['paths'].split('|'):doc.add(Path(s))
for x in d['cand']:
 for s in x['evidence'].split('|'):
  if s.endswith('.md'):doc.add(Path(s))
for p in H.glob('review/*/report.md'):doc.add(p)
for p in D.glob('jobs/Q/R*/Q*/report.md'):doc.add(p)
books={}
for tup in [
 (R,'第一阶段','decision.md measurement.md balanced.md quality.md device.md native.md rollback.md solar/README.md steady/README.md quality/closing.md meter/README.md slow/README.md audit/hypotheses.md'),
 (D,'定位与专项','reviews/measure/stages-221.md reviews/measure/tiers-221.md reviews/measure/selection-221.md reviews/measure/map-221.md reviews/measure/pole-221.md reviews/measure/entry-replay.md jobs/05/Stop221/C04/report.md jobs/05/Beacon221/C04/report.md jobs/F1/R2/F1/report.md reviews/progress.md'),
 (L,'首建与停测','STOP-07.md validation.md protocol.md images.md'),
 (O,'新旧交接','SkyArc-225-Shader-Handout.md SkyArc-Duo-A20Pro-9h.md')]:
 root,label,ps=tup
 books[label]=[]
 for s in ps.split():
  p=root/s;assert p.exists(),p
  doc.add(p);books[label].append([str(p),p.read_text().splitlines()[0].strip('# ')])
for k in range(1,5):doc.add(D/('reviews/Q%d-disclose.md'%k))
doc.add(D/'reviews/blind-05-disclose.md')
d['books']=books
d['extra']={p.parent.name:str(p) for p in H.glob('review/*/report.md')}
d['qdocs']=sorted([str(p) for p in D.glob('jobs/Q/R*/Q*/report.md')])
d['tiers']=[[v.strip() for v in line.split('|')[1:-1]] for line in (D/'reviews/measure/tiers-221.md').read_text().splitlines() if line.startswith(('|白天|','|黄昏|'))][:16]
for s in ['edge-stop-221','glass-stop-221','entry-221','east-221']:
 doc.add(D/('reviews/measure/'+s+'.md'))
d['audit']=[]
for p in sorted(doc):
 assert p.exists(),p
 s=p.read_text()
 d['audit'].append([str(p),s.splitlines()[0].strip('# ')[:130],hashlib.sha256(p.read_bytes()).hexdigest()])
d['titles']={p[0]:p[1] for p in d['audit']}
print('docs',len(doc))
text={str(p):p.read_text() for p in sorted(doc)}
d['md']=b64(gzip.compress(js(text).encode(),compresslevel=5,mtime=0))
d['concur']=[[r['pst'][11:19],int(r['active_children'])] for r in csv.DictReader((R/'scheduling/concurrency.csv').open())]
for x in d['photos']:
 f=Path('small')/x['file']
 x['src']='data:image/jpeg;base64,'+b64(f.read_bytes())
assert len(d['qdocs'])==15,len(d['qdocs'])
for x in d['runs']:assert Path(x['link']).is_file()
for x in d['blind']:
 for key in ('left_file','right_file'):assert (H/x[key]).is_file()
for x in d['edits']:
 for key in ('a_path','b_path'):assert Path(x[key]).is_file()
def page(data):
 s=Path('shell.html').read_text().replace('/*STYLES*/',Path('style.css').read_text()).replace('/*CODE*/',Path('site.js').read_text()).replace('/*JSON*/',js(data).replace('/Volumes/',r'\u002fVolumes/'))
 return s
if Path('shell.html').is_file():
 out=page(d);(B/'index.html').write_text(out)
 print('size',len(out.encode()))
 d['md']=''
 for x in d['photos']:x['src']=str(W/x['file'])
 (W/'test.html').write_text(page(d))

