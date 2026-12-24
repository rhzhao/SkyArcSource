from pathlib import Path
import csv,os,json,hashlib,math
q=Path(os.environ['Q']);d=q.parent
def rows(p):
 with open(p,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
deck=json.loads((q/'private/deck.json').read_text())
m=rows(q/'private/manifest.csv')
root=d.parents[1]/'219/R02/work/mix-dev221c'
for name in ('route','trial'):
 rel='graphics/src/apple/'+name+'.rs'
 assert hashlib.sha256((root/'before'/rel).read_bytes()).hexdigest()+'  '+rel in (root/'src.sha256').read_text()
assert 'let eye = rot * Vec3::Z * 36.' in (root/'before/graphics/src/apple/route.rs').read_text()
assert 'let (eye, vp) = self.pose.camera(aspect);' in (root/'before/graphics/src/apple/trial.rs').read_text()
assert 'self.pose.yaw,-self.pose.pitch,' in (root/'before/graphics/src/apple/trial.rs').read_text()
assert 'Quat::from_rotation_x(-self.pitch.to_radians())' in (root/'before/graphics/src/apple/route.rs').read_text()
records=[]
for x in deck:
 if x['mode']=='定点':x['mode']='固定巡航机位'
 rec=[]; cams=[]
 for i,r in enumerate(z for z in m if z['id']==x['id']):
  f=Path(r['raw']);folder=f.parent
  if f.suffix=='.bgra':
   shot,rep=map(int,f.stem.split('-'));row=next(z for z in rows(folder/'observed.csv') if int(z['serial'])==shot and int(z['rep'])==rep and z['role']=='read')
   cam=float(row['py'])+float(row['eye_y']); method='位置加视点偏移'; n=int(row['uploads']);b=int(row['charged'])
  elif f.stem.startswith('Nora'):
   row=next(z for z in rows(folder/'nora.csv') if z['id']==f.stem[-2:] and z['shot']=='1');cam=float(row['cy']);method='相机记录';n=int(row['uploads']);b=int(row['charged_bytes'])
   assert row['aircraft']=='Arc07'
  else:
   row=next(z for z in rows(folder/'flight.csv') if z['id']==f.stem)
   # flight.csv writes the negative pose pitch. A positive pose pitch puts the view above the aircraft.
   pose_pitch=-float(row['pitch'])
   cam=float(row['y'])+36*math.sin(math.radians(pose_pitch));method='航迹与相机公式推算'
   assert (pose_pitch,round(cam,2))=={'05':(14.5,406.51),'11':(15,272.32),'18':(15,272.32)}[r['id']]
   bindings=next(z for z in rows(folder/'route218.csv') if int(z['serial'])==(int(f.stem)-1)%14+1)
   n=int(bindings['uploads']);b=int(bindings['charged'])
   assert bindings['arm']==bindings['requested']==bindings['actual']
  rec.append([n,b]);cams.append(round(cam,2))
  records.append([r['id'],r['side'],x['mode'],x['device'],x['period'],x['where'],row['t'],method,round(cam,2),n,b,'Arc07',r['model_evidence']])
 assert cams[0]==cams[1] and ((x['kind']=='noise')==(rec[0]!=rec[1]))
 x['camType']=method;x['camera']=cams[0];x['uploads']=[a[0] for a in rec]
 x['sourceShot']=round(float(row['t']),3)
 if 'FT' in x['groups']:
  refs=['FH']+(['FB'] if 'FB' in x['groups'] else [])+['玻璃组']
  x['labels']=[s+'（与'+'、'.join(refs)+'共图）' if s=='229 FT' else s for s in x['labels']]
 if x['groups']==['GS']:x['labels']=['221 GS' if s=='GS' else '221 A 首拍' for s in x['labels']]
 if x['groups']==['V']:x['labels']=['221 V' if s=='V' else '221 A 首拍' for s in x['labels']]
 x['labels']=[s.replace('FB','228 FB') if s=='FB' else s for s in x['labels']]
with open(q/'private/pairing.csv','w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow('id,side,mode,platform,period,region,shot_s,camera_basis,cam_y,uploads,bytes,model,source'.split(','));w.writerows(records)
(q/'private/meta.json').write_text(json.dumps(deck,ensure_ascii=False,indent=1))
print(len(records),'identities; camera heights',[(z['id'],z['camera']) for z in deck if z['alt']])

