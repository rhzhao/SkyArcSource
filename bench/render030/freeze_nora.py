"""Build the stable Nora benchmark bundle without changing any recorded input."""
from pathlib import Path
from hashlib import sha256
import subprocess,csv,json,os,re,runpy,shutil,struct,sys,zipfile
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
P=D/'phone217'
A=P/'src217'
R=Path('/Volumes/SkyArcStorage/Deliveries/Sprint217/Nora')
def dump_csv(f,rows):
 with f.open('w',newline='') as h:
  wr=csv.DictWriter(h,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def digest(p):return sha256(p.read_bytes()).hexdigest()
def put(f,to):
 to=R/to; to.parent.mkdir(exist_ok=True,parents=True)
 if not to.exists():shutil.copyfile(f,to)
 assert digest(to)==digest(f),to
def close():
 dest=R.parent/'Nora-217.zip'
 files=sorted(p for p in R.rglob('*') if p.is_file() and not p.name.startswith('.') and p.name!='SHA256SUMS')
 sums=R/'SHA256SUMS'
 sums.write_text(''.join(f'{digest(p)}  {p.relative_to(R)}\n' for p in files))
 subprocess.run([sys.executable,'-B',R/'check_bundle.py'],cwd=R,check=True)
 with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED,compresslevel=2) as z:
  for f in files+[sums]:
   z.write(f,arcname=f.relative_to(R.parent),compress_type=zipfile.ZIP_STORED if f.suffix in ('.png','.jpg') else zipfile.ZIP_DEFLATED)
 with zipfile.ZipFile(dest) as z:
  assert len(z.namelist())==len(files)+1 and z.testzip() is None
  for f in files+[sums]:
   assert sha256(z.read(str(f.relative_to(R.parent)))).hexdigest()==digest(f)
 print('verified',len(files)+1,dest,digest(dest))
def main():
 R.mkdir(parents=True,exist_ok=True)
 validate=runpy.run_path(str(A/'platform/Apple/duo-nora.py'))['validate']
 route=A/'graphics/src/apple/route/nora.rs'
 assert (route.read_bytes()==(D/'stock/frozen/graphics/src/apple/route/nora.rs').read_bytes()==(D/'stock/lab/graphics/src/apple/route/nora.rs').read_bytes())
 put(route,'Track/nora.rs');put(A/'platform/Apple/duo-nora.py','Track/duo-nora.py')
 put(D/'nora/fit3.csv','Track/path-120hz.csv')
 clearance=json.loads(next(s for s in (D/'nora/fit3.log').read_text().splitlines() if s.startswith('{"segments":')))
 assert clearance['segments']==2760 and all(clearance[k]['nonpositive_segments']==0 for k in ('plane','camera'))
 (R/'Track/clearance.json').write_text(json.dumps(clearance,indent=2))
 fit=read(D/'nora/fit3.csv')
 assert len(fit)==2761
 names=['港区铁路与红顶老城','绿穹顶与诺拉湖','湖心低空','东岸高楼前']
 anchors=[];flights=[];provenance=[]; tracks=[]
 for period,section in [(1,'Dusk'),(0,'Day')]:
  for mode,n in [('nora-photos',1),('nora-stages',1),('nora',4)]:
   sources=sorted(p for p in P.glob(mode+'-217-*') if json.loads((p/'run.json').read_text())['period']==period)
   assert len(sources)==n,(period,mode,len(sources))
   for i,p in enumerate(sources,1):
    result=validate(p)
    assert json.loads(json.dumps(result))==json.loads((p/'metrics.json').read_text())
    assert result['build']==217 and result['size']==(1536,1081,2853,2007)
    log=(p/'launch.log').read_text()
    assert 'Duo aircraft=Arc07' in log and 'hardware RT • 5038538 triangles' in log
    tag={'nora-photos':'Anchors','nora-stages':'Stages','nora':f'Flight{i}'}[mode]
    target=f'{section}/{tag}'
    for k in ('run.json','metrics.json','data/nora.csv','data/flight.csv')+(('data/stages.csv',) if mode=='nora-stages' else ()):
     put(p/k,target+'/'+k)
    provenance.append(dict(folder=target,source=p.name,mode=mode,flight_sha=digest(p/'data/flight.csv'),nora_sha=digest(p/'data/nora.csv'),log_sha=digest(p/'launch.log')))
    f=read(p/'data/flight.csv'); t=read(p/'data/nora.csv')
    if mode!='nora':
     tracks.append([(r['id'],r['t'],*[r[a] for a in ('x','y','z','speed','bank','yaw','pitch')],*[u[a] for a in ('cx','cy','cz','gear','throttle','agl')]) for r,u in zip(f,t)])
    if mode=='nora-photos':
     for idx,(name,tick) in enumerate(zip(names,[150,264,429,504]),1):
      num=f'{idx:02}'; r,u=f[tick+60],t[tick+60]
      assert r['id']==u['id']==num and u['shot']=='1'
      line=fit[(tick+60)*4]
      for key in ('x','y','z','speed','cx','cy','cz','agl'):
       assert abs(float(line[key])-float({**r,**u}[key]))<.002,(key,line[key],r,u)
      file=f'{section}/{num}.png';put(p/f'data/{num}.png',file)
      with (R/file).open('rb') as h:assert struct.unpack('>II',h.read(24)[16:24])==(2853,2007)
      anchors.append(dict(period=section,id=num,scene=name,png=file,tick=tick,**{k:{**r,**u}[k] for k in ('t','x','y','z','speed','agl','cx','cy','cz','bank','pitch','yaw','aircraft','gear','throttle')},sha256=digest(R/file)))
    elif mode=='nora':
     stat=result['all'];worst=stat['worst_second']
     heat='>'.join(r['thermal'] for j,r in enumerate(f) if float(r['t'])>=0 and (j==0 or float(f[j-1]['t'])<0 or f[j-1]['thermal']!=r['thermal']))
     flights.append(dict(folder=target,source=p.name,thermal=heat,**{k:stat[k] for k in ('frames','fps','p95_ms','p99_ms','longest_ms','uploads','charged_bytes','streaming_frames','planar_frames','encoder95_ms')},worst=worst['frames'],start_t=worst['start_t'],id_from=worst['start_id'],id_to=worst['end_id'],**{k:result[k] for k in ('lead_frames','lead_uploads','lead_missing')}))
 assert all(s==tracks[0] for s in tracks)
 dump_csv(R/'Track/anchors.csv',anchors);dump_csv(R/'Flights.csv',flights);dump_csv(R/'Trace.csv',provenance)
 for n in ('summary.md','runs.csv','segments.csv','by_heat.csv','startup.csv','stream.csv','windows.csv','events.csv','checks.csv'):
  put(D/'jobs/FX05/verified'/n,'Audit/'+n)
 put(D/'jobs/FX05/report.md','Audit/Method.md')
 put(D/'jobs/FX09/result.json','Mac/Reflection.json')
 put(D/'jobs/FX09/report.md','Mac/Reflection.md')
 print('same track across all captures','anchors',len(anchors),'runs',len(flights),'frames',sum(r['frames'] for r in flights))
if __name__=='__main__':
 if '--zip' in sys.argv:close()
 else:main()
