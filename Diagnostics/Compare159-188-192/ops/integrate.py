from pathlib import Path
p=Path('gallery.py')
s=p.read_text().replace("a['timeline']={}","""a['notes']={}
for r in rows('observations'):a['notes'].setdefault(r['id'],[]).append([r['review'],r['observation']])
assert len(a['notes'])==56
a['timeline']={}""")
p.write_text(s)
p=Path('gallery.html')
s=p.read_text().replace('<div id="cards"></div><div id="aux" class="c"></div>','''<div id="cards"></div><div id="aux" class="c"></div>
<div id="sight" style="border:1px solid var(--line);border-radius:10px;padding:12px 16px;line-height:1.75"></div>''')
s=s.replace("state.loaded=[];const list=[];","""const notes=data.notes[idx];const refs=$('sight');refs.replaceChildren();
 for (const [i,[review,item]] of notes.entries()){
   const line=document.createElement('div');line.style.marginBottom='7px';
   const b=document.createElement('b');b.style.color=i===0?'var(--ac)':'var(--mut)';b.textContent=idx+'　'+review+'　';
   line.append(b,item);
   if(i===0)refs.append(line);
   else {
       if(i===1){const more=document.createElement('details');more.innerHTML='<summary style="cursor:pointer;color:var(--spark)">查看同一机位的其他复核意见（'+(notes.length-1)+'）</summary>';refs.append(more)}
       refs.lastElementChild.append(line);
   }
 }
 if(cl(n-1)===8){
   const find=tab('定位瀑布右侧细线',()=>{setZone(-1,179/2853,1550/2007);$('region').scrollIntoView({behavior:'smooth'})},false);refs.append(find);
 }
 state.loaded=[];const list=[];""")
s=s.replace("if(state.zone<0)state.zone=1;","if(state.zone<0)state.zone=1;")
s=s.replace("if(z>=0){x=regions[z][2];y=regions[z][3]}","if(z>=0){x=regions[z][2];y=regions[z][3]}")
s=s.replace("load(clamp(parseInt(args.get('id'),10)||7,1,56));","""load(clamp(parseInt(args.get('id'),10)||7,1,56));
if(args.get('subject')==='falls'&&cl(state.n-1)===8)setZone(-1,179/2853,1550/2007);""")
p.write_text(s)
p=Path('notes.py');s=p.read_text()
s=s.replace("for idx in notes:\n assert",'''for i in notes:
 notes[i]=[(a,b.split("可请 04")[0].strip().replace('分布不同：188 更密','分布看上去不同，188 更密')) for a,b in notes[i]]
for idx in notes:
 assert''').replace("line[1]=re.sub", "line[1]=re.sub").replace("notes[i]=[(a,b.","notes[i]=[[a,b.").replace("188 更密')) for a,b in notes[i]]","188 更密')] for a,b in notes[i]]")
s=s.replace("with (out/'data/observations.csv').open",'''notes['06'].insert(0,['投影复算','159 的住宅投影更宽。草地 1,798 个点和铺装等 407 个点在 188 手机三角形里均未命中。补入第 2 类几何后，离线复算恢复这些遮挡。点“投影复算”查看。'])
notes['40'].insert(0,['投影复算','左侧体育馆外，159 的矩形暗边与遮挡盒边界吻合。188 暗边较弱，其位置与真实三角形轮廓更接近。192 已没有太阳直射。'])
with (out/'data/observations.csv').open''')
p.write_text(s)
