from pathlib import Path
import shutil,os
q=Path(os.environ['Q']);p=q/'scripts';out=Path(os.environ['OUT'])
prev=q/'review'/'archive-v1';prev.mkdir(exist_ok=True)
for f in [p/'meta.py',p/'ballot.js',p/'results.js',p/'shell.html',q/'private/meta.json',q/'private/pairing.csv',out/'index.html',out/'plan.html']:
 if not (prev/f.name).exists():shutil.copyfile(f,prev/f.name)
def fix(name,a,b):
 f=p/name;s=f.read_text();assert s.count(a)==1,(f,a,s.count(a));f.write_text(s.replace(a,b))
fix('meta.py'," if x['mode']=='定点':x['mode']='固定巡航机位'\n","")
fix('meta.py',' rec=[]; cams=[]'," if x['mode']=='定点':x['mode']='固定巡航机位'\n rec=[]; cams=[]")
fix('meta.py','records=[]', """assert 'self.pose.yaw,-self.pose.pitch,' in (root/'before/graphics/src/apple/trial.rs').read_text()
assert 'Quat::from_rotation_x(-self.pitch.to_radians())' in (root/'before/graphics/src/apple/route.rs').read_text()
records=[]""")
fix('meta.py',"cam=float(row['y'])+36*math.sin(math.radians(float(row['pitch'])));method='航迹与相机公式推算'", """# flight.csv writes the negative pose pitch. A positive pose pitch puts the view above the aircraft.
   pose_pitch=-float(row['pitch'])
   cam=float(row['y'])+36*math.sin(math.radians(pose_pitch));method='航迹与相机公式推算'
   assert (pose_pitch,round(cam,2))=={'05':(14.5,406.51),'11':(15,272.32),'18':(15,272.32)}[r['id']]""")
fix('meta.py'," x['sourceShot']=round(float(row['t']),3)", """ x['sourceShot']=round(float(row['t']),3)
 if 'FT' in x['groups']:
  refs=['FH']+(['FB'] if 'FB' in x['groups'] else [])+['玻璃组']
  x['labels']=[s+'（与'+'、'.join(refs)+'共图）' if s=='229 FT' else s for s in x['labels']]""")
fix('results.js'," 对有分数，'+seen.length+' 对没看出差别，'+(cases.length-scored.length)+' 对暂不打分。"," 对有分数，其中 '+seen.length+' 对没看出差别。其余 '+(cases.length-scored.length)+' 对暂不打分。")
fix('results.js','<div class="status"><span>仅供选片','<div class="status"><span id="saveSummary"></span><span>仅供选片')
fix('results.js',"el('results').innerHTML=out;bindJumps()","el('results').innerHTML=out;status();bindJumps()")
fix('ballot.js',"另一个窗口已更改进度，本页暂停写入。请先导出本页评分。","另一个窗口已更改进度。请先导出本页记录，关闭其他窗口后刷新，再恢复评分。")
fix('ballot.js','\n}\nfunction persist()',"""
 if(el('saveSummary')){el('saveSummary').className=a.className;el('saveSummary').textContent=a.textContent}
}
function persist()""")
fix('ballot.js',"return URL.createObjectURL(blob)","return URL.createObjectURL(blob)")
fix('ballot.js',"function revoke(){objects.forEach(u=>URL.revokeObjectURL(u));objects=[]}","""const pinned=new Set();
function revoke(){objects.forEach(u=>{if(!pinned.has(u))URL.revokeObjectURL(u)});objects=[]}""")
fix('ballot.js',"for(const link of $$('[data-original]'))link.href=all[+link.dataset.original].value.src","""for(const link of $$('[data-original]')){
    link.href=all[+link.dataset.original].value.src;
    if(pack){link.download=q.raw[+link.dataset.original].split('/').pop();link.textContent+=' ↓';link.title='保存原始 PNG';link.onclick=()=>pinned.add(link.href)}
   }""")
fix('ballot.js',"点击画面","点击画面") if False else None
fix('results.js',"const aa=0","") if False else None
fix('results.js','已处理 \'+count()+\' / 24。评分只保存在本机，网站不会收集你的选择。','已处理 \'+count()+\' / 24。评分不会上传。')
fix('results.js',"if(!state.locked)s+='<h3>恢复进度</h3>","if(!state.locked&&!conflict)s+='<h3>恢复进度</h3>")
fix('results.js',"s+='<details><summary>不能下载文件？复制完整记录</summary>", "if(conflict)s+='<p class=\"warn\">其他窗口改动了记录，请导出本页再关闭其他窗口，刷新后恢复。</p>';s+='<details><summary>不能下载文件？复制完整记录</summary>")
fix('results.js',"if(state.locked){el('csv').onclick=asCsv;return}","if(state.locked){el('csv').onclick=asCsv;return}if(conflict)return;")
fix('results.js',"if(state.locked)return;state=next;","if(state.locked||conflict)return;state=next;")
fix('results.js','<br>原图 \'+k.w','<br>航段取景时刻约 \'+k.sourceShot+\' 秒。<br>原图 \'+k.w')
fix('results.js','圈外也可能有变化。','圈外也可能有变化。')
fix('ballot.js',"if(!state.locked)paintScore();\n window.scrollTo", "if(!state.locked)paintScore();\n window.scrollTo") if False else None

